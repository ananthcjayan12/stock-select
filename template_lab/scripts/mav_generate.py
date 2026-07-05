from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Any

from mav_audio import generate_audio
from mav_build_preview import build_preview_v2
from mav_inputs import concise_topic_from_research, facts_from_file, read_pipeline_inputs
from mav_layout_qa import layout_qa_v2
from mav_plan import plan_choreography_scenes, repair_choreography_scenes_with_model
from mav_presentation_risk import presentation_risk, presentation_risk_for_plan
from mav_schema import (
    TARGET_DURATION_SECONDS,
    load_manifest,
    raise_if_invalid,
    read_json,
    run_dir,
    validate_narration,
    validate_run_input,
    validation_payload,
    write_json,
)
from mav_script import generate_narration
from mav_timing import derive_timing
from mav_visual_qa import visual_qa


def _load_facts(path: Path | None) -> list[dict[str, str]]:
    if not path:
        return read_pipeline_inputs()["facts"]
    return facts_from_file(path)


def build_input(args: argparse.Namespace) -> dict[str, Any]:
    pipeline_inputs = read_pipeline_inputs() if not args.facts else {}
    topic = args.topic or pipeline_inputs.get("topic") or "MAV pipeline story"
    if pipeline_inputs and pipeline_inputs.get("grounded_research"):
        topic = concise_topic_from_research(pipeline_inputs["ticker"], pipeline_inputs["grounded_research"])
    return {
        "run_id": args.run_id,
        "topic": topic,
        "tone": args.tone,
        "target_duration_seconds": float(args.duration),
        "facts": _load_facts(args.facts),
        "raw_numbers": pipeline_inputs.get("raw_numbers"),
        "grounded_research": pipeline_inputs.get("grounded_research"),
        "current_target": pipeline_inputs.get("current_target"),
        "narrative_mode": pipeline_inputs.get("narrative_mode"),
    }


def generate_preview(args: argparse.Namespace) -> dict[str, Any]:
    input_payload = build_input(args)
    raise_if_invalid(validate_run_input(input_payload))
    path = run_dir(input_payload["run_id"])
    claude_plan_repair = bool(getattr(args, "claude_plan_repair", False))
    force_claude_plan_repair = bool(getattr(args, "force_claude_plan_repair", False))
    paid_requested = args.use_claude or args.use_elevenlabs or claude_plan_repair
    choreography_v2 = bool(getattr(args, "choreography_v2", False))
    if not choreography_v2:
        raise RuntimeError("Template Lab now supports only MAV choreography v2. Pass --choreography-v2.")
    if not args.use_claude:
        raise RuntimeError("MAV choreography v2 requires --use-claude because video choreography must be planned from the script/research/timing, not generated locally.")
    if force_claude_plan_repair and not claude_plan_repair:
        raise RuntimeError("--force-claude-plan-repair requires --claude-plan-repair")
    if paid_requested and not args.confirm_paid_api:
        raise RuntimeError("Paid/API generation requires --confirm-paid-api. Repair/build/QA commands never require paid APIs.")
    if paid_requested and args.clean and path.exists() and not args.force_paid_api:
        raise RuntimeError("Refusing to delete an existing paid/API run cache. Use local repair/build/QA, or pass --force-paid-api if you intentionally want to spend again.")
    if args.clean and path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    write_json(path / "input.json", input_payload)

    if args.use_claude and (path / "narration.json").exists() and not args.force_paid_api:
        narration = read_json(path / "narration.json")
    else:
        narration = generate_narration(input_payload, use_model=args.use_claude)
    narration_violations = validate_narration(narration, input_payload)
    raise_if_invalid(narration_violations)
    write_json(path / "narration.json", narration)
    (path / "narration.txt").write_text("\n\n".join(item["text"] for item in narration["paragraphs"]) + "\n", encoding="utf-8")
    (path / "narration_elevenlabs.txt").write_text(narration["elevenlabs_narration"] + "\n", encoding="utf-8")

    audio_report = generate_audio(path, narration, target_duration=float(input_payload.get("target_duration_seconds", TARGET_DURATION_SECONDS)), use_elevenlabs=args.use_elevenlabs)
    fallback_duration = float(audio_report.get("audio_duration_seconds") or audio_report["estimated_duration_seconds"])
    timing = derive_timing(path, narration, fallback_duration=fallback_duration)

    candidate_name = "scene_plan_v2.candidate.json"
    final_plan_name = "scene_plan_v2.json"
    if args.use_claude and (path / candidate_name).exists() and not args.force_paid_api:
        candidate = read_json(path / candidate_name)
    else:
        candidate = plan_choreography_scenes(input_payload, narration, timing, use_model=args.use_claude)
    write_json(path / candidate_name, candidate)
    manifest = load_manifest()
    repaired = candidate
    from mav_schema import validate_choreography_plan

    violations = validate_choreography_plan(candidate, timing, manifest)
    risk_report_for_repair = presentation_risk_for_plan(candidate)
    repair_issues: list[Any] = list(violations) + risk_report_for_repair.get("warnings", [])
    if repair_issues and claude_plan_repair:
        repair_candidate_path = path / "scene_plan_v2.repair_candidate.json"
        if repair_candidate_path.exists() and not force_claude_plan_repair:
            repaired = read_json(repair_candidate_path)
        else:
            repaired = repair_choreography_scenes_with_model(candidate, repair_issues, input_payload, narration, timing)
            write_json(repair_candidate_path, repaired)
        violations = validate_choreography_plan(repaired, timing, manifest)
    plan_report = validation_payload(violations)
    write_json(path / "validation" / "plan_validation_v2.json", plan_report)
    raise_if_invalid(violations)
    write_json(path / final_plan_name, repaired)

    manifest_payload = build_preview_v2(path)
    layout_report = layout_qa_v2(path)
    if layout_report["status"] != "passed":
        raise RuntimeError(f"Layout validation failed: {layout_report['violations']}")
    risk_report = presentation_risk(path)
    if risk_report["status"] != "passed":
        raise RuntimeError(f"Presentation-risk validation failed: {risk_report['warnings']}")
    visual_report = visual_qa(path, enabled=args.visual_qa)
    summary = {
        "run_id": input_payload["run_id"],
        "mode": "choreography_v2",
        "run_path": str(path),
        "audio_duration_seconds": timing["audio_duration_seconds"],
        "scenes": len(repaired["scenes"]),
        "plan_validation": plan_report["status"],
        "layout_validation": layout_report["status"],
        "presentation_risk": risk_report["status"],
        "visual_qa": visual_report["status"],
        "preview": str(path / manifest_payload["master"]),
        "mp4": "not rendered",
    }
    write_json(path / "generation_summary.json", summary)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a Template Lab MAV web preview.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--topic", help="Optional override. Defaults to current_target/raw_numbers/grounded_research pipeline inputs.")
    parser.add_argument("--facts", type=Path)
    parser.add_argument("--tone", default="investigative editorial")
    parser.add_argument("--duration", type=float, default=50.0)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--use-claude", action="store_true", help="Use live Claude hooks when configured. Required for choreography v2.")
    parser.add_argument("--choreography-v2", action="store_true", help="Use the AI-only Vox-style choreography planner and build master_v2.html")
    parser.add_argument("--use-elevenlabs", action="store_true", help="Use live ElevenLabs timed TTS instead of development silent audio")
    parser.add_argument("--claude-plan-repair", action="store_true", help="After a failed Claude v2 plan, make one extra Claude call to repair only the scene-plan JSON")
    parser.add_argument("--force-claude-plan-repair", action="store_true", help="Refresh only scene_plan_v2.repair_candidate.json; does not force narration, audio, or the first scene-plan call")
    parser.add_argument("--confirm-paid-api", action="store_true", help="Required for any command that may call paid external APIs")
    parser.add_argument("--force-paid-api", action="store_true", help="Allow deleting paid run caches or refreshing paid API artifacts")
    parser.add_argument("--visual-qa", action="store_true", help="Enable optional subjective visual QA hook")
    return parser.parse_args()


def main() -> int:
    try:
        summary = generate_preview(parse_args())
    except Exception as exc:
        print(f"MAV generation failed: {exc}", file=sys.stderr)
        return 1
    print("MAV preview generated.")
    print(f"Run: {summary['run_id']}")
    print(f"Audio duration: {summary['audio_duration_seconds']:.2f} seconds")
    print(f"Scenes: {summary['scenes']}")
    print(f"Plan validation: {summary['plan_validation']}")
    print(f"Layout validation: {summary['layout_validation']}")
    print(f"Presentation risk: {summary['presentation_risk']}")
    print(f"Visual QA: {summary['visual_qa']}")
    print("Preview ready")
    print("MP4: not rendered")
    print(f"Open with: python3 scripts/mav_preview.py --run-id {summary['run_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
