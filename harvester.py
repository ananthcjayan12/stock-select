#!/usr/bin/env python3
"""
Microapp 2: The Harvester & Research Engine

Reads the selected ticker from current_target.txt, harvests Yahoo Finance
fundamentals, and asks Gemini with Google Search grounding for current catalyst
research. Outputs raw_numbers.json and grounded_research.txt for downstream apps.
"""

from __future__ import annotations

import json
import logging
import os
import re
import signal
import sys
import warnings
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import Any, Dict, Iterator

import yfinance as yf
from dotenv import load_dotenv
from google import genai
from google.genai import types


warnings.filterwarnings("ignore", message="Timestamp.utcnow is deprecated.*")

TARGET_PATH = Path("current_target.txt")
RAW_NUMBERS_PATH = Path("raw_numbers.json")
GROUNDED_RESEARCH_PATH = Path("grounded_research.txt")
ENV_PATH = Path(".env")

TICKER_RE = re.compile(r"^[A-Z]{1,5}$")
YFINANCE_TIMEOUT_SECONDS = 20
GEMINI_TIMEOUT_MILLISECONDS = 60_000
GEMINI_MODEL = "gemini-2.5-flash"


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


@contextmanager
def time_limit(seconds: int, label: str) -> Iterator[None]:
    """Raise TimeoutError if a blocking operation exceeds the given seconds."""
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def _handle_timeout(signum: int, frame: FrameType | None) -> None:
        raise TimeoutError(f"{label} exceeded {seconds} seconds")

    previous_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, _handle_timeout)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)


def fetch_yahoo_fundamentals(ticker: str) -> Dict[str, Any]:
    """Fetch selected Yahoo Finance fields with defensive .get() access."""
    try:
        yahoo_ticker = yf.Ticker(ticker)
        with time_limit(YFINANCE_TIMEOUT_SECONDS, "Yahoo Finance harvest"):
            info = yahoo_ticker.get_info()
    except Exception as exc:
        logging.critical("Yahoo Finance harvest failed for %s: %s", ticker, exc)
        sys.exit(1)

    fields = {
        "ticker": ticker,
        # Valuation
        "marketCap": info.get("marketCap"),
        "trailingPE": info.get("trailingPE"),
        "forwardPE": info.get("forwardPE"),
        "trailingEps": info.get("trailingEps"),
        # Profitability
        "profitMargins": info.get("profitMargins"),
        "operatingMargins": info.get("operatingMargins"),
        "returnOnEquity": info.get("returnOnEquity"),
        # Revenue & cash
        "totalRevenue": info.get("totalRevenue"),
        "revenueGrowth": info.get("revenueGrowth"),
        "freeCashflow": info.get("freeCashflow"),
        # Balance sheet risk
        "debtToEquity": info.get("debtToEquity"),
        # Price context
        "currentPrice": info.get("currentPrice") or info.get("regularMarketPrice"),
        "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
        "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
        # Smart-money signals
        "shortPercentOfFloat": info.get("shortPercentOfFloat"),
        "heldPercentInstitutions": info.get("heldPercentInstitutions"),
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
    """Persist Yahoo Finance numbers for downstream infographic generation."""
    try:
        path.write_text(json.dumps(raw_numbers, indent=4), encoding="utf-8")
    except OSError as exc:
        logging.critical("Could not write %s: %s", path, exc)
        sys.exit(1)

    logging.info("Wrote Yahoo Finance fundamentals to %s", path)


def build_grounding_prompt(ticker: str, raw_numbers: Dict[str, Any]) -> str:
    """Build a tightly scoped Gemini prompt using local fundamentals as context."""
    return f"""
You are a financial research engine for a short-form market news pipeline.

Use live Google Search grounding to research {ticker} stock.

Known Yahoo Finance context:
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

    print(f"Yahoo fundamentals written: {RAW_NUMBERS_PATH}")
    print(f"Grounded research written: {GROUNDED_RESEARCH_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
