# Template Lab End-to-End Runbook

This file explains how to run the MAV Template Lab pipeline from raw inputs to a browser preview.

For agent-to-agent development transfer, see:

```text
template_lab/DEVELOPMENT_HANDOFF.md
```

Run all commands from the repo root:

```bash
cd /Users/ananthu/Desktop/new_repos/stock-select
```

## 1. Prepare Inputs

The generator reads these files from the repo root by default:

```text
current_target.txt       # ticker or current target name
raw_numbers.json         # structured finance/fundamentals JSON
grounded_research.txt    # research/catalyst text
```

`grounded_research.txt` can end with `Bullish` or `Bearish`; that final line is used as a hint for narrative mode. If no clear hint exists, the code classifies the research into a mode such as `sector_wave`, `bull_breakout`, `bear_pressure`, or `turnaround`.

You can override the topic with `--topic`, or pass a custom facts file with `--facts path/to/facts.json`.

### Selector, Harvester, And Cooldown DB

Run the stock selector first when you want the system to pick a ticker from social attention:

```bash
.venv/bin/python selector.py
```

`selector.py` writes only the chosen ticker to:

```text
current_target.txt
```

It does not automatically insert the selected ticker into `channel_history.db`. That is intentional: the DB is a cooldown/published-history list, so a failed or rejected run should not block the ticker.

After `current_target.txt` exists, run the harvester:

```bash
.venv/bin/python harvester.py
```

`harvester.py` reads `current_target.txt`, writes `raw_numbers.json`, then calls Gemini grounding and writes `grounded_research.txt`. It needs `GEMINI_API_KEY` in `.env`.

If you previously saw:

```text
zsh: bus error  python harvester.py
```

that was a native crash inside the old yfinance/pandas fundamentals path. The harvester now uses plain HTTP JSON endpoints instead of `yf.Ticker(...).get_info()`.

View the cooldown DB:

```bash
sqlite3 channel_history.db \
  "SELECT ticker, published_date, narrative_mode FROM video_history ORDER BY published_date DESC;"
```

Mark a ticker as used/published after you approve or publish the video:

```bash
sqlite3 channel_history.db \
  "INSERT OR REPLACE INTO video_history (ticker, published_date, narrative_mode) VALUES ('WEN', date('now'), 'manual');"
```

Use an explicit date or mode when needed:

```bash
sqlite3 channel_history.db \
  "INSERT OR REPLACE INTO video_history (ticker, published_date, narrative_mode) VALUES ('WEN', '2026-07-06', 'sector_wave');"
```

Remove one ticker from the cooldown DB:

```bash
sqlite3 channel_history.db \
  "DELETE FROM video_history WHERE ticker = 'WEN';"
```

Clear the whole cooldown DB only when you intentionally want every ticker eligible again:

```bash
sqlite3 channel_history.db "DELETE FROM video_history;"
```

## 2. Configure APIs

Live full generation needs paid/external APIs:

- Gemini for narration and scene planning
- Gemini TTS for voiceover audio
- local OpenAI Whisper for paragraph timing

Put keys in `.env` at the repo root or inside `template_lab/.env`.

Common variables:

```bash
GEMINI_API_KEY=...
GEMINI_TTS_MODEL=gemini-3.1-flash-tts-preview
GEMINI_TTS_VOICE=Kore
MAV_WHISPER_MODEL=base.en
```

The pipeline refuses paid paths unless `--confirm-paid-api` is present.
Gemini TTS timing is derived by local OpenAI Whisper speech-to-text, so no Whisper API key is needed. `openai-whisper` must be installed in the venv.

Gemini is the default low-cost provider for all script and scene-planning tasks. Claude/Anthropic remains available as an advanced fallback. To force Claude for a run, set `ANTHROPIC_API_KEY`, then add either `--model-provider anthropic` or set:

```bash
MAV_MODEL_PROVIDER=anthropic
```

## 3. Run A Full Live Generation

Use a fresh run id:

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

Gemini TTS is also the default audio provider, so `--use-gemini-tts` is optional. Keep it in commands when you want the provider choice to be obvious:

```bash
RUN_ID=memory-chip-live-002

python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

## 4. Generated Artifacts

Outputs are written to:

```text
template_lab/runs/<run-id>/
```

Important files:

```text
input.json                         # normalized run input
story_skeleton.json                # script phase 1 output
narration.json                     # final narration JSON
narration.txt                      # plain paragraph text
voiceover.mp3                      # live audio used by the preview
voiceover.wav                      # Gemini TTS source WAV sidecar, if generated
audio_generation.json              # audio report/cache info
audio_timing.json                  # paragraph timing from local Whisper
audio_word_timestamps.json         # word-by-word Whisper timing used for action sync
scene_outline.json                 # scene planning phase 1 output
scene_choreography.json            # scene planning phase 2 output
scene_plan_v2.candidate.json       # scene planning phase 3 candidate
scene_plan_v2.repair_candidate.json # optional model repair output
scene_plan_v2.json                 # validated final plan
preview_manifest_v2.json           # preview build manifest
compositions/master_v2.html        # browser preview
validation/                        # plan/layout/risk/visual QA reports
generation_summary.json            # final summary
```

## 5. Preview In Browser

The run-specific preview helper prints the exact URL and starts a local server:

```bash
python3 template_lab/scripts/mav_preview.py --run-id "$RUN_ID" --port 8766
```

Open the printed URL. It will look like:

```text
http://127.0.0.1:8766/runs/<run-id>/compositions/master_v2.html
```

You can also serve the whole lab:

```bash
python3 template_lab/scripts/serve_lab.py --port 8766
```

## 6. Resume From A Step

`mav_generate.py` supports `--from-step`:

```text
1 = inputs
2 = script
3 = audio
4 = timing
5 = plan
6 = validate/repair
7 = build
8 = QA only
```

Examples:

Re-run scene planning from cached script/audio/timing:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

Re-run validation and local build from existing JSON without paid APIs:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 6
```

Rebuild HTML from an existing validated `scene_plan_v2.json`:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 7
```

Run QA only from existing preview artifacts:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 8
```

Do not use `--clean` with `--from-step > 1`; resume mode needs cached artifacts.

## 7. Restart After Failures

When a run fails, keep the same `RUN_ID` and restart from the failed step. The command will continue through later steps unless you also add `--stop-after-step`.

The error usually names the internal task or script that failed. Use this map:

| Step | What It Does | Main Scripts | Common Failed Task | Restart From |
|---|---|---|---|---|
| 1 | Read `current_target.txt`, `raw_numbers.json`, `grounded_research.txt` and write `input.json` | `mav_generate.py`, `mav_inputs.py`, `mav_schema.py` | input validation | `--from-step 1` or new `RUN_ID` |
| 2 | Generate story skeleton and narration | `mav_script.py`, `mav_models.py`, prompts in `template_lab/prompts/` | `script_structure`, `script_writing` | `--from-step 2` |
| 3 | Generate voiceover audio | `mav_audio.py` | Gemini TTS / audio cache | `--from-step 3` |
| 4 | Derive paragraph timing | `mav_timing.py` | Whisper transcription / timing validation | `--from-step 4` |
| 5 | Generate scene outline, choreography, and asset plan | `mav_plan.py`, `mav_models.py`, prompts in `template_lab/prompts/` | `scene_architect`, `motion_director`, `asset_placer` | `--from-step 5` |
| 6 | Validate and repair the scene plan | `mav_schema.py`, `mav_plan.py`, `mav_presentation_risk.py` | plan validation, `plan_repair` | `--from-step 6` |
| 7 | Build browser preview HTML | `mav_build_preview.py` | preview build | `--from-step 7` |
| 8 | Run layout/risk/visual QA | `mav_layout_qa.py`, `mav_presentation_risk.py`, `mav_visual_qa.py` | QA report failure | `--from-step 8` |

Example: if the pipeline fails with:

```text
Gemini motion_director call stopped with max_tokens
```

that is a step 5 scene-planning failure. Resume from cached script/audio/timing like this:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

If the pipeline fails with:

```text
Gemini script_writing call stopped with max_tokens
```

that is a step 2 script failure. Resume from step 2:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 2 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

If `narration.json` already exists and you intentionally want to refresh it with another paid call, add `--force-paid-api`.

For audio failures, rerun step 3:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 3 \
  --use-gemini \
  --use-gemini-tts \
  --confirm-paid-api \
  --model-plan-repair
```

If the existing audio cache is bad and must be regenerated, remove only the audio artifacts first:

```bash
rm -rf template_lab/runs/$RUN_ID/audio_chunks \
       template_lab/runs/$RUN_ID/voiceover.mp3 \
       template_lab/runs/$RUN_ID/voiceover.wav \
       template_lab/runs/$RUN_ID/audio_generation.json \
       template_lab/runs/$RUN_ID/audio_timing.json \
       template_lab/runs/$RUN_ID/audio_word_timestamps.json
```

Then rerun from step 3.

For validation/repair failures, rerun step 6:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 6 \
  --model-plan-repair \
  --confirm-paid-api
```

If `scene_plan_v2.repair_candidate.json` already exists and you want a fresh model repair attempt, add `--force-model-plan-repair`.

Model output budgets are configured in:

```text
template_lab/prompts/prompt_model_mapping.json
```

Each model task has a `max_tokens` value. You can override all tasks for one shell command with:

```bash
MAV_MODEL_MAX_TOKENS=64000 \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

Or override one task, for example:

```bash
MAV_MOTION_DIRECTOR_MAX_TOKENS=64000 \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

## 8. Run Each Stage Separately

For debugging, combine `--from-step` with `--stop-after-step`. Each command writes its artifacts and exits. Use the same `RUN_ID` for the whole sequence.

Set a run id once:

```bash
RUN_ID=memory-chip-debug-001
```

Pre-stage A, select the ticker:

```bash
.venv/bin/python selector.py
```

Check:

```text
current_target.txt
```

Pre-stage B, harvest numbers and grounded research:

```bash
.venv/bin/python harvester.py
```

Check:

```text
raw_numbers.json
grounded_research.txt
```

Step 1, normalize inputs only:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --stop-after-step 1
```

Check:

```text
template_lab/runs/<run-id>/input.json
template_lab/runs/<run-id>/generation_summary.json
```

Step 2, script only:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 2 \
  --use-gemini \
  --confirm-paid-api \
  --stop-after-step 2
```

Check:

```text
template_lab/runs/<run-id>/story_skeleton.json
template_lab/runs/<run-id>/narration.json
template_lab/runs/<run-id>/narration.txt
```

Step 3, audio only. Gemini TTS is the default and expected provider:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 3 \
  --use-gemini-tts \
  --confirm-paid-api \
  --stop-after-step 3
```

Check:

```text
template_lab/runs/<run-id>/voiceover.mp3
template_lab/runs/<run-id>/audio_generation.json
```

Step 4, timing only. This runs local Whisper against `voiceover.mp3`:

```bash
MAV_WHISPER_MODEL=base.en \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 4 \
  --stop-after-step 4
```

Check:

```text
template_lab/runs/<run-id>/audio_timing.json
template_lab/runs/<run-id>/audio_word_timestamps.json
```

Step 5, scene planning only:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --stop-after-step 5 \
  --use-gemini \
  --confirm-paid-api
```

Check:

```text
template_lab/runs/<run-id>/scene_outline.json
template_lab/runs/<run-id>/scene_choreography.json
template_lab/runs/<run-id>/scene_plan_v2.candidate.json
```

Step 6, validate and repair only:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 6 \
  --stop-after-step 6
```

If you want model repair for remaining non-local violations, add:

```bash
--model-plan-repair --confirm-paid-api
```

Check:

```text
template_lab/runs/<run-id>/validation/plan_validation_v2.json
template_lab/runs/<run-id>/scene_plan_v2.json
```

Step 7, build preview HTML only:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 7 \
  --stop-after-step 7
```

Check:

```text
template_lab/runs/<run-id>/preview_manifest_v2.json
template_lab/runs/<run-id>/compositions/master_v2.html
```

Step 8, QA only:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 8
```

Check:

```text
template_lab/runs/<run-id>/validation/layout_qa_v2.json
template_lab/runs/<run-id>/validation/presentation_risk.json
template_lab/runs/<run-id>/validation/visual_qa.json
```

Then preview:

```bash
python3 template_lab/scripts/mav_preview.py --run-id "$RUN_ID" --port 8766
```

## 9. Edit Prompts And Re-run

All prompts live in:

```text
template_lab/prompts/
```

Use the prompt map here:

```text
template_lab/prompts/PROMPT_MAPPING.md
```

Use the model map here:

```text
template_lab/prompts/prompt_model_mapping.json
template_lab/prompts/PROMPT_MODEL_MAPPING.md
```

After changing script prompts, re-run from step 2. Use `--force-paid-api` if you want to refresh an existing cached narration:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 2 \
  --use-gemini \
  --confirm-paid-api \
  --force-paid-api \
  --model-plan-repair
```

After changing scene planning prompts, re-run from step 5:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

After changing repair prompts, re-run from step 6:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 6 \
  --model-plan-repair \
  --force-model-plan-repair \
  --confirm-paid-api
```

## 10. Local Checks

Run tests:

```bash
python3 -m unittest discover -s template_lab/tests
```

List available prompts:

```bash
PYTHONPATH=template_lab python3 -c "from prompts import list_prompts; print(list_prompts())"
```

Build and QA an existing run without paid APIs:

```bash
python3 template_lab/scripts/mav_build_preview.py --run-id "$RUN_ID" --v2
python3 template_lab/scripts/mav_layout_qa.py --run-id "$RUN_ID"
python3 template_lab/scripts/mav_presentation_risk.py --run-id "$RUN_ID"
```

## 11. Common Failures

Missing cached artifact:

```text
Cannot resume: missing cached ...
```

Run from an earlier step, or use a run id that already has the needed artifact.

Paid API refusal:

```text
Paid/API generation requires --confirm-paid-api
```

Add `--confirm-paid-api` only when you intentionally want to call paid/external services.

Plan validation failure:

```text
MAV generation failed: ...
```

Check:

```text
template_lab/runs/<run-id>/validation/plan_validation_v2.json
```

Then either edit `scene_plan_v2.candidate.json` locally and rerun from step 6, or allow model repair with `--model-plan-repair --confirm-paid-api`.
