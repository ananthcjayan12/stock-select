#!/usr/bin/env python3
"""
Microapp 2: The Harvester & Research Engine

Reads the selected ticker from current_target.txt, harvests market fundamentals,
and asks Gemini with Google Search grounding for current catalyst research.
Outputs raw_numbers.json and grounded_research.txt for downstream apps.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict

import requests
from dotenv import load_dotenv
from google import genai
from google.genai import types


TARGET_PATH = Path("current_target.txt")
RAW_NUMBERS_PATH = Path("raw_numbers.json")
GROUNDED_RESEARCH_PATH = Path("grounded_research.txt")
ENV_PATH = Path(".env")

TICKER_RE = re.compile(r"^[A-Z]{1,5}$")
REQUEST_TIMEOUT_SECONDS = 20
GEMINI_TIMEOUT_MILLISECONDS = 60_000
GEMINI_MODEL = "gemini-2.5-flash"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
NASDAQ_SUMMARY_URL = "https://api.nasdaq.com/api/quote/{ticker}/summary"
NASDAQ_FINANCIALS_URL = "https://api.nasdaq.com/api/company/{ticker}/financials"
REQUEST_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.nasdaq.com",
    "Referer": "https://www.nasdaq.com/market-activity/stocks",
    "User-Agent": "Mozilla/5.0 (compatible; stock-select/1.0)",
}
FINANCIAL_STATEMENT_SCALE = 1000


def read_target(path: Path = TARGET_PATH) -> str:
    """Read and validate the ticker selected by Microapp 1."""
    try:
        ticker = path.read_text(encoding="utf-8").strip().upper()
    except FileNotFoundError:
        logging.critical("Missing target handoff file: %s", path)
        sys.exit(1)
    except OSError as exc:
        logging.critical("Could not read target handoff file %s: %s", path, exc)
        sys.exit(1)

    if not ticker:
        logging.critical("Target handoff file is empty: %s", path)
        sys.exit(1)
    if not TICKER_RE.fullmatch(ticker):
        logging.critical("Invalid ticker in %s: %r", path, ticker)
        sys.exit(1)

    return ticker


def _json_safe(value: Any) -> Any:
    """Convert common finance-library scalar values into JSON-safe values."""
    if value is None:
        return None
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    return value


def _coerce_float(value: Any) -> float | None:
    """Parse common finance strings like '$1,234', '12.5%', or '--'."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    if text.upper() in {"", "N/A", "NA", "--", "NONE", "NULL"}:
        return None

    is_negative = text.startswith("(") and text.endswith(")")
    if is_negative:
        text = text[1:-1]

    is_percent = text.endswith("%")
    text = text.replace("$", "").replace(",", "").replace("%", "").strip()

    try:
        number = float(text)
    except ValueError:
        return None

    if is_negative:
        number = -number
    if is_percent:
        number /= 100
    return number


def _fetch_json(url: str, *, params: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Fetch JSON using requests so the harvester does not depend on pandas/yfinance."""
    response = requests.get(
        url,
        params=params,
        headers=REQUEST_HEADERS,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    return payload if isinstance(payload, dict) else {}


def _fetch_yahoo_chart_meta(ticker: str) -> Dict[str, Any]:
    """Fetch price context from Yahoo's anonymous chart endpoint."""
    payload = _fetch_json(
        YAHOO_CHART_URL.format(ticker=ticker),
        params={"range": "1y", "interval": "1d"},
    )
    chart = payload.get("chart") if isinstance(payload.get("chart"), dict) else {}
    error = chart.get("error")
    results = chart.get("result") or []
    if error:
        raise RuntimeError(error)
    if not results or not isinstance(results[0], dict):
        raise RuntimeError("Yahoo chart endpoint returned no result")
    meta = results[0].get("meta") or {}
    return meta if isinstance(meta, dict) else {}


def _try_fetch_nasdaq_summary(ticker: str) -> Dict[str, Any]:
    """Fetch Nasdaq quote summary; return an empty dict if the endpoint is unavailable."""
    try:
        payload = _fetch_json(
            NASDAQ_SUMMARY_URL.format(ticker=ticker),
            params={"assetclass": "stocks"},
        )
    except Exception as exc:
        logging.warning(
            "Nasdaq summary fetch failed for %s; continuing with partial fundamentals: %s",
            ticker,
            exc,
        )
        return {}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    return data


def _try_fetch_nasdaq_financials(ticker: str) -> Dict[str, Any]:
    """Fetch Nasdaq annual financials; return an empty dict if the endpoint is unavailable."""
    try:
        payload = _fetch_json(
            NASDAQ_FINANCIALS_URL.format(ticker=ticker),
            params={"frequency": 1},
        )
    except Exception as exc:
        logging.warning(
            "Nasdaq financials fetch failed for %s; continuing with partial fundamentals: %s",
            ticker,
            exc,
        )
        return {}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    return data


def _summary_value(summary: Dict[str, Any], key: str) -> Any:
    summary_data = summary.get("summaryData") if isinstance(summary.get("summaryData"), dict) else {}
    entry = summary_data.get(key) if isinstance(summary_data.get(key), dict) else {}
    return entry.get("value")


def _financial_row(financials: Dict[str, Any], table_name: str, label: str) -> Dict[str, Any]:
    table = financials.get(table_name) if isinstance(financials.get(table_name), dict) else {}
    for row in table.get("rows") or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("value1", "")).strip().lower() == label.lower():
            return row
    return {}


def _annual_statement_value(
    financials: Dict[str, Any],
    table_name: str,
    label: str,
    period_key: str = "value2",
) -> float | None:
    value = _coerce_float(_financial_row(financials, table_name, label).get(period_key))
    return value * FINANCIAL_STATEMENT_SCALE if value is not None else None


def _annual_ratio_value(
    financials: Dict[str, Any],
    label: str,
    period_key: str = "value2",
) -> float | None:
    return _coerce_float(_financial_row(financials, "financialRatiosTable", label).get(period_key))


def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def _first_not_none(*values: float | None) -> float | None:
    for value in values:
        if value is not None:
            return value
    return None


def fetch_yahoo_fundamentals(ticker: str) -> Dict[str, Any]:
    """Fetch selected market fields without yfinance's pandas-backed info path."""
    try:
        chart_meta = _fetch_yahoo_chart_meta(ticker)
    except Exception as exc:
        logging.critical("Yahoo Finance chart harvest failed for %s: %s", ticker, exc)
        sys.exit(1)

    nasdaq_summary = _try_fetch_nasdaq_summary(ticker)
    nasdaq_financials = _try_fetch_nasdaq_financials(ticker)

    current_price = _coerce_float(chart_meta.get("regularMarketPrice"))
    market_cap = _coerce_float(_summary_value(nasdaq_summary, "MarketCap"))
    fifty_two_week_high = _coerce_float(chart_meta.get("fiftyTwoWeekHigh"))
    fifty_two_week_low = _coerce_float(chart_meta.get("fiftyTwoWeekLow"))

    total_revenue = _annual_statement_value(nasdaq_financials, "incomeStatementTable", "Total Revenue")
    previous_revenue = _annual_statement_value(
        nasdaq_financials,
        "incomeStatementTable",
        "Total Revenue",
        "value3",
    )
    operating_income = _annual_statement_value(nasdaq_financials, "incomeStatementTable", "Operating Income")
    net_income = _annual_statement_value(nasdaq_financials, "incomeStatementTable", "Net Income")
    operating_cash_flow = _annual_statement_value(nasdaq_financials, "cashFlowTable", "Net Cash Flow-Operating")
    capital_expenditures = _annual_statement_value(nasdaq_financials, "cashFlowTable", "Capital Expenditures")
    long_term_debt = _annual_statement_value(nasdaq_financials, "balanceSheetTable", "Long-Term Debt")
    total_equity = _annual_statement_value(nasdaq_financials, "balanceSheetTable", "Total Equity")

    shares_outstanding = _safe_ratio(market_cap, current_price)
    trailing_eps = _safe_ratio(net_income, shares_outstanding)
    trailing_pe = _safe_ratio(current_price, trailing_eps)
    if trailing_pe is None:
        trailing_pe = _safe_ratio(market_cap, net_income)

    free_cash_flow = None
    if operating_cash_flow is not None and capital_expenditures is not None:
        free_cash_flow = operating_cash_flow + capital_expenditures
    debt_to_equity_ratio = _safe_ratio(long_term_debt, total_equity)

    fields = {
        "ticker": ticker,
        # Valuation
        "marketCap": market_cap,
        "trailingPE": trailing_pe,
        "forwardPE": None,
        "trailingEps": trailing_eps,
        # Profitability
        "profitMargins": _first_not_none(
            _annual_ratio_value(nasdaq_financials, "Profit Margin"),
            _safe_ratio(net_income, total_revenue),
        ),
        "operatingMargins": _first_not_none(
            _annual_ratio_value(nasdaq_financials, "Operating Margin"),
            _safe_ratio(operating_income, total_revenue),
        ),
        "returnOnEquity": _first_not_none(
            _annual_ratio_value(nasdaq_financials, "After Tax ROE"),
            _safe_ratio(net_income, total_equity),
        ),
        # Revenue & cash
        "totalRevenue": total_revenue,
        "revenueGrowth": _safe_ratio(
            total_revenue - previous_revenue
            if total_revenue is not None and previous_revenue is not None
            else None,
            abs(previous_revenue) if previous_revenue is not None else None,
        ),
        "freeCashflow": free_cash_flow,
        # Balance sheet risk
        "debtToEquity": debt_to_equity_ratio * 100 if debt_to_equity_ratio is not None else None,
        # Price context
        "currentPrice": current_price,
        "fiftyTwoWeekHigh": fifty_two_week_high,
        "fiftyTwoWeekLow": fifty_two_week_low,
        # Smart-money signals
        "shortPercentOfFloat": None,
        "heldPercentInstitutions": None,
        "fundamentalSources": ["Yahoo Finance chart API", "Nasdaq quote/financials API"],
    }

    safe = {key: _json_safe(value) for key, value in fields.items()}

    # Derived: how close is the stock to its 52-week high?
    current = safe.get("currentPrice")
    high = safe.get("fiftyTwoWeekHigh")
    if current and high and high > 0:
        safe["pricePct52wHigh"] = round((current / high) * 100, 1)
    else:
        safe["pricePct52wHigh"] = None

    return safe


def write_raw_numbers(raw_numbers: Dict[str, Any], path: Path = RAW_NUMBERS_PATH) -> None:
    """Persist market numbers for downstream infographic generation."""
    try:
        path.write_text(json.dumps(raw_numbers, indent=4), encoding="utf-8")
    except OSError as exc:
        logging.critical("Could not write %s: %s", path, exc)
        sys.exit(1)

    logging.info("Wrote market fundamentals to %s", path)


def build_grounding_prompt(ticker: str, raw_numbers: Dict[str, Any]) -> str:
    """Build a tightly scoped Gemini prompt using local fundamentals as context."""
    return f"""
You are a financial research engine for a short-form market news pipeline.

Use live Google Search grounding to research {ticker} stock.

Known market fundamentals context:
- Market capitalization: {raw_numbers.get("marketCap")}
- Trailing P/E: {raw_numbers.get("trailingPE")}
- Forward P/E: {raw_numbers.get("forwardPE")}
- Profit margins: {raw_numbers.get("profitMargins")}
- Operating margins: {raw_numbers.get("operatingMargins")}
- Return on equity: {raw_numbers.get("returnOnEquity")}
- Total revenue: {raw_numbers.get("totalRevenue")}

Find the exact catalyst from the last 24-48 hours that could explain why {ticker}
is seeing elevated retail trader attention today. Prioritize earnings releases,
guidance changes, analyst upgrades/downgrades, major contracts, product launches,
regulatory news, litigation, leadership changes, M&A, or sector-wide news.

Return concise factual research only:
1. Main catalyst in 2-4 sentences.
2. Why retail traders may care.
3. Key numbers or dates from the source material.
4. Brief source list with publication names or URLs when available.
5. Overall catalyst sentiment as the very last line of your response — write exactly one word: bullish, bearish, or mixed. No punctuation, no label, just the word on its own line.

If no credible recent catalyst is found, say that clearly and summarize the
closest relevant recent context without inventing facts.
""".strip()


def generate_grounded_research(ticker: str, raw_numbers: Dict[str, Any]) -> str:
    """Ask Gemini for grounded catalyst research using native Google Search."""
    if not os.getenv("GEMINI_API_KEY"):
        logging.critical("GEMINI_API_KEY is not set; cannot call Gemini grounding engine")
        sys.exit(1)

    try:
        http_options = types.HttpOptions(timeout=GEMINI_TIMEOUT_MILLISECONDS)
        client = genai.Client(http_options=http_options)
        google_search_tool = types.Tool(google_search=types.GoogleSearch())
        config = types.GenerateContentConfig(
            tools=[google_search_tool],
            http_options=http_options,
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=build_grounding_prompt(ticker, raw_numbers),
            config=config,
        )
    except Exception as exc:
        logging.critical("Gemini grounded research generation failed for %s: %s", ticker, exc)
        sys.exit(1)

    research_text = (response.text or "").strip()
    if not research_text:
        logging.critical("Gemini returned empty research text for %s", ticker)
        sys.exit(1)

    return research_text


def write_grounded_research(research_text: str, path: Path = GROUNDED_RESEARCH_PATH) -> None:
    """Persist grounded catalyst research for the narrative builder."""
    try:
        path.write_text(research_text, encoding="utf-8")
    except OSError as exc:
        logging.critical("Could not write %s: %s", path, exc)
        sys.exit(1)

    logging.info("Wrote grounded research context to %s", path)


def main() -> int:
    """Run Microapp 2 end to end."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    load_dotenv(dotenv_path=ENV_PATH)

    ticker = read_target()
    logging.info("Harvesting research context for %s", ticker)

    raw_numbers = fetch_yahoo_fundamentals(ticker)
    write_raw_numbers(raw_numbers)

    research_text = generate_grounded_research(ticker, raw_numbers)
    write_grounded_research(research_text)

    print(f"Market fundamentals written: {RAW_NUMBERS_PATH}")
    print(f"Grounded research written: {GROUNDED_RESEARCH_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
