from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parents[1]
PROJECT_DIR = LAB_ROOT / "project"
CONFIG_DIR = LAB_ROOT / "configs"
RENDERS_DIR = LAB_ROOT / "renders"
LOGS_DIR = RENDERS_DIR / "logs"

PROFILES = {
    "draft": {"width": 1280, "height": 720, "fps": 15, "quality": "draft", "resolution": None},
    "final": {"width": 1920, "height": 1080, "fps": 30, "quality": "high", "resolution": "1080p"},
}

TEMPLATES = {
    "editorial_title": {"duration": 6.0, "html": "compositions/editorial_title.html", "required": ["line_1", "line_2"]},
    "document_investigation": {"duration": 7.0, "html": "compositions/document_investigation.html", "required": ["headline", "annotation", "document"]},
    "three_subject_collage": {"duration": 7.0, "html": "compositions/three_subject_collage.html", "required": ["headline", "subjects"]},
    "golden_reel": {"duration": 20.0, "html": "compositions/golden_reel.html", "required": ["templates"]},
}


def load_config(template_id: str) -> dict[str, Any]:
    path = CONFIG_DIR / f"{template_id}.json"
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def _contains_remote_url(value: Any) -> bool:
    if isinstance(value, str):
        return bool(re.search(r"https?://|//", value))
    if isinstance(value, list):
        return any(_contains_remote_url(item) for item in value)
    if isinstance(value, dict):
        return any(_contains_remote_url(item) for item in value.values())
    return False


def validate_config(template_id: str) -> dict[str, Any]:
    cfg = load_config(template_id)
    if cfg.get("id") != template_id:
        raise ValueError(f"{template_id}: config id mismatch")
    if template_id not in TEMPLATES:
        raise ValueError(f"Unknown template id {template_id}")
    duration = float(cfg.get("duration", 0))
    if duration <= 0:
        raise ValueError(f"{template_id}: duration must be positive")
    if abs(duration - TEMPLATES[template_id]["duration"]) > 0.001:
        raise ValueError(f"{template_id}: duration {duration} does not match expected {TEMPLATES[template_id]['duration']}")
    if cfg.get("variant") not in {"timeline_frame", "document_zoom", "subject_cards", "combined_reel"}:
        raise ValueError(f"{template_id}: unsupported variant")
    if _contains_remote_url(cfg):
        raise ValueError(f"{template_id}: remote URLs are not allowed")
    content = cfg.get("content") or {}
    for field in TEMPLATES[template_id]["required"]:
        if field not in content:
            raise ValueError(f"{template_id}: missing content.{field}")
    hero_times = cfg.get("hero_frames") or [cfg.get("hero_frame")]
    for value in hero_times:
        if value is None:
            continue
        t = float(value)
        if not 0 <= t <= duration:
            raise ValueError(f"{template_id}: hero frame {t} outside duration")
    for rel in cfg.get("assets", []):
        path = PROJECT_DIR / rel
        if not path.exists():
            raise FileNotFoundError(f"{template_id}: missing asset {path}")
    return cfg


def ffprobe(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def verify_media(path: Path, *, width: int, height: int, fps: int, duration: float, tolerance: float = 0.35) -> dict[str, Any]:
    if not path.exists() or path.stat().st_size == 0:
        raise FileNotFoundError(path)
    data = ffprobe(path)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise RuntimeError(f"{path} has no video stream")
    actual_width = int(video.get("width") or 0)
    actual_height = int(video.get("height") or 0)
    if (actual_width, actual_height) != (width, height):
        raise RuntimeError(f"{path} resolution {(actual_width, actual_height)} != {(width, height)}")
    rate = video.get("avg_frame_rate") or "0/1"
    num, den = [float(part) for part in rate.split("/")]
    actual_fps = num / den if den else 0
    if abs(actual_fps - fps) > 0.25:
        raise RuntimeError(f"{path} fps {actual_fps} != {fps}")
    actual_duration = float(data.get("format", {}).get("duration") or 0)
    if abs(actual_duration - duration) > tolerance:
        raise RuntimeError(f"{path} duration {actual_duration} != {duration}")
    return {
        "path": str(path),
        "width": actual_width,
        "height": actual_height,
        "fps": round(actual_fps, 3),
        "duration": round(actual_duration, 3),
    }


def node_env() -> dict[str, str]:
    env = os.environ.copy()
    preferred = Path.home() / ".nvm" / "versions" / "node" / "v22.9.0" / "bin"
    if preferred.exists():
        env["PATH"] = f"{preferred}{os.pathsep}{env.get('PATH', '')}"
    return env


def hyperframes_bin() -> Path:
    path = LAB_ROOT / "node_modules" / ".bin" / "hyperframes"
    if not path.exists():
        raise FileNotFoundError("HyperFrames is not installed. Run `npm install` inside template_lab.")
    return path


def ensure_tooling() -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required")
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe is required")
    env = node_env()
    node = subprocess.run(["node", "--version"], capture_output=True, text=True, env=env, check=True).stdout.strip()
    major = int(node.lstrip("v").split(".")[0])
    if major < 20:
        raise RuntimeError(f"Node >=20 is required for HyperFrames; found {node}")
    subprocess.run([str(hyperframes_bin()), "--version"], capture_output=True, text=True, env=env, check=True, timeout=90)
