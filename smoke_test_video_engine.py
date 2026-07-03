#!/usr/bin/env python3
"""Low-token smoke test for the Vox-style video engine.

This test intentionally avoids all LLM/API calls by writing a tiny deterministic
scene_plan.json before invoking Module 2. It validates the local stack:

- FFmpeg/ffprobe can create and inspect audio.
- Jinja/HTML layer generation works.
- HyperFrames can render short stems.
- OTIO timeline export works.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

import module_2_render
import module_3_timeline
from module_1_assets import RunPaths


REPO_ROOT = Path(__file__).resolve().parent


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _run(cmd: list[str]) -> None:
    logging.info("Running: %s", " ".join(cmd))
    subprocess.run(cmd, check=True)


def _require_binary(name: str) -> None:
    if not shutil.which(name):
        raise RuntimeError(f"Required binary not found in PATH: {name}")


def create_smoke_run(run_name: str, duration: float) -> RunPaths:
    run_dir = REPO_ROOT / "runs" / run_name
    global_assets = run_dir / "assets" / "global"
    dynamic_assets = run_dir / "assets" / "dynamic"
    rendered_stems = run_dir / "rendered_stems"
    html_dir = run_dir / "html"

    for path in (global_assets, dynamic_assets, rendered_stems, html_dir):
        path.mkdir(parents=True, exist_ok=True)

    paths = RunPaths(
        run_dir=run_dir,
        script=run_dir / "script.txt",
        voiceover=run_dir / "voiceover.mp3",
        timing_manifest=run_dir / "timing_manifest.json",
        asset_manifest=run_dir / "asset_manifest.json",
        global_assets=global_assets,
        dynamic_assets=dynamic_assets,
    )

    paths.script.write_text("Smoke test. The pipeline is alive.", encoding="utf-8")
    _write_json(
        global_assets / "brand_colors.json",
        {
            "primary": "#FFD700",
            "bg_dark": "#1a1a1a",
            "text": "#f0f0f0",
            "accent": "#FF4136",
            "muted": "#888888",
        },
    )
    _write_json(paths.asset_manifest, {"generated_at": run_name, "records": []})
    _write_json(
        paths.timing_manifest,
        {
            "source": "smoke_test",
            "audio_duration_seconds": duration,
            "segments": [
                {
                    "index": 1,
                    "text": "Smoke test. The pipeline is alive.",
                    "start_seconds": 0.0,
                    "end_seconds": duration,
                    "duration_seconds": duration,
                    "characters": 34,
                }
            ],
        },
    )
    _write_json(
        run_dir / "scene_plan.json",
        {
            "project": {"width": 1920, "height": 1080, "fps": 10, "duration": duration},
            "scenes": [
                {
                    "id": "scene_001",
                    "start": 0.0,
                    "duration": duration,
                    "background": {
                        "type": "vox_background",
                        "motion": "fade_in",
                        "color": "#1a1a1a",
                    },
                    "text": [
                        {
                            "content": "Pipeline smoke test",
                            "start": 0.1,
                            "duration": max(0.5, duration - 0.2),
                            "style": "vox_headline",
                            "animation": "highlight_reveal",
                            "x": 120,
                            "y": 620,
                            "max_width": 1000,
                        }
                    ],
                    "charts": [
                        {
                            "type": "vox_stat_card",
                            "start": 0.3,
                            "duration": max(0.5, duration - 0.4),
                            "animation": "fade_in",
                            "label": "Local stack",
                            "value": "OK",
                            "x": 1180,
                            "y": 360,
                        }
                    ],
                    "lower_thirds": [],
                }
            ],
        },
    )

    _run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-t",
            str(duration),
            "-q:a",
            "9",
            "-acodec",
            "libmp3lame",
            str(paths.voiceover),
        ]
    )
    shutil.copy2(paths.voiceover, dynamic_assets / "voiceover.mp3")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a zero-token smoke test for the video engine.")
    parser.add_argument("--run-name", default="smoke-test")
    parser.add_argument("--duration", type=float, default=2.0)
    parser.add_argument("--render", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        _require_binary("ffmpeg")
        _require_binary("ffprobe")
        if args.render:
            _require_binary("npx")

        paths = create_smoke_run(args.run_name, args.duration)

        if args.render:
            module_2_render.render_stems(paths, fps=10, width=1920, height=1080, model="unused-smoke-test")
        else:
            logging.info("--no-render selected; skipping HyperFrames and timeline export")
            return 0

        exports = module_3_timeline.build_timeline(paths)
        print("\nSmoke test complete.")
        print(f"Run dir:  {paths.run_dir}")
        print(f"OTIO:     {exports.otio}")
        if exports.fcp7_xml:
            print(f"FCP7 XML: {exports.fcp7_xml}")
        if exports.fcpxml:
            print(f"FCPXML:   {exports.fcpxml}")
        return 0
    except Exception as exc:
        logging.exception("Smoke test failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
