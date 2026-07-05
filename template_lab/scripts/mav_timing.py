from __future__ import annotations

from pathlib import Path
from typing import Any

from mav_audio import ffprobe_duration
from mav_schema import normalize_text, spoken_word_count, validate_timing, write_json, read_json


def _timing_from_alignment(run_path: Path, narration: dict[str, Any], audio_duration: float) -> list[dict[str, Any]] | None:
    alignment_path = run_path / "audio_alignment.json"
    if not alignment_path.exists():
        return None
    payload = read_json(alignment_path)
    alignment = payload.get("normalized_alignment") or payload.get("alignment")
    if not alignment:
        return None
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    if not chars or not starts or not ends or len(chars) != len(starts) or len(chars) != len(ends):
        return None
    full = "".join(chars)
    search_from = 0
    timed = []
    for index, paragraph in enumerate(narration["paragraphs"]):
        needle = normalize_text(paragraph["text"])
        found = full.find(needle, search_from)
        if found < 0:
            return None
        end_index = min(len(ends) - 1, found + len(needle) - 1)
        start = starts[found] if index else 0.0
        end = ends[end_index]
        timed.append({"id": paragraph["id"], "start": round(start, 3), "end": round(end, 3), "duration": round(end - start, 3)})
        search_from = end_index + 1
    if timed:
        timed[0]["start"] = 0.0
        timed[-1]["end"] = round(audio_duration, 3)
        timed[-1]["duration"] = round(timed[-1]["end"] - timed[-1]["start"], 3)
        for i in range(1, len(timed)):
            timed[i]["start"] = timed[i - 1]["end"]
            timed[i]["duration"] = round(timed[i]["end"] - timed[i]["start"], 3)
    return timed


def derive_timing(run_path: Path, narration: dict[str, Any], *, fallback_duration: float) -> dict[str, Any]:
    duration = ffprobe_duration(run_path / "voiceover.mp3") or fallback_duration
    paragraphs = narration["paragraphs"]
    aligned = _timing_from_alignment(run_path, narration, duration)
    if aligned:
        payload = {"audio_duration_seconds": round(duration, 3), "source": "elevenlabs_character_alignment", "paragraphs": aligned}
        write_json(run_path / "audio_timing.json", payload)
        violations = validate_timing(payload, narration)
        if violations:
            raise ValueError("; ".join(v.message for v in violations))
        return payload
    weights = [max(1, spoken_word_count(item["text"])) for item in paragraphs]
    total = sum(weights)
    cursor = 0.0
    timed = []
    for index, item in enumerate(paragraphs):
        if index == len(paragraphs) - 1:
            end = duration
        else:
            end = cursor + duration * weights[index] / total
        timed.append({"id": item["id"], "start": round(cursor, 3), "end": round(end, 3), "duration": round(end - cursor, 3)})
        cursor = end
    payload = {"audio_duration_seconds": round(duration, 3), "source": "ffprobe_or_word_count_estimate", "paragraphs": timed}
    write_json(run_path / "audio_timing.json", payload)
    violations = validate_timing(payload, narration)
    if violations:
        raise ValueError("; ".join(v.message for v in violations))
    return payload
