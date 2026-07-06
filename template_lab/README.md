# Template Lab

Isolated MAV v2 preview lab for fixed-SVG editorial videos. It is not connected to production Modules 1-3.

## Start Here

- End-to-end run instructions: `END_TO_END_README.md`
- Prompt editing map: `prompts/PROMPT_MAPPING.md`
- Prompt model map: `prompts/PROMPT_MODEL_MAPPING.md`

## What Remains

- Claude-planned MAV v2 scene plans: `scene_plan_v2.json`
- Interactive web previews: `compositions/master_v2.html`
- Fixed local SVG library: `project/assets/editorial_svg/`
- Renderer/runtime files under `project/css/`, `project/js/`, and `project/vendor/`
- Motion grammar and continuity registries
- Local validators and tests

The old standalone procedural gallery, golden reel renders, HyperFrames render scripts, generated run folders, and contact-sheet artifacts were removed. See `CLEANUP_SCAN.md`.

## Paid API Rule

Do not run Claude, ElevenLabs, Gemini, or any other paid/external API path unless the user explicitly confirms that exact run.

The generator enforces this with `--confirm-paid-api`. Existing cached runs should be repaired, rebuilt, or inspected locally instead of rerunning paid steps.

## Prompt System

All LLM prompts live in `prompts/`. Edit `.txt` files to change prompt behavior
without modifying Python code. See `prompts/PROMPT_REGISTRY.md` for the full map.

```bash
PYTHONPATH=template_lab python3 -c "from prompts import list_prompts; print(list_prompts())"
```

## Generate A Live MAV V2 Preview

From the repo root:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id memory-chip-live-003 \
  --choreography-v2 \
  --use-claude \
  --use-elevenlabs \
  --confirm-paid-api \
  --claude-plan-repair
```

This reads the same root pipeline inputs as `writer.py` / `voiceover.py`:

- `current_target.txt`
- `raw_numbers.json`
- `grounded_research.txt`

The output is:

```text
template_lab/runs/<run-id>/
  narration.json
  voiceover.mp3
  audio_alignment.json
  audio_timing.json
  scene_plan_v2.candidate.json
  scene_plan_v2.json
  preview_manifest_v2.json
  compositions/master_v2.html
  validation/
```

## Preview

```bash
python3 template_lab/scripts/serve_lab.py --port 8766
```

Open:

```text
http://127.0.0.1:8766/runs/<run-id>/compositions/master_v2.html
```

## Local-Only Rebuild/QA

These commands do not call paid APIs:

```bash
python3 template_lab/scripts/mav_build_preview.py --run-id <run-id> --v2
python3 template_lab/scripts/mav_layout_qa.py --run-id <run-id>
python3 -m unittest discover -s template_lab/tests
```

## Isolation

This folder is additive. It does not import or modify:

- `module_1_assets.py`
- `module_2_render.py`
- `module_3_timeline.py`
