#!/usr/bin/env python3
"""Low-token Claude scene-plan debugger.

This script calls Claude with only the first N timing segments/assets, prints the
raw tool payload timings, then runs the same repair/validation path used by
module_2_render.py. It does not render anything.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from module_2_render import ScenePlan, _coerce_scene_plan_payload


REPO_ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Debug Claude scene-plan payloads with tiny context.")
    parser.add_argument("--date", default="2026-07-02")
    parser.add_argument("--segments", type=int, default=2)
    parser.add_argument("--assets", type=int, default=2)
    parser.add_argument("--model", default="claude-sonnet-4-5")
    args = parser.parse_args()

    load_dotenv(dotenv_path=REPO_ROOT / ".env")
    run_dir = REPO_ROOT / "runs" / args.date
    timing = json.loads((run_dir / "timing_manifest.json").read_text(encoding="utf-8"))
    asset_records = json.loads((run_dir / "asset_manifest.json").read_text(encoding="utf-8")).get("records", [])[: args.assets]
    segments = timing["segments"][: args.segments]
    small_timing = {
        **timing,
        "segments": segments,
        "audio_duration_seconds": float(segments[-1]["end_seconds"]),
    }
    context = {
        "project": {"width": 1920, "height": 1080, "fps": 30, "duration": small_timing["audio_duration_seconds"]},
        "timing_segments": segments,
        "asset_manifest": asset_records,
        "script_excerpt": (run_dir / "script.txt").read_text(encoding="utf-8")[:700],
    }
    system = (
        "You are a Vox-style motion graphics creative director. Use the provided tool. "
        "Use exactly one scene per timing segment. Use only provided asset_ids. "
        "Keep all text/chart/lower-third item start+duration inside its scene duration."
    )
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    message = client.messages.create(
        model=args.model,
        max_tokens=1800,
        temperature=0.2,
        system=system,
        tools=[{"name": "create_scene_plan", "description": "Create a tiny scene plan", "input_schema": ScenePlan.model_json_schema()}],
        tool_choice={"type": "tool", "name": "create_scene_plan"},
        messages=[{"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
    )

    raw = None
    for block in message.content:
        if getattr(block, "type", None) == "tool_use":
            raw = block.input
            break
    if raw is None:
        raise RuntimeError("Claude did not return a tool_use payload")

    print(f"raw scenes: {len(raw.get('scenes', []))}")
    for index, scene in enumerate(raw.get("scenes", []), start=1):
        items = scene.get("text") or []
        print(
            "raw",
            index,
            "scene",
            scene.get("start"),
            scene.get("duration"),
            "text",
            [(item.get("start"), item.get("duration")) for item in items],
        )

    plan = _coerce_scene_plan_payload(raw, small_timing, 1920, 1080, 30)
    print("validated scenes:")
    for scene in plan.scenes:
        print(scene.id, scene.start, scene.duration, [(item.start, item.duration) for item in scene.text])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
