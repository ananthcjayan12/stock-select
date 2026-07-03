#!/usr/bin/env python3
"""Module 3: build OTIO and FCP-style XML exports for CapCut/FCP editors."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from module_1_assets import RunPaths


REPO_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class TimelineExports:
    otio: Path
    fcp7_xml: Path | None
    fcpxml: Path | None


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _ffprobe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def _rate_frames(seconds: float, fps: int) -> int:
    return int(round(seconds * fps))


def _media_ref(path: Path, duration: float, fps: int, run_dir: Path):
    import opentimelineio as otio

    try:
        target = path.resolve().relative_to(run_dir.resolve()).as_posix()
    except ValueError:
        target = path.resolve().as_uri()
    frames = _rate_frames(duration, fps)
    return otio.schema.ExternalReference(
        target_url=target,
        available_range=otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(0, fps),
            duration=otio.opentime.RationalTime(frames, fps),
        ),
    )


def _make_clip(name: str, path: Path, duration: float, fps: int, run_dir: Path):
    import opentimelineio as otio

    frames = _rate_frames(duration, fps)
    return otio.schema.Clip(
        name=name,
        media_reference=_media_ref(path, duration, fps, run_dir),
        source_range=otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(0, fps),
            duration=otio.opentime.RationalTime(frames, fps),
        ),
    )


def build_timeline(run_paths: RunPaths, duration_limit: float | None = None) -> TimelineExports:
    """Build timeline.otio and XML exports with Vox layer ordering.

    OTIO track order is explicit and named for editor readability:
    V5 captions, V4 text, V3 charts, V2 subjects, V1 opaque background, A1 voiceover.
    Higher video tracks composite over lower tracks in FCP/CapCut-style editors,
    so captions stay legible and the background fills the canvas below all alpha
    overlay stems.
    """
    try:
        import opentimelineio as otio
    except ImportError as exc:
        raise RuntimeError("opentimelineio is required. Install with `pip install -r requirements.txt`.") from exc

    manifest_path = run_paths.run_dir / "render_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    manifest = _load_json(manifest_path)
    fps = int(manifest["fps"])
    manifest_duration = float(manifest.get("duration_seconds") or _ffprobe_duration(run_paths.voiceover))
    total_duration = min(_ffprobe_duration(run_paths.voiceover), manifest_duration)
    if duration_limit is not None:
        if duration_limit <= 0:
            raise ValueError("--duration must be greater than zero")
        total_duration = min(total_duration, float(duration_limit))
    stems = {name: Path(path) for name, path in manifest["stems"].items()}

    timeline = otio.schema.Timeline(name=f"Vox Daily {run_paths.run_dir.name}")
    stack = otio.schema.Stack(name="tracks")

    # Append bottom-to-top video tracks so track names remain obvious in editors.
    video_order = [
        ("V1_background", "background"),
        ("V2_subjects", "subjects"),
        ("V3_charts", "charts"),
        ("V4_text", "text"),
        ("V5_captions", "captions"),
    ]
    for track_name, key in video_order:
        path = stems.get(key)
        if not path or not path.exists():
            if key in {"subjects", "charts", "captions"}:
                logging.info("No %s stem found; skipping %s", key, track_name)
                continue
            raise FileNotFoundError(f"Missing required stem for {key}: {path}")
        stem_duration = _ffprobe_duration(path)
        if abs(stem_duration - total_duration) > 1.0:
            logging.warning("%s duration %.3f differs from voiceover %.3f", path.name, stem_duration, total_duration)
        track = otio.schema.Track(name=track_name, kind=otio.schema.TrackKind.Video)
        track.append(_make_clip(key, path, total_duration, fps, run_paths.run_dir))
        stack.append(track)

    audio_track = otio.schema.Track(name="A1_voiceover", kind=otio.schema.TrackKind.Audio)
    audio_track.append(_make_clip("voiceover", run_paths.voiceover, total_duration, fps, run_paths.run_dir))
    stack.append(audio_track)
    timeline.tracks = stack

    otio_path = run_paths.run_dir / "timeline.otio"
    fcp7_path = run_paths.run_dir / "timeline_fcp7.xml"
    fcpxml_path = run_paths.run_dir / "timeline.fcpxml"

    otio.adapters.write_to_file(timeline, str(otio_path))
    try:
        otio.adapters.write_to_file(timeline, str(fcp7_path), adapter_name="fcp_xml")
        fcp7_out: Path | None = fcp7_path
    except Exception as exc:
        logging.warning("FCP7 XML export unavailable: %s", exc)
        fcp7_out = None

    try:
        otio.adapters.write_to_file(timeline, str(fcpxml_path), adapter_name="fcpx_xml")
        fcpxml_out: Path | None = fcpxml_path
    except Exception as exc:
        logging.warning("FCPXML export unavailable; wrote OTIO/FCP7 only: %s", exc)
        fcpxml_out = None

    return TimelineExports(otio=otio_path, fcp7_xml=fcp7_out, fcpxml=fcpxml_out)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build OTIO/FCP timeline exports for a run.")
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--duration", type=float, default=None, help="Build timeline for only the first N seconds")
    return parser.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args()
    run_dir = REPO_ROOT / "runs" / args.date
    paths = RunPaths(
        run_dir=run_dir,
        script=run_dir / "script.txt",
        voiceover=run_dir / "voiceover.mp3",
        timing_manifest=run_dir / "timing_manifest.json",
        asset_manifest=run_dir / "asset_manifest.json",
        global_assets=run_dir / "assets" / "global",
        dynamic_assets=run_dir / "assets" / "dynamic",
    )
    print(build_timeline(paths, duration_limit=args.duration))
