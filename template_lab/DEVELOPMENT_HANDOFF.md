# MAV Template Lab Development Handoff

Date: 2026-07-06

This document is for the next agent taking over the stock-video MAV Template Lab work.

## Current Goal

The pipeline turns a selected stock ticker plus research into a Vox/Think School-style animated browser preview:

```text
selector.py -> harvester.py -> template_lab/scripts/mav_generate.py -> browser preview
```

The most recent priority was reducing model cost by making Gemini available for all script and scene-planning tasks. Gemini is now the default provider.

## Current Provider Setup

Default model provider:

```text
gemini
```

Default model for every MAV prompt task:

```text
gemini-3.1-flash-lite
```

Claude is still supported as a fallback provider through the same routing layer.

Main model mapping:

```text
template_lab/prompts/prompt_model_mapping.json
```

Main model router:

```text
template_lab/scripts/mav_models.py
```

Provider controls:

```bash
--use-gemini                         # force Gemini for the run
--use-model                          # use provider from prompt_model_mapping.json
--use-claude                         # legacy alias, forces Anthropic/Claude
--model-provider gemini|anthropic    # explicit provider override
MAV_MODEL_PROVIDER=gemini|anthropic  # env override for all model tasks
MAV_<TASK>_PROVIDER=anthropic        # env override for one task
MAV_<TASK>_MODEL=...                 # env model override for one task
```

Required keys:

```bash
GEMINI_API_KEY=...
ANTHROPIC_API_KEY=...      # only needed for Claude fallback
GEMINI_TTS_MODEL=gemini-3.1-flash-tts-preview
GEMINI_TTS_VOICE=Kore
MAV_WHISPER_MODEL=base.en  # local Whisper model for Gemini TTS timing
ELEVENLABS_API_KEY=...     # only needed with --use-elevenlabs
ELEVENLABS_VOICE_ID=...
```

## Important Files

### Pre-pipeline stock selection

```text
selector.py
harvester.py
channel_history.db
current_target.txt
raw_numbers.json
grounded_research.txt
```

`selector.py` writes the chosen ticker to `current_target.txt`.

It does not automatically insert selected tickers into `channel_history.db`; the DB is a cooldown/published-history table. Mark a ticker manually after approving or publishing the video.

`harvester.py` no longer uses yfinance. It was changed because yfinance/pandas caused a native macOS `SIGBUS` bus error. It now uses plain HTTP JSON sources:

- Yahoo chart JSON for price and 52-week data
- Nasdaq quote/financials JSON for fundamentals
- Gemini grounding for catalyst research

### MAV generation

```text
template_lab/scripts/mav_generate.py
template_lab/scripts/mav_script.py
template_lab/scripts/mav_plan.py
template_lab/scripts/mav_models.py
template_lab/scripts/mav_schema.py
template_lab/scripts/mav_audio.py
template_lab/scripts/mav_timing.py
template_lab/scripts/mav_build_preview.py
```

`mav_generate.py` has the stage runner and resume logic.

`mav_models.py` is the only place that should know how to call Anthropic or Gemini. Keep new model/provider work inside that router where possible.

`mav_script.py` and `mav_plan.py` now call `call_model_json()` instead of provider-specific APIs.

`mav_audio.py` now resolves audio through one provider-neutral layer:

```text
gemini -> Gemini TTS WAV sidecar plus MP3 preview audio
elevenlabs -> ElevenLabs timed TTS plus character alignment
```

`mav_timing.py` uses character alignment when present. For Gemini TTS, it runs local OpenAI Whisper with word timestamps, writes paragraph timing to `audio_timing.json`, and writes word-by-word timing to `audio_word_timestamps.json`; there is no silent/word-count timing path.

### Prompt files

```text
template_lab/prompts/
template_lab/prompts/PROMPT_MAPPING.md
template_lab/prompts/PROMPT_MODEL_MAPPING.md
template_lab/prompts/PROMPT_REGISTRY.md
```

The prompts are plain `.txt` files. Prompt-to-model routing is JSON-driven.

### Preview work

```text
template_lab/scripts/mav_build_preview.py
template_lab/project/js/svg_renderer.js
template_lab/project/assets/editorial_svg/
```

Recent preview fixes included:

- planned SVG object hydration
- reset/replay state so objects do not remain visible before their scene
- cue syncing actions to ElevenLabs alignment when available
- disabling the automatic middle axis unless explicitly requested
- support for draw connections and action labels from generated scene plans

## End-To-End Command

Gemini plus Gemini TTS:

```bash
RUN_ID=memory-chip-live-001

python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --use-gemini \
  --use-gemini-tts \
  --confirm-paid-api \
  --model-plan-repair
```

Preview:

```bash
python3 template_lab/scripts/mav_preview.py --run-id "$RUN_ID" --port 8766
```

## Stage Commands

The detailed stage-by-stage commands are in:

```text
template_lab/END_TO_END_README.md
```

Look for:

```text
## 8. Run Each Stage Separately
```

Step map:

```text
Pre-stage A = selector.py
Pre-stage B = harvester.py
1 = inputs
2 = script
3 = audio: Gemini TTS by default, or --use-elevenlabs
4 = timing: local Whisper paragraph timing plus audio_word_timestamps.json
5 = scene plan
6 = validate/repair
7 = build preview
8 = QA
```

Resume rule: keep the same `RUN_ID`, then rerun with `--from-step N`. Do not use `--clean` when resuming from step 2 or later.

## Tests And Verification

Last verified locally:

```bash
.venv/bin/python -m py_compile \
  template_lab/scripts/mav_models.py \
  template_lab/scripts/mav_generate.py \
  template_lab/scripts/mav_script.py \
  template_lab/scripts/mav_plan.py \
  template_lab/scripts/mav_audio.py \
  template_lab/scripts/mav_timing.py

.venv/bin/python -m unittest discover template_lab/tests -v
```

Result:

```text
29 tests passed
```

`pytest` was not installed in the venv during verification, so use `unittest` unless the environment changes.

A smoke test with `--use-gemini --stop-after-step 2` completed successfully using the existing Gemini key. The temporary run folder was removed afterward.

## Known Caveats

- Paid calls require `--confirm-paid-api`.
- Gemini is default, but old `.env` task model overrides can cause provider/model mismatches. The router now raises a clear error if, for example, a Claude model is selected while provider is Gemini.
- `channel_history.db` is not automatically updated when a stock is selected. Insert or delete cooldown rows manually with `sqlite3`.
- `scene_plan_v2.repair_candidate.json` is cached. Use `--force-model-plan-repair` for a fresh repair call.
- Existing run artifacts may use older `planner_mode` values such as `choreography_v2_claude`; newly generated plans should use `choreography_v2_model`.
- Gemini TTS does not write `audio_alignment.json`; paragraph timing and word-by-word cue timing are generated from local OpenAI Whisper.
- Gemini TTS requires `ffmpeg` because the preview still expects `voiceover.mp3`; the source WAV is saved as `voiceover.wav`.
- Full Gemini step 5 quality and cost should be observed over several real topics before deciding whether any single task should stay on Claude.

## Suggested Next Work

- Run a full one-minute production pass with Gemini and record actual rupee cost.
- Add provider/model metadata to `generation_summary.json` for easier cost attribution.
- Add audio provider metadata to `generation_summary.json` for TTS cost attribution.
- Add a small CLI helper for `channel_history.db` add/remove/list actions.
- Consider a per-task mixed mode if Gemini is good for script but weak for one scene-planning phase.
- Add a regression fixture for a real Gemini-generated `scene_plan_v2.candidate.json`.
