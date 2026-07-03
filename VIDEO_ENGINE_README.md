# Vox-Style Daily Video Engine Setup

This guide explains how to run the daily video engine added in:

- `module_1_assets.py`
- `module_2_render.py`
- `module_3_timeline.py`
- `make_daily_video.py`
- `components/`

The engine consumes the existing upstream files:

- `narration.txt`
- `voiceover_full.mp3`
- `tts_chunks.json`

and produces a dated run folder:

```text
runs/YYYY-MM-DD/
  script.txt
  voiceover.mp3
  timing_manifest.json
  asset_manifest.json
  scene_plan.json
  render_manifest.json
  html/
  rendered_stems/
  timeline.otio
  timeline_fcp7.xml
  timeline.fcpxml
```

## 1. What You Need Installed

You need five groups of dependencies:

1. Python packages from `requirements.txt`
2. FFmpeg and `ffprobe`
3. Node.js and `npx`
4. HyperFrames CLI
5. API keys for Claude and optional asset providers

## 2. Python Setup

From the repo root:

```bash
cd /Users/ananthu/Desktop/new_repos/stock-select
source .venv/bin/activate
pip install -r requirements.txt
```

Verify the important packages:

```bash
python - <<'PY'
import anthropic
import dotenv
import pydantic
import tenacity
import PIL
import numpy
import jinja2
import opentimelineio
import whisper

print("Python video engine dependencies OK")
PY
```

For CapCut/FCP XML export, make sure the OTIO XML adapter packages are present:

```bash
pip install otio-fcp-adapter otio-fcpx-xml-adapter
```

If `whisper` fails, reinstall the package:

```bash
pip install --upgrade openai-whisper
```

Whisper will download its model on first run. The engine defaults to:

```bash
WHISPER_MODEL=base
```

You can use a smaller model for faster tests:

```bash
export WHISPER_MODEL=tiny
```

or a better model for final alignment:

```bash
export WHISPER_MODEL=small
```

## 3. Install FFmpeg

The engine uses `ffprobe` to read exact media durations and validate rendered stems.

On macOS with Homebrew:

```bash
brew install ffmpeg
```

Verify:

```bash
ffmpeg -version
ffprobe -version
```

If either command is missing, the timeline and render verification stages will fail.

## 4. Install Node.js and npx

HyperFrames is executed through `npx`.

On macOS with Homebrew:

```bash
brew install node
```

Verify:

```bash
node -v
npx -v
```

Node.js 18 or newer is recommended.

## 5. Install or Verify HyperFrames

The render module probes HyperFrames with:

```bash
npx hyperframes --version
```

Run that manually first:

```bash
npx hyperframes --version
```

If it asks to install the package, accept the prompt. If you prefer a local project install:

```bash
npm init -y
npm install hyperframes
npx hyperframes --version
```

The engine renders a specific generated composition file with HyperFrames' current
`-c/--composition` flag:

```bash
npx hyperframes render -c html/text_layer.html -o rendered_stems/text_layer.webm --format webm
```

Important note: WebM alpha works well as a transparent render target, but some desktop editors may treat transparent WebM inconsistently. This engine currently emits WebM overlays because that is the explicit render path in the implementation plan. If CapCut shows black backgrounds for overlays, the next improvement should be adding a transparent ProRes 4444 `.mov` render path.

## 6. API Keys

Create or update `.env` in the repo root:

```bash
# Required for Claude scene planning and search-query generation
ANTHROPIC_API_KEY=sk-ant-...

# Optional but recommended for stock/editorial imagery
PEXELS_API_KEY=...

# Recommended by Wikimedia API etiquette for User-Agent contact
WIKIMEDIA_EMAIL=you@example.com

# Optional: Whisper model choice
WHISPER_MODEL=base
```

The existing upstream pipeline may also use:

```bash
ELEVENLABS_API_KEY=...
```

Do not commit `.env`.

## 7. How To Get Each API Key

### Anthropic Claude

Claude is required. The engine uses Claude for:

- asset search-query generation
- scene-plan generation
- visual rhythm and component choices

Steps:

1. Go to the Anthropic Console.
2. Sign in or create an account.
3. Open API Keys.
4. Create a new key.
5. Copy it into `.env` as `ANTHROPIC_API_KEY`.

Use:

```bash
ANTHROPIC_API_KEY=sk-ant-your-key
```

The default model is:

```bash
claude-sonnet-4-5
```

You can override it:

```bash
python make_daily_video.py --model claude-sonnet-4-5
```

### Pexels

Pexels is optional, but recommended. If `PEXELS_API_KEY` is missing, the engine skips Pexels and only attempts Wikimedia.

Steps:

1. Go to the Pexels API page.
2. Create or sign into a Pexels account.
3. Request an API key.
4. Copy the key into `.env`.

Use:

```bash
PEXELS_API_KEY=your-pexels-key
```

### Wikimedia Commons

Wikimedia Commons does not require an API key for this usage, but it expects a meaningful User-Agent with a way to contact you.

Use:

```bash
WIKIMEDIA_EMAIL=you@example.com
```

The engine includes that email in the Wikimedia User-Agent header.

## 8. Required Input Files

Before running the video engine, these files must exist:

```text
narration.txt
voiceover_full.mp3
tts_chunks.json
```

Check:

```bash
ls -lh narration.txt voiceover_full.mp3 tts_chunks.json
```

The current engine intentionally does not import or run:

- `selector.py`
- `harvester.py`
- `writer.py`
- `voiceover.py`

It only consumes their output artifacts.

## 9. Global Assets

The engine uses this permanent folder:

```text
assets/global/
```

If it does not exist, `module_1_assets.py` creates it and writes:

```text
assets/global/brand_colors.json
```

Recommended optional files:

```text
assets/global/paper_texture.jpg
assets/global/grid_bg.png
assets/global/fonts/
```

The engine never deletes or redownloads files in `assets/global/`.

Daily downloaded imagery goes into:

```text
runs/YYYY-MM-DD/assets/dynamic/
```

## 10. First Smoke Tests

Run these before a full render.

### Check Python syntax

```bash
python -m py_compile module_1_assets.py module_2_render.py module_3_timeline.py make_daily_video.py
```

### Check CLIs

```bash
python module_1_assets.py --help
python module_2_render.py --help
python module_3_timeline.py --help
python make_daily_video.py --help
```

### Check media duration

```bash
ffprobe -v quiet -print_format json -show_format voiceover_full.mp3
```

### Check HyperFrames

```bash
npx hyperframes --version
```

### Zero-token end-to-end smoke test

This test does not call Claude, Pexels, Wikimedia, or Whisper. It creates a
2-second synthetic run, renders short HyperFrames stems, and builds the timeline:

```bash
python smoke_test_video_engine.py
```

For an even lighter dry run that creates only the local smoke-test files:

```bash
python smoke_test_video_engine.py --no-render
```

### One-minute real preview

After you have a real dated run such as `runs/2026-07-02/`, render a short
preview slice before committing to the full video. This does not call Claude,
Pexels, Wikimedia, or Whisper; it trims the existing run to a preview folder and
renders only that slice:

```bash
python preview_daily_video.py --date 2026-07-02 --duration 60
```

Output:

```text
runs/2026-07-02-preview-60/
  rendered_stems/background_layer.mp4
  rendered_stems/subjects_layer.webm
  rendered_stems/text_layer.webm
  timeline.otio
  timeline_fcp7.xml
  timeline.fcpxml
```

For a setup-only check that creates the preview folder without rendering:

```bash
python preview_daily_video.py --date 2026-07-02 --duration 60 --skip-render --skip-timeline
```

## 11. Run Stage 1 Only

This creates the run folder, normalizes inputs, runs Whisper alignment, asks Claude for search queries, downloads assets, applies the Vox image treatment, and writes manifests.

```bash
python module_1_assets.py
```

For a faster test without asset downloading:

```bash
python module_1_assets.py --skip-fetch
```

Expected output:

```text
runs/YYYY-MM-DD/
  script.txt
  voiceover.mp3
  timing_manifest.json
  asset_manifest.json
```

Important: `--skip-fetch` still requires Whisper timing unless `timing_manifest.json` already exists for that run.

## 12. Run Full Pipeline

```bash
python make_daily_video.py
```

With explicit options:

```bash
python make_daily_video.py \
  --date 2026-07-02 \
  --script narration.txt \
  --voiceover voiceover_full.mp3 \
  --timing tts_chunks.json \
  --model claude-sonnet-4-5 \
  --fps 30 \
  --width 1920 \
  --height 1080
```

Expected final outputs:

```text
runs/2026-07-02/rendered_stems/background_layer.mp4
runs/2026-07-02/rendered_stems/subjects_layer.webm
runs/2026-07-02/rendered_stems/text_layer.webm
runs/2026-07-02/rendered_stems/charts_layer.webm       # only when charts are generated
runs/2026-07-02/rendered_stems/captions_layer.webm     # only when captions are generated
runs/2026-07-02/timeline.otio
runs/2026-07-02/timeline_fcp7.xml
```

`timeline.fcpxml` is written only if the FCPXML adapter is available in your OTIO installation.

## 13. Useful Iteration Commands

Skip asset fetching but render again:

```bash
python make_daily_video.py --skip-fetch
```

Skip rendering and rebuild only the timeline from existing stems:

```bash
python make_daily_video.py --skip-fetch --skip-render
```

Render only Module 2 for an existing run:

```bash
python module_2_render.py --date 2026-07-02
```

Force Claude to regenerate `scene_plan.json` instead of reusing the existing one:

```bash
python module_2_render.py --date 2026-07-02 --regenerate-plan
```

Build only the timeline for an existing run:

```bash
python module_3_timeline.py --date 2026-07-02
```

## 14. CapCut Import

Try importing, in this order:

1. `timeline_fcp7.xml`
2. `timeline.fcpxml`, if created
3. `timeline.otio`, if your editor/toolchain supports it

If CapCut imports the timeline but transparent overlays show as black, the likely issue is WebM alpha handling in CapCut. The rendered files are still useful as browser-transparent previews, but the production fix is to add a `.mov` alpha render path.

## 15. Common Failures

### `openai-whisper is required`

Install:

```bash
pip install -r requirements.txt
```

Then rerun:

```bash
python module_1_assets.py
```

### `ffprobe: command not found`

Install FFmpeg:

```bash
brew install ffmpeg
```

### `npx not found`

Install Node:

```bash
brew install node
```

### `HyperFrames CLI not found`

Test:

```bash
npx hyperframes --version
```

If needed:

```bash
npm init -y
npm install hyperframes
```

### `ANTHROPIC_API_KEY is required`

Add this to `.env`:

```bash
ANTHROPIC_API_KEY=sk-ant-your-key
```

### Pexels warnings

If you see:

```text
PEXELS_API_KEY missing; skipping Pexels fetch
```

that is not fatal. Add a Pexels key for better visual coverage.

### `timeline.fcpxml` was not created

This is not fatal. The code always attempts:

```text
timeline.otio
timeline_fcp7.xml
timeline.fcpxml
```

but FCPXML depends on adapter availability. Use `timeline_fcp7.xml` first for CapCut testing.

## 16. Official Reference Links

- HyperFrames rendering: https://hyperframes.heygen.com/guides/rendering
- Anthropic Console: https://console.anthropic.com/
- Anthropic API keys docs: https://docs.anthropic.com/
- Pexels API: https://www.pexels.com/api/
- Wikimedia API etiquette: https://www.mediawiki.org/wiki/API:Etiquette
- FFmpeg downloads: https://ffmpeg.org/download.html
- OpenTimelineIO: https://opentimelineio.readthedocs.io/
