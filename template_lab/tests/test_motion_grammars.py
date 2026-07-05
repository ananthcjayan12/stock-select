from __future__ import annotations

import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from mav_schema import APPROVED_ACTIONS, CAMERA_SEQUENCE_INTENTS, SCENE_SHELLS, load_motion_grammars
from mav_plan import plan_choreography_scenes


class MotionGrammarRegistryTest(unittest.TestCase):
    def test_required_grammars_exist(self) -> None:
        payload = load_motion_grammars()
        grammar_ids = {item["id"] for item in payload["grammars"]}
        required = {
            "reveal_evidence",
            "compare_values",
            "count_and_break",
            "trace_system",
            "build_then_break",
            "concentrate_nodes",
            "timeline_interruption",
            "document_annotation",
            "zoom_into_detail",
            "cause_and_effect",
            "before_after",
            "question_then_reveal",
            "object_transformation",
            "network_bottleneck",
            "map_to_chart",
            "chart_to_timeline",
            "number_to_object",
            "object_to_transition",
            "collapse_to_symbol",
            "expand_from_symbol",
            "sequence_of_three",
            "headline_takeover",
        }
        self.assertTrue(required.issubset(grammar_ids))

    def test_grammars_reference_approved_contracts(self) -> None:
        for grammar in load_motion_grammars()["grammars"]:
            self.assertTrue(set(grammar["compatible_shells"]).issubset(SCENE_SHELLS))
            self.assertTrue(set(grammar["actions"]).issubset(APPROVED_ACTIONS))
            self.assertGreaterEqual(grammar["timing"]["min_actions"], 3)
            self.assertGreater(grammar["timing"]["final_action_after"], 0.45)
            self.assertTrue(grammar["camera_patterns"])
            for intent in grammar["camera_patterns"]:
                self.assertIn(intent, CAMERA_SEQUENCE_INTENTS)

    def test_choreography_v2_has_no_local_creative_fallback(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "requires an AI scene planner"):
            plan_choreography_scenes(
                {"run_id": "no-local", "topic": "test", "facts": [{"id": "f1", "text": "Fact."}]},
                {"title": "Test", "paragraphs": [{"id": "p1", "text": "A test paragraph.", "beat_label": "test"}]},
                {"audio_duration_seconds": 4.0, "paragraphs": [{"id": "p1", "start": 0.0, "end": 4.0, "duration": 4.0}]},
                use_model=False,
            )


if __name__ == "__main__":
    unittest.main()
