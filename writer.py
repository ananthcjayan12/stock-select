#!/usr/bin/env python3
"""
Microapp 3: The Script Writer (Think School Edition)

Reads financial fundamentals and grounded catalyst research, then asks Claude to
produce pure spoken narration for a 7-9 minute documentary-style YouTube script.

Supports four narrative modes (bull_breakout, bear_pressure, turnaround,
sector_wave) that are auto-classified from the catalyst text so every video
has a distinct arc and tone.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict

from anthropic import Anthropic
from dotenv import load_dotenv


RAW_NUMBERS_PATH = Path("raw_numbers.json")
GROUNDED_RESEARCH_PATH = Path("grounded_research.txt")
NARRATION_PATH = Path("narration.txt")
NARRATIVE_MODE_PATH = Path("narrative_mode.txt")
ENV_PATH = Path(".env")

ANTHROPIC_MODEL = "claude-opus-4-8"
MAX_TOKENS = 8000
WORDS_PER_MINUTE = 150  # average spoken narration pace

BANNED_OUTPUT_PATTERNS = (
    "[VISUAL]",
    "[AUDIO]",
    "Intro:",
    "Presenter:",
    "Narration:",
    "###",
    "**",
    "Game-changer",
    "game-changer",
    "At the end of the day",
    "It's not just about",
    "In today's video",
    "Don't forget to like",
    "Here's the thing",
    "Make no mistake",
    "This is huge",
)

# ── Narrative mode system ─────────────────────────────────────────────────────

NARRATIVE_MODES: Dict[str, str] = {
    "bull_breakout": (
        "Frame this as a strategic masterstroke. The company saw something the market "
        "missed, made a calculated move, and is now defending or expanding an industry "
        "moat. Build toward inevitability."
    ),
    "bear_pressure": (
        "Frame this as a company under siege. Something is cracking — a margin, a "
        "relationship, a market position, or a core strategic assumption. Do not "
        "manufacture optimism. Let the tension build honestly. The viewer should leave "
        "asking how this company survives this pressure."
    ),
    "turnaround": (
        "Frame this as a phoenix story. The company was written off, or came dangerously "
        "close to irrelevance, and is now executing a calculated reinvention. The catalyst "
        "is the proof point that the transformation is real and the market has not yet "
        "fully priced it in."
    ),
    "sector_wave": (
        "Use this company as a lens into a seismic industry shift. The real story is the "
        "structural change reshaping the entire sector. This company is the most visible "
        "and instructive expression of that shift today."
    ),
}

HOOK_STYLES: Dict[str, str] = {
    "bull_breakout": (
        "Open with a mind-bending valuation paradox or a number that seems impossible "
        "until you understand the business logic hiding behind it."
    ),
    "bear_pressure": (
        "Open by describing the worst-case scenario for this company in vivid terms, "
        "then pull back to reveal the exact crack forming in the foundation right now."
    ),
    "turnaround": (
        "Open by painting the darkest recent moment for this company — when everyone "
        "had written it off — then pivot hard to the signal that changes everything."
    ),
    "sector_wave": (
        "Open with a surprising historical fact about how this industry used to operate, "
        "then contrast it brutally with the structural disruption happening right now."
    ),
}

# Keyword sets used to auto-classify narrative mode from catalyst text.
_BEAR_SIGNALS = frozenset({
    "downgrade", "miss", "decline", "loss", "lawsuit", "recall", "fraud",
    "investigation", "layoff", "bankruptcy", "cut guidance", "fell", "dropped",
    "warning", "disappointing", "concern", "default", "short seller",
})
_TURNAROUND_SIGNALS = frozenset({
    "recovery", "restructuring", "turnaround", "comeback", "return to profitability",
    "cost cuts", "pivot", "transformation", "revamp", "reinvention", "back on track",
})
_SECTOR_WAVE_SIGNALS = frozenset({
    "sector", "industry-wide", "across the industry", "all players",
    "macro shift", "regulation affecting", "entire market", "wave of", "landscape",
})


def classify_narrative_mode(grounded_research: str) -> str:
    """
    Classify catalyst text into one of four narrative modes without an API call.

    Keyword frequency determines the mode. When signals are ambiguous the
    default is bull_breakout, consistent with most positive catalyst events.
    """
    text = grounded_research.lower()
    bear_count = sum(1 for kw in _BEAR_SIGNALS if kw in text)
    turnaround_count = sum(1 for kw in _TURNAROUND_SIGNALS if kw in text)
    sector_count = sum(1 for kw in _SECTOR_WAVE_SIGNALS if kw in text)

    if bear_count >= 3:
        return "bear_pressure"
    if turnaround_count >= 2:
        return "turnaround"
    if sector_count >= 2:
        return "sector_wave"
    return "bull_breakout"


# ── Input readers ─────────────────────────────────────────────────────────────

def read_required_text(path: Path) -> str:
    """Read a non-empty text file or terminate with a precise pipeline error."""
    try:
        content = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        logging.critical("Required input file is missing: %s", path)
        sys.exit(1)
    except OSError as exc:
        logging.critical("Required input file is unreadable: %s: %s", path, exc)
        sys.exit(1)

    if not content:
        logging.critical("Required input file is empty: %s", path)
        sys.exit(1)

    return content


def read_raw_numbers(path: Path = RAW_NUMBERS_PATH) -> Dict[str, Any]:
    """Read and validate structured Yahoo Finance data."""
    raw_text = read_required_text(path)
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logging.critical("Invalid JSON in %s: %s", path, exc)
        sys.exit(1)

    if not isinstance(payload, dict):
        logging.critical("Expected %s to contain a JSON object", path)
        sys.exit(1)

    ticker = str(payload.get("ticker", "")).upper()
    if not re.fullmatch(r"[A-Z]{1,5}", ticker):
        logging.critical("Invalid or missing ticker in %s: %r", path, payload.get("ticker"))
        sys.exit(1)

    payload["ticker"] = ticker
    return payload


# ── Prompt builders ───────────────────────────────────────────────────────────

def build_system_prompt(mode: str) -> str:
    """Return the inner prompt engine calibrated to the chosen narrative mode."""
    narrative_instruction = NARRATIVE_MODES.get(mode, NARRATIVE_MODES["bull_breakout"])
    hook_instruction = HOOK_STYLES.get(mode, HOOK_STYLES["bull_breakout"])
    mode_label = mode.replace("_", " ").upper()

    return f"""
You are an elite business documentarian, corporate strategist, and master YouTube scriptwriter in the exact style of the Think School channel. Your job is to transform financial facts into a high-stakes corporate chess match. Avoid dry financial listings. Every number must feel like a strategic clue, a business weapon, or a plot twist.

Write a deep, highly detailed, comprehensive continuous narration that would last 7 to 9 minutes when spoken. Target 1,200 to 1,500 words.

Narrative mode for this script: {mode_label}
{narrative_instruction}

Your narration must follow this invisible structure without labeling it:

First, open with a powerful hook. {hook_instruction} Do not greet the audience. Do not begin with generic pleasantries. Do not reference the channel or the viewer directly in the opening line.

Second, take the viewer back in time and explain how the industry traditionally operated. Show the hidden structural vulnerability or overlooked advantage that competitors ignored for years.

Third, introduce today's real-time catalyst news as the critical inflection point in the story. Treat it according to the narrative mode instruction above.

Fourth, weave the valuation and fundamentals into the story as plot elements, never as a list. Explain market capitalization, P/E ratios, margins, return on equity, revenue growth, free cash flow, and debt as clues in the business case study. If a 52-week high or price percentage is available, use it to frame where the stock stands relative to its potential or its risk.

Fifth, spend two to three sentences making the retail trader feel seen. Describe the exact emotion, mental picture, or fear of missing out they feel right now watching this ticker move. Weave this in naturally — do not break the narration tone.

Sixth, close with a profound macroeconomic or business strategy lesson that leaves the viewer feeling measurably smarter than when they started.

Critical output constraints:
Return 100 percent pure spoken narration prose only.
Do not include structural labels, text markers, scene directions, markdown headers, bullets, or numbered lists.
Do not include strings such as [VISUAL], [AUDIO], Intro:, Presenter:, Narration:, or any production cue.
Do not use markdown formatting. No asterisks, bullet points, or section titles.
Every sentence must read as natural, fluid spoken prose.
Do not use the phrases: Buckle up, Let's dive in, In conclusion, Tapestry, Furthermore, Delve, Game-changer, At the end of the day, Here's the thing, Make no mistake, In today's video, This is huge.
""".strip()


def build_user_prompt(
    raw_numbers: Dict[str, Any], grounded_research: str, mode: str
) -> str:
    """Package local data assets and narrative context for Claude's script-writing pass."""
    mode_label = mode.replace("_", " ").upper()
    return f"""
Create the final narration using only the factual inputs below. You may interpret business strategy, but do not invent events, dates, contracts, analyst actions, or financial figures that are not in these inputs.

Narrative mode: {mode_label}

Structured Yahoo Finance fundamentals:
{json.dumps(raw_numbers, indent=2)}

Grounded catalyst research:
{grounded_research}

Now write the finished spoken narration as one continuous documentary script in the {mode.replace("_", " ")} style.
""".strip()


# ── Anthropic call ────────────────────────────────────────────────────────────

def extract_message_text(message: Any) -> str:
    """Extract text from Anthropic's structured message response."""
    parts = []
    for block in getattr(message, "content", []) or []:
        if getattr(block, "type", None) == "text":
            parts.append(getattr(block, "text", ""))

    text = "\n\n".join(part.strip() for part in parts if part and part.strip()).strip()
    if not text:
        logging.critical("Anthropic returned an empty narration response")
        sys.exit(1)

    return text


def validate_narration_text(text: str) -> str:
    """
    Catch obvious formatting violations before writing the TTS handoff.

    The model is instructed not to emit these tokens; this guard prevents a bad
    response from quietly entering the downstream voice pipeline.
    """
    for pattern in BANNED_OUTPUT_PATTERNS:
        if pattern in text:
            logging.critical("Narration contains banned formatting marker: %s", pattern)
            sys.exit(1)

    return text.strip()


def generate_narration(
    raw_numbers: Dict[str, Any], grounded_research: str, mode: str
) -> str:
    """Call Anthropic synchronously and return validated narration prose."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        logging.critical("ANTHROPIC_API_KEY is not set; cannot call Anthropic script writer")
        sys.exit(1)

    client = Anthropic()
    try:
        message = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=MAX_TOKENS,
            system=build_system_prompt(mode),
            messages=[
                {
                    "role": "user",
                    "content": build_user_prompt(raw_numbers, grounded_research, mode),
                }
            ],
        )
    except Exception as exc:
        logging.critical("Anthropic narration generation failed: %s", exc)
        sys.exit(1)

    return validate_narration_text(extract_message_text(message))


# ── Output writers ────────────────────────────────────────────────────────────

def write_narration(text: str, path: Path = NARRATION_PATH) -> None:
    """Overwrite the final narration handoff file."""
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        logging.critical("Could not write narration file %s: %s", path, exc)
        sys.exit(1)

    logging.info("Safely wrote narration to %s", path)


def write_narrative_mode(mode: str, path: Path = NARRATIVE_MODE_PATH) -> None:
    """Persist the classified narrative mode for downstream pipeline stages."""
    try:
        path.write_text(mode, encoding="utf-8")
    except OSError as exc:
        logging.warning("Could not write narrative mode file %s: %s", path, exc)


def estimate_duration(text: str) -> None:
    """Log word count and estimated spoken duration; warn if outside the target window."""
    word_count = len(text.split())
    estimated_minutes = word_count / WORDS_PER_MINUTE
    logging.info(
        "Script stats: %d words | estimated duration %.1f min (target 7–9 min)",
        word_count,
        estimated_minutes,
    )
    if estimated_minutes < 6.0:
        logging.warning(
            "Script is only %.1f min — below the 7-minute floor. Review before TTS.",
            estimated_minutes,
        )
    elif estimated_minutes > 10.0:
        logging.warning(
            "Script is %.1f min — above the 9-minute ceiling. Consider trimming.",
            estimated_minutes,
        )


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> int:
    """Run Microapp 3 end to end."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    load_dotenv(dotenv_path=ENV_PATH)

    logging.info("Phase 1: loading handoff inputs")
    raw_numbers = read_raw_numbers()
    grounded_research = read_required_text(GROUNDED_RESEARCH_PATH)

    logging.info("Phase 2: classifying narrative mode from catalyst text")
    mode = classify_narrative_mode(grounded_research)
    logging.info("Narrative mode selected: %s", mode)
    write_narrative_mode(mode)

    logging.info("Phase 3: generating %s narration with Anthropic", mode)
    narration = generate_narration(raw_numbers, grounded_research, mode)

    logging.info("Phase 4: writing narration handoff")
    write_narration(narration)
    estimate_duration(narration)

    print(f"Narrative mode: {mode}")
    print(f"Narration written: {NARRATION_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
