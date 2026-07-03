from __future__ import annotations

import unittest

from scripts.lab_common import PROJECT_DIR, TEMPLATES, validate_config


class ConfigValidationTest(unittest.TestCase):
    def test_all_configs_validate(self) -> None:
        for template_id in TEMPLATES:
            with self.subTest(template_id=template_id):
                cfg = validate_config(template_id)
                self.assertEqual(cfg["id"], template_id)

    def test_assets_exist(self) -> None:
        for template_id in TEMPLATES:
            cfg = validate_config(template_id)
            for rel in cfg.get("assets", []):
                self.assertTrue((PROJECT_DIR / rel).exists(), rel)

    def test_no_remote_urls(self) -> None:
        for template_id in TEMPLATES:
            text = (PROJECT_DIR / TEMPLATES[template_id]["html"]).read_text(encoding="utf-8")
            self.assertNotIn("https://", text)
            self.assertNotIn("http://", text)
            self.assertNotIn("//cdnjs", text)


if __name__ == "__main__":
    unittest.main()
