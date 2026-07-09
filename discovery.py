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
REQUEST_HEADERS = {
    "Accept": "application/json, text/xml, application/xml, text/html, */*",
    "User-Agent": "Mozilla/5.0 (compatible; mav-studio/1.0)",
}

THEME_QUERIES = {
    "history": ["this day in history", "historical discovery today"],
    "product_comparison": ["product launch 2026", "tech review comparison", "gadget comparison"],
    "cars": ["new car 2026", "electric vehicle review", "car comparison"],
    "geography": ["geopolitics news today", "infrastructure megaproject", "geography discovery"],
    "football": [
        "football tactical analysis",
        "Premier League tactical analysis",
        "Champions League tactical analysis",
        "football transfer tactical fit",
        "football match preview tactics",
    ],
}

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

THEME_FALLBACKS = {
    "stocks": [
        "A high-velocity stock catalyst with unusual retail attention",
        "A crowded AI trade where fundamentals and attention are diverging",
    ],
    "history": [
        "A forgotten event from this week in history that still shapes today",
        "A historical discovery that changes the popular version of a famous story",
    ],
    "product_comparison": [
        "A new tech product launch with a sharp buyer tradeoff",
        "A gadget comparison where the cheaper product may be the smarter choice",
    ],
    "cars": [
        "A new EV launch that changes the price-performance argument",
        "A car comparison built around range, charging, and real ownership cost",
    ],
    "geography": [
        "A geopolitics story where geography quietly explains the conflict",
        "An infrastructure megaproject that redraws trade routes",
    ],
    "football": [
        "A transfer rumor that exposes a club's tactical problem",
        "A Champions League matchup explained through one formation battle",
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


def _parse_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).isoformat()
    except Exception:
        return value


def _source_from_url(url: str | None) -> str:
    if not url:
        return "Google News"
    host = urlparse(url).netloc.replace("www.", "")
    return host or "Google News"


def google_news_suggestions(theme_id: str, query: str, *, limit: int = 5) -> list[DiscoverySuggestion]:
    url = (
        "https://news.google.com/rss/search"
        f"?q={quote_plus(query + ' when:14d')}&hl=en-US&gl=US&ceid=US:en"
    )
    xml = _get_text(url)
    root = ET.fromstring(xml)
    items = root.findall(".//item")
    suggestions: list[DiscoverySuggestion] = []
    for index, item in enumerate(items[:limit]):
        title = _strip_html(item.findtext("title") or "")
        link = item.findtext("link")
        source_node = item.find("source")
        source = _strip_html(source_node.text if source_node is not None else "") or _source_from_url(link)
        summary = _strip_html(item.findtext("description") or "")
        suggestions.append(
            DiscoverySuggestion(
                id=_suggestion_id(theme_id, title, index),
                theme_id=theme_id,
                title=title,
                source=source,
                url=link,
                published_at=_parse_date(item.findtext("pubDate")),
                summary=summary[:280],
                score=max(1.0, 100.0 - index),
            )
        )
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
    if any(term in text for term in FOOTBALL_ANALYSIS_TERMS):
        score += 3.0
    if any(term in text for term in FOOTBALL_ENTITY_TERMS):
        score += 2.0
    return score


def football_suggestions(*, limit: int = 10) -> list[DiscoverySuggestion]:
    suggestions: list[DiscoverySuggestion] = []
    for query in THEME_QUERIES["football"]:
        for suggestion in google_news_suggestions("football", query, limit=max(6, limit)):
            relevance = _football_relevance_score(suggestion)
            if relevance < 2.0:
                continue
            suggestion.score += relevance * 20.0
            suggestions.append(suggestion)
    return _dedupe(suggestions, limit)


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
        suggestions.append(
            DiscoverySuggestion(
                id=_suggestion_id(theme_id, title, len(suggestions)),
                theme_id=theme_id,
                title=title,
                source="Hacker News",
                url=item.get("url") or f"https://news.ycombinator.com/item?id={story_id}",
                published_at=datetime.fromtimestamp(float(item.get("time", 0)), timezone.utc).isoformat()
                if item.get("time")
                else None,
                summary=f"{item.get('score', 0)} points and {item.get('descendants', 0)} comments on Hacker News.",
                score=float(item.get("score") or 0),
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


def discover_theme(theme_id: str, *, limit: int = 10) -> list[dict[str, Any]]:
    suggestions: list[DiscoverySuggestion] = []
    try:
        if theme_id == "stocks":
            suggestions.extend(stock_suggestions(limit=limit))
        elif theme_id == "history":
            suggestions.extend(wikipedia_on_this_day(limit=6))
            for query in THEME_QUERIES[theme_id]:
                suggestions.extend(google_news_suggestions(theme_id, query, limit=3))
        elif theme_id == "product_comparison":
            suggestions.extend(hacker_news_suggestions(limit=4))
            for query in THEME_QUERIES[theme_id]:
                suggestions.extend(google_news_suggestions(theme_id, query, limit=3))
        elif theme_id == "geography":
            suggestions.extend(wikipedia_current_events(limit=5))
            for query in THEME_QUERIES[theme_id]:
                suggestions.extend(google_news_suggestions(theme_id, query, limit=3))
        elif theme_id == "football":
            suggestions.extend(football_suggestions(limit=limit))
        else:
            for query in THEME_QUERIES.get(theme_id, []):
                suggestions.extend(google_news_suggestions(theme_id, query, limit=4))
    except Exception as exc:
        logging.warning("Discovery failed for %s; using local fallback: %s", theme_id, exc)

    if not suggestions:
        suggestions = _fallback_suggestions(theme_id, limit)
    return [item.to_dict() for item in _dedupe(suggestions, limit)]


def research_topic(theme_id: str, topic: str, *, custom_angle: str = "") -> dict[str, Any]:
    """Generate a grounded research fact bundle when Gemini is configured.

    If Gemini is not available, the returned fallback still satisfies the MAV
    pipeline facts schema and keeps the UI usable.
    """
    topic = topic.strip()
    angle = custom_angle.strip()
    fallback_text = f"Topic: {topic}."
    if angle:
        fallback_text += f" Editorial angle: {angle}."

    if not os.getenv("GEMINI_API_KEY"):
        return {
            "research": fallback_text,
            "facts": [
                {"id": "grounded_research", "text": fallback_text, "source": "mav_studio"},
                {"id": "current_target", "text": topic, "source": "mav_studio"},
            ],
            "provider": "local_fallback",
        }

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            http_options=types.HttpOptions(timeout=60_000),
        )
        google_search_tool = types.Tool(google_search=types.GoogleSearch())
        prompt = (
            f"Use Google Search grounding to research a 60-second documentary video topic.\n"
            f"Theme: {theme_id}\n"
            f"Topic: {topic}\n"
            f"Angle: {angle or 'Find the strongest current editorial angle.'}\n\n"
            "Return 5-8 concise facts with dates, names, and numbers where possible. "
            "End with a one-sentence thesis for the video."
        )
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(tools=[google_search_tool]),
        )
        text = (response.text or "").strip() or fallback_text
        return {
            "research": text,
            "facts": [
                {"id": "grounded_research", "text": text, "source": "gemini_search_grounding"},
                {"id": "current_target", "text": topic, "source": "mav_studio"},
            ],
            "provider": "gemini_search_grounding",
        }
    except Exception as exc:
        logging.warning("Grounded research failed for %s: %s", topic, exc)
        return {
            "research": fallback_text,
            "facts": [
                {"id": "grounded_research", "text": fallback_text, "source": "mav_studio"},
                {"id": "current_target", "text": topic, "source": "mav_studio"},
            ],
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
