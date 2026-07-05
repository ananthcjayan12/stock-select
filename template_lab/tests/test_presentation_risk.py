from __future__ import annotations

import tempfile
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mav_presentation_risk import presentation_risk
from mav_schema import write_json
from test_continuity import valid_choreography_plan


class PresentationRiskTest(unittest.TestCase):
    def test_static_layout_is_flagged(self) -> None:
        plan, _ = valid_choreography_plan()
        plan["scenes"][0]["actions"] = [
            {"at": 0.0, "action": "reveal", "target": "ai"},
            {"at": 0.2, "action": "reveal", "target": "server"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            run_path = Path(tmp)
            write_json(run_path / "scene_plan_v2.json", plan)
            report = presentation_risk(run_path)
        codes = {item["code"] for item in report["warnings"]}
        self.assertIn("PRESENTATION_RISK_STATIC_LAYOUT", codes)
        self.assertIn("PRESENTATION_RISK_FRONT_LOADED", codes)

    def test_valid_choreography_has_no_risk_warnings(self) -> None:
        plan, _ = valid_choreography_plan()
        with tempfile.TemporaryDirectory() as tmp:
            run_path = Path(tmp)
            write_json(run_path / "scene_plan_v2.json", plan)
            report = presentation_risk(run_path)
        self.assertEqual(report["status"], "passed")


if __name__ == "__main__":
    unittest.main()
