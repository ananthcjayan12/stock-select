from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG_ROOT = ROOT / "project" / "assets" / "editorial_svg"
MANIFEST = SVG_ROOT / "manifest.json"


class SvgManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_exactly_40_unique_ids(self) -> None:
        ids = [asset["id"] for asset in self.manifest["assets"]]
        self.assertEqual(len(ids), 40)
        self.assertEqual(len(set(ids)), 40)

    def test_files_parts_and_approved_values(self) -> None:
        variants = set(self.manifest["approved_variants"])
        palettes = set(self.manifest["approved_palettes"])
        animations = set(self.manifest["approved_animation_presets"])
        for asset in self.manifest["assets"]:
            path = SVG_ROOT / asset["file"]
            self.assertTrue(path.exists(), asset["id"])
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"<image\b|base64|(?:href|src)\s*=\s*['\"](?:https?:)?//")
            self.assertNotRegex(text, r"\.(png|jpe?g|webp)", asset["id"])
            parts = set(re.findall(r'data-part="([^"]+)"', text))
            for part in asset["parts"]:
                self.assertIn(part, parts, f"{asset['id']} missing {part}")
            self.assertTrue(set(asset["variants"]).issubset(variants))
            self.assertTrue(set(asset["palettes"]).issubset(palettes))
            self.assertTrue(set(asset["animation_presets"]).issubset(animations))


if __name__ == "__main__":
    unittest.main()
