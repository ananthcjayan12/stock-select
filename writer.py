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
from typing import Any, Dict, List

from anthropic import Anthropic
from dotenv import load_dotenv


RAW_NUMBERS_PATH = Path("raw_numbers.json")
GROUNDED_RESEARCH_PATH = Path("grounded_research.txt")
NARRATION_PATH = Path("narration.txt")
ELEVENLABS_NARRATION_PATH = Path("narration_elevenlabs.txt")
NARRATIVE_MODE_PATH = Path("narrative_mode.txt")
TTS_CHUNKS_PATH = Path("tts_chunks.json")
ENV_PATH = Path(".env")

ANTHROPIC_MODEL = "claude-opus-4-8"
MAX_TOKENS = 8000
WORDS_PER_MINUTE = 150  # average spoken narration pace
ELEVENLABS_QUALITY_CHARS = 900
GOOGLE_SYNC_SAFE_BYTES = 4500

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
    "*",
    "•",
)
DATE_RELATIVE_OUTPUT_PATTERNS = (
    r"\btoday\b",
    r"\bright\s+now\b",
    r"\bnow\b",
    r"\bcurrently\b",
    r"\bat\s+the\s+moment\b",
    r"\bat\s+present\b",
    r"\bthese\s+days\b",
    r"\bthis\s+(week|month|year|season)\b",
    r"\brecent(?:ly)?\b",
    r"\blatest\b",
    r"\bas\s+of\b",
)

# ── Narrative mode system ─────────────────────────────────────────────────────

NARRATIVE_MODES: Dict[str, str] = {
    "bull_breakout": (
        "Frame this as a strategic masterstroke. The company saw something the market "
        "missed, made a calculated move, and is defending or expanding an industry "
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
        "close to irrelevance, and is executing a calculated reinvention. The catalyst "
        "is the proof point that the transformation is real and the market has not yet "
        "fully priced it in."
    ),
    "sector_wave": (
        "Use this company as a lens into a seismic industry shift. The real story is the "
        "structural change reshaping the entire sector. This company is the most visible "
        "and instructive expression of that shift."
    ),
}

HOOK_STYLES: Dict[str, str] = {
    "bull_breakout": (
        "Open with a mind-bending valuation paradox or a number that seems impossible "
        "until you understand the business logic hiding behind it."
    ),
    "bear_pressure": (
        "Open by describing the worst-case scenario for this company in vivid terms, "
        "then pull back to reveal the exact crack forming in the foundation."
    ),
    "turnaround": (
        "Open by painting the darkest documented moment for this company — when everyone "
        "had written it off — then pivot hard to the signal that changes everything."
    ),
    "sector_wave": (
        "Open with a surprising historical fact about how this industry used to operate, "
        "then contrast it brutally with the structural disruption reshaping the market."
    ),
}

# Keyword sets used to auto-classify narrative mode from catalyst text.
# Includes common Gemini paraphrases so varied phrasing doesn't miss the signal.
_BEAR_SIGNALS = frozenset({
    "downgrade", "downgraded", "price target cut", "target cut",
    "miss", "missed", "missed estimates", "below expectations", "below consensus",
    "decline", "declining", "revenue decline",
    "loss", "net loss", "operating loss", "reported a loss",
    "lawsuit", "litigation", "legal action", "antitrust", "class action",
    "recall", "fraud", "fraudulent", "investigation", "under investigation",
    "layoff", "layoffs", "workforce reduction", "headcount reduction", "job cuts",
    "bankruptcy", "chapter 11", "insolvency",
    "cut guidance", "lowered guidance", "guidance cut", "reduced outlook",
    "fell", "fallen", "dropped", "slumped", "plunged", "tumbled",
    "warning", "profit warning", "disappointing", "disappoints",
    "concern", "concerns", "worried", "default", "short seller", "bearish",
})
_TURNAROUND_SIGNALS = frozenset({
    "recovery", "recovering", "recovered",
    "restructuring", "restructured", "restructure",
    "turnaround", "turn around", "turning around",
    "comeback", "return to profitability", "profitable again", "back to profit",
    "cost cuts", "cost cutting", "cost reduction", "expense reduction",
    "pivot", "pivoting", "transformation", "transforming", "revamp",
    "reinvention", "reinventing", "back on track", "back to growth",
    "stabilizing", "stabilized", "new ceo", "new leadership", "leadership change",
})
_SECTOR_WAVE_SIGNALS = frozenset({
    "sector", "industry-wide", "across the industry", "all players",
    "macro shift", "regulation affecting", "entire market", "wave of",
    "landscape", "entire sector", "industry trend", "broader market",
    "competitive landscape", "market-wide", "industry disruption",
    "regulatory change", "new regulation",
})


def classify_narrative_mode(grounded_research: str) -> str:
    """
    Classify catalyst text into one of four narrative modes without an API call.

    First checks if Gemini appended an explicit sentiment word on the last line
    (bullish / bearish / mixed) as requested in the harvester prompt. Falls back
    to keyword frequency counting when that signal is absent.
    """
    text = grounded_research.lower().strip()

    # --- Gemini explicit sentiment signal (last line of research text) ---
    last_line = text.rsplit("\n", 1)[-1].strip().rstrip(".")
    if last_line == "bearish":
        return "bear_pressure"
    if last_line == "bullish":
        return "bull_breakout"
    # "mixed" falls through to keyword counting for a finer classification.

    # --- Keyword frequency fallback ---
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

Third, introduce the source-backed catalyst as the critical inflection point in the story. Treat it according to the narrative mode instruction above. Keep the narration evergreen: use exact dates, quarters, seasons, or years for time-sensitive facts, and never use date-relative wording such as today, now, currently, recently, this week, this season, latest, at the moment, or as of.

Fourth, weave the valuation and fundamentals into the story as plot elements, never as a list. Explain market capitalization, P/E ratios, margins, return on equity, revenue growth, free cash flow, and debt as clues in the business case study. If a 52-week high or price percentage is available, use it to frame where the stock stands relative to its potential or its risk.

Number rule — before introducing any specific figure, write one to two sentences that establish why a person who has never bought a stock should feel something about it. What human reality does this number represent? What does it mean for jobs, prices, competition, or power? Only after that emotional setup should the figure appear. Never drop a raw number into narration without first creating that emotional context.

Analogy rule — whenever you explain how an industry or financial mechanism works, anchor it first with a single concrete everyday analogy drawn from ordinary life — a farmer managing a harvest, a restaurant controlling its menu prices, a landlord deciding how many apartments to rent out. The viewer must understand the human logic before they hear the financial terminology. One sharp analogy is worth ten accurate sentences of jargon.

Fifth, make the retail investor feel seen at least three separate times across the script — not just once. Each time, tie the emotional check-in directly to the plot beat happening in that exact moment of the story. The first touch should acknowledge the feeling of watching this opportunity from the outside. The second should surface the specific fear or greed this catalyst triggers. The third should be the honest voice that asks the question the viewer is afraid to ask themselves. Do not cluster these together — spread them across the arc so the viewer feels accompanied throughout the entire journey, not just at one moment.

Sixth, close with a profound macroeconomic or business strategy lesson that leaves the viewer feeling measurably smarter than when they started. After the big lesson, add one final grounding sentence that translates it into a concrete, practical thing the viewer can watch for — a specific signal, a metric, or an event that will tell them whether the thesis is playing out or breaking down. Do not give financial advice. Give them a lens.

ElevenLabs v3 performance markup:
Write the final narration with natural ElevenLabs v3 audio tags in square brackets.
Do not limit yourself to a fixed tag list. ElevenLabs v3 supports natural-language tags, so choose the most accurate tags for the emotion, pacing, and delivery of each moment.
Place tags immediately before the sentence or phrase they should modify.
Start each major paragraph or major emotional shift with a useful tag so downstream ElevenLabs chunks retain performance direction.
Keep each paragraph under 850 characters so ElevenLabs chunks can split cleanly at paragraph boundaries without adding synthetic tags later.
Do not add tags mechanically. Use them because they improve the performance.
Tags must precede a complete sentence of at least ten words. Never attach a performance tag to a standalone fragment, repeated word, or phrase shorter than ten words — this causes audio glitches in ElevenLabs rendering.
Prefer emotional, pacing, and delivery tags over sound effects. Do not use music cues, visual cues, camera directions, or scene directions.
Use pause, whisper, breath, intensity, and emotion tags only where a real narrator would perform them.

Critical output constraints:
Return 100 percent spoken narration prose only, with ElevenLabs v3 audio tags embedded inline.
Do not include structural labels, text markers, scene directions, markdown headers, bullets, or numbered lists.
Do not include strings such as [VISUAL], [AUDIO], Intro:, Presenter:, Narration:, or any production cue.
Do not use markdown formatting. No asterisks, bullet points, or section titles.
Every sentence must read as natural, fluid spoken prose.
Write dates, percentages, ratios, and large numbers in a way that sounds natural when spoken by a text to speech engine.
Avoid slash notation, ticker-table language, stock-screen abbreviations, and dense punctuation that would make synthetic narration sound robotic.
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

Write the finished spoken narration as one continuous documentary script in the {mode.replace("_", " ")} style.
""".strip()


# ── Anthropic call ────────────────────────────────────────────────────────────

def validate_narration_text(text: str) -> str:
    """
    Catch formatting violations and missing performance tags before the TTS handoff.

    The model is instructed not to emit banned tokens and to include ElevenLabs
    tags; these guards prevent bad responses from entering the voice pipeline.
    """
    for pattern in BANNED_OUTPUT_PATTERNS:
        if pattern in text:
            logging.critical("Narration contains banned formatting marker: %s", pattern)
            sys.exit(1)
    for pattern in DATE_RELATIVE_OUTPUT_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            logging.critical("Narration contains date-relative language and is not evergreen: %s", pattern)
            sys.exit(1)

    # Require at least 6 ElevenLabs performance tags for a 7-9 min script.
    tag_matches = re.findall(r"\[[a-zA-Z][^\]]{2,60}\]", text)
    if len(tag_matches) < 6:
        logging.critical(
            "Narration has only %d ElevenLabs tags (expected >=6). "
            "Claude may have dropped performance markup. Review before TTS.",
            len(tag_matches),
        )
        sys.exit(1)

    return normalize_for_elevenlabs(text)


def normalize_for_elevenlabs(text: str) -> str:
    """Normalize master narration while preserving ElevenLabs tags and em-dash pacing."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    # Preserve em-dashes: ElevenLabs v3 treats them as natural pause cues.
    normalized = normalized.replace("\u201c", '"').replace("\u201d", '"')
    normalized = normalized.replace("\u2018", "'").replace("\u2019", "'")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def normalize_for_plain_tts(text: str) -> str:
    """Normalize text for plain TTS engines (Google etc.) that misread em-dashes."""
    normalized = normalize_for_elevenlabs(text)
    normalized = normalized.replace("\u2014", ", ").replace("\u2013", ", ")
    normalized = normalized.replace("\u2212", ", ")  # minus sign
    normalized = re.sub(r" , ", ", ", normalized)
    normalized = re.sub(r"\s+([,.;:!?])", r"\1", normalized)
    normalized = re.sub(r"([,.;:!?])(?=[^\s\"'])", r"\1 ", normalized)
    return normalized.strip()


# Backward-compatible alias so any external callers keep working.
normalize_for_tts = normalize_for_plain_tts


def strip_elevenlabs_tags(text: str) -> str:
    """Remove ElevenLabs v3 audio tags and normalize for plain TTS engines."""
    stripped = re.sub(r"\[[^\]]+\]\s*", "", text)
    return normalize_for_plain_tts(stripped)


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


def write_elevenlabs_narration(text: str, path: Path = ELEVENLABS_NARRATION_PATH) -> None:
    """Overwrite the ElevenLabs v3 narration handoff with inline audio tags."""
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        logging.critical("Could not write ElevenLabs narration file %s: %s", path, exc)
        sys.exit(1)

    logging.info("Safely wrote ElevenLabs v3 narration to %s", path)


def _sentences(text: str) -> List[str]:
    """Split text into sentence-like units while preserving readable prose."""
    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    units: List[str] = []
    for paragraph in paragraphs:
        units.extend(
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", paragraph)
            if sentence.strip()
        )
    return units


def _chunk_by_chars(text: str, max_chars: int) -> List[str]:
    """Create sentence-aware chunks constrained by character count."""
    chunks: List[str] = []
    current = ""

    for sentence in _sentences(text):
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
        current = sentence

    if current:
        chunks.append(current)

    return chunks


def _chunk_paragraphs_by_chars(text: str, max_chars: int) -> List[str]:
    """Create chunks from whole paragraphs so Claude-authored tags stay intact."""
    chunks: List[str] = []
    current = ""

    for paragraph in [item.strip() for item in text.split("\n\n") if item.strip()]:
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
            current = ""

        if len(paragraph) <= max_chars:
            current = paragraph
        else:
            chunks.extend(_chunk_by_chars(paragraph, max_chars))

    if current:
        chunks.append(current)

    return chunks


def _chunk_by_bytes(text: str, max_bytes: int) -> List[str]:
    """Create sentence-aware chunks constrained by UTF-8 byte count."""
    chunks: List[str] = []
    current = ""

    for sentence in _sentences(text):
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate.encode("utf-8")) <= max_bytes:
            current = candidate
            continue

        if current:
            chunks.append(current)
        current = sentence

    if current:
        chunks.append(current)

    return chunks


def _chunk_records(chunks: List[str]) -> List[Dict[str, Any]]:
    """Attach stable metadata to each TTS chunk."""
    return [
        {
            "index": index,
            "text": chunk,
            "characters": len(chunk),
            "utf8_bytes": len(chunk.encode("utf-8")),
        }
        for index, chunk in enumerate(chunks, start=1)
    ]


def write_tts_chunks(text: str, path: Path = TTS_CHUNKS_PATH) -> None:
    """
    Write provider-safe TTS chunks.

    ElevenLabs docs recommend short 800-900 character generations for the most
    consistent accent and delivery. Google Cloud synchronous TTS has a 5,000 byte
    content limit, so we stay below it with a 4,500 byte safety margin.
    """
    plain_text = strip_elevenlabs_tags(text)
    elevenlabs_chunks = _chunk_paragraphs_by_chars(text, ELEVENLABS_QUALITY_CHARS)
    payload = {
        "elevenlabs_master_file": str(ELEVENLABS_NARRATION_PATH),
        "plain_tts_master_file": str(NARRATION_PATH),
        "elevenlabs_quality_chunks": {
            "max_characters": ELEVENLABS_QUALITY_CHARS,
            "chunks": _chunk_records(elevenlabs_chunks),
        },
        "google_cloud_sync_chunks": {
            "max_utf8_bytes": GOOGLE_SYNC_SAFE_BYTES,
            "chunks": _chunk_records(_chunk_by_bytes(plain_text, GOOGLE_SYNC_SAFE_BYTES)),
        },
    }

    try:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError as exc:
        logging.critical("Could not write TTS chunks file %s: %s", path, exc)
        sys.exit(1)

    logging.info(
        "Safely wrote TTS chunks to %s (%d ElevenLabs chunks, %d Google chunks)",
        path,
        len(payload["elevenlabs_quality_chunks"]["chunks"]),
        len(payload["google_cloud_sync_chunks"]["chunks"]),
    )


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
    plain_narration = strip_elevenlabs_tags(narration)
    write_elevenlabs_narration(narration)
    write_narration(plain_narration)
    write_tts_chunks(narration)
    estimate_duration(plain_narration)

    print(f"Narrative mode: {mode}")
    print(f"ElevenLabs narration written: {ELEVENLABS_NARRATION_PATH}")
    print(f"Narration written: {NARRATION_PATH}")
    print(f"TTS chunks written: {TTS_CHUNKS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
