from __future__ import annotations

import hashlib
import base64
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from mav_models import load_env
from mav_schema import normalize_text, spoken_word_count, write_json


def _cache_key(text: str, voice_id: str, model_id: str, output_format: str) -> str:
    digest = hashlib.sha256()
    digest.update(normalize_text(text).encode("utf-8"))
    digest.update(voice_id.encode("utf-8"))
    digest.update(model_id.encode("utf-8"))
    digest.update(output_format.encode("utf-8"))
    return digest.hexdigest()


def estimate_audio_duration(narration: dict[str, Any], target: float) -> float:
    words = spoken_word_count(narration.get("elevenlabs_narration", ""))
    estimated = words / 135.0 * 60.0
    return max(target - 3.0, min(target + 3.0, estimated))


def _call_elevenlabs_with_timestamps(text: str) -> dict[str, Any]:
    load_env()
    api_key = os.getenv("ELEVENLABS_API_KEY") or os.getenv("XI_API_KEY")
    voice_id = os.getenv("ELEVENLABS_VOICE_ID")
    if not api_key or not voice_id:
        raise RuntimeError("ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID are required for live audio")
    model_id = os.getenv("ELEVENLABS_MODEL_ID", "eleven_v3")
    output_format = os.getenv("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128")
    params = urllib.parse.urlencode({"output_format": output_format})
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?{params}"
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": float(os.getenv("ELEVENLABS_STABILITY", "0.5")),
            "similarity_boost": float(os.getenv("ELEVENLABS_SIMILARITY_BOOST", "0.75")),
        },
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "xi-api-key": api_key,
            "accept": "application/json",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ElevenLabs timed TTS failed with HTTP {exc.code}: {detail}") from exc


def generate_audio(run_path: Path, narration: dict[str, Any], *, target_duration: float, use_elevenlabs: bool = False) -> dict[str, Any]:
    run_path.mkdir(parents=True, exist_ok=True)
    chunks_dir = run_path / "audio_chunks"
    chunks_dir.mkdir(exist_ok=True)
    text = narration["elevenlabs_narration"]
    load_env()
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "dev-silent") if use_elevenlabs else "dev-silent"
    model_id = os.getenv("ELEVENLABS_MODEL_ID", "eleven_v3") if use_elevenlabs else "dev-silent"
    output_format = os.getenv("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128")
    key = _cache_key(text, voice_id, model_id, output_format)
    audio_path = run_path / "voiceover.mp3"
    duration = estimate_audio_duration(narration, target_duration)
    reused = False
    sidecar = chunks_dir / "chunk_001.txt"
    alignment_payload = None
    if audio_path.exists() and (chunks_dir / "cache_key.txt").exists() and (chunks_dir / "cache_key.txt").read_text(encoding="utf-8") == key:
        reused = True
        alignment_path = run_path / "audio_alignment.json"
        if alignment_path.exists():
            alignment_payload = json.loads(alignment_path.read_text(encoding="utf-8"))
    else:
        sidecar.write_text(text, encoding="utf-8")
        (chunks_dir / "cache_key.txt").write_text(key, encoding="utf-8")
        if use_elevenlabs:
            response = _call_elevenlabs_with_timestamps(text)
            audio_path.write_bytes(base64.b64decode(response["audio_base64"]))
            alignment_payload = {
                "alignment": response.get("alignment"),
                "normalized_alignment": response.get("normalized_alignment"),
            }
            write_json(run_path / "audio_alignment.json", alignment_payload)
        elif shutil.which("ffmpeg"):
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=mono:sample_rate=44100",
                    "-t",
                    f"{duration:.3f}",
                    "-q:a",
                    "9",
                    "-acodec",
                    "libmp3lame",
                    str(audio_path),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        else:
            audio_path.write_bytes(b"")
    actual_duration = ffprobe_duration(audio_path) or duration
    report = {
        "provider": "elevenlabs_timed_tts" if use_elevenlabs else "development_silent_audio",
        "cache_key": key,
        "cache_reused": reused,
        "voice_id": voice_id,
        "model_id": model_id,
        "output_format": output_format,
        "estimated_duration_seconds": round(duration, 3),
        "audio_duration_seconds": round(actual_duration, 3),
        "has_alignment": bool(alignment_payload),
        "chunks": [{"id": "chunk_001", "path": "audio_chunks/chunk_001.txt", "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}],
    }
    write_json(run_path / "audio_generation.json", report)
    return report


def ffprobe_duration(path: Path) -> float | None:
    if not path.exists() or not shutil.which("ffprobe") or path.stat().st_size == 0:
        return None
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(result.stdout)
    return float(data.get("format", {}).get("duration") or 0)
