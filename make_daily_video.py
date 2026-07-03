#!/usr/bin/env python3
"""Master orchestrator for the daily Vox-style video engine."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

import module_1_assets
import module_2_render
import module_3_timeline
from module_1_assets import RunPaths


REPO_ROOT = Path(__file__).resolve().parent


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate daily Vox-style video timeline artifacts.")
    parser.add_argument("--date", default=date.today().isoformat(), help="Run date, YYYY-MM-DD")
    parser.add_argument("--script", type=Path, default=REPO_ROOT / "narration.txt")
    parser.add_argument("--voiceover", type=Path, default=REPO_ROOT / "voiceover_full.mp3")
    parser.add_argument("--timing", type=Path, default=REPO_ROOT / "tts_chunks.json")
    parser.add_argument("--skip-fetch", action="store_true")
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument("--model", default="claude-sonnet-4-5")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--duration", type=float, default=None, help="Render/build only the first N seconds for a quick test")
    parser.add_argument("--regenerate-plan", action="store_true", help="Ignore existing scene_plan.json and ask Claude again")
    parser.add_argument(
        "--background-renderer",
        choices=("ffmpeg", "hyperframes"),
        default="ffmpeg",
        help="Render opaque background with fast FFmpeg path or HyperFrames",
    )
    return parser.parse_args()


def assert_upstream_outputs(args: argparse.Namespace) -> None:
    for label, path in (("script", args.script), ("voiceover", args.voiceover), ("timing", args.timing)):
        if not path.exists():
            raise FileNotFoundError(f"Missing upstream {label}: {path}")


def _paths_for_date(run_date: str) -> RunPaths:
    run_dir = REPO_ROOT / "runs" / run_date
    return RunPaths(
        run_dir=run_dir,
        script=run_dir / "script.txt",
        voiceover=run_dir / "voiceover.mp3",
        timing_manifest=run_dir / "timing_manifest.json",
        asset_manifest=run_dir / "asset_manifest.json",
        global_assets=run_dir / "assets" / "global",
        dynamic_assets=run_dir / "assets" / "dynamic",
    )


def load_existing_render_manifest(run_paths: RunPaths) -> dict:
    path = run_paths.run_dir / "render_manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"--skip-render requires existing render manifest: {path}")
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    setup_logging()
    args = parse_args()
    try:
        assert_upstream_outputs(args)

        logging.info("=== STAGE 1: Asset Preparation ===")
        run_paths = module_1_assets.prepare_run(
            date=args.date,
            script_src=args.script,
            voiceover_src=args.voiceover,
            chunks_src=args.timing,
            skip_fetch=args.skip_fetch,
            model=args.model,
        )
        logging.info("Run directory: %s", run_paths.run_dir)

        if not args.skip_render:
            logging.info("=== STAGE 2: Visual Rendering ===")
            module_2_render.render_stems(
                run_paths,
                fps=args.fps,
                width=args.width,
                height=args.height,
                model=args.model,
                regenerate_plan=args.regenerate_plan,
                background_renderer=args.background_renderer,
                duration_limit=args.duration,
            )
        else:
            logging.warning("--skip-render: using existing stems in %s", run_paths.run_dir / "rendered_stems")
            load_existing_render_manifest(run_paths)

        logging.info("=== STAGE 3: Timeline Assembly ===")
        exports = module_3_timeline.build_timeline(run_paths, duration_limit=args.duration)

        print("\nVideo engine complete.")
        print(f"   Run dir:  {run_paths.run_dir}")
        print(f"   OTIO:     {exports.otio}")
        if exports.fcp7_xml:
            print(f"   FCP7 XML: {exports.fcp7_xml}")
        if exports.fcpxml:
            print(f"   FCPXML:   {exports.fcpxml}")
        return 0
    except Exception as exc:
        logging.exception("Video engine failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
