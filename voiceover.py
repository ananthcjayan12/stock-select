#!/usr/bin/env python3
"""
Microapp 4: ElevenLabs Voiceover Generator

Synthesizes the ElevenLabs-tagged narration in chunks and combines the chunks into
one MP3. Defaults to a short test sample so development runs do not waste credits.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List

import requests
from dotenv import load_dotenv


ENV_PATH = Path(".env")
NARRATION_ELEVENLABS_PATH = Path("narration_elevenlabs.txt")
TTS_CHUNKS_PATH = Path("tts_chunks.json")
OUTPUT_DIR = Path("voiceover_chunks")
SAMPLE_OUTPUT_PATH = Path("voiceover_sample.mp3")
FULL_OUTPUT_PATH = Path("voiceover_full.mp3")

ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"
DEFAULT_MODEL_ID = "eleven_v3"
DEFAULT_OUTPUT_FORMAT = "mp3_44100_128"
REQUEST_TIMEOUT_SECONDS = 120

WORDS_PER_MINUTE = 150
DEFAULT_SAMPLE_SECONDS = 60
DEFAULT_SAMPLE_CHUNKS = 2


def find_binary(name: str) -> str | None:
    """Find a command in PATH or common Homebrew locations."""
    discovered = shutil.which(name)
    if discovered:
        return discovered

    for candidate in (Path("/opt/homebrew/bin") / name, Path("/usr/local/bin") / name):
        if candidate.exists():
            return str(candidate)

    return None


def read_required_text(path: Path) -> str:
    """Read a non-empty text file or exit with a precise error."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        logging.critical("Required file is missing: %s", path)
        sys.exit(1)
    except OSError as exc:
        logging.critical("Required file is unreadable: %s: %s", path, exc)
        sys.exit(1)

    if not text:
        logging.critical("Required file is empty: %s", path)
        sys.exit(1)

    return text


def get_required_env(name: str) -> str:
    """Read a required environment variable without ever logging the value."""
    value = os.getenv(name, "").strip()
    if not value:
        logging.critical("%s is not set. Add it to .env before running voiceover.py", name)
        sys.exit(1)
    return value


def spoken_word_count(text: str) -> int:
    """Count spoken words while ignoring ElevenLabs square-bracket tags."""
    without_tags = re.sub(r"\[[^\]]+\]", " ", text)
    return len(re.findall(r"\b[\w']+\b", without_tags))


def split_sentences_with_tags(text: str) -> List[str]:
    """Split text into sentence-like pieces while keeping inline audio tags."""
    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    pieces: List[str] = []
    for paragraph in paragraphs:
        pieces.extend(
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", paragraph)
            if sentence.strip()
        )
    return pieces


def split_tagged_segments(text: str) -> List[str]:
    """Split text at existing ElevenLabs tags without inventing new tags."""
    matches = list(re.finditer(r"\[[^\]]+\]", text))
    if not matches:
        return split_sentences_with_tags(text)

    segments: List[str] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        segment = text[start:end].strip()
        if segment:
            segments.append(re.sub(r"\s+", " ", segment))
    return segments


def split_tagged_units(text: str) -> List[str]:
    """Split tagged segments into sentence units, carrying the segment's own tag."""
    units: List[str] = []
    for segment in split_tagged_segments(text):
        match = re.match(r"^(\[[^\]]+\])\s*(.*)$", segment, flags=re.DOTALL)
        if not match:
            units.append(segment)
            continue

        tag, body = match.groups()
        sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", body.strip())
            if sentence.strip()
        ]
        if not sentences:
            units.append(tag)
            continue

        for sentence in sentences:
            units.append(f"{tag} {sentence}")

    return units


def build_sample_chunks(
    text: str,
    *,
    sample_seconds: int = DEFAULT_SAMPLE_SECONDS,
    sample_chunks: int = DEFAULT_SAMPLE_CHUNKS,
) -> List[str]:
    """
    Build a short test sample split into roughly equal spoken-duration chunks.

    The estimate uses 150 spoken words per minute, so the default creates two
    chunks of about 75 spoken words each.
    """
    if sample_chunks <= 0:
        logging.critical("sample_chunks must be greater than zero")
        sys.exit(1)

    total_words = max(1, round(WORDS_PER_MINUTE * sample_seconds / 60))
    words_per_chunk = max(1, round(total_words / sample_chunks))
    units = split_tagged_units(text)

    chunks: List[str] = []
    current: List[str] = []
    current_words = 0

    for unit in units:
        unit_words = spoken_word_count(unit)
        if len(chunks) >= sample_chunks:
            break

        if current and current_words + unit_words > words_per_chunk:
            chunks.append(" ".join(current).strip())
            if len(chunks) >= sample_chunks:
                break
            current = []
            current_words = 0

        current.append(unit)
        current_words += unit_words

    if current and len(chunks) < sample_chunks:
        chunks.append(" ".join(current).strip())

    return [chunk for chunk in chunks[:sample_chunks] if chunk]


def load_full_chunks(path: Path = TTS_CHUNKS_PATH) -> List[str]:
    """Load full ElevenLabs chunks created by writer.py."""
    raw_text = read_required_text(path)
    try:
        payload = json.loads(raw_text)
        chunks = payload["elevenlabs_quality_chunks"]["chunks"]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        logging.critical("Could not parse ElevenLabs chunks from %s: %s", path, exc)
        sys.exit(1)

    texts = [str(item.get("text", "")).strip() for item in chunks]
    texts = [text for text in texts if text]
    if not texts:
        logging.critical("No ElevenLabs chunks found in %s", path)
        sys.exit(1)

    return texts


def synthesize_chunk(
    *,
    text: str,
    chunk_path: Path,
    api_key: str,
    voice_id: str,
    model_id: str,
    output_format: str,
) -> None:
    """Call ElevenLabs Text to Speech for one chunk and save the MP3 bytes."""
    text_sidecar_path = chunk_path.with_suffix(".txt")
    if (
        chunk_path.exists()
        and chunk_path.stat().st_size > 0
        and text_sidecar_path.exists()
        and text_sidecar_path.read_text(encoding="utf-8") == text
    ):
        logging.info("Reusing existing audio chunk %s (%d bytes)", chunk_path, chunk_path.stat().st_size)
        return

    url = f"{ELEVENLABS_BASE_URL}/{voice_id}"
    params = {"output_format": output_format}
    headers = {
        "xi-api-key": api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    payload = {
        "text": text,
        "model_id": model_id,
    }

    try:
        response = requests.post(
            url,
            params=params,
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.HTTPError as exc:
        detail = response.text[:500] if "response" in locals() else str(exc)
        logging.critical("ElevenLabs synthesis failed for %s: %s", chunk_path.name, detail)
        sys.exit(1)
    except requests.RequestException as exc:
        logging.critical("ElevenLabs synthesis request failed for %s: %s", chunk_path.name, exc)
        sys.exit(1)

    chunk_path.write_bytes(response.content)
    text_sidecar_path.write_text(text, encoding="utf-8")
    logging.info("Wrote audio chunk %s (%d bytes)", chunk_path, chunk_path.stat().st_size)


def ensure_ffmpeg() -> None:
    """Require ffmpeg for reliable MP3 concatenation."""
    ffmpeg_path = find_binary("ffmpeg")
    if not ffmpeg_path:
        logging.critical("ffmpeg is required to combine MP3 chunks but was not found")
        sys.exit(1)
    try:
        subprocess.run([ffmpeg_path, "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except subprocess.CalledProcessError:
        logging.critical("ffmpeg was found but could not run: %s", ffmpeg_path)
        sys.exit(1)


def combine_mp3_chunks(chunk_paths: Iterable[Path], output_path: Path) -> None:
    """Combine MP3 chunks into a single MP3 using ffmpeg's concat demuxer."""
    ensure_ffmpeg()
    ffmpeg_path = find_binary("ffmpeg")
    chunk_paths = list(chunk_paths)
    concat_list = OUTPUT_DIR / "concat_list.txt"
    concat_list.write_text(
        "\n".join(f"file {shlex.quote(str(path.resolve()))}" for path in chunk_paths),
        encoding="utf-8",
    )

    command = [
        str(ffmpeg_path),
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-c",
        "copy",
        str(output_path),
    ]
    try:
        subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    except subprocess.CalledProcessError as exc:
        logging.critical("ffmpeg failed to combine chunks: %s", exc.stderr[-1000:])
        sys.exit(1)

    logging.info("Combined %d chunk(s) into %s", len(chunk_paths), output_path)


def probe_duration_seconds(path: Path) -> float | None:
    """Return audio duration via ffprobe when available."""
    ffprobe_path = find_binary("ffprobe")
    if not ffprobe_path:
        return None

    command = [
        str(ffprobe_path),
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
    except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
        return None


def parse_args() -> argparse.Namespace:
    """Parse CLI flags."""
    parser = argparse.ArgumentParser(description="Generate ElevenLabs voiceover audio from narration.")
    parser.add_argument("--full", action="store_true", help="Generate the full narration instead of the short sample.")
    parser.add_argument("--sample-seconds", type=int, default=DEFAULT_SAMPLE_SECONDS)
    parser.add_argument("--sample-chunks", type=int, default=DEFAULT_SAMPLE_CHUNKS)
    parser.add_argument("--model-id", default=os.getenv("ELEVENLABS_MODEL_ID", DEFAULT_MODEL_ID))
    parser.add_argument("--output-format", default=os.getenv("ELEVENLABS_OUTPUT_FORMAT", DEFAULT_OUTPUT_FORMAT))
    parser.add_argument("--voice-id", default=os.getenv("ELEVENLABS_VOICE_ID", ""))
    return parser.parse_args()


def main() -> int:
    """Generate test or full ElevenLabs voiceover audio."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    load_dotenv(dotenv_path=ENV_PATH)
    args = parse_args()

    api_key = get_required_env("ELEVENLABS_API_KEY")
    voice_id = args.voice_id.strip() or get_required_env("ELEVENLABS_VOICE_ID")

    if args.full:
        chunks = load_full_chunks()
        output_path = FULL_OUTPUT_PATH
        logging.info("Mode: full voiceover (%d chunk(s))", len(chunks))
    else:
        narration = read_required_text(NARRATION_ELEVENLABS_PATH)
        chunks = build_sample_chunks(
            narration,
            sample_seconds=args.sample_seconds,
            sample_chunks=args.sample_chunks,
        )
        output_path = SAMPLE_OUTPUT_PATH
        logging.info(
            "Mode: sample voiceover (%d chunk(s), about %d seconds total)",
            len(chunks),
            args.sample_seconds,
        )

    OUTPUT_DIR.mkdir(exist_ok=True)
    chunk_paths: List[Path] = []
    for index, chunk in enumerate(chunks, start=1):
        chunk_path = OUTPUT_DIR / f"{'full' if args.full else 'sample'}_chunk_{index:03d}.mp3"
        logging.info(
            "Synthesizing chunk %d/%d: %d spoken words, %d chars",
            index,
            len(chunks),
            spoken_word_count(chunk),
            len(chunk),
        )
        synthesize_chunk(
            text=chunk,
            chunk_path=chunk_path,
            api_key=api_key,
            voice_id=voice_id,
            model_id=args.model_id,
            output_format=args.output_format,
        )
        chunk_paths.append(chunk_path)

    combine_mp3_chunks(chunk_paths, output_path)
    duration = probe_duration_seconds(output_path)
    if duration is not None:
        logging.info("Final audio duration: %.1f seconds", duration)

    print(f"Voiceover written: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
