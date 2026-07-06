from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parents[1]
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

from prompts import load as load_prompt

from mav_schema import run_dir, validate_narration, write_json


def _raise_script_failure(run_path: Path, message: str, debug_events: list[dict[str, Any]], **extra: Any) -> None:
    payload = {"event": "script_generation_failed", "message": message, **extra}
    debug_events.append(payload)
    debug_path = run_path / "debug" / "script_generation_debug.json"
    write_json(debug_path, debug_events)
    detail = f"{message}. See {debug_path}"
    if extra:
        detail += f" Details: {json.dumps(extra, ensure_ascii=False)}"
    raise RuntimeError(detail)


def generate_narration(input_payload: dict[str, Any], *, use_model: bool = False) -> dict[str, Any]:
    if not use_model:
        raise RuntimeError("Narration generation requires --use-model, --use-gemini, or --use-claude. No local fallback script is available.")

    from mav_models import call_model_json

    run_path = run_dir(input_payload["run_id"])
    debug_events: list[dict[str, Any]] = [{"event": "script_generation_started", "use_model": True}]
    fact_lines = "\n".join(f"- {item.get('id')}: {item.get('text')}" for item in input_payload.get("facts", []))

    skeleton = call_model_json(
        task="script_structure",
        system=load_prompt("script_structure.system"),
        user=load_prompt(
            "script_structure.user",
            topic=input_payload["topic"],
            tone=input_payload.get("tone", "investigative editorial"),
            narrative_mode=input_payload.get("narrative_mode") or "sector_wave",
            target_duration=input_payload.get("target_duration_seconds", 50),
            raw_numbers=input_payload.get("raw_numbers", ""),
            grounded_research=input_payload.get("grounded_research", ""),
            fact_lines=fact_lines,
        ),
    )
    if skeleton is None:
        _raise_script_failure(run_path, "Script Structure phase returned no JSON", debug_events)

    write_json(run_path / "story_skeleton.json", skeleton)
    debug_events.append({"event": "story_skeleton_saved", "artifact": "story_skeleton.json", "beats": len(skeleton.get("beats", []))})

    narration = call_model_json(
        task="script_writing",
        system=load_prompt("script_writing.system"),
        user=load_prompt(
            "script_writing.user",
            story_skeleton=json.dumps(skeleton, indent=2),
            topic=input_payload["topic"],
            tone=input_payload.get("tone", "investigative editorial"),
            target_duration=input_payload.get("target_duration_seconds", 50),
        ),
        max_tokens=10000,
    )
    if narration is None:
        _raise_script_failure(run_path, "Script Writing phase returned no JSON", debug_events)

    write_json(run_path / "debug" / "narration_model_raw.json", narration)
    debug_events.append({"event": "script_writing_raw_saved", "artifact": "debug/narration_model_raw.json"})

    violations = validate_narration(narration, input_payload)
    if violations:
        violation_payload = [violation.to_dict() for violation in violations]
        write_json(run_path / "debug" / "script_generation_debug.json", debug_events)
        _raise_script_failure(
            run_path,
            "Script Writing validation failed",
            debug_events,
            violations=violation_payload,
            raw_output=str(run_path / "debug" / "narration_model_raw.json"),
        )

    debug_events.append({"event": "script_writing_passed_validation", "fallback": None})
    write_json(run_path / "debug" / "script_generation_debug.json", debug_events)
    return narration
