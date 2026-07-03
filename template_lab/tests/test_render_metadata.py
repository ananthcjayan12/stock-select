from __future__ import annotations

import os
import unittest
from pathlib import Path

from scripts.lab_common import PROFILES, RENDERS_DIR, TEMPLATES, validate_config, verify_media


class RenderMetadataTest(unittest.TestCase):
    def test_profile_settings(self) -> None:
        self.assertEqual((PROFILES["draft"]["width"], PROFILES["draft"]["height"], PROFILES["draft"]["fps"]), (1280, 720, 15))
        self.assertEqual((PROFILES["final"]["width"], PROFILES["final"]["height"], PROFILES["final"]["fps"]), (1920, 1080, 30))

    @unittest.skipUnless(os.getenv("TEMPLATE_LAB_RENDER_TESTS") == "1", "set TEMPLATE_LAB_RENDER_TESTS=1 after rendering")
    def test_existing_render_metadata(self) -> None:
        profile = PROFILES["draft"]
        for template_id in TEMPLATES:
            cfg = validate_config(template_id)
            path = RENDERS_DIR / "draft" / f"{template_id}.mp4"
            verify_media(path, width=profile["width"], height=profile["height"], fps=profile["fps"], duration=float(cfg["duration"]))


if __name__ == "__main__":
    unittest.main()
