from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from mav_build_preview import _audio_src_for_run as audio_src_for_v2_run
from mav_build_preview import _sync_action_times_to_audio
from mav_build_preview_v3 import _audio_src_for_run as audio_src_for_v3_run
from mav_build_preview_v3 import _scene_section as v3_scene_section


class MavBuildPreviewTest(unittest.TestCase):
    def test_audio_source_is_relative_to_composition(self) -> None:
        run_path = ROOT / "runs" / "audio-path-test"

        self.assertEqual(audio_src_for_v2_run(run_path), "../voiceover.mp3")
        self.assertEqual(audio_src_for_v3_run(run_path), "../voiceover.mp3")

    def test_v3_scene_section_injects_content_inside_shell_wrapper(self) -> None:
        html = v3_scene_section(
            {
                "id": "scene_01",
                "start": 0,
                "duration": 4,
                "scene_html": '<div id="b01_card">Text</div><style>#b01_card{color:var(--ink);}</style>',
            }
        )

        self.assertIn('<div class="camera">', html)
        self.assertIn('<div class="v3-scene-content">', html)
        self.assertLess(html.index('<div class="camera">'), html.index('<div class="v3-scene-content">'))
        self.assertLess(html.index('<div class="v3-scene-content">'), html.index('id="b01_card"'))

    def test_sync_action_times_waits_for_spoken_cue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_path = Path(tmp)
            spoken = "Intro words. Cantor target lands now."
            (run_path / "audio_alignment.json").write_text(
                json.dumps(
                    {
                        "normalized_alignment": {
                            "characters": list(spoken),
                            "character_start_times_seconds": [index * 0.1 for index in range(len(spoken))],
                            "character_end_times_seconds": [(index + 1) * 0.1 for index in range(len(spoken))],
                        }
                    }
                ),
                encoding="utf-8",
            )
            narration = {
                "paragraphs": [
                    {
                        "id": "paragraph_01",
                        "text": spoken,
                    }
                ]
            }
            plan = {
                "version": "2.0",
                "run_id": "sync-test",
                "title": "Sync Test",
                "duration": 5,
                "scenes": [
                    {
                        "id": "scene_01",
                        "start": 0,
                        "duration": 5,
                        "narration_ids": ["paragraph_01"],
                        "objects": [{"id": "cantor_card", "label": "Cantor target", "role": "first"}],
                        "actions": [{"at": 0.2, "action": "reveal", "target": "cantor_card"}],
                    }
                ],
            }

            synced = _sync_action_times_to_audio(plan, narration, run_path)

        self.assertGreaterEqual(synced["scenes"][0]["actions"][0]["at"], 1.2)

    def test_sync_action_times_uses_whisper_word_timestamps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_path = Path(tmp)
            (run_path / "audio_word_timestamps.json").write_text(
                json.dumps(
                    {
                        "source": "openai_whisper_word_timestamps",
                        "words": [
                            {"index": 0, "paragraph_id": "paragraph_01", "word": "intro", "start": 0.0, "end": 0.2},
                            {"index": 1, "paragraph_id": "paragraph_01", "word": "words", "start": 0.2, "end": 0.4},
                            {"index": 2, "paragraph_id": "paragraph_01", "word": "cantor", "start": 1.25, "end": 1.5},
                            {"index": 3, "paragraph_id": "paragraph_01", "word": "target", "start": 1.5, "end": 1.8},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            narration = {"paragraphs": [{"id": "paragraph_01", "text": "Intro words. Cantor target lands now."}]}
            plan = {
                "version": "2.0",
                "run_id": "sync-test",
                "title": "Sync Test",
                "duration": 5,
                "scenes": [
                    {
                        "id": "scene_01",
                        "start": 0,
                        "duration": 5,
                        "narration_ids": ["paragraph_01"],
                        "objects": [{"id": "cantor_card", "label": "Cantor target", "role": "first"}],
                        "actions": [{"at": 0.2, "action": "reveal", "target": "cantor_card"}],
                    }
                ],
            }

            synced = _sync_action_times_to_audio(plan, narration, run_path)

        self.assertGreaterEqual(synced["scenes"][0]["actions"][0]["at"], 1.25)


if __name__ == "__main__":
    unittest.main()
