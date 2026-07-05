from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SvgRegistrySafetyTest(unittest.TestCase):
    def test_forbidden_planner_keys_are_declared(self) -> None:
        text = (ROOT / "project" / "js" / "svg_validation.js").read_text(encoding="utf-8")
        for key in ["svg", "svg_markup", "path", "path_data", "raw_html", "raw_css", "javascript"]:
            self.assertIn(key, text)

    def test_renderer_does_not_accept_raw_markup(self) -> None:
        text = (ROOT / "project" / "js" / "svg_renderer.js").read_text(encoding="utf-8")
        self.assertIn("assertPlannerPayloadSafe", text)
        self.assertNotIn("eval(", text)
        self.assertNotIn("new Function", text)

    def test_hydration_preserves_planned_actor_attributes(self) -> None:
        text = (ROOT / "project" / "js" / "svg_renderer.js").read_text(encoding="utf-8")
        self.assertIn("if (host.id) node.id = host.id", text)
        self.assertIn('attr.name.startsWith("data-")', text)
        self.assertIn('attr.name.startsWith("aria-")', text)


if __name__ == "__main__":
    unittest.main()
