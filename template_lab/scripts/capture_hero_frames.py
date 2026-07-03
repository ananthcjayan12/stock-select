from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from lab_common import PROFILES, RENDERS_DIR, TEMPLATES, ensure_tooling, load_config, validate_config
from render_lab import render_one


def times_for(template_id: str) -> list[float]:
    cfg = validate_config(template_id)
    if "hero_frames" in cfg:
        return [float(t) for t in cfg["hero_frames"]]
    return [float(cfg["hero_frame"])]


def ensure_render(template_id: str, profile: str) -> Path:
    path = RENDERS_DIR / profile / f"{template_id}.mp4"
    if path.exists():
        return path
    render_one(template_id, profile)
    return path


def capture(template_id: str, profile: str = "final") -> list[Path]:
    ensure_tooling()
    src = ensure_render(template_id, profile)
    out_dir = RENDERS_DIR / "hero_frames" / template_id
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for t in times_for(template_id):
        out = out_dir / f"{template_id}_{t:05.2f}s.png"
        subprocess.run(["ffmpeg", "-y", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(out)], check=True, capture_output=True, text=True)
        outputs.append(out)
        print(f"Captured {out}")
    return outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture Template Lab hero frames.")
    parser.add_argument("template", choices=["all", *TEMPLATES.keys()])
    parser.add_argument("--draft", action="store_true", help="Capture from draft renders instead of final renders")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    profile = "draft" if args.draft else "final"
    selected = list(TEMPLATES) if args.template == "all" else [args.template]
    for template_id in selected:
        capture(template_id, profile)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
