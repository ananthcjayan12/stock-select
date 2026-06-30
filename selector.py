#!/usr/bin/env python3
"""
Microapp 1: The Stock Selector

Collects retail-social ticker velocity from ApeWisdom and Stocktwits, filters out
recently published tickers, applies a Google Trends spike multiplier, and writes
the winning ticker to current_target.txt for the next pipeline stage.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Set

import requests

try:
    from pytrends.request import TrendReq
except ImportError:  # Keep the social selector usable even if pytrends is absent.
    TrendReq = None  # type: ignore[assignment]


DB_PATH = Path("channel_history.db")
OUTPUT_PATH = Path("current_target.txt")

APEWISDOM_URL = "https://apewisdom.io/api/v1.0/filter/all-stocks/page/1"
STOCKTWITS_URL = "https://api.stocktwits.com/api/2/trending/symbols.json"
REQUEST_TIMEOUT_SECONDS = 10
REQUEST_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (compatible; stock-select/1.0)",
}

COOLDOWN_DAYS = 30
APEWISDOM_LIMIT = 25
STOCKTWITS_WEIGHTED_LIMIT = 20
GOOGLE_TRENDS_TIMEFRAME = "now 7-d"
GOOGLE_TRENDS_GEO = "US"
GOOGLE_TRENDS_BATCH_SIZE = 5
GOOGLE_TRENDS_BATCH_DELAY_SECONDS = 2
USE_GOOGLE_TRENDS = False
MAX_ATTENTION_SPIKE_RATIO = 3.0
US_STOCKTWITS_REGIONS = {"US"}
US_STOCKTWITS_EXCHANGES = {"NASDAQ", "NYSE", "AMEX", "NYSEARCA", "OTC"}

MACRO_NOISE = {"USD", "CEO", "CALL", "PUT", "SPY", "QQQ", "IWM", "VXX"}
TICKER_RE = re.compile(r"^[A-Z]{1,5}$")


@dataclass
class CandidateScore:
    """Holds all scoring components for one ticker."""

    ticker: str
    reddit_mentions: float = 0.0
    reddit_mentions_24h_ago: float = 0.0
    stocktwits_weight: float = 0.0
    google_spike_ratio: float = 1.0

    @property
    def velocity_score(self) -> float:
        return (self.reddit_mentions + self.stocktwits_weight) * self.google_spike_ratio


def initialize_db(db_path: Path = DB_PATH) -> None:
    """Create the local history database and required table if absent."""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS video_history (
                ticker TEXT UNIQUE,
                published_date TEXT,
                narrative_mode TEXT
            )
            """
        )
        # Add narrative_mode to existing databases created before this column existed.
        try:
            conn.execute("ALTER TABLE video_history ADD COLUMN narrative_mode TEXT")
        except Exception:
            pass  # Column already present — safe to ignore.
        conn.commit()


def get_cooldowns(db_path: Path = DB_PATH, days: int = COOLDOWN_DAYS) -> Set[str]:
    """Return tickers published within the cooldown window."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT ticker
            FROM video_history
            WHERE date(published_date) >= date(?)
            """,
            (cutoff,),
        ).fetchall()

    return {str(row[0]).upper() for row in rows if row and row[0]}


def _merge_candidate(
    candidates: Dict[str, CandidateScore],
    ticker: str,
    *,
    reddit_mentions: float = 0.0,
    reddit_mentions_24h_ago: float = 0.0,
    stocktwits_weight: float = 0.0,
) -> None:
    """Add or update a ticker's social scoring components."""
    normalized = ticker.strip().upper()
    if not normalized:
        return

    candidate = candidates.setdefault(normalized, CandidateScore(ticker=normalized))
    candidate.reddit_mentions += reddit_mentions
    candidate.reddit_mentions_24h_ago += reddit_mentions_24h_ago
    candidate.stocktwits_weight += stocktwits_weight


def _extract_apewisdom_records(payload: object) -> list:
    """Return ApeWisdom records from either the documented array or paged shape."""
    if isinstance(payload, dict):
        records = payload.get("results", [])
    elif isinstance(payload, list):
        records = payload
    else:
        records = []

    return list(records or [])


def _is_us_stocktwits_symbol(record: dict) -> bool:
    """Keep only US Stocktwits stock records before ticker sanitization."""
    region = str(record.get("region", "")).upper()
    exchange = str(record.get("exchange", "")).upper()
    instrument_class = str(record.get("instrument_class", "")).upper()

    return (
        region in US_STOCKTWITS_REGIONS
        and exchange in US_STOCKTWITS_EXCHANGES
        and instrument_class == "STOCK"
    )


def fetch_social_data() -> Dict[str, CandidateScore]:
    """
    Fetch and combine social candidates from ApeWisdom and Stocktwits.

    Each source is isolated in its own try/except block so one upstream outage does
    not prevent the selector from using the other feed.
    """
    candidates: Dict[str, CandidateScore] = {}

    try:
        response = requests.get(APEWISDOM_URL, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()

        records = _extract_apewisdom_records(payload)
        for record in list(records or [])[:APEWISDOM_LIMIT]:
            ticker = str(record.get("ticker", ""))
            mentions = float(record.get("mentions", 0) or 0)
            mentions_24h_ago = float(record.get("mentions_24h_ago", 0) or 0)
            _merge_candidate(
                candidates,
                ticker,
                reddit_mentions=mentions,
                reddit_mentions_24h_ago=mentions_24h_ago,
            )
    except Exception as exc:
        logging.warning("ApeWisdom fetch failed; continuing without it: %s", exc)

    try:
        response = requests.get(STOCKTWITS_URL, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()
        symbols = payload.get("symbols", []) if isinstance(payload, dict) else []

        # The requested formula is positive for the first 20 zero-based positions.
        us_stock_symbols = [record for record in symbols if _is_us_stocktwits_symbol(record)]
        if not us_stock_symbols:
            logging.warning("Stocktwits returned no US stock symbols in the trending feed")

        for index, record in enumerate(us_stock_symbols[:STOCKTWITS_WEIGHTED_LIMIT]):
            symbol_value = record.get("symbol", "")
            ticker = symbol_value.get("symbol", "") if isinstance(symbol_value, dict) else symbol_value
            weight = float((20 - index) * 15)
            _merge_candidate(candidates, str(ticker), stocktwits_weight=weight)
    except Exception as exc:
        logging.warning("Stocktwits fetch failed; continuing without it: %s", exc)

    return candidates


def sanitize_candidates(
    candidates: Dict[str, CandidateScore],
    cooldown_tickers: Iterable[str],
) -> Dict[str, CandidateScore]:
    """Discard tickers that violate cooldown, ticker-shape, or macro-noise rules."""
    cooldown_set = {ticker.upper() for ticker in cooldown_tickers}
    sanitized: Dict[str, CandidateScore] = {}

    for ticker, candidate in candidates.items():
        if ticker in cooldown_set:
            logging.info("Skipping %s: in %s-day cooldown", ticker, COOLDOWN_DAYS)
            continue
        if ticker in MACRO_NOISE:
            logging.info("Skipping %s: macro/noise ticker", ticker)
            continue
        if not TICKER_RE.fullmatch(ticker):
            logging.info("Skipping %s: invalid ticker format", ticker)
            continue

        sanitized[ticker] = candidate

    return sanitized


def _chunks(items: Sequence[str], size: int) -> Iterable[List[str]]:
    """Yield fixed-size chunks while preserving ticker order."""
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def _calculate_spike_ratio_from_series(series) -> float:
    """Calculate last-24-hours mean divided by full trailing-window mean."""
    series = series.astype(float)
    trailing_mean = float(series.mean())
    if trailing_mean <= 0:
        return 1.0

    last_timestamp = series.index.max()
    cutoff = last_timestamp - timedelta(hours=24)
    last_24h_series = series[series.index >= cutoff]
    last_24h_mean = float(last_24h_series.mean()) if not last_24h_series.empty else trailing_mean

    if last_24h_mean <= 0:
        return 1.0

    return last_24h_mean / trailing_mean


def _is_rate_limit_error(exc: Exception) -> bool:
    """Detect Google Trends throttling from pytrends' exception message."""
    return "429" in str(exc) or "Too Many Requests" in str(exc)


def calculate_google_spikes(tickers: Sequence[str]) -> Dict[str, float]:
    """
    Calculate Google spike ratios in small batches.

    PyTrends supports up to five keywords per payload. Batching reduces the number
    of Google requests sharply versus one TrendReq session per ticker, which helps
    avoid HTTP 429 rate limiting from the unofficial Trends endpoint.
    """
    ratios = {ticker: 1.0 for ticker in tickers}

    if TrendReq is None:
        logging.warning("pytrends is not installed; defaulting all spike ratios to 1.0")
        return ratios

    try:
        pytrends = TrendReq(
            hl="en-US",
            tz=360,
            timeout=(REQUEST_TIMEOUT_SECONDS, REQUEST_TIMEOUT_SECONDS),
            requests_args={"headers": REQUEST_HEADERS},
        )
    except Exception as exc:
        logging.warning("Could not initialize Google Trends client; using neutral ratios: %s", exc)
        return ratios

    ticker_list = list(tickers)
    for batch_index, ticker_batch in enumerate(_chunks(ticker_list, GOOGLE_TRENDS_BATCH_SIZE), start=1):
        keyword_by_ticker = {ticker: f"{ticker} stock" for ticker in ticker_batch}
        keywords = list(keyword_by_ticker.values())

        try:
            pytrends.build_payload(keywords, timeframe=GOOGLE_TRENDS_TIMEFRAME, geo=GOOGLE_TRENDS_GEO)
            trend_data = pytrends.interest_over_time()

            if trend_data.empty:
                logging.info("No Google Trends data for batch %s; using neutral ratios", batch_index)
                continue

            for ticker, keyword in keyword_by_ticker.items():
                if keyword not in trend_data.columns:
                    logging.info("No Google Trends column for %s; using neutral ratio", ticker)
                    continue
                ratios[ticker] = _calculate_spike_ratio_from_series(trend_data[keyword])
        except Exception as exc:
            logging.warning(
                "Google Trends batch %s failed for %s; using neutral ratios: %s",
                batch_index,
                ", ".join(ticker_batch),
                exc,
            )
            if _is_rate_limit_error(exc):
                logging.warning("Google Trends rate limit detected; skipping remaining Trends batches this run")
                break

        if batch_index * GOOGLE_TRENDS_BATCH_SIZE < len(ticker_list):
            time.sleep(GOOGLE_TRENDS_BATCH_DELAY_SECONDS)

    return ratios


def calculate_google_spike(ticker: str) -> float:
    """
    Calculate last-24-hours Google Trends mean divided by trailing-7-day mean.

    If Trends data is unavailable, empty, or has a zero denominator, return the
    neutral multiplier 1.0 so social scoring can continue.
    """
    return calculate_google_spikes([ticker]).get(ticker, 1.0)


def calculate_attention_spikes(candidates: Dict[str, CandidateScore]) -> Dict[str, float]:
    """
    Return the multiplier used by the scoring model.

    By default this uses ApeWisdom's own 24-hour mention momentum, which is free,
    fast, and first-party to the social data source. Google Trends can still be
    enabled with USE_GOOGLE_TRENDS, but pytrends is an unofficial client and is
    often rate-limited by Google.
    """
    if USE_GOOGLE_TRENDS:
        return calculate_google_spikes(list(candidates.keys()))

    ratios: Dict[str, float] = {}
    for ticker, candidate in candidates.items():
        if candidate.reddit_mentions_24h_ago <= 0 or candidate.reddit_mentions <= 0:
            ratios[ticker] = 1.0
            continue

        raw_ratio = candidate.reddit_mentions / candidate.reddit_mentions_24h_ago
        ratios[ticker] = min(max(raw_ratio, 0.1), MAX_ATTENTION_SPIKE_RATIO)

    return ratios


def write_current_target(ticker: str, output_path: Path = OUTPUT_PATH) -> None:
    """Overwrite the downstream handshake file with only the chosen ticker."""
    output_path.write_text(ticker.upper(), encoding="utf-8")


def main() -> int:
    """Run the selector end to end."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    initialize_db()
    cooldowns = get_cooldowns()
    logging.info("Loaded %d ticker(s) from the %s-day cooldown database", len(cooldowns), COOLDOWN_DAYS)

    candidates = fetch_social_data()
    filtered_candidates = sanitize_candidates(candidates, cooldowns)
    logging.info("Processing %d sanitized ticker candidate(s)", len(filtered_candidates))

    if not filtered_candidates:
        write_current_target("")
        logging.error("No valid ticker candidates found; wrote an empty current_target.txt")
        return 1

    google_spike_ratios = calculate_attention_spikes(filtered_candidates)
    scored_candidates = []
    for ticker, candidate in filtered_candidates.items():
        candidate.google_spike_ratio = google_spike_ratios.get(ticker, 1.0)
        scored_candidates.append(candidate)
        logging.info(
            "Score %s: reddit=%.2f reddit_24h_ago=%.2f stocktwits=%.2f attention_spike=%.3f velocity=%.2f",
            ticker,
            candidate.reddit_mentions,
            candidate.reddit_mentions_24h_ago,
            candidate.stocktwits_weight,
            candidate.google_spike_ratio,
            candidate.velocity_score,
        )

    scored_candidates.sort(key=lambda item: item.velocity_score, reverse=True)
    winner = scored_candidates[0]

    write_current_target(winner.ticker)
    logging.info("Winning ticker: %s", winner.ticker)
    logging.info("Final score: %.2f", winner.velocity_score)
    print(f"Winning ticker: {winner.ticker}")
    print(f"Final score: {winner.velocity_score:.2f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
