#!/usr/bin/env python3
"""Trending topic discovery for MAV Studio templates.

The functions in this module intentionally use public, no-auth feeds wherever
possible so the Studio can populate suggestions before any paid model call.
"""

from __future__ import annotations

import html
import json
import logging
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse

import requests


REQUEST_TIMEOUT_SECONDS = 12
DEFAULT_NEWS_FRESHNESS_DAYS = 3
HISTORY_NEWS_FRESHNESS_DAYS = 14
PRODUCT_NEWS_FRESHNESS_DAYS = 7
HACKER_NEWS_MAX_AGE_DAYS = 3
REQUEST_HEADERS = {
    "Accept": "application/json, text/xml, application/xml, text/html, */*",
    "User-Agent": "Mozilla/5.0 (compatible; mav-studio/1.0)",
}

THEME_QUERIES = {
    "stocks": [
        "stock market breaking news",
        "retail stocks trending",
        "earnings catalyst stock",
        "analyst upgrade stock",
        "market mover stock",
    ],
    "history": [
        "archaeological discovery",
        "historical artifact discovery",
        "ancient DNA discovery",
        "historical research breakthrough",
        "ancient artifact discovery",
    ],
    "product_comparison": [
        "new tech product launch",
        "smartphone launch",
        "AI gadget launch",
        "laptop review",
        "headphones review",
    ],
    "cars": [
        "new car launch",
        "electric vehicle launch",
        "new EV price",
        "car recall",
        "car review",
    ],
    "geography": [
        "geopolitics breaking news",
        "global infrastructure project news",
        "shipping route disruption",
        "border conflict news",
        "climate migration infrastructure news",
    ],
    "football": [
        "2026 FIFA World Cup news",
        "FIFA World Cup 2026 results",
        "World Cup 2026 standings",
        "World Cup 2026 schedule",
        "soccer football breaking news",
        "Premier League news",
        "Champions League news",
        "football transfer news",
        "football injury news",
        "football match result",
    ],
}

FOOTBALL_WORLD_CUP_QUERIES = (
    "2026 FIFA World Cup news",
    "FIFA World Cup 2026 results",
    "World Cup 2026 standings",
    "World Cup 2026 schedule",
    "World Cup knockout round updates",
)

FOOTBALL_BLOCKLIST = (
    "american football",
    "nfl",
    "college football",
    "fantasy football",
    "super bowl",
    "quarterback",
    "touchdown",
    "gridiron",
    "draft pick",
    "hospitality",
    "hotel",
    "tourism",
    "travel package",
    "fan festival",
    "economic impact",
    "airport",
    "university",
)

FOOTBALL_ANCHORS = (
    "football",
    "soccer",
    "premier league",
    "champions league",
    "la liga",
    "serie a",
    "bundesliga",
    "europa league",
    "uefa",
    "fifa",
    "world cup",
)

FOOTBALL_ANALYSIS_TERMS = (
    "tactical",
    "tactics",
    "analysis",
    "breakdown",
    "formation",
    "pressing",
    "counter-press",
    "low block",
    "match preview",
    "transfer fit",
    "squad",
    "xg",
    "possession",
)

FOOTBALL_NEWS_TERMS = (
    "breaking",
    "news",
    "transfer",
    "signing",
    "injury",
    "suspension",
    "result",
    "score",
    "fixture",
    "draw",
    "manager",
    "coach",
    "sacked",
    "appointed",
    "contract",
    "ban",
    "appeal",
)

FOOTBALL_WORLD_CUP_TERMS = (
    "world cup",
    "fifa world cup",
    "2026 world cup",
    "world cup 2026",
    "knockout round",
    "group stage",
    "standings",
    "schedule",
    "live scores",
)

FOOTBALL_ENTITY_TERMS = (
    "arsenal",
    "aston villa",
    "barcelona",
    "bayern",
    "chelsea",
    "dortmund",
    "inter",
    "juventus",
    "liverpool",
    "manchester",
    "milan",
    "napoli",
    "newcastle",
    "psg",
    "real madrid",
    "tottenham",
    "transfer",
)

HISTORY_RELEVANCE_TERMS = (
    "archaeology",
    "archaeological",
    "ancient",
    "artifact",
    "artefact",
    "fossil",
    "excavation",
    "historian",
    "archive",
    "manuscript",
    "civil war",
    "roman",
    "egypt",
    "medieval",
    "dna",
    "heritage",
)

HISTORY_BLOCKLIST = (
    "discovery center",
    "children's museum",
    "seeks input",
    "job fair",
    "calendar",
    "opening hours",
)

GEOGRAPHY_RELEVANCE_TERMS = (
    "geopolitics",
    "geopolitical",
    "border",
    "shipping",
    "route",
    "canal",
    "strait",
    "port",
    "pipeline",
    "infrastructure",
    "rail",
    "trade route",
    "climate",
    "migration",
    "drought",
    "flood",
    "territory",
    "map",
    "war",
    "conflict",
    "earthquake",
    "power grid",
)

GEOGRAPHY_BLOCKLIST = (
    "stocks",
    "earnings",
    "wall street",
    "barclays",
    "fantasy",
    "local streets repaved",
    "vmware",
    "msp",
    "cloud migration",
    "software migration",
    "customer migration",
)

PRODUCT_RELEVANCE_TERMS = (
    "launch",
    "launches",
    "launched",
    "unveil",
    "unveils",
    "announces",
    "release",
    "released",
    "review",
    "hands-on",
    "price",
    "preorder",
    "smartphone",
    "iphone",
    "android",
    "pixel",
    "galaxy",
    "laptop",
    "macbook",
    "windows",
    "headphones",
    "earbuds",
    "camera",
    "console",
    "gpu",
    "chip",
    "ai model",
    "app",
    "browser",
)

PRODUCT_BLOCKLIST = (
    "study finds",
    "researchers",
    "brain region",
    "caregiver",
    "attachment",
    "clinical trial",
    "medical",
)

CARS_RELEVANCE_TERMS = (
    "car",
    "cars",
    "ev",
    "electric",
    "vehicle",
    "recall",
    "review",
    "launch",
    "price",
    "range",
    "charging",
    "battery",
    "sedan",
    "suv",
    "truck",
    "tesla",
    "ford",
    "toyota",
    "bmw",
    "mercedes",
    "hyundai",
    "kia",
)

CARS_BLOCKLIST = (
    "stock price",
    "earnings",
)

STOCK_NEWS_BLOCKLIST = (
    "stock quote price and forecast",
    "quote price and forecast",
)

RESEARCH_THEME_GUIDANCE = {
    "football": (
        "For football topics, correct obvious team-name misspellings before searching. "
        "If the match is completed, return the competition, round, match date, final score, scorers, "
        "major cards/injuries/substitutions, managers, formations or tactical shapes, and decisive tactical pattern "
        "when those details are available. If the topic appears to be an upcoming match, say that clearly with the exact scheduled date."
    ),
    "product_comparison": (
        "For product topics, return current model names, release dates, prices, key specs, known tradeoffs, and source-backed buyer context."
    ),
    "cars": (
        "For car topics, return model year, launch or review date, price, range or powertrain specs, safety/ownership-cost facts, and competitor context."
    ),
    "geography": (
        "For geography topics, return exact places, dates, routes, distances, affected groups, and the physical or political constraint driving the story."
    ),
    "history": (
        "For history topics, return exact dates, people, places, primary-source/document context where available, and the long-term consequence."
    ),
}

THEME_FALLBACKS = {
    "stocks": [
        "Live stock catalyst unavailable - refresh discovery for current retail attention",
        "Live market news unavailable - enter a current ticker or catalyst",
    ],
    "history": [
        "Live history news unavailable - refresh for current archaeology or research discoveries",
        "Live history discovery unavailable - enter a recent history headline",
    ],
    "product_comparison": [
        "Live product news unavailable - refresh for current launches and reviews",
        "Live gadget trend unavailable - enter a recent product headline",
    ],
    "cars": [
        "Live car news unavailable - refresh for current launches, recalls, and reviews",
        "Live automotive trend unavailable - enter a recent car headline",
    ],
    "geography": [
        "Live geopolitics news unavailable - refresh for current map-driven stories",
        "Live infrastructure news unavailable - enter a recent geography headline",
    ],
    "football": [
        "Live football news unavailable - refresh for current results, transfers, and injuries",
        "Live football trend unavailable - enter a recent football headline",
    ],
}


@dataclass
class DiscoverySuggestion:
    id: str
    theme_id: str
    title: str
    source: str
    url: str | None = None
    published_at: str | None = None
    summary: str = ""
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _strip_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def _suggestion_id(theme_id: str, title: str, index: int) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-")[:54]
    return f"{theme_id}-{slug or index}"


def _get_json(url: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = requests.get(url, params=params, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    payload = response.json()
    return payload if isinstance(payload, dict) else {}


def _get_text(url: str, *, params: dict[str, Any] | None = None) -> str:
    response = requests.get(url, params=params, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.text


def load_env() -> None:
    root = Path(__file__).resolve().parent
    for path in (root / ".env", root / "template_lab" / ".env"):
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _parse_date(value: str | None) -> str | None:
    parsed = _parse_datetime(value)
    if parsed:
        return parsed.isoformat()
    return value if value else None


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc)
    except Exception:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc)
        except Exception:
            return None


def _freshness_days(theme_id: str) -> int:
    if theme_id == "history":
        return HISTORY_NEWS_FRESHNESS_DAYS
    if theme_id == "product_comparison":
        return PRODUCT_NEWS_FRESHNESS_DAYS
    return DEFAULT_NEWS_FRESHNESS_DAYS


def _recency_score(published_at: str | None, *, max_age_days: int) -> float:
    published = _parse_datetime(published_at)
    if not published:
        return 0.0
    age_hours = max(0.0, (datetime.now(timezone.utc) - published).total_seconds() / 3600)
    max_hours = max(1, max_age_days * 24)
    return max(0.0, 50.0 * (1.0 - min(age_hours, max_hours) / max_hours))


def _is_recent(published_at: str | None, *, max_age_days: int) -> bool:
    published = _parse_datetime(published_at)
    if not published:
        return True
    return published >= datetime.now(timezone.utc) - timedelta(days=max_age_days)


def _source_from_url(url: str | None) -> str:
    if not url:
        return "Google News"
    host = urlparse(url).netloc.replace("www.", "")
    return host or "Google News"


def google_news_suggestions(theme_id: str, query: str, *, limit: int = 5, freshness_days: int | None = None) -> list[DiscoverySuggestion]:
    freshness_days = freshness_days or _freshness_days(theme_id)
    url = (
        "https://news.google.com/rss/search"
        f"?q={quote_plus(query + f' when:{freshness_days}d')}&hl=en-US&gl=US&ceid=US:en"
    )
    xml = _get_text(url)
    root = ET.fromstring(xml)
    items = root.findall(".//item")
    suggestions: list[DiscoverySuggestion] = []
    for index, item in enumerate(items[: max(limit * 3, limit)]):
        title = _strip_html(item.findtext("title") or "")
        link = item.findtext("link")
        source_node = item.find("source")
        source = _strip_html(source_node.text if source_node is not None else "") or _source_from_url(link)
        summary = _strip_html(item.findtext("description") or "")
        published_at = _parse_date(item.findtext("pubDate"))
        if not title or not _is_recent(published_at, max_age_days=freshness_days):
            continue
        suggestions.append(
            DiscoverySuggestion(
                id=_suggestion_id(theme_id, title, index),
                theme_id=theme_id,
                title=title,
                source=source,
                url=link,
                published_at=published_at,
                summary=summary[:280],
                score=max(1.0, 100.0 - index) + _recency_score(published_at, max_age_days=freshness_days),
            )
        )
        if len(suggestions) >= limit:
            break
    return suggestions


def _football_relevance_score(suggestion: DiscoverySuggestion) -> float:
    text = f"{suggestion.title} {suggestion.summary} {suggestion.source}".lower()
    if any(term in text for term in FOOTBALL_BLOCKLIST):
        return -10.0
    if re.search(r"\([a-z0-9_-]{8,}\)", text):
        return -10.0
    score = 0.0
    if any(term in text for term in FOOTBALL_ANCHORS):
        score += 2.0
    if any(term in text for term in FOOTBALL_NEWS_TERMS):
        score += 3.0
    if any(term in text for term in FOOTBALL_WORLD_CUP_TERMS):
        score += 6.0
    if any(term in text for term in FOOTBALL_ANALYSIS_TERMS):
        score -= 1.0
    if any(term in text for term in FOOTBALL_ENTITY_TERMS):
        score += 2.0
    return score


def _keyword_relevance_score(
    suggestion: DiscoverySuggestion,
    *,
    terms: tuple[str, ...],
    blocklist: tuple[str, ...] = (),
) -> float:
    text = f"{suggestion.title} {suggestion.summary} {suggestion.source}".lower()
    if any(term in text for term in blocklist):
        return -10.0
    return float(sum(1 for term in terms if term in text))


def _theme_relevance_score(theme_id: str, suggestion: DiscoverySuggestion) -> float:
    if theme_id == "football":
        return _football_relevance_score(suggestion)
    if theme_id == "history":
        return _keyword_relevance_score(suggestion, terms=HISTORY_RELEVANCE_TERMS, blocklist=HISTORY_BLOCKLIST)
    if theme_id == "geography":
        return _keyword_relevance_score(suggestion, terms=GEOGRAPHY_RELEVANCE_TERMS, blocklist=GEOGRAPHY_BLOCKLIST)
    if theme_id == "product_comparison":
        return _keyword_relevance_score(suggestion, terms=PRODUCT_RELEVANCE_TERMS, blocklist=PRODUCT_BLOCKLIST)
    if theme_id == "cars":
        return _keyword_relevance_score(suggestion, terms=CARS_RELEVANCE_TERMS, blocklist=CARS_BLOCKLIST)
    return 1.0


def _filter_theme_relevance(theme_id: str, suggestions: list[DiscoverySuggestion]) -> list[DiscoverySuggestion]:
    if theme_id == "stocks":
        return suggestions
    filtered: list[DiscoverySuggestion] = []
    for suggestion in suggestions:
        relevance = _theme_relevance_score(theme_id, suggestion)
        if relevance < 1.0:
            continue
        suggestion.score += relevance * 12.0
        filtered.append(suggestion)
    return filtered


def football_suggestions(*, limit: int = 10) -> list[DiscoverySuggestion]:
    world_cup_suggestions: list[DiscoverySuggestion] = []
    general_suggestions: list[DiscoverySuggestion] = []
    for query in FOOTBALL_WORLD_CUP_QUERIES:
        for suggestion in google_news_suggestions("football", query, limit=max(6, limit), freshness_days=2):
            relevance = _football_relevance_score(suggestion)
            if relevance < 2.0:
                continue
            suggestion.score += 180.0 + relevance * 20.0
            world_cup_suggestions.append(suggestion)
    for query in THEME_QUERIES["football"]:
        if query in FOOTBALL_WORLD_CUP_QUERIES:
            continue
        for suggestion in google_news_suggestions("football", query, limit=max(6, limit), freshness_days=2):
            relevance = _football_relevance_score(suggestion)
            if relevance < 2.0:
                continue
            suggestion.score += relevance * 20.0
            general_suggestions.append(suggestion)

    merged = _dedupe(world_cup_suggestions, max(2, min(limit, 4)))
    for suggestion in _dedupe(general_suggestions + world_cup_suggestions, limit):
        if len(merged) >= limit:
            break
        if suggestion.id not in {item.id for item in merged}:
            merged.append(suggestion)
    return merged[:limit]


def wikipedia_on_this_day(theme_id: str = "history", *, limit: int = 6) -> list[DiscoverySuggestion]:
    now = datetime.now(timezone.utc)
    url = f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/{now.month}/{now.day}"
    payload = _get_json(url)
    suggestions: list[DiscoverySuggestion] = []
    for index, event in enumerate(payload.get("events", [])[:limit]):
        year = event.get("year")
        text = _strip_html(str(event.get("text", "")))
        title = f"{year}: {text}" if year else text
        page = None
        pages = event.get("pages") or []
        if pages and isinstance(pages[0], dict):
            page = pages[0].get("content_urls", {}).get("desktop", {}).get("page")
        suggestions.append(
            DiscoverySuggestion(
                id=_suggestion_id(theme_id, title, index),
                theme_id=theme_id,
                title=title,
                source="Wikipedia On This Day",
                url=page,
                published_at=now.date().isoformat(),
                summary=text[:280],
                score=120.0 - index,
            )
        )
    return suggestions


def wikipedia_current_events(theme_id: str = "geography", *, limit: int = 5) -> list[DiscoverySuggestion]:
    suggestions: list[DiscoverySuggestion] = []
    for days_back in range(0, 4):
        day = datetime.now(timezone.utc) - timedelta(days=days_back)
        page = f"Portal:Current_events/{day.year}_{day.strftime('%B')}_{day.day}"
        payload = _get_json(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "parse",
                "page": page,
                "prop": "text",
                "format": "json",
                "origin": "*",
            },
        )
        raw_html = payload.get("parse", {}).get("text", {}).get("*", "")
        items = re.findall(r"<li>(.*?)</li>", raw_html, flags=re.DOTALL)
        for item in items:
            text = _strip_html(item)
            if len(text) < 60:
                continue
            title = text.split(". ", 1)[0][:180]
            suggestions.append(
                DiscoverySuggestion(
                    id=_suggestion_id(theme_id, title, len(suggestions)),
                    theme_id=theme_id,
                    title=title,
                    source="Wikipedia Current Events",
                    url=f"https://en.wikipedia.org/wiki/{quote_plus(page.replace(' ', '_'))}",
                    published_at=day.date().isoformat(),
                    summary=text[:280],
                    score=100.0 - len(suggestions),
                )
            )
            if len(suggestions) >= limit:
                return suggestions
    return suggestions


def hacker_news_suggestions(theme_id: str = "product_comparison", *, limit: int = 5) -> list[DiscoverySuggestion]:
    ids_payload = requests.get(
        "https://hacker-news.firebaseio.com/v0/topstories.json",
        headers=REQUEST_HEADERS,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    ids_payload.raise_for_status()
    story_ids = ids_payload.json()[:35]
    suggestions: list[DiscoverySuggestion] = []
    keywords = ("launch", "product", "review", "ai", "device", "browser", "app", "model")
    for story_id in story_ids:
        item = _get_json(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json")
        title = _strip_html(str(item.get("title", "")))
        if not title or not any(keyword in title.lower() for keyword in keywords):
            continue
        published_at = (
            datetime.fromtimestamp(float(item.get("time", 0)), timezone.utc).isoformat()
            if item.get("time")
            else None
        )
        if not _is_recent(published_at, max_age_days=HACKER_NEWS_MAX_AGE_DAYS):
            continue
        suggestions.append(
            DiscoverySuggestion(
                id=_suggestion_id(theme_id, title, len(suggestions)),
                theme_id=theme_id,
                title=title,
                source="Hacker News",
                url=item.get("url") or f"https://news.ycombinator.com/item?id={story_id}",
                published_at=published_at,
                summary=f"{item.get('score', 0)} points and {item.get('descendants', 0)} comments on Hacker News.",
                score=float(item.get("score") or 0) + _recency_score(published_at, max_age_days=HACKER_NEWS_MAX_AGE_DAYS),
            )
        )
        if len(suggestions) >= limit:
            break
    return suggestions


def stock_suggestions(*, limit: int = 8) -> list[DiscoverySuggestion]:
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from selector import fetch_social_data, get_cooldowns, initialize_db, sanitize_candidates

    db_path = root / "channel_history.db"
    initialize_db(db_path)
    candidates = sanitize_candidates(fetch_social_data(), get_cooldowns(db_path=db_path))
    ranked = sorted(candidates.values(), key=lambda item: item.velocity_score, reverse=True)[:limit]
    suggestions: list[DiscoverySuggestion] = []
    for index, candidate in enumerate(ranked):
        title = f"{candidate.ticker}: retail attention velocity spike"
        suggestions.append(
            DiscoverySuggestion(
                id=_suggestion_id("stocks", title, index),
                theme_id="stocks",
                title=title,
                source="ApeWisdom + Stocktwits",
                url=f"https://stocktwits.com/symbol/{candidate.ticker}",
                published_at=datetime.now(timezone.utc).isoformat(),
                summary=(
                    f"Velocity score {candidate.velocity_score:.1f}; "
                    f"Reddit mentions {candidate.reddit_mentions:.0f}; "
                    f"Stocktwits weight {candidate.stocktwits_weight:.0f}."
                ),
                score=float(candidate.velocity_score),
            )
        )
    return suggestions


def _fallback_suggestions(theme_id: str, limit: int) -> list[DiscoverySuggestion]:
    titles = THEME_FALLBACKS.get(theme_id, THEME_FALLBACKS["history"])
    return [
        DiscoverySuggestion(
            id=_suggestion_id(theme_id, title, index),
            theme_id=theme_id,
            title=title,
            source="Local fallback",
            published_at=datetime.now(timezone.utc).date().isoformat(),
            summary="Use this as a seed topic when live discovery feeds are unavailable.",
            score=1.0,
        )
        for index, title in enumerate(titles[:limit])
    ]


def _dedupe(suggestions: list[DiscoverySuggestion], limit: int) -> list[DiscoverySuggestion]:
    seen: set[str] = set()
    unique: list[DiscoverySuggestion] = []
    for suggestion in sorted(suggestions, key=lambda item: item.score, reverse=True):
        key = re.sub(r"\W+", "", suggestion.title.lower())[:96]
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(suggestion)
        if len(unique) >= limit:
            break
    return unique


def _merge_stock_suggestions(
    social: list[DiscoverySuggestion],
    news: list[DiscoverySuggestion],
    limit: int,
) -> list[DiscoverySuggestion]:
    social_unique = _dedupe(social, limit)
    news_unique = _dedupe(news, limit)
    merged: list[DiscoverySuggestion] = []
    pairs = max(len(social_unique), len(news_unique))
    for index in range(pairs):
        if index < len(news_unique):
            merged.append(news_unique[index])
        if len(merged) >= limit:
            break
        if index < len(social_unique):
            merged.append(social_unique[index])
        if len(merged) >= limit:
            break
    return merged[:limit]


def _filter_stock_news(suggestions: list[DiscoverySuggestion]) -> list[DiscoverySuggestion]:
    filtered: list[DiscoverySuggestion] = []
    for suggestion in suggestions:
        text = f"{suggestion.title} {suggestion.summary} {suggestion.source}".lower()
        if any(term in text for term in STOCK_NEWS_BLOCKLIST):
            continue
        filtered.append(suggestion)
    return filtered


def discover_theme(theme_id: str, *, limit: int = 10) -> list[dict[str, Any]]:
    suggestions: list[DiscoverySuggestion] = []
    try:
        if theme_id == "stocks":
            social_suggestions = stock_suggestions(limit=limit)
            news_suggestions: list[DiscoverySuggestion] = []
            for query in THEME_QUERIES[theme_id]:
                news_suggestions.extend(google_news_suggestions(theme_id, query, limit=3, freshness_days=2))
            news_suggestions = _filter_stock_news(news_suggestions)
            suggestions = _merge_stock_suggestions(social_suggestions, news_suggestions, limit)
        elif theme_id == "history":
            for query in THEME_QUERIES[theme_id]:
                suggestions.extend(google_news_suggestions(theme_id, query, limit=4))
        elif theme_id == "product_comparison":
            suggestions.extend(hacker_news_suggestions(limit=4))
            for query in THEME_QUERIES[theme_id]:
                suggestions.extend(google_news_suggestions(theme_id, query, limit=4))
        elif theme_id == "geography":
            for query in THEME_QUERIES[theme_id]:
                suggestions.extend(google_news_suggestions(theme_id, query, limit=4))
            suggestions.extend(wikipedia_current_events(limit=5))
        elif theme_id == "football":
            suggestions.extend(football_suggestions(limit=limit))
        else:
            for query in THEME_QUERIES.get(theme_id, []):
                suggestions.extend(google_news_suggestions(theme_id, query, limit=4))
    except Exception as exc:
        logging.warning("Discovery failed for %s; using local fallback: %s", theme_id, exc)

    if theme_id != "stocks":
        suggestions = _filter_theme_relevance(theme_id, suggestions)
    if not suggestions:
        suggestions = _fallback_suggestions(theme_id, limit)
    if theme_id == "stocks":
        return [item.to_dict() for item in suggestions[:limit]]
    return [item.to_dict() for item in _dedupe(suggestions, limit)]


def research_topic(theme_id: str, topic: str, *, custom_angle: str = "") -> dict[str, Any]:
    """Generate a grounded research fact bundle when Gemini is configured.

    If Gemini is not available, the returned fallback still satisfies the MAV
    pipeline facts schema and keeps the UI usable.
    """
    load_env()
    topic = topic.strip()
    angle = custom_angle.strip()
    fallback_text = f"Topic: {topic}."
    if angle:
        fallback_text += f" Editorial angle: {angle}."

    def facts_for(text: str, source: str) -> list[dict[str, str]]:
        facts = [
            {"id": "grounded_research", "text": text, "source": source},
            {"id": "current_target", "text": topic, "source": "mav_studio"},
        ]
        if angle:
            facts.append({"id": "editorial_angle", "text": angle, "source": "mav_studio"})
        return facts

    gemini_api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not gemini_api_key:
        return {
            "research": fallback_text,
            "facts": facts_for(fallback_text, "mav_studio"),
            "provider": "local_fallback",
        }

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=gemini_api_key,
            http_options=types.HttpOptions(timeout=60_000),
        )
        google_search_tool = types.Tool(google_search=types.GoogleSearch())
        prompt = (
            f"Use Google Search grounding to research a 60-second evergreen documentary video topic.\n"
            f"Theme: {theme_id}\n"
            f"Topic: {topic}\n"
            f"Angle: {angle or 'Find the strongest source-backed editorial angle.'}\n\n"
            f"Theme-specific requirements: {RESEARCH_THEME_GUIDANCE.get(theme_id, 'Use the most relevant current, source-backed facts for this template.')}\n\n"
            "Return 5-8 concise facts with names, numbers, and absolute dates where possible. "
            "Prioritize up-to-date, verifiable sources from Google Search grounding. "
            "Do not use date-relative phrasing such as today, now, currently, recently, this week, or latest. "
            "If a fact is time-sensitive, anchor it with an exact date or season/year. "
            "End with a one-sentence evergreen thesis for the video."
        )
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(tools=[google_search_tool]),
        )
        text = (response.text or "").strip() or fallback_text
        return {
            "research": text,
            "facts": facts_for(text, "gemini_search_grounding"),
            "provider": "gemini_search_grounding",
        }
    except Exception as exc:
        logging.warning("Grounded research failed for %s: %s", topic, exc)
        return {
            "research": fallback_text,
            "facts": facts_for(fallback_text, "mav_studio"),
            "provider": "local_fallback_after_error",
        }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Discover MAV Studio topics.")
    parser.add_argument("theme_id", choices=["stocks", "history", "product_comparison", "cars", "geography", "football"])
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    print(json.dumps(discover_theme(args.theme_id, limit=args.limit), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
