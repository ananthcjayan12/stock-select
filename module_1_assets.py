#!/usr/bin/env python3
"""Module 1: asset management, timing alignment, and visual fetches.

This module consumes the upstream stock-select artifacts and creates a dated,
reproducible run folder for the video engine. It deliberately treats
``assets/global`` as permanent brand material and writes all daily downloads to
the run-local ``assets/dynamic`` directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import mimetypes
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Literal

import requests
from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

from writer import strip_elevenlabs_tags


REPO_ROOT = Path(__file__).resolve().parent
RUNS_DIR = REPO_ROOT / "runs"
ROOT_GLOBAL_ASSETS = REPO_ROOT / "assets" / "global"
DEFAULT_BRAND_COLORS = {
    "primary": "#FFD700",
    "bg_dark": "#1a1a1a",
    "text": "#f0f0f0",
    "accent": "#FF4136",
    "muted": "#888888",
    "bg_dark_rgb": [26, 26, 26],
    "accent_rgb": [255, 215, 0],
}
PORTRAIT_KEYWORDS = {"ceo", "executive", "founder", "headshot", "portrait", "chairman"}
TEXTURE_KEYWORDS = {
    "factory",
    "floor",
    "cleanroom",
    "plant",
    "warehouse",
    "market",
    "trading",
    "chart",
    "map",
    "schematic",
    "diagram",
    "office",
    "building",
    "city",
    "data center",
}
VisualAssetType = Literal["cutout", "texture"]


@dataclass(frozen=True)
class RunPaths:
    run_dir: Path
    script: Path
    voiceover: Path
    timing_manifest: Path
    asset_manifest: Path
    global_assets: Path
    dynamic_assets: Path


class TimingSegment(BaseModel):
    index: int
    text: str
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(ge=0)
    duration_seconds: float = Field(ge=0)
    characters: int = Field(ge=0)


class AssetRecord(BaseModel):
    asset_id: str
    local_path: str
    source: Literal["wikimedia", "pexels", "manual"]
    original_url: str
    query: str
    title: str
    author: str | None = None
    license: str | None = None
    width: int | None = None
    height: int | None = None
    raw_path: str
    treated_path: str
    visual_type: VisualAssetType = "texture"
    subject_isolated: bool = False


class AssetManifest(BaseModel):
    generated_at: str
    records: list[AssetRecord]


def _model_dump(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()  # pragma: no cover - pydantic v1 fallback


def _json_dump(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _sha12(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]


def _ensure_global_assets() -> None:
    ROOT_GLOBAL_ASSETS.mkdir(parents=True, exist_ok=True)
    brand_path = ROOT_GLOBAL_ASSETS / "brand_colors.json"
    if not brand_path.exists():
        _json_dump(brand_path, DEFAULT_BRAND_COLORS)
    grid_path = ROOT_GLOBAL_ASSETS / "grid.svg"
    if not grid_path.exists():
        grid_path.write_text(
            """<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60" viewBox="0 0 60 60">
  <path d="M0 0H60V60H0Z" fill="none"/>
  <path d="M60 0H0V60" stroke="white" stroke-opacity="0.08" stroke-width="1"/>
</svg>
""",
            encoding="utf-8",
        )


def _link_or_copy_global_assets(run_global: Path) -> None:
    if run_global.exists() or run_global.is_symlink():
        return
    run_global.parent.mkdir(parents=True, exist_ok=True)
    try:
        rel = os.path.relpath(ROOT_GLOBAL_ASSETS, run_global.parent)
        run_global.symlink_to(rel, target_is_directory=True)
    except OSError:
        shutil.copytree(ROOT_GLOBAL_ASSETS, run_global, dirs_exist_ok=True)


def _load_brand_colors() -> dict[str, Any]:
    path = ROOT_GLOBAL_ASSETS / "brand_colors.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logging.warning("Invalid brand_colors.json; using defaults")
    return DEFAULT_BRAND_COLORS


def _ffprobe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def _load_elevenlabs_chunks(chunks_src: Path) -> list[dict[str, Any]]:
    data = json.loads(chunks_src.read_text(encoding="utf-8"))
    chunks = data.get("elevenlabs_quality_chunks", {}).get("chunks")
    if not chunks:
        raise ValueError("tts_chunks.json does not contain elevenlabs_quality_chunks.chunks")
    cleaned: list[dict[str, Any]] = []
    for chunk in chunks:
        text = strip_elevenlabs_tags(chunk["text"])
        cleaned.append(
            {
                "index": int(chunk["index"]),
                "text": text,
                "characters": len(text),
            }
        )
    return cleaned


def _normalize_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _flatten_whisper_words(result: dict[str, Any]) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for segment in result.get("segments", []):
        for word in segment.get("words", []) or []:
            token = re.sub(r"[^a-z0-9']+", "", str(word.get("word", "")).lower())
            if token:
                words.append(
                    {
                        "word": token,
                        "start": float(word.get("start", segment.get("start", 0.0))),
                        "end": float(word.get("end", segment.get("end", 0.0))),
                    }
                )
    if not words:
        raise RuntimeError("Whisper returned no word-level timestamps")
    return words


def _best_window_start(target: list[str], transcript_words: list[str], start_hint: int) -> int:
    """Find a chunk start near the previous chunk using fuzzy word-window matching."""
    if not target:
        return start_hint
    sample = target[: min(18, len(target))]
    search_start = max(0, start_hint - 12)
    search_end = min(len(transcript_words), start_hint + max(60, len(target) * 2))
    best_score = -1.0
    best_idx = start_hint
    for idx in range(search_start, max(search_start + 1, search_end - len(sample) + 1)):
        window = transcript_words[idx : idx + len(sample)]
        score = SequenceMatcher(None, sample, window).ratio()
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def align_chunks_to_transcript(
    chunks: list[dict[str, Any]], whisper_segments: list[dict[str, Any]], audio_duration: float
) -> list[TimingSegment]:
    words = _flatten_whisper_words({"segments": whisper_segments})
    transcript_words = [w["word"] for w in words]
    cursor = 0
    segments: list[TimingSegment] = []

    for chunk in chunks:
        target = _normalize_words(chunk["text"])
        if not target:
            continue
        start_idx = _best_window_start(target, transcript_words, cursor)
        end_idx = min(len(words) - 1, start_idx + max(1, len(target)) - 1)
        cursor = end_idx + 1
        start = max(0.0, float(words[start_idx]["start"]))
        end = min(audio_duration, float(words[end_idx]["end"]))
        if segments and start < segments[-1].end_seconds:
            start = segments[-1].end_seconds
        if end <= start:
            end = min(audio_duration, start + 0.5)
        segments.append(
            TimingSegment(
                index=chunk["index"],
                text=chunk["text"],
                start_seconds=round(start, 3),
                end_seconds=round(end, 3),
                duration_seconds=round(end - start, 3),
                characters=chunk["characters"],
            )
        )

    if not segments:
        raise RuntimeError("Unable to align any ElevenLabs chunks to Whisper transcript")
    # Force the final chunk to the authoritative media duration to prevent tail drift.
    last = segments[-1]
    segments[-1] = last.copy(
        update={
            "end_seconds": round(audio_duration, 3),
            "duration_seconds": round(audio_duration - last.start_seconds, 3),
        }
    )
    return segments


def derive_timing_manifest(voiceover_path: Path, chunks_src: Path, out_path: Path) -> list[TimingSegment]:
    """Run Whisper word timestamps and map them to ElevenLabs narrative chunks."""
    try:
        import whisper  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "openai-whisper is required for timing alignment. Install dependencies with "
            "`pip install -r requirements.txt`."
        ) from exc

    chunks = _load_elevenlabs_chunks(chunks_src)
    audio_duration = _ffprobe_duration(voiceover_path)
    model_name = os.getenv("WHISPER_MODEL", "base")
    logging.info("Running Whisper %s alignment on %s", model_name, voiceover_path)
    model = whisper.load_model(model_name)
    result = model.transcribe(
        str(voiceover_path),
        word_timestamps=True,
        language="en",
        verbose=False,
    )
    segments = align_chunks_to_transcript(chunks, result["segments"], audio_duration)
    payload = {
        "source": "whisper",
        "whisper_model": model_name,
        "audio_duration_seconds": round(audio_duration, 3),
        "segments": [_model_dump(s) for s in segments],
    }
    _json_dump(out_path, payload)
    return segments


def _extract_anthropic_text(message: Any) -> str:
    parts: list[str] = []
    for block in getattr(message, "content", []) or []:
        if getattr(block, "type", None) == "text":
            parts.append(getattr(block, "text", ""))
    return "\n".join(parts).strip()


def _normalize_visual_type(value: Any, query: str = "") -> VisualAssetType:
    raw = str(value or "").strip().lower()
    if raw in {"cutout", "subject", "object", "person", "logo"}:
        return "cutout"
    if raw in {"texture", "document", "environment", "scene", "diagram"}:
        return "texture"
    lowered = query.lower()
    if _is_portrait_query(lowered) or any(word in lowered for word in ("logo", "machine", "device", "person", "founder")):
        return "cutout"
    if any(word in lowered for word in TEXTURE_KEYWORDS):
        return "texture"
    return "texture"


def _claude_json_array(prompt: str, model: str) -> list[dict[str, str]]:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is required for Claude search query generation")

    client = Anthropic(api_key=api_key)
    system = (
        "You are a visual research assistant. Use the provided tool to return 8-12 search "
        "queries. Each query must include a search string and an expected visual type. "
        "Use type='cutout' only for a single isolatable subject such as a person, logo, "
        "device, or machine. Use type='texture' for environments, factories, markets, "
        "maps, charts, documents, and complex diagrams. "
        "Focus on archival photography, financial data visualization, corporate and "
        "industry settings. Do NOT include ticker symbols; use company names and "
        "descriptions."
    )
    tools = (
        [
            {
                "name": "provide_search_queries",
                "description": "Return archive/image search queries for the video asset fetcher.",
                "input_schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "queries": {
                            "type": "array",
                            "minItems": 4,
                            "maxItems": 15,
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "query": {"type": "string", "minLength": 1, "maxLength": 80},
                                    "type": {"type": "string", "enum": ["cutout", "texture"]},
                                },
                                "required": ["query", "type"],
                            },
                        }
                    },
                    "required": ["queries"],
                },
            }
        ]
    )
    message = client.messages.create(
        model=model,
        max_tokens=1000,
        temperature=0.2,
        system=system,
        tools=tools,
        tool_choice={"type": "tool", "name": "provide_search_queries"},
        messages=[{"role": "user", "content": prompt}],
    )
    for block in getattr(message, "content", []) or []:
        if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == "provide_search_queries":
            data = getattr(block, "input", {}) or {}
            queries = data.get("queries")
            if isinstance(queries, list):
                return _normalize_query_specs(queries)
    text = _extract_anthropic_text(message)
    if text:
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("queries")
        if isinstance(data, list):
            return _normalize_query_specs(data)
    raise ValueError(f"Claude did not return search queries; stop_reason={getattr(message, 'stop_reason', None)}")


def _normalize_query_specs(items: list[Any]) -> list[dict[str, str]]:
    specs: list[dict[str, str]] = []
    for item in items:
        if isinstance(item, str):
            query = item.strip()
            visual_type = _normalize_visual_type(None, query)
        elif isinstance(item, dict):
            query = str(item.get("query") or item.get("search_query") or item.get("text") or "").strip()
            visual_type = _normalize_visual_type(item.get("type") or item.get("visual_type"), query)
        else:
            continue
        if query:
            specs.append({"query": query[:80], "type": visual_type})
    return specs


def _fallback_queries(script: str) -> list[dict[str, str]]:
    words = [w for w in _normalize_words(script) if len(w) > 4]
    common = {"because", "where", "there", "their", "about", "which", "would", "could"}
    freq: dict[str, int] = {}
    for word in words:
        if word not in common:
            freq[word] = freq.get(word, 0) + 1
    keywords = [w for w, _ in sorted(freq.items(), key=lambda kv: kv[1], reverse=True)[:5]]
    base = " ".join(keywords[:3]) or "financial markets"
    return [
        {"query": f"{base} archival photo", "type": "texture"},
        {"query": "semiconductor factory archival photo", "type": "texture"},
        {"query": "stock market trading floor archival", "type": "texture"},
        {"query": "courtroom antitrust lawsuit archival", "type": "texture"},
        {"query": "computer chip isolated product photo", "type": "cutout"},
    ]


def generate_search_queries(script: str, model: str) -> list[dict[str, str]]:
    prompt = f"Script:\n{script[:8000]}"
    for attempt in range(2):
        try:
            queries = _claude_json_array(prompt, model)
            valid = [q for q in queries if q.get("query") and len(q["query"]) <= 80]
            if 4 <= len(valid) <= 15:
                return valid
            raise ValueError(f"Expected 4-15 valid queries, got {len(valid)}")
        except Exception as exc:
            logging.warning("Claude query generation attempt %d failed: %s", attempt + 1, exc)
    return _fallback_queries(script)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def _get_json(url: str, *, headers: dict[str, str] | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = requests.get(url, headers=headers, params=params, timeout=15)
    response.raise_for_status()
    return response.json()


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def _download(url: str, out_path: Path, headers: dict[str, str] | None = None) -> None:
    with requests.get(url, headers=headers, stream=True, timeout=20) as response:
        response.raise_for_status()
        with out_path.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 128):
                if chunk:
                    handle.write(chunk)


def _is_portrait_query(query: str) -> bool:
    return any(keyword in query.lower() for keyword in PORTRAIT_KEYWORDS)


def _hex_to_rgb(value: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 6:
        try:
            return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            return fallback
    return fallback


def apply_vox_treatment(
    raw_path: Path,
    out_path: Path,
    brand_colors: dict[str, Any],
    subject_isolation: bool = False,
) -> Path:
    """Apply editorial image treatment and optional cutout background removal."""
    try:
        import numpy as np
        from PIL import Image, ImageEnhance, ImageOps
    except ImportError as exc:
        raise RuntimeError("Pillow and numpy are required for image treatment") from exc

    img = Image.open(raw_path).convert("RGB")
    img.thumbnail((2400, 2400))
    # Boost contrast before duotoning so the tint lands on a punchy base
    img = ImageEnhance.Contrast(img).enhance(1.35)
    img = ImageEnhance.Brightness(img).enhance(0.88)
    img = ImageEnhance.Sharpness(img).enhance(1.15)

    shadow = tuple(brand_colors.get("bg_dark_rgb") or _hex_to_rgb(brand_colors.get("bg_dark", "#111111"), (17, 17, 17)))
    highlight = tuple(brand_colors.get("accent_rgb") or _hex_to_rgb(brand_colors.get("primary", "#FFD700"), (255, 215, 0)))
    gray = ImageOps.grayscale(img)
    palette: list[int] = []
    for i in range(256):
        t = i / 255.0
        palette.extend(int(shadow[c] + (highlight[c] - shadow[c]) * t) for c in range(3))
    gray_p = gray.convert("P")
    gray_p.putpalette(palette)
    # alpha=0.82 means 82% duotone, 18% original — heavy editorial tint like Vox
    treated = Image.blend(img, gray_p.convert("RGB"), alpha=0.82)

    # Film grain: sigma=14 gives visible, cinematic texture
    arr = np.array(treated).astype(np.int16)
    grain = np.random.normal(0, 14, arr.shape).astype(np.int16)
    treated = Image.fromarray(np.clip(arr + grain, 0, 255).astype(np.uint8))

    if subject_isolation:
        try:
            from rembg import remove as rembg_remove  # type: ignore

            treated = rembg_remove(treated.convert("RGBA"))
            out_path = out_path.with_suffix(".png")
        except ImportError:
            logging.warning("rembg not installed; skipping subject isolation for %s", raw_path.name)
    else:
        # Texture/document assets keep their rectangle, so a vignette and duotone
        # help them read like archival paper placed on a Vox grid canvas.
        cx, cy = treated.width / 2, treated.height / 2
        y, x = np.ogrid[: treated.height, : treated.width]
        dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
        max_dist = np.sqrt(cx**2 + cy**2)
        mask = np.clip(255 - (dist / max_dist) * 110, 135, 255).astype(np.uint8)
        treated = Image.composite(treated, Image.new("RGB", treated.size, (0, 0, 0)), Image.fromarray(mask))

    if out_path.suffix.lower() == ".png":
        treated.save(out_path)
    else:
        treated.convert("RGB").save(out_path, quality=95)
    return out_path


def _image_dimensions(path: Path) -> tuple[int | None, int | None]:
    try:
        from PIL import Image

        with Image.open(path) as img:
            return img.width, img.height
    except Exception:
        return None, None


def _record_download(
    *,
    source: Literal["wikimedia", "pexels"],
    url: str,
    query: str,
    title: str,
    author: str | None,
    license_name: str | None,
    visual_type: VisualAssetType,
    dynamic_assets: Path,
    brand_colors: dict[str, Any],
    seen_urls: set[str],
) -> AssetRecord | None:
    if url in seen_urls:
        return None
    seen_urls.add(url)
    asset_id = _sha12(url)
    ext = Path(url.split("?", 1)[0]).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = mimetypes.guess_extension(mimetypes.guess_type(url)[0] or "") or ".jpg"
    raw_path = dynamic_assets / f"{asset_id}_raw{ext}"
    treated_path = dynamic_assets / f"{asset_id}.jpg"
    try:
        _download(url, raw_path)
        subject = visual_type == "cutout"
        treated_path = apply_vox_treatment(raw_path, treated_path, brand_colors, subject_isolation=subject)
    except Exception as exc:
        logging.warning("Skipping failed %s asset %s: %s", source, url, exc)
        return None
    width, height = _image_dimensions(treated_path)
    return AssetRecord(
        asset_id=asset_id,
        local_path=str(treated_path),
        source=source,
        original_url=url,
        query=query,
        title=title or query,
        author=author,
        license=license_name,
        width=width,
        height=height,
        raw_path=str(raw_path),
        treated_path=str(treated_path),
        visual_type=visual_type,
        subject_isolated=subject and treated_path.suffix.lower() == ".png",
    )


def fetch_wikimedia(
    query: str,
    visual_type: VisualAssetType,
    dynamic_assets: Path,
    brand_colors: dict[str, Any],
    seen_urls: set[str],
) -> list[AssetRecord]:
    email = os.getenv("WIKIMEDIA_EMAIL", "unknown@example.com")
    headers = {"User-Agent": f"stock-select-video-engine/1.0 ({email})"}
    search = _get_json(
        "https://commons.wikimedia.org/w/api.php",
        headers=headers,
        params={
            "action": "query",
            "format": "json",
            "list": "search",
            "srnamespace": 6,
            "srsearch": query,
            "srinfo": "totalhits",
            "srprop": "size",
            "srlimit": 3,
        },
    )
    records: list[AssetRecord] = []
    for item in search.get("query", {}).get("search", []):
        title = item.get("title")
        if not title:
            continue
        info = _get_json(
            "https://commons.wikimedia.org/w/api.php",
            headers=headers,
            params={
                "action": "query",
                "format": "json",
                "titles": title,
                "prop": "imageinfo",
                "iiprop": "url|dimensions|mime|extmetadata",
            },
        )
        pages = info.get("query", {}).get("pages", {})
        for page in pages.values():
            imageinfo = (page.get("imageinfo") or [{}])[0]
            if imageinfo.get("mime") not in {"image/jpeg", "image/png"}:
                continue
            if int(imageinfo.get("width") or 0) < 800:
                continue
            meta = imageinfo.get("extmetadata") or {}
            record = _record_download(
                source="wikimedia",
                url=imageinfo["url"],
                query=query,
                title=title.replace("File:", ""),
                author=(meta.get("Artist") or {}).get("value"),
                license_name=(meta.get("LicenseShortName") or {}).get("value"),
                visual_type=visual_type,
                dynamic_assets=dynamic_assets,
                brand_colors=brand_colors,
                seen_urls=seen_urls,
            )
            if record:
                records.append(record)
    return records


def fetch_pexels(
    query: str,
    visual_type: VisualAssetType,
    dynamic_assets: Path,
    brand_colors: dict[str, Any],
    seen_urls: set[str],
) -> list[AssetRecord]:
    api_key = os.getenv("PEXELS_API_KEY")
    if not api_key:
        logging.warning("PEXELS_API_KEY missing; skipping Pexels fetch")
        return []
    data = _get_json(
        "https://api.pexels.com/v1/search",
        headers={"Authorization": api_key},
        params={"query": query, "per_page": 3, "orientation": "landscape"},
    )
    records: list[AssetRecord] = []
    for photo in data.get("photos", []):
        url = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("large")
        if not url:
            continue
        record = _record_download(
            source="pexels",
            url=url,
            query=query,
            title=photo.get("alt") or query,
            author=photo.get("photographer"),
            license_name="Pexels License",
            visual_type=visual_type,
            dynamic_assets=dynamic_assets,
            brand_colors=brand_colors,
            seen_urls=seen_urls,
        )
        if record:
            records.append(record)
    return records


def fetch_assets(queries: list[dict[str, str]], dynamic_assets: Path, existing_manifest: Path | None = None) -> list[AssetRecord]:
    brand_colors = _load_brand_colors()
    seen_urls: set[str] = set()
    records: list[AssetRecord] = []
    if existing_manifest and existing_manifest.exists():
        try:
            existing = AssetManifest(**json.loads(existing_manifest.read_text(encoding="utf-8")))
            records.extend(existing.records)
            seen_urls.update(record.original_url for record in existing.records)
        except Exception:
            logging.warning("Ignoring invalid existing asset manifest: %s", existing_manifest)

    for spec in queries:
        query = spec["query"]
        visual_type = _normalize_visual_type(spec.get("type"), query)
        logging.info("Fetching %s visuals for query: %s", visual_type, query)
        try:
            records.extend(fetch_wikimedia(query, visual_type, dynamic_assets, brand_colors, seen_urls))
        except Exception as exc:
            logging.warning("Wikimedia query failed for %r: %s", query, exc)
        try:
            records.extend(fetch_pexels(query, visual_type, dynamic_assets, brand_colors, seen_urls))
        except Exception as exc:
            logging.warning("Pexels query failed for %r: %s", query, exc)
    return records


def _normalize_inputs(script_src: Path, voiceover_src: Path, chunks_src: Path, run_paths: RunPaths) -> None:
    if not script_src.exists():
        raise FileNotFoundError(script_src)
    if not voiceover_src.exists():
        raise FileNotFoundError(voiceover_src)
    if not chunks_src.exists():
        raise FileNotFoundError(chunks_src)
    text = strip_elevenlabs_tags(script_src.read_text(encoding="utf-8"))
    run_paths.script.write_text(text, encoding="utf-8")
    shutil.copy2(voiceover_src, run_paths.voiceover)
    shutil.copy2(voiceover_src, run_paths.dynamic_assets / "voiceover.mp3")


def prepare_run(
    date: str,
    script_src: Path,
    voiceover_src: Path,
    chunks_src: Path,
    skip_fetch: bool = False,
    model: str = "claude-sonnet-4-5",
) -> RunPaths:
    """Create a run folder, derive timing, fetch images, and write manifests."""
    load_dotenv()
    _ensure_global_assets()
    run_dir = RUNS_DIR / date
    dynamic_assets = run_dir / "assets" / "dynamic"
    run_paths = RunPaths(
        run_dir=run_dir,
        script=run_dir / "script.txt",
        voiceover=run_dir / "voiceover.mp3",
        timing_manifest=run_dir / "timing_manifest.json",
        asset_manifest=run_dir / "asset_manifest.json",
        global_assets=run_dir / "assets" / "global",
        dynamic_assets=dynamic_assets,
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    dynamic_assets.mkdir(parents=True, exist_ok=True)
    _link_or_copy_global_assets(run_paths.global_assets)
    _normalize_inputs(script_src, voiceover_src, chunks_src, run_paths)

    if not run_paths.timing_manifest.exists():
        derive_timing_manifest(run_paths.voiceover, chunks_src, run_paths.timing_manifest)
    else:
        logging.info("Using existing timing manifest: %s", run_paths.timing_manifest)

    script = run_paths.script.read_text(encoding="utf-8")
    if skip_fetch:
        logging.warning("--skip-fetch enabled; preserving/creating asset manifest without downloads")
        if not run_paths.asset_manifest.exists():
            _json_dump(run_paths.asset_manifest, {"generated_at": date, "records": []})
        return run_paths

    queries = generate_search_queries(script, model)
    records = fetch_assets(queries, dynamic_assets, existing_manifest=run_paths.asset_manifest)
    manifest = AssetManifest(generated_at=date, records=records)
    try:
        AssetManifest(**_model_dump(manifest))
    except ValidationError as exc:
        raise RuntimeError(f"Generated invalid asset manifest: {exc}") from exc
    _json_dump(run_paths.asset_manifest, _model_dump(manifest))
    logging.info("Wrote %d asset records to %s", len(records), run_paths.asset_manifest)
    return run_paths


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare video-engine assets for a dated run.")
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--script", type=Path, default=REPO_ROOT / "narration.txt")
    parser.add_argument("--voiceover", type=Path, default=REPO_ROOT / "voiceover_full.mp3")
    parser.add_argument("--timing", type=Path, default=REPO_ROOT / "tts_chunks.json")
    parser.add_argument("--skip-fetch", action="store_true")
    parser.add_argument("--model", default="claude-sonnet-4-5")
    return parser.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args()
    paths = prepare_run(args.date, args.script, args.voiceover, args.timing, args.skip_fetch, args.model)
    print(paths.run_dir)
