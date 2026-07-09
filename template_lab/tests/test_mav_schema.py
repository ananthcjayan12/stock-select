from __future__ import annotations

import os
from argparse import Namespace
import unittest
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from mav_schema import validate_narration, validate_run_input
from mav_script import generate_narration


class MavSchemaTest(unittest.TestCase):
    def sample_input(self) -> dict:
        return {
            "run_id": "schema-test",
            "topic": "Why AI is creating a memory-chip bottleneck",
            "tone": "investigative",
            "target_duration_seconds": 50,
            "facts": [
                {"id": "fact_01", "text": "AI servers require large amounts of advanced memory."},
                {"id": "fact_02", "text": "Advanced memory supply depends on specialized chip manufacturing capacity."},
                {"id": "fact_03", "text": "Demand can grow faster than supply."},
            ],
        }

    def test_run_input_validates(self) -> None:
        self.assertEqual(validate_run_input(self.sample_input()), [])

    def sample_narration(self) -> dict:
        paragraphs = [
            {
                "id": f"paragraph_{index:02d}",
                "beat_label": "beat",
                "text": "Memory demand is no longer a background detail because AI servers turn capacity into pricing power.",
                "claim_ids": [],
            }
            for index in range(1, 7)
        ]
        plain = " ".join(item["text"] for item in paragraphs)
        return {
            "title": "Memory Bottleneck",
            "target_duration_seconds": 50,
            "spoken_word_count": 126,
            "paragraphs": paragraphs,
            "elevenlabs_narration": plain,
        }

    def test_narration_requires_model(self) -> None:
        payload = self.sample_input()
        with self.assertRaisesRegex(RuntimeError, "requires --use-model"):
            generate_narration(payload)

    def test_unknown_claim_id_fails(self) -> None:
        payload = self.sample_input()
        narration = self.sample_narration()
        narration["paragraphs"][0]["claim_ids"] = ["missing_fact"]
        violations = validate_narration(narration, payload)
        self.assertTrue(any(v.code == "UNKNOWN_CLAIM_ID" for v in violations))

    def test_dotted_claim_id_uses_known_root(self) -> None:
        payload = self.sample_input()
        payload["facts"].append({"id": "raw_numbers", "text": "Structured numbers."})
        narration = self.sample_narration()
        narration["paragraphs"][0]["claim_ids"] = ["raw_numbers.currentPrice"]
        violations = validate_narration(narration, payload)
        self.assertFalse(any(v.code == "UNKNOWN_CLAIM_ID" for v in violations))

    def test_prompt_loading(self) -> None:
        sys.path.insert(0, str(ROOT))
        from prompts import list_prompts, load

        names = list_prompts()
        self.assertIn("script_structure.system", names)
        self.assertIn("scene_architect.system", names)
        self.assertIn("vox_reference_rules", names)
        self.assertIn("v3_scene_designer.system", names)
        self.assertIn("v3_design_system", names)

        text = load("script_structure.user", topic="TEST_TOPIC")
        self.assertIn("TEST_TOPIC", text)
        self.assertNotIn("{topic}", text)

        text = load("script_structure.user")
        self.assertIn("{topic}", text)

        motion_text = load(
            "motion_director.system",
            scene_shells="editorial_stage",
            motion_grammars_summary="cause_and_effect",
            continuity_roles="chart_line",
        )
        self.assertIn('"scenes"', motion_text)

    def test_prompt_model_mapping(self) -> None:
        from mav_models import configured_models, model_config_for_task

        models = configured_models()
        expected = {
            "script_structure": ("gemini", "gemini-3.1-flash-lite", "claude-sonnet-5", "MAV_SCRIPT_STRUCTURE_MODEL", 64000),
            "script_writing": ("gemini", "gemini-3.1-flash-lite", "claude-opus-4-8", "MAV_SCRIPT_WRITING_MODEL", 64000),
            "scene_architect": ("gemini", "gemini-3.1-flash-lite", "claude-opus-4-8", "MAV_SCENE_ARCHITECT_MODEL", 64000),
            "motion_director": ("gemini", "gemini-3.1-flash-lite", "claude-opus-4-8", "MAV_MOTION_DIRECTOR_MODEL", 64000),
            "asset_placer": ("gemini", "gemini-3.1-flash-lite", "claude-opus-4-8", "MAV_ASSET_PLACER_MODEL", 64000),
            "plan_repair": ("gemini", "gemini-3.1-flash-lite", "claude-sonnet-5", "MAV_PLAN_REPAIR_MODEL", 64000),
            "v3_scene_designer": ("zai", "glm-5.2", "claude-opus-4-8", "MAV_V3_SCENE_DESIGNER_MODEL", 64000),
        }
        for task, (provider, model, anthropic_model, env_var, max_tokens) in expected.items():
            self.assertIn(task, models)
            self.assertEqual(models[task]["provider"], provider)
            self.assertEqual(models[task]["model"], model)
            self.assertEqual(models[task]["provider_models"]["anthropic"], anthropic_model)
            self.assertEqual(models[task]["env_var"], env_var)
            self.assertEqual(models[task]["max_tokens"], max_tokens)
            self.assertTrue(models[task]["prompt_files"])
        self.assertEqual(models["v3_scene_designer"]["provider_models"]["zai"], "glm-5.2")

        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(model_config_for_task("asset_placer").provider, "gemini")
        with patch.dict("os.environ", {"MAV_MODEL_PROVIDER": "anthropic"}, clear=True):
            resolved = model_config_for_task("asset_placer")
            self.assertEqual(resolved.provider, "anthropic")
            self.assertEqual(resolved.model, "claude-opus-4-8")
        with patch.dict("os.environ", {}, clear=True):
            resolved = model_config_for_task("v3_scene_designer")
            self.assertEqual(resolved.provider, "zai")
            self.assertEqual(resolved.model, "glm-5.2")

    def test_v3_use_gemini_keeps_scene_designer_on_zai(self) -> None:
        from mav_generate import _configure_model_provider

        args = Namespace(
            model_provider="configured",
            use_gemini=True,
            use_claude=False,
            v3=True,
            v3_scene_provider="configured",
        )
        with patch.dict("os.environ", {}, clear=True):
            provider = _configure_model_provider(args)
            self.assertEqual(provider, "gemini")
            self.assertEqual(os.environ["MAV_MODEL_PROVIDER"], "gemini")
            self.assertEqual(os.environ["MAV_V3_SCENE_DESIGNER_PROVIDER"], "zai")

    def test_v3_scene_concurrency_defaults(self) -> None:
        from mav_plan_v3 import _scene_generation_concurrency

        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(_scene_generation_concurrency("zai", "glm-5.2", 6), 4)
            self.assertEqual(_scene_generation_concurrency("zai", "glm-5.2", 2), 2)
            self.assertEqual(_scene_generation_concurrency("gemini", "gemini-3.5-flash", 6), 1)
        with patch.dict("os.environ", {"MAV_V3_SCENE_CONCURRENCY": "6"}, clear=True):
            self.assertEqual(_scene_generation_concurrency("gemini", "gemini-3.5-flash", 6), 6)

    def test_local_repair_headline_truncation(self) -> None:
        plan = {"scenes": [{"id": "s1", "display_text": {"headline": "This Is A Very Long Headline That Exceeds Six Words Limit", "support": ""}}]}
        from mav_plan import local_repair
        from mav_schema import Violation

        violations = [Violation("EDITORIAL_HEADLINE_TOO_LONG", "too long", scene_id="s1")]
        repaired, remaining = local_repair(plan, violations)
        headline = repaired["scenes"][0]["display_text"]["headline"]
        self.assertLessEqual(len(headline.split()), 6)
        self.assertEqual(remaining, [])

    def test_local_repair_converts_absolute_action_times(self) -> None:
        from mav_plan import local_repair
        from mav_schema import Violation

        plan = {
            "scenes": [
                {
                    "id": "s1",
                    "start": 10.0,
                    "duration": 5.0,
                    "actions": [
                        {"at": 11.25, "action": "reveal", "target": "a"},
                        {"at": 14.5, "action": "annotate", "target": "a"},
                    ],
                }
            ]
        }
        violations = [Violation("ACTION_OUT_OF_RANGE", "absolute times", scene_id="s1")]
        repaired, remaining = local_repair(plan, violations)
        self.assertEqual([item["at"] for item in repaired["scenes"][0]["actions"]], [1.25, 4.5])
        self.assertEqual(remaining, [])


if __name__ == "__main__":
    unittest.main()
