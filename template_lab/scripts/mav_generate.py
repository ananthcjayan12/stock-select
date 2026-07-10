from __future__ import annotations

import argparse
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from mav_audio import generate_audio, is_live_audio_provider, resolve_audio_provider
from mav_build_preview import build_preview_v2
from mav_inputs import concise_topic_from_research, facts_from_file, read_pipeline_inputs
from mav_layout_qa import layout_qa_v2
from mav_plan import local_repair, plan_choreography_scenes, repair_choreography_scenes_with_model
from mav_presentation_risk import presentation_risk, presentation_risk_for_plan
from mav_schema import (
    TARGET_DURATION_SECONDS,
    load_manifest,
    raise_if_invalid,
    read_json,
    run_dir,
    validate_choreography_plan,
    validate_narration,
    validate_run_input,
    validation_payload,
    write_json,
)
from mav_script import generate_narration
from mav_timing import derive_timing
from mav_visual_qa import visual_qa
from mav_costs import cost_summary_for_run

STEP_LABELS = {
    1: "inputs",
    2: "script",
    3: "audio",
    4: "timing",
    5: "scene_plan",
    6: "validate_repair",
    7: "build_preview",
    8: "qa",
}


def _model_requested(args: argparse.Namespace) -> bool:
    return bool(args.use_model or args.use_gemini or args.use_claude or getattr(args, "v3", False))


def _configure_model_provider(args: argparse.Namespace) -> str:
    provider = getattr(args, "model_provider", "configured")
    if args.use_gemini and args.use_claude and provider == "configured":
        raise RuntimeError("Choose only one provider shortcut: --use-gemini or --use-claude.")
    if provider != "configured" and (
        (args.use_gemini and provider != "gemini") or (args.use_claude and provider != "anthropic")
    ):
        raise RuntimeError(f"--model-provider {provider} conflicts with the selected provider shortcut.")
    v3_scene_provider = getattr(args, "v3_scene_provider", "configured")
    if v3_scene_provider != "configured":
        os.environ["MAV_V3_SCENE_DESIGNER_PROVIDER"] = v3_scene_provider
    elif getattr(args, "v3", False) and not os.getenv("MAV_V3_SCENE_DESIGNER_PROVIDER"):
        os.environ["MAV_V3_SCENE_DESIGNER_PROVIDER"] = "zai"
    if getattr(args, "v3", False):
        os.environ.setdefault("MAV_V3_CREATIVE_DIRECTOR_PROVIDER", "zai")
        os.environ.setdefault("MAV_V3_CREATIVE_DIRECTOR_MODEL", "glm-5.2")
        os.environ.setdefault("MAV_V3_SCENE_CODER_PROVIDER", "moonshot")
        os.environ.setdefault("MAV_V3_SCENE_CODER_MODEL", "kimi-k2.7-code")
        os.environ.setdefault("MAV_V3_BEAT_PATCH_PROVIDER", "moonshot")
        os.environ.setdefault("MAV_V3_BEAT_PATCH_MODEL", "kimi-k2.7-code")
    if provider != "configured":
        os.environ["MAV_MODEL_PROVIDER"] = provider
        return provider
    if args.use_gemini:
        os.environ["MAV_MODEL_PROVIDER"] = "gemini"
        return "gemini"
    if args.use_claude:
        os.environ["MAV_MODEL_PROVIDER"] = "anthropic"
        return "anthropic"
    return os.getenv("MAV_MODEL_PROVIDER", "configured")


def _configure_audio_provider(args: argparse.Namespace) -> str:
    return resolve_audio_provider(
        audio_provider=getattr(args, "audio_provider", "auto"),
        use_elevenlabs=bool(getattr(args, "use_elevenlabs", False)),
        use_gemini_tts=bool(getattr(args, "use_gemini_tts", False)),
    )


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
        "template_id": args.template_id or str(args.run_id).split("-", 1)[0],
        "topic": topic,
        "tone": args.tone,
        "target_duration_seconds": float(args.duration),
        "facts": _load_facts(args.facts),
        "raw_numbers": pipeline_inputs.get("raw_numbers"),
        "grounded_research": pipeline_inputs.get("grounded_research"),
        "current_target": pipeline_inputs.get("current_target"),
        "narrative_mode": pipeline_inputs.get("narrative_mode"),
    }


def _read_cached_json(path: Path, label: str) -> Any:
    if not path.exists():
        raise RuntimeError(f"Cannot resume: missing cached {label} at {path}")
    return read_json(path)


def _log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] MAV generate: {message}", file=sys.stderr, flush=True)


def _write_narration_files(path: Path, narration: dict[str, Any]) -> None:
    (path / "narration.txt").write_text("\n\n".join(item["text"] for item in narration["paragraphs"]) + "\n", encoding="utf-8")
    (path / "narration_elevenlabs.txt").write_text(narration["elevenlabs_narration"] + "\n", encoding="utf-8")


def _step_summary(
    input_payload: dict[str, Any],
    path: Path,
    step: int,
    artifacts: list[str],
    *,
    mode: str = "choreography_v2",
    **extra: Any,
) -> dict[str, Any]:
    summary = {
        "run_id": input_payload["run_id"],
        "mode": mode,
        "run_path": str(path),
        "status": "stopped",
        "stopped_after_step": step,
        "stopped_after": STEP_LABELS[step],
        "next_step": step + 1 if step < 8 else None,
        "artifacts": artifacts,
    }
    summary.update(extra)
    cost_summary = cost_summary_for_run(path)
    if cost_summary:
        summary["cost_summary"] = cost_summary
    write_json(path / "generation_summary.json", summary)
    return summary


def generate_preview(args: argparse.Namespace) -> dict[str, Any]:
    initial_payload = build_input(args)
    os.environ["MAV_RUN_ID"] = initial_payload["run_id"]
    from_step = getattr(args, "from_step", 1)
    stop_after_step = getattr(args, "stop_after_step", 8)
    path = run_dir(initial_payload["run_id"])
    model_provider = _configure_model_provider(args)
    audio_provider = _configure_audio_provider(args)
    use_model = _model_requested(args)
    v3_mode = bool(getattr(args, "v3", False))
    model_plan_repair = bool(getattr(args, "model_plan_repair", False) or getattr(args, "claude_plan_repair", False))
    force_model_plan_repair = bool(
        getattr(args, "force_model_plan_repair", False) or getattr(args, "force_claude_plan_repair", False)
    )
    if stop_after_step < from_step:
        raise RuntimeError("--stop-after-step must be greater than or equal to --from-step")
    paid_requested = (
        (use_model and ((from_step <= 2 <= stop_after_step) or (from_step <= 5 <= stop_after_step)))
        or (is_live_audio_provider(audio_provider) and from_step <= 3 <= stop_after_step)
        or (model_plan_repair and from_step <= 6 <= stop_after_step)
    )
    choreography_v2 = bool(getattr(args, "choreography_v2", False))
    if not choreography_v2 and not v3_mode:
        raise RuntimeError("Template Lab requires a scene engine. Pass --choreography-v2 or --v3.")
    if getattr(args, "v3_scene_id", None) and not v3_mode:
        raise RuntimeError("--v3-scene-id can only be used with --v3")
    if not use_model and from_step <= 2 <= stop_after_step:
        raise RuntimeError("Script generation requires --use-model, --use-gemini, or --use-claude.")
    if not use_model and from_step <= 5 <= stop_after_step:
        raise RuntimeError(
            "MAV choreography v2 requires --use-model, --use-gemini, or --use-claude because video choreography "
            "must be planned from the script/research/timing, not generated locally."
        )
    if force_model_plan_repair and not model_plan_repair:
        raise RuntimeError("--force-model-plan-repair requires --model-plan-repair")
    if args.clean and from_step > 1:
        raise RuntimeError("--clean cannot be combined with --from-step > 1 because cached artifacts are required.")
    if paid_requested and not args.confirm_paid_api:
        raise RuntimeError("Paid/API generation requires --confirm-paid-api. Repair/build/QA commands never require paid APIs.")
    if paid_requested and args.clean and path.exists() and not args.force_paid_api:
        raise RuntimeError("Refusing to delete an existing paid/API run cache. Use local repair/build/QA, or pass --force-paid-api if you intentionally want to spend again.")
    if args.clean and path.exists():
        shutil.rmtree(path)

    if from_step <= 1:
        input_payload = initial_payload
        raise_if_invalid(validate_run_input(input_payload))
        path.mkdir(parents=True, exist_ok=True)
        write_json(path / "input.json", input_payload)
    else:
        input_payload = _read_cached_json(path / "input.json", "input payload")
        if getattr(args, "template_id", "") and input_payload.get("template_id") != args.template_id:
            input_payload["template_id"] = args.template_id
            write_json(path / "input.json", input_payload)
        raise_if_invalid(validate_run_input(input_payload))
    if stop_after_step == 1:
        return _step_summary(input_payload, path, 1, ["input.json"])

    if from_step <= 2:
        if use_model and (path / "narration.json").exists() and not args.force_paid_api:
            narration = read_json(path / "narration.json")
            script_source = "cached_narration_json"
        else:
            narration = generate_narration(input_payload, use_model=use_model)
            script_source = "model_generation"
        script_validation = validation_payload(validate_narration(narration, input_payload))
        write_json(path / "debug" / "narration_validation_advisory.json", script_validation)
        write_json(path / "narration.json", narration)
        _write_narration_files(path, narration)
    else:
        narration = _read_cached_json(path / "narration.json", "narration")
        script_source = "cached_narration_json"
        script_validation = validation_payload(validate_narration(narration, input_payload))
        write_json(path / "debug" / "narration_validation_advisory.json", script_validation)
    write_json(
        path / "debug" / "step_02_script.json",
        {
            "run_id": input_payload["run_id"],
            "from_step": from_step,
            "stop_after_step": stop_after_step,
            "use_model": use_model,
            "model_provider": model_provider,
            "use_claude": args.use_claude,
            "use_gemini": args.use_gemini,
            "force_paid_api": args.force_paid_api,
            "script_source": script_source,
            "cache_exists": (path / "narration.json").exists(),
            "story_skeleton_exists": (path / "story_skeleton.json").exists(),
            "paragraphs": len(narration.get("paragraphs", [])),
            "title": narration.get("title", ""),
            "script_validation": script_validation,
        },
    )
    if stop_after_step == 2:
        artifacts = ["narration.json", "narration.txt", "narration_elevenlabs.txt"]
        if (path / "story_skeleton.json").exists():
            artifacts.insert(0, "story_skeleton.json")
        artifacts.append("debug/step_02_script.json")
        artifacts.append("debug/narration_validation_advisory.json")
        if (path / "debug" / "script_generation_debug.json").exists():
            artifacts.append("debug/script_generation_debug.json")
        return _step_summary(input_payload, path, 2, artifacts, paragraphs=len(narration["paragraphs"]), script_source=script_source)

    if from_step <= 3:
        audio_report = generate_audio(
            path,
            narration,
            target_duration=float(input_payload.get("target_duration_seconds", TARGET_DURATION_SECONDS)),
            audio_provider=audio_provider,
        )
    else:
        audio_report = _read_cached_json(path / "audio_generation.json", "audio generation report")
    if stop_after_step == 3:
        return _step_summary(
            input_payload,
            path,
            3,
            ["voiceover.mp3", "audio_generation.json"],
            audio_duration_seconds=audio_report.get("audio_duration_seconds"),
            audio_provider=audio_report.get("provider"),
        )

    if from_step <= 4:
        fallback_duration = float(audio_report.get("audio_duration_seconds") or audio_report["estimated_duration_seconds"])
        timing = derive_timing(path, narration, fallback_duration=fallback_duration)
    else:
        timing = _read_cached_json(path / "audio_timing.json", "audio timing")
    if stop_after_step == 4:
        artifacts = ["audio_timing.json"]
        if (path / "audio_word_timestamps.json").exists():
            artifacts.append("audio_word_timestamps.json")
        return _step_summary(input_payload, path, 4, artifacts, audio_duration_seconds=timing["audio_duration_seconds"])

    if v3_mode:
        from mav_build_preview_v3 import build_preview_v3
        from mav_plan_v3 import generate_v3_scenes, load_v3_plan_with_scene_files
        from mav_validate_v3 import repair_v3_plan, validate_v3_plan

        v3_scene_id = getattr(args, "v3_scene_id", None)
        _log(
            f"V3 mode run={input_payload['run_id']} from_step={from_step} "
            f"stop_after_step={stop_after_step}; cached artifacts through step 4 are being reused when present"
            + (f"; target_scene={v3_scene_id}" if v3_scene_id else "")
        )
        if from_step <= 5:
            if v3_scene_id:
                _log(f"step 5: regenerating only {v3_scene_id}; this makes one paid model call")
            else:
                _log("step 5: generating V3 scenes; this makes one paid model call per narration paragraph")
            v3_plan = generate_v3_scenes(input_payload, narration, timing, target_scene_id=v3_scene_id)
        else:
            _log("step 5: loading cached scene_plan_v3.json plus editable v3_scenes/*.json overrides")
            v3_plan = load_v3_plan_with_scene_files(path)
        v3_plan, v3_repairs = repair_v3_plan(v3_plan)
        if v3_repairs:
            write_json(path / "scene_plan_v3.json", v3_plan)
            for scene in v3_plan.get("scenes", []):
                if scene.get("id"):
                    write_json(path / "v3_scenes" / f"{scene['id']}.json", scene)
            write_json(path / "validation" / "v3_repair_report.json", {"status": "repaired", "repairs": v3_repairs})
            _log(f"step 5 repair: normalized {len(v3_repairs)} V3 scenes before validation")
        _log(f"step 5 complete: V3 plan has {v3_plan['scene_count']} scenes")
        if stop_after_step == 5:
            return _step_summary(
                input_payload,
                path,
                5,
                ["scene_plan_v3.json"],
                mode="v3_generative",
                scenes=v3_plan["scene_count"],
            )

        validation_path = path / "validation" / "plan_validation_v3.json"
        if from_step <= 6:
            _log("step 6: validating generated V3 HTML and GSAP safety constraints")
            v3_violations = validate_v3_plan(v3_plan)
            v3_report = {
                "status": "passed" if not v3_violations else "failed",
                "violations": [violation.to_dict() for violation in v3_violations],
            }
            write_json(validation_path, v3_report)
            _log(f"step 6 complete: validation {v3_report['status']} ({len(v3_violations)} violations)")
            if v3_violations:
                raise RuntimeError(f"V3 validation failed: {[violation.message for violation in v3_violations]}")
        elif validation_path.exists():
            _log("step 6: loading cached validation/plan_validation_v3.json")
            v3_report = read_json(validation_path)
        else:
            _log("step 6: cached validation report missing; validating V3 plan locally")
            v3_violations = validate_v3_plan(v3_plan)
            v3_report = {
                "status": "passed" if not v3_violations else "failed",
                "violations": [violation.to_dict() for violation in v3_violations],
            }
        if stop_after_step == 6:
            return _step_summary(
                input_payload,
                path,
                6,
                ["validation/plan_validation_v3.json", "scene_plan_v3.json"],
                mode="v3_generative",
                plan_validation=v3_report["status"],
                scenes=v3_plan["scene_count"],
            )

        if from_step <= 7:
            _log("step 7: building compositions/master_v3.html")
            manifest_payload = build_preview_v3(path)
        else:
            _log("step 7: loading cached preview_manifest_v3.json")
            manifest_payload = _read_cached_json(path / "preview_manifest_v3.json", "V3 preview manifest")
        _log(f"step 7 complete: preview={manifest_payload['master']}")
        if stop_after_step == 7:
            return _step_summary(
                input_payload,
                path,
                7,
                ["preview_manifest_v3.json", manifest_payload["master"]],
                mode="v3_generative",
                preview=str(path / manifest_payload["master"]),
            )

        _log("step 8: running V3 visual QA hook")
        visual_report = visual_qa(path, enabled=args.visual_qa)
        summary = {
            "run_id": input_payload["run_id"],
            "mode": "v3_generative",
            "run_path": str(path),
            "audio_duration_seconds": timing["audio_duration_seconds"],
            "scenes": v3_plan["scene_count"],
            "plan_validation": v3_report["status"],
            "layout_validation": "visual_only",
            "presentation_risk": "not_applicable",
            "visual_qa": visual_report["status"],
            "preview": str(path / manifest_payload["master"]),
            "mp4": "not rendered",
        }
        cost_summary = cost_summary_for_run(path)
        if cost_summary:
            summary["cost_summary"] = cost_summary
        write_json(path / "generation_summary.json", summary)
        return summary

    candidate_name = "scene_plan_v2.candidate.json"
    final_plan_name = "scene_plan_v2.json"
    if from_step <= 6:
        if from_step <= 5:
            if from_step < 5 and use_model and (path / candidate_name).exists() and not args.force_paid_api:
                candidate = read_json(path / candidate_name)
            else:
                candidate = plan_choreography_scenes(input_payload, narration, timing, use_model=use_model)
            write_json(path / candidate_name, candidate)
        else:
            candidate = _read_cached_json(path / candidate_name, "candidate scene plan")
        if stop_after_step == 5:
            artifacts = [candidate_name]
            if (path / "scene_outline.json").exists():
                artifacts.insert(0, "scene_outline.json")
            if (path / "scene_choreography.json").exists():
                artifacts.insert(-1, "scene_choreography.json")
            return _step_summary(input_payload, path, 5, artifacts, scenes=len(candidate.get("scenes", [])))

    validation_path = path / "validation" / "plan_validation_v2.json"
    if from_step <= 6:
        manifest = load_manifest()
        repaired = candidate
        violations = validate_choreography_plan(candidate, timing, manifest)
        if violations:
            candidate, _ = local_repair(candidate, violations)
            repaired = candidate
            violations = validate_choreography_plan(candidate, timing, manifest)
        risk_report_for_repair = presentation_risk_for_plan(candidate)
        repair_issues: list[Any] = list(violations) + risk_report_for_repair.get("warnings", [])
        if repair_issues and model_plan_repair:
            repair_candidate_path = path / "scene_plan_v2.repair_candidate.json"
            if repair_candidate_path.exists() and not force_model_plan_repair:
                repaired = read_json(repair_candidate_path)
            else:
                repaired = repair_choreography_scenes_with_model(candidate, repair_issues, input_payload, narration, timing)
                write_json(repair_candidate_path, repaired)
            violations = validate_choreography_plan(repaired, timing, manifest)
        plan_report = validation_payload(violations)
        write_json(validation_path, plan_report)
        raise_if_invalid(violations)
        write_json(path / final_plan_name, repaired)
    else:
        repaired = _read_cached_json(path / final_plan_name, "final scene plan")
        if validation_path.exists():
            plan_report = read_json(validation_path)
        else:
            plan_report = validation_payload(validate_choreography_plan(repaired, timing, load_manifest()))
    if stop_after_step == 6:
        artifacts = ["validation/plan_validation_v2.json", final_plan_name]
        if (path / "scene_plan_v2.repair_candidate.json").exists():
            artifacts.insert(1, "scene_plan_v2.repair_candidate.json")
        return _step_summary(input_payload, path, 6, artifacts, plan_validation=plan_report["status"], scenes=len(repaired["scenes"]))

    if from_step <= 7:
        manifest_payload = build_preview_v2(path)
    else:
        manifest_payload = _read_cached_json(path / "preview_manifest_v2.json", "preview manifest")
    if stop_after_step == 7:
        return _step_summary(input_payload, path, 7, ["preview_manifest_v2.json", manifest_payload["master"]], preview=str(path / manifest_payload["master"]))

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
    cost_summary = cost_summary_for_run(path)
    if cost_summary:
        summary["cost_summary"] = cost_summary
    write_json(path / "generation_summary.json", summary)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a Template Lab MAV web preview.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--template-id", default="", help="Template id for visual identity lookup, for example football or geography")
    parser.add_argument("--topic", help="Optional override. Defaults to current_target/raw_numbers/grounded_research pipeline inputs.")
    parser.add_argument("--facts", type=Path)
    parser.add_argument("--tone", default="investigative editorial")
    parser.add_argument("--duration", type=float, default=50.0)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--use-model", action="store_true", help="Use the configured live model provider for script and choreography generation.")
    parser.add_argument("--use-gemini", action="store_true", help="Use Gemini for script and choreography generation.")
    parser.add_argument("--use-claude", action="store_true", help="Use Anthropic/Claude for script and choreography generation. Legacy alias.")
    parser.add_argument(
        "--model-provider",
        choices=("configured", "gemini", "anthropic", "zai", "moonshot"),
        default="configured",
        help="Override the prompt mapping provider for all model tasks.",
    )
    parser.add_argument(
        "--v3-scene-provider",
        choices=("configured", "gemini", "anthropic", "zai"),
        default="configured",
        help="Override only the V3 scene designer provider; use zai for GLM 5.2.",
    )
    parser.add_argument("--choreography-v2", action="store_true", help="Use the AI-only Vox-style choreography planner and build master_v2.html")
    parser.add_argument("--v3", action="store_true", help="Use the V3 generative scene engine and build master_v3.html")
    parser.add_argument("--v3-scene-id", help="Regenerate or rebuild around one V3 scene id, for example scene_02")
    parser.add_argument("--use-gemini-tts", action="store_true", help="Use Gemini TTS for voiceover audio. This is also the default audio provider.")
    parser.add_argument("--use-elevenlabs", action="store_true", help="Use live ElevenLabs timed TTS for voiceover audio.")
    parser.add_argument(
        "--audio-provider",
        choices=("auto", "gemini", "elevenlabs"),
        default="auto",
        help="Override audio generation provider. auto uses --use-elevenlabs when set, otherwise Gemini TTS.",
    )
    parser.add_argument("--model-plan-repair", action="store_true", help="After a failed v2 plan, make one extra model call to repair only the scene-plan JSON")
    parser.add_argument("--force-model-plan-repair", action="store_true", help="Refresh only scene_plan_v2.repair_candidate.json; does not force narration, audio, or the first scene-plan call")
    parser.add_argument("--claude-plan-repair", action="store_true", help="Legacy alias for --model-plan-repair")
    parser.add_argument("--force-claude-plan-repair", action="store_true", help="Legacy alias for --force-model-plan-repair")
    parser.add_argument("--confirm-paid-api", action="store_true", help="Required for any command that may call paid external APIs")
    parser.add_argument("--force-paid-api", action="store_true", help="Allow deleting paid run caches or refreshing paid API artifacts")
    parser.add_argument("--visual-qa", action="store_true", help="Enable optional subjective visual QA hook")
    parser.add_argument(
        "--from-step",
        type=int,
        default=1,
        choices=range(1, 9),
        help="Resume from step N (1=inputs, 2=script, 3=audio, 4=timing, 5=plan, 6=validate, 7=build, 8=qa)",
    )
    parser.add_argument(
        "--stop-after-step",
        type=int,
        default=8,
        choices=range(1, 9),
        help="Stop after step N for one-step-at-a-time debugging.",
    )
    return parser.parse_args()


def main() -> int:
    try:
        summary = generate_preview(parse_args())
    except Exception as exc:
        print(f"MAV generation failed: {exc}", file=sys.stderr)
        return 1
    if summary.get("status") == "stopped":
        print("MAV pipeline step completed.")
        print(f"Run: {summary['run_id']}")
        print(f"Stopped after step {summary['stopped_after_step']}: {summary['stopped_after']}")
        print(f"Run path: {summary['run_path']}")
        if summary.get("artifacts"):
            print("Artifacts:")
            for artifact in summary["artifacts"]:
                print(f"  - {artifact}")
        if summary.get("next_step"):
            print(f"Next: rerun with --from-step {summary['next_step']}")
        return 0
    print("MAV preview generated.")
    print(f"Run: {summary['run_id']}")
    print(f"Mode: {summary.get('mode', 'unknown')}")
    print(f"Audio duration: {summary['audio_duration_seconds']:.2f} seconds")
    print(f"Scenes: {summary['scenes']}")
    if "plan_validation" in summary:
        print(f"Plan validation: {summary['plan_validation']}")
    if "layout_validation" in summary:
        print(f"Layout validation: {summary['layout_validation']}")
    if "presentation_risk" in summary:
        print(f"Presentation risk: {summary['presentation_risk']}")
    if "visual_qa" in summary:
        print(f"Visual QA: {summary['visual_qa']}")
    print("Preview ready")
    print(f"Render MP4: python3 template_lab/scripts/mav_render.py --run-id {summary['run_id']}")
    print(f"Open with: python3 template_lab/scripts/mav_preview.py --run-id {summary['run_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
