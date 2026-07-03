#!/usr/bin/env python3
"""Create and render a short preview run from an existing daily video run.

This lets us validate the real assets, scene plan, HyperFrames overlays, and
timeline wiring on a short slice before committing to a full 7-9 minute render.
It does not call Claude.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import module_2_render
import module_3_timeline
from module_1_assets import RunPaths


REPO_ROOT = Path(__file__).resolve().parent


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _link_or_copy(source: Path, target: Path) -> None:
    if target.exists() or target.is_symlink():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.symlink_to(os.path.relpath(source, target.parent), target_is_directory=source.is_dir())
    except OSError:
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target)


def _trim_voiceover(source: Path, target: Path, duration: float) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-t",
        f"{duration:.3f}",
        "-acodec",
        "libmp3lame",
        "-q:a",
        "4",
        str(target),
    ]
    logging.info("Creating %.1fs preview voiceover: %s", duration, target)
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _rewrite_asset_manifest(source_run: Path, preview_run: Path) -> dict[str, Any]:
    manifest = _load_json(source_run / "asset_manifest.json")
    source_prefix = source_run.resolve()
    preview_prefix = preview_run.resolve()
    for record in manifest.get("records", []):
        for key in ("local_path", "raw_path", "treated_path"):
            value = record.get(key)
            if not value:
                continue
            path = Path(value)
            if not path.is_absolute():
                path = (REPO_ROOT / path).resolve()
            try:
                relative = path.resolve().relative_to(source_prefix)
            except ValueError:
                continue
            record[key] = str(preview_prefix / relative)
    return manifest


def _trim_timing_manifest(source_run: Path, duration: float) -> dict[str, Any]:
    timing = _load_json(source_run / "timing_manifest.json")
    segments = []
    for segment in timing.get("segments", []):
        start = float(segment["start_seconds"])
        if start >= duration:
            break
        end = min(float(segment["end_seconds"]), duration)
        clipped = dict(segment)
        clipped["end_seconds"] = round(end, 3)
        clipped["duration_seconds"] = round(max(0.05, end - start), 3)
        segments.append(clipped)
    timing["audio_duration_seconds"] = duration
    timing["segments"] = segments
    return timing


def _trim_items(items: list[dict[str, Any]], scene_duration: float) -> list[dict[str, Any]]:
    trimmed = []
    for item in items:
        item = dict(item)
        start = max(0.0, float(item.get("start") or 0.0))
        if start >= scene_duration:
            continue
        duration = max(0.05, float(item.get("duration") or min(2.0, scene_duration)))
        if start + duration > scene_duration:
            duration = max(0.05, scene_duration - start - 0.05)
        item["start"] = round(start, 3)
        item["duration"] = round(duration, 3)
        trimmed.append(item)
    return trimmed


def _trim_scene_plan(source_run: Path, duration: float, fps: int, width: int, height: int) -> dict[str, Any]:
    plan = _load_json(source_run / "scene_plan.json")
    plan["project"] = {**plan.get("project", {}), "duration": duration, "fps": fps, "width": width, "height": height}

    scenes = []
    for scene in plan.get("scenes", []):
        start = float(scene["start"])
        if start >= duration:
            break
        end = min(start + float(scene["duration"]), duration)
        clipped_duration = round(max(0.05, end - start), 3)
        clipped = dict(scene)
        clipped["duration"] = clipped_duration
        clipped["subjects"] = _trim_items(clipped.get("subjects") or [], clipped_duration)
        clipped["text"] = _trim_items(clipped.get("text") or [], clipped_duration)
        clipped["charts"] = _trim_items(clipped.get("charts") or [], clipped_duration)
        clipped["lower_thirds"] = _trim_items(clipped.get("lower_thirds") or [], clipped_duration)
        scenes.append(clipped)
    if scenes:
        scenes[-1]["duration"] = round(duration - float(scenes[-1]["start"]), 3)
    plan["scenes"] = scenes
    return plan


def create_preview_run(
    *,
    source_date: str,
    duration: float,
    fps: int,
    width: int,
    height: int,
) -> RunPaths:
    source_run = REPO_ROOT / "runs" / source_date
    if not source_run.exists():
        raise FileNotFoundError(source_run)
    preview_name = f"{source_date}-preview-{int(duration)}"
    preview_run = REPO_ROOT / "runs" / preview_name
    preview_run.mkdir(parents=True, exist_ok=True)
    for generated in ("html", "rendered_stems"):
        shutil.rmtree(preview_run / generated, ignore_errors=True)
    for generated_file in ("render_manifest.json", "timeline.otio", "timeline_fcp7.xml", "timeline.fcpxml"):
        (preview_run / generated_file).unlink(missing_ok=True)

    _link_or_copy(source_run / "assets" / "global", preview_run / "assets" / "global")
    _link_or_copy(source_run / "assets" / "dynamic", preview_run / "assets" / "dynamic")
    shutil.copy2(source_run / "script.txt", preview_run / "script.txt")
    _trim_voiceover(source_run / "voiceover.mp3", preview_run / "voiceover.mp3", duration)
    _write_json(preview_run / "asset_manifest.json", _rewrite_asset_manifest(source_run, preview_run))
    _write_json(preview_run / "timing_manifest.json", _trim_timing_manifest(source_run, duration))
    _write_json(preview_run / "scene_plan.json", _trim_scene_plan(source_run, duration, fps, width, height))

    return RunPaths(
        run_dir=preview_run,
        script=preview_run / "script.txt",
        voiceover=preview_run / "voiceover.mp3",
        timing_manifest=preview_run / "timing_manifest.json",
        asset_manifest=preview_run / "asset_manifest.json",
        global_assets=preview_run / "assets" / "global",
        dynamic_assets=preview_run / "assets" / "dynamic",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a short preview slice of a daily video run.")
    parser.add_argument("--date", default="2026-07-02", help="Source run date")
    parser.add_argument("--duration", type=float, default=60.0, help="Preview duration in seconds")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument("--skip-timeline", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        paths = create_preview_run(
            source_date=args.date,
            duration=args.duration,
            fps=args.fps,
            width=args.width,
            height=args.height,
        )
        logging.info("Preview run ready: %s", paths.run_dir)
        if not args.skip_render:
            module_2_render.render_stems(
                paths,
                fps=args.fps,
                width=args.width,
                height=args.height,
                model="unused-preview",
                regenerate_plan=False,
                background_renderer="ffmpeg",
            )
        if not args.skip_timeline:
            exports = module_3_timeline.build_timeline(paths)
            logging.info("Preview OTIO: %s", exports.otio)
            if exports.fcp7_xml:
                logging.info("Preview FCP7 XML: %s", exports.fcp7_xml)
            if exports.fcpxml:
                logging.info("Preview FCPXML: %s", exports.fcpxml)
        print(f"Preview complete: {paths.run_dir}")
        return 0
    except Exception as exc:
        logging.exception("Preview failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
