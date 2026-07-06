from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parents[1]
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

from prompts import load as load_prompt

from mav_schema import SCENE_SHELLS
from mav_schema import TIMING_TOLERANCE_SECONDS
from mav_schema import V2_SAFE_OBJECT_SLOTS
from mav_schema import load_continuity_registry
from mav_schema import load_manifest
from mav_schema import load_motion_grammars
from mav_schema import run_dir
from mav_schema import write_json


def _choreography_scene_plan_schema() -> dict[str, Any]:
    string_array = {"type": "array", "items": {"type": "string"}}
    empty_object = {"type": "object", "additionalProperties": False, "properties": {}}
    continuity_in = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "source_role": {"type": "string"},
            "target": {"type": "string"},
            "source_object": {"type": "string"},
        },
    }
    continuity_out = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "source_object": {"type": "string"},
            "transfer_role": {"type": "string"},
            "role": {"type": "string"},
            "next_scene_target": {"type": "string"},
        },
    }
    transition_out = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "type": {"type": "string"},
            "source": {"type": "string"},
            "target": {"type": "string"},
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "version": {"type": "string", "description": "Must be exactly 2.0."},
            "planner_mode": {"type": "string", "description": "Use choreography_v2_model for newly generated plans."},
            "run_id": {"type": "string"},
            "title": {"type": "string"},
            "duration": {"type": "number"},
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "string"},
                        "start": {"type": "number"},
                        "duration": {"type": "number"},
                        "narration_ids": string_array,
                        "visual_thesis": {"type": "string"},
                        "scene_shell": {"type": "string"},
                        "layout_variant": {"type": "string"},
                        "motion_grammar": {"type": "string"},
                        "initial_state": empty_object,
                        "objects": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "id": {"type": "string"},
                                    "role": {"type": "string"},
                                    "element_id": {"type": "string"},
                                    "variant": {"type": "string"},
                                    "palette": {"type": "string"},
                                    "animation": {"type": "string"},
                                    "slot": {"type": "string", "enum": sorted(V2_SAFE_OBJECT_SLOTS)},
                                    "label": {"type": "string"},
                                },
                                "required": ["id", "role", "element_id", "variant", "palette", "animation", "slot", "label"],
                            },
                        },
                        "actions": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "at": {"type": "number"},
                                    "action": {"type": "string"},
                                    "target": {"type": "string"},
                                    "from": {"type": "string"},
                                    "to": {"type": "string"},
                                    "against": {"type": "string"},
                                    "value": {"type": "string"},
                                    "text": {"type": "string"},
                                    "role": {"type": "string"},
                                },
                                "required": ["at", "action", "target"],
                            },
                        },
                        "display_text": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "headline": {"type": "string"},
                                "support": {"type": "string"},
                                "supporting_text": {"type": "string"},
                                "kicker": {"type": "string"},
                            },
                            "required": ["headline", "support"],
                        },
                        "continuity_in": continuity_in,
                        "continuity_out": continuity_out,
                        "camera_sequence": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "from": {"type": "number"},
                                    "to": {"type": "number"},
                                    "intent": {"type": "string"},
                                    "target": {"type": "string"},
                                },
                                "required": ["from", "to", "intent"],
                            },
                        },
                        "transition_out": transition_out,
                    },
                    "required": [
                        "id",
                        "start",
                        "duration",
                        "narration_ids",
                        "visual_thesis",
                        "scene_shell",
                        "layout_variant",
                        "motion_grammar",
                        "initial_state",
                        "objects",
                        "actions",
                        "display_text",
                        "continuity_in",
                        "continuity_out",
                        "camera_sequence",
                        "transition_out",
                    ],
                },
            },
        },
        "required": ["version", "planner_mode", "run_id", "title", "duration", "scenes"],
    }


def plan_choreography_scenes(input_payload: dict[str, Any], narration: dict[str, Any], timing: dict[str, Any], *, use_model: bool = False) -> dict[str, Any]:
    manifest = load_manifest()
    if not use_model:
        raise RuntimeError("Choreography v2 requires an AI scene planner. Local code validates and renders the plan; it does not invent video choreography.")

    from mav_models import call_model_json

    run_path = run_dir(input_payload["run_id"])
    narration_with_timing = _merge_narration_timing(narration, timing)
    vox_rules = load_prompt("vox_reference_rules")

    scene_outline = call_model_json(
        task="scene_architect",
        system=load_prompt("scene_architect.system"),
        user=load_prompt(
            "scene_architect.user",
            vox_reference_rules=vox_rules,
            narration_with_timing=json.dumps(narration_with_timing, indent=2),
            audio_duration=timing["audio_duration_seconds"],
        ),
        max_tokens=4000,
    )
    if scene_outline is None:
        raise RuntimeError("Scene Architect (Phase 1) returned no output.")
    write_json(run_path / "scene_outline.json", scene_outline)

    grammars = load_motion_grammars()
    continuity = load_continuity_registry()
    grammar_summary = ", ".join(f"{item['id']} (requires: {item['required_roles']})" for item in grammars["grammars"])
    choreography = call_model_json(
        task="motion_director",
        system=load_prompt(
            "motion_director.system",
            scene_shells=", ".join(sorted(SCENE_SHELLS)),
            motion_grammars_summary=grammar_summary,
            continuity_roles=", ".join(item["id"] for item in continuity["roles"]),
        ),
        user=load_prompt(
            "motion_director.user",
            scene_outline=json.dumps(scene_outline, indent=2),
            motion_grammars_full=json.dumps(grammars, indent=2),
            continuity_registry=json.dumps(continuity, indent=2),
            narration_with_timing=json.dumps(narration_with_timing, indent=2),
        ),
        max_tokens=6000,
    )
    if choreography is None:
        raise RuntimeError("Motion Director (Phase 2) returned no output.")
    write_json(run_path / "scene_choreography.json", choreography)

    assets_for_prompt = [
        {
            "id": item["id"],
            "variants": item["variants"],
            "palettes": item["palettes"],
            "animation_presets": item["animation_presets"],
            "tags": item.get("tags", []),
        }
        for item in manifest["assets"]
    ]
    schema_summary = (
        "version, planner_mode, run_id, title, duration, scenes[]. "
        "Each scene: id, start, duration, narration_ids, visual_thesis, scene_shell, "
        "layout_variant, motion_grammar, initial_state, objects[], actions[], "
        "display_text{headline,support}, continuity_in, continuity_out, "
        "camera_sequence[], transition_out."
    )
    final_plan = call_model_json(
        task="asset_placer",
        system=load_prompt("asset_placer.system", output_schema_summary=schema_summary),
        user=load_prompt(
            "asset_placer.user",
            choreography_plan=json.dumps(choreography, indent=2),
            scene_outline=json.dumps(scene_outline, indent=2),
            narration_with_timing=json.dumps(narration_with_timing, indent=2),
            input_payload=json.dumps(input_payload, indent=2),
            assets_json=json.dumps(assets_for_prompt, indent=2),
            run_id=input_payload["run_id"],
            audio_duration=timing["audio_duration_seconds"],
        ),
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
    if final_plan is None:
        raise RuntimeError("Asset Placer (Phase 3) returned no output.")
    return final_plan


def _merge_narration_timing(narration: dict[str, Any], timing: dict[str, Any]) -> list[dict[str, Any]]:
    """Merge narration paragraphs with their timing for prompt context."""
    timing_by_id = {item["id"]: item for item in timing.get("paragraphs", [])}
    result = []
    for paragraph in narration.get("paragraphs", []):
        timed = timing_by_id.get(paragraph["id"], {})
        result.append(
            {
                "id": paragraph["id"],
                "text": paragraph["text"],
                "beat_label": paragraph.get("beat_label", ""),
                "start": timed.get("start", 0),
                "end": timed.get("end", 0),
                "duration": timed.get("duration", 0),
            }
        )
    return result


LOCALLY_FIXABLE = {
    "DUPLICATE_V2_SLOT",
    "UNSUPPORTED_V2_SLOT",
    "EDITORIAL_HEADLINE_TOO_LONG",
    "ACTION_OUT_OF_RANGE",
}


def _scene_by_id(plan: dict[str, Any], scene_id: str | None) -> dict[str, Any] | None:
    if not scene_id:
        return None
    for scene in plan.get("scenes", []):
        if scene.get("id") == scene_id:
            return scene
    return None


def _repair_scene_slots(scene: dict[str, Any]) -> None:
    used: set[str] = set()
    fallbacks = ["center", "right", "left", "bottom", "hero"]
    for obj in scene.get("objects", []):
        slot = obj.get("slot")
        if slot in V2_SAFE_OBJECT_SLOTS and slot not in used:
            used.add(slot)
            continue
        for fallback in fallbacks:
            if fallback not in used:
                obj["slot"] = fallback
                used.add(fallback)
                break


def local_repair(plan: dict[str, Any], violations: list[Any]) -> tuple[dict[str, Any], list[Any]]:
    """Fix deterministic violations without an LLM call."""
    remaining = []
    for violation in violations:
        if hasattr(violation, "code"):
            code = violation.code
            scene_id = violation.scene_id
        elif isinstance(violation, dict):
            code = violation.get("code", "")
            scene_id = violation.get("scene_id")
        else:
            code = ""
            scene_id = None
        scene = _scene_by_id(plan, scene_id)
        if code == "EDITORIAL_HEADLINE_TOO_LONG" and scene is not None:
            display_text = scene.setdefault("display_text", {})
            headline = str(display_text.get("headline", ""))
            display_text["headline"] = " ".join(headline.split()[:6])
        elif code in {"DUPLICATE_V2_SLOT", "UNSUPPORTED_V2_SLOT"} and scene is not None:
            _repair_scene_slots(scene)
        elif code == "ACTION_OUT_OF_RANGE" and scene is not None:
            start = float(scene.get("start", 0) or 0)
            duration = float(scene.get("duration", 0) or 0)
            end = start + duration
            for action in scene.get("actions", []):
                at = float(action.get("at", 0) or 0)
                if start and start - TIMING_TOLERANCE_SECONDS <= at <= end + TIMING_TOLERANCE_SECONDS:
                    action["at"] = round(max(0, min(at - start, duration)), 3)
                else:
                    action["at"] = max(0, min(at, duration))
        else:
            remaining.append(violation)
    return plan, remaining


def repair_choreography_scenes_with_model(
    candidate: dict[str, Any],
    violations: list[Any],
    input_payload: dict[str, Any],
    narration: dict[str, Any],
    timing: dict[str, Any],
) -> dict[str, Any]:
    """Ask the configured model to repair a failed v2 plan without local creative rewriting."""
    manifest = load_manifest()
    from mav_models import call_model_json

    violation_payload = [violation.to_dict() if hasattr(violation, "to_dict") else violation for violation in violations]
    assets_for_prompt = [
        {
            "id": item["id"],
            "variants": item["variants"],
            "palettes": item["palettes"],
            "animation_presets": item["animation_presets"],
        }
        for item in manifest["assets"]
    ]
    generated = call_model_json(
        task="plan_repair",
        system=load_prompt("plan_repair.system"),
        user=load_prompt(
            "plan_repair.user",
            violations=json.dumps(violation_payload, indent=2),
            candidate_plan=json.dumps(candidate, indent=2),
            input_payload=json.dumps(input_payload, indent=2),
            narration=json.dumps(narration, indent=2),
            timing=json.dumps(timing, indent=2),
            assets_json=json.dumps(assets_for_prompt, indent=2),
            motion_grammars=json.dumps(load_motion_grammars(), indent=2),
            continuity_registry=json.dumps(load_continuity_registry(), indent=2),
        ),
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
    if generated is None:
        raise RuntimeError("Plan repair returned no JSON.")
    return generated
