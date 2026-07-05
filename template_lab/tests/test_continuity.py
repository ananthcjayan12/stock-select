from __future__ import annotations

import copy
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from mav_schema import load_continuity_registry, load_manifest, validate_choreography_plan


def _obj(actor_id: str, asset_id: str, role: str, slot: str, label: str) -> dict:
    asset = next(item for item in load_manifest()["assets"] if item["id"] == asset_id)
    return {
        "id": actor_id,
        "role": role,
        "element_id": asset_id,
        "variant": asset["variants"][0],
        "palette": asset["palettes"][0],
        "animation": asset["animation_presets"][0],
        "slot": slot,
        "label": label,
    }


def valid_choreography_plan() -> tuple[dict, dict]:
    timing = {
        "audio_duration_seconds": 12.0,
        "paragraphs": [
            {"id": "p1", "start": 0.0, "end": 4.0, "duration": 4.0},
            {"id": "p2", "start": 4.0, "end": 8.0, "duration": 4.0},
            {"id": "p3", "start": 8.0, "end": 12.0, "duration": 4.0},
        ],
    }
    scenes = [
        {
            "id": "scene_001",
            "start": 0.0,
            "duration": 4.0,
            "narration_ids": ["p1"],
            "visual_thesis": "AI demand flows into memory capacity.",
            "scene_shell": "cause_effect_stage",
            "layout_variant": "flow_axis",
            "motion_grammar": "cause_and_effect",
            "initial_state": {},
            "display_text": {"headline": "AI PULLS MEMORY"},
            "objects": [
                _obj("ai", "technology.ai_brain", "cause", "left", "AI"),
                _obj("server", "technology.server_rack", "effect", "right", "memory"),
            ],
            "actions": [
                {"at": 0.0, "action": "reveal", "target": "ai"},
                {"at": 1.0, "action": "draw_connection", "from": "ai", "to": "server"},
                {"at": 2.6, "action": "highlight", "target": "server", "text": "capacity"},
            ],
            "continuity_in": {},
            "continuity_out": {"source_object": "server", "transfer_role": "connection_line", "next_scene_target": "document"},
            "camera_sequence": [{"from": 0.0, "to": 4.0, "intent": "follow_target", "target": "server"}],
            "transition_out": {"type": "connection_to_axis"},
        },
        {
            "id": "scene_002",
            "start": 4.0,
            "duration": 4.0,
            "narration_ids": ["p2"],
            "visual_thesis": "A legal document interrupts the market story.",
            "scene_shell": "document_stage",
            "layout_variant": "annotation",
            "motion_grammar": "document_annotation",
            "initial_state": {},
            "display_text": {"headline": "THE LAWSUIT"},
            "objects": [
                _obj("doc", "legal.document", "document", "center", "complaint"),
                _obj("gavel", "legal.gavel", "stamp", "right", "risk"),
            ],
            "actions": [
                {"at": 0.0, "action": "reveal", "target": "doc"},
                {"at": 1.1, "action": "underline", "target": "doc", "text": "coordination"},
                {"at": 2.7, "action": "stamp", "target": "gavel", "text": "risk"},
            ],
            "continuity_in": {"source_role": "connection_line", "target": "doc"},
            "continuity_out": {"source_object": "gavel", "transfer_role": "warning_stamp", "next_scene_target": "question"},
            "camera_sequence": [{"from": 0.0, "to": 4.0, "intent": "zoom_into_detail", "target": "doc"}],
            "transition_out": {"type": "paper_wipe"},
        },
        {
            "id": "scene_003",
            "start": 8.0,
            "duration": 4.0,
            "narration_ids": ["p3"],
            "visual_thesis": "The warning mark becomes the unresolved question.",
            "scene_shell": "editorial_stage",
            "layout_variant": "question",
            "motion_grammar": "object_transformation",
            "initial_state": {},
            "display_text": {"headline": "WHAT CHANGES NEXT"},
            "objects": [
                _obj("line", "finance.line_chart", "source", "left", "signal"),
                _obj("chart", "finance.bar_chart", "result", "right", "result"),
            ],
            "actions": [
                {"at": 0.0, "action": "reveal", "target": "line"},
                {"at": 1.0, "action": "transform_role", "target": "line", "to_role": "chart_line"},
                {"at": 2.8, "action": "highlight", "target": "chart", "text": "?"},
            ],
            "continuity_in": {"source_role": "warning_stamp", "target": "line"},
            "continuity_out": {},
            "camera_sequence": [{"from": 0.0, "to": 4.0, "intent": "push_to_transition", "target": "chart"}],
            "transition_out": {"type": "none"},
        },
    ]
    return {"version": "2.0", "planner_mode": "choreography_v2", "run_id": "test", "title": "Test", "duration": 12.0, "scenes": scenes}, timing


class ContinuityValidationTest(unittest.TestCase):
    def test_continuity_registry_has_roles(self) -> None:
        roles = {item["id"] for item in load_continuity_registry()["roles"]}
        self.assertIn("connection_line", roles)
        self.assertIn("warning_stamp", roles)

    def test_valid_choreography_passes(self) -> None:
        plan, timing = valid_choreography_plan()
        self.assertEqual(validate_choreography_plan(plan, timing, load_manifest()), [])

    def test_missing_continuity_fails(self) -> None:
        plan, timing = valid_choreography_plan()
        broken = copy.deepcopy(plan)
        for scene in broken["scenes"]:
            scene["continuity_out"] = {}
        violations = validate_choreography_plan(broken, timing, load_manifest())
        self.assertTrue(any(item.code == "INSUFFICIENT_CONTINUITY" for item in violations))

    def test_string_continuity_fails_without_crashing(self) -> None:
        plan, timing = valid_choreography_plan()
        broken = copy.deepcopy(plan)
        broken["scenes"][0]["continuity_in"] = "none"
        broken["scenes"][0]["continuity_out"] = "chip"
        violations = validate_choreography_plan(broken, timing, load_manifest())
        self.assertTrue(any(item.code == "CONTINUITY_IN_TYPE" for item in violations))
        self.assertTrue(any(item.code == "CONTINUITY_OUT_TYPE" for item in violations))


if __name__ == "__main__":
    unittest.main()
