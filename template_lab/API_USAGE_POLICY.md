# API Usage Policy

Paid or external API calls require explicit user confirmation before every run.

This includes:

- Anthropic / Claude
- ElevenLabs
- Gemini
- Any other paid model, TTS, search, media, or hosted generation API

For MAV, use local-only rebuild/QA after a live artifact exists:

```bash
python3 scripts/mav_build_preview.py --run-id <run_id> --v2
python3 scripts/mav_layout_qa.py --run-id <run_id>
```

Never rerun the whole paid pipeline to fix layout, collision, text-fit, or preview issues. Fix those with local JSON edits, preview rebuilds, and QA commands.

The live MAV command must include `--confirm-paid-api`. Existing paid run caches must not be deleted unless the user explicitly asks and the command includes `--force-paid-api`.
