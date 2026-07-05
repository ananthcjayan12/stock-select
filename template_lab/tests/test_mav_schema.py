from __future__ import annotations

import unittest
import sys
from pathlib import Path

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

    def test_deterministic_narration_validates(self) -> None:
        payload = self.sample_input()
        narration = generate_narration(payload)
        self.assertEqual(validate_narration(narration, payload), [])

    def test_unknown_claim_id_fails(self) -> None:
        payload = self.sample_input()
        narration = generate_narration(payload)
        narration["paragraphs"][0]["claim_ids"] = ["missing_fact"]
        violations = validate_narration(narration, payload)
        self.assertTrue(any(v.code == "UNKNOWN_CLAIM_ID" for v in violations))


if __name__ == "__main__":
    unittest.main()
