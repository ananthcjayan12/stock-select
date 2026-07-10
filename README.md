# MAV Studio

MAV Studio is a React + FastAPI control surface for the existing MAV video pipeline. It adds template selection, trending topic discovery, run creation, step-by-step execution, SSE pipeline logs, scene previews, scene regeneration, preview artifact links, and MP4 render triggers.

## What Was Added

- `mav-studio/`: React + Vite frontend on port `5173`.
- `mav-studio-api/`: FastAPI backend on port `8000`.
- `discovery.py`: standalone discovery engine for stocks, history, products, cars, geography, and football.
- `template_lab/templates/`: six template configs, prompt overrides, and animated HTML previews.
- `MAV_PROMPT_DIR` support in `template_lab/prompts/__init__.py`.
- Non-stock Studio runs harvest Gemini Google Search-grounded facts before script generation when paid APIs are confirmed and no real grounded facts are supplied.

## Setup

Create or reuse the Python environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r mav-studio-api/requirements.txt
```

Install the frontend dependencies:

```bash
node --version   # use Node 20 or newer
cd mav-studio
npm install
cd ..
```

On this machine, if `node --version` shows `v16`, prepend the installed nvm Node:

```bash
export PATH="$HOME/.nvm/versions/node/v22.12.0/bin:$PATH"
```

Rendering uses Hyperframes and requires Node 20 or newer. The render script auto-detects a compatible nvm Node when possible; if needed, point it at a specific Node bin directory:

```bash
export MAV_NODE_BIN_DIR="$HOME/.nvm/versions/node/v22.12.0/bin"
```

## Environment

The app can browse free discovery feeds without API keys. Actual video generation uses the existing MAV pipeline and may call paid providers.

Set the keys you need in `.env` or your shell before running the API:

```bash
GEMINI_API_KEY=...
ZAI_API_KEY=...       # required for V3 scene HTML/CSS/GSAP generation with GLM 5.2
ANTHROPIC_API_KEY=...
ELEVENLABS_API_KEY=...
```

V3 scene generation uses Z.AI GLM 5.2 by default, even when narration and audio use Gemini. Full scene batches run concurrently with `MAV_V3_SCENE_CONCURRENCY=4` by default; set that variable higher or lower if needed.

Football discovery uses Google News RSS with tactical-analysis queries such as `football tactical analysis`, `Premier League tactical analysis`, and `football transfer tactical fit`. Results are filtered away from NFL/American-football collisions and scored toward formations, tactical previews, transfer fit, squads, and major competitions.

When a Gemini key is configured and paid APIs are confirmed, non-stock template research uses Gemini Google Search grounding through the discovery research endpoint. The resulting fact bundle is fed into script outline and script writing so product, car, history, geography, and football videos are based on source-backed, up-to-date context instead of model memory alone.

Generated scripts are treated as evergreen video assets. Research prompts ask for absolute dates or seasons for time-sensitive facts, and narration validation rejects date-relative language before audio generation.

The Studio settings panel can set the TTS voice and per-step model map before creating a run. Those settings are saved on the run and are reused for reruns/regeneration:

- Voice: Gemini TTS voice/model or ElevenLabs voice ID/model.
- LLM mapping: script outline, script writing, V3 scene design, and plan repair.
- Scene concurrency: concurrent GLM calls for full V3 scene batches.

The Studio UI keeps `Confirm paid APIs` unchecked by default. Create-only runs are safe; execution requires checking that box.

## Run The App

Start the backend:

```bash
source .venv/bin/activate
cd mav-studio-api
uvicorn main:app --reload --port 8000
```

If another local service is already using `8000`, run the API on `8001` instead:

```bash
uvicorn main:app --reload --port 8001
```

Start the frontend in another terminal:

```bash
cd mav-studio
npm run dev
```

When the API is on `8001`, start the frontend with:

```bash
VITE_API_BASE_URL=http://localhost:8001 npm run dev
```

Open:

- Frontend: `http://localhost:5173`
- API health: `http://localhost:8000/api/health`
- API docs: `http://localhost:8000/docs`

## Basic Workflow

1. Choose a template from the grid.
2. Select a trending suggestion or type a custom topic.
3. Add an optional editorial angle.
4. Adjust voice/model settings if the run needs a different narrator or provider map.
5. Click `Create run` to save the run without spending on generation.
6. Check `Confirm paid APIs`, then click `Create + run` or execute an existing run from the pipeline panel.
7. Use `Run all` to continue through the remaining pipeline steps in one job, or `Run next` to execute only the next step.
8. Select any numbered step tile, add an optional prompt, then use `Run step` to stop there or `Regenerate from step` to rebuild that step and the downstream artifacts.
9. Watch logs stream in the pipeline panel.
10. Play the master preview or use the scene cards to play individual scene timelines.
11. Add an optional scene note and click `Regenerate` on that scene card to rebuild that scene and refresh the preview.
12. Use the render button after a preview exists to create the MP4.

## Useful API Endpoints

- `GET /api/templates`
- `GET /api/discover/{theme_id}`
- `POST /api/discover/{theme_id}/research`
- `POST /api/runs`
- `GET /api/runs`
- `GET /api/runs/{run_id}`
- `POST /api/runs/{run_id}/execute`
- `GET /api/runs/{run_id}/stream`
- `POST /api/runs/{run_id}/scenes/{scene_id}/regenerate`
- `POST /api/runs/{run_id}/render`

## Standalone Discovery

Run discovery without the web app:

```bash
python3 discovery.py history --limit 8
python3 discovery.py stocks --limit 8
```

## Notes

- Generated API run metadata is stored under `mav-studio-api/data/runs/`.
- MAV pipeline artifacts remain under `template_lab/runs/`.
- Template prompt overrides fall back to the original stock prompts when a file is not present in the selected template prompt directory.
