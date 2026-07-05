from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from mav_schema import LAB_ROOT

REPO_ROOT = LAB_ROOT.parent
RAW_NUMBERS_PATH = REPO_ROOT / "raw_numbers.json"
GROUNDED_RESEARCH_PATH = REPO_ROOT / "grounded_research.txt"
CURRENT_TARGET_PATH = REPO_ROOT / "current_target.txt"


def read_pipeline_inputs() -> dict[str, Any]:
    raw_numbers = json.loads(RAW_NUMBERS_PATH.read_text(encoding="utf-8"))
    grounded_research = GROUNDED_RESEARCH_PATH.read_text(encoding="utf-8").strip()
    current_target = CURRENT_TARGET_PATH.read_text(encoding="utf-8").strip()
    ticker = str(raw_numbers.get("ticker") or current_target).strip().upper()
    facts = [
        {"id": "raw_numbers", "text": f"Structured fundamentals for {ticker}: {json.dumps(raw_numbers, ensure_ascii=False)}", "source": str(RAW_NUMBERS_PATH.name)},
        {"id": "grounded_research", "text": grounded_research, "source": str(GROUNDED_RESEARCH_PATH.name)},
        {"id": "current_target", "text": f"Current target ticker is {current_target}.", "source": str(CURRENT_TARGET_PATH.name)},
    ]
    topic = f"{ticker} catalyst from current pipeline inputs"
    return {
        "ticker": ticker,
        "topic": topic,
        "raw_numbers": raw_numbers,
        "grounded_research": grounded_research,
        "current_target": current_target,
        "facts": facts,
        "narrative_mode": classify_narrative_mode(grounded_research),
    }


def classify_narrative_mode(grounded_research: str) -> str:
    text = grounded_research.lower().strip()
    last_line = text.rsplit("\n", 1)[-1].strip().rstrip(".")
    if last_line == "bearish":
        return "bear_pressure"
    if last_line == "bullish":
        return "bull_breakout"
    bear = sum(1 for kw in ("lawsuit", "litigation", "risk", "negative", "antitrust", "pressure", "concern") if kw in text)
    turnaround = sum(1 for kw in ("recovery", "turnaround", "restructuring", "comeback", "transformation") if kw in text)
    sector = sum(1 for kw in ("sector", "industry", "ai", "infrastructure", "memory", "supply") if kw in text)
    if bear >= 2:
        return "bear_pressure"
    if turnaround >= 2:
        return "turnaround"
    if sector >= 3:
        return "sector_wave"
    return "bull_breakout"


def facts_from_file(path: Path) -> list[dict[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("facts"), list):
        return payload["facts"]
    raise ValueError("Facts file must be a list or an object with a facts list")


def concise_topic_from_research(ticker: str, grounded_research: str) -> str:
    first = re.split(r"(?<=[.!?])\s+", grounded_research.strip())[0]
    return f"{ticker}: {first[:120]}"
