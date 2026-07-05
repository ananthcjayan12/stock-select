from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mav_schema import read_json, write_json


ENTRANCE_ACTIONS = {"reveal", "mask_reveal", "paper_remove"}
RELATIONAL_ACTIONS = {
    "annotate",
    "collapse",
    "compare_values",
    "count_to",
    "draw_connection",
    "highlight",
    "interrupt",
    "stamp",
    "trace_path",
    "transform_role",
    "underline",
}


def presentation_risk_for_plan(plan: dict[str, Any]) -> dict[str, Any]:
    warnings: list[dict[str, Any]] = []
    scenes = plan.get("scenes", [])
    no_continuity_run = 0
    slow_push_run = 0
    prior_shell = ""
    prior_grammar = ""
    for index, scene in enumerate(scenes):
        scene_id = scene.get("id")
        duration = float(scene.get("duration", 0) or 0)
        actions = scene.get("actions", [])
        non_entrances = [item for item in actions if item.get("action") not in ENTRANCE_ACTIONS]
        if len(non_entrances) < 2:
            warnings.append({"code": "PRESENTATION_RISK_STATIC_LAYOUT", "scene_id": scene_id, "message": "Scene has fewer than two meaningful state changes"})
        if actions and all(float(item.get("at", 0) or 0) <= duration * 0.2 for item in actions):
            warnings.append({"code": "PRESENTATION_RISK_FRONT_LOADED", "scene_id": scene_id, "message": "All scene actions happen in the first 20 percent"})
        last_meaningful = max([float(item.get("at", 0) or 0) for item in non_entrances] or [0.0])
        if duration >= 3.0 and last_meaningful < duration * 0.6:
            warnings.append({"code": "PRESENTATION_RISK_NO_INTERNAL_PAYOFF", "scene_id": scene_id, "message": "Final 40 percent has no meaningful visual development"})
        labels = [obj for obj in scene.get("objects", []) if str(obj.get("label", "")).strip()]
        if len(labels) >= 3 and not any(item.get("action") in RELATIONAL_ACTIONS for item in actions):
            warnings.append({"code": "PRESENTATION_RISK_THREE_LABELED_CARDS", "scene_id": scene_id, "message": "Three labeled objects remain static"})
        cameras = scene.get("camera_sequence", [])
        if not cameras or all(item.get("intent") in {"locked", "slow_push"} for item in cameras):
            warnings.append({"code": "PRESENTATION_RISK_GENERIC_CAMERA", "scene_id": scene_id, "message": "Camera behavior is generic"})
        if all(item.get("action") in ENTRANCE_ACTIONS for item in actions):
            warnings.append({"code": "PRESENTATION_RISK_ONLY_ENTRANCES", "scene_id": scene_id, "message": "Every action is an entrance"})
        if scene.get("layout_variant") == "three_card_compare":
            warnings.append({"code": "PRESENTATION_RISK_THREE_CARD_LAYOUT", "scene_id": scene_id, "message": "Three-card layout used"})
        shell = scene.get("scene_shell")
        grammar = scene.get("motion_grammar")
        if index and shell == prior_shell and grammar == prior_grammar:
            warnings.append({"code": "PRESENTATION_RISK_REPEATED_GRAMMAR", "scene_id": scene_id, "message": "Adjacent scenes repeat shell and grammar"})
        prior_shell = shell
        prior_grammar = grammar
        if not scene.get("continuity_in") and index > 0:
            no_continuity_run += 1
        else:
            no_continuity_run = 0
        if no_continuity_run >= 3:
            warnings.append({"code": "PRESENTATION_RISK_FULL_SCENE_RESET", "scene_id": scene_id, "message": "No continuity object across three consecutive boundaries"})
        if any(item.get("intent") == "slow_push" for item in cameras):
            slow_push_run += 1
        else:
            slow_push_run = 0
        if slow_push_run > 2:
            warnings.append({"code": "PRESENTATION_RISK_GENERIC_CAMERA", "scene_id": scene_id, "message": "More than two consecutive slow pushes"})
    report = {
        "status": "passed" if not warnings else "failed",
        "warnings": warnings,
        "checks": [
            "meaningful_state_changes",
            "front_loaded_actions",
            "final_40_percent_payoff",
            "three_labeled_static_objects",
            "camera_variety",
            "continuity_runs",
            "adjacent_shell_grammar_repetition",
        ],
    }
    return report


def presentation_risk(run_path: Path, *, plan_name: str = "scene_plan_v2.json") -> dict[str, Any]:
    plan = read_json(run_path / plan_name)
    report = presentation_risk_for_plan(plan)
    write_json(run_path / "validation" / "presentation_risk.json", report)
    return report


def main() -> None:
    from mav_schema import run_dir

    parser = argparse.ArgumentParser(description="Run local presentation-risk checks. No APIs are called.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--plan-name", default="scene_plan_v2.json")
    args = parser.parse_args()
    report = presentation_risk(run_dir(args.run_id), plan_name=args.plan_name)
    print(f"Presentation risk: {report['status']}")
    if report["warnings"]:
        print(report["warnings"])


if __name__ == "__main__":
    main()
