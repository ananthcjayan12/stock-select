# MAV Studio — Final Implementation Plan

> React + Vite frontend, Python FastAPI backend, multi-template video generation with proven trending topic discovery.

---

## 1. Architecture

```mermaid
graph TD
    subgraph "Frontend — React + Vite (port 5173)"
        A[Template Grid] --> B[Trending Suggestions]
        B --> C[Topic Selection + Custom Angle]
        C --> D[Pipeline Runner with 8-Step Stepper]
        D --> E[Scene Editor + Preview + Render]
    end

    subgraph "Backend — FastAPI (port 8000)"
        F["/api/templates"] --> G[Template Registry]
        H["/api/discover/{theme}"] --> I[Discovery Engine]
        J["/api/runs"] --> K[Pipeline Orchestrator]
        L["/api/runs/{id}/stream"] --> M[SSE Progress]
    end

    subgraph "Discovery Sources (proven)"
        N["Google News RSS\n(all themes)"]
        O["Wikipedia On This Day\n(history)"]
        P["Wikipedia Current Events\n(geography)"]
        Q["Hacker News API\n(products/tech)"]
        R["ApeWisdom + Stocktwits\n(stocks — existing)"]
    end

    Frontend -->|REST + SSE| Backend
    I --> N & O & P & Q & R
    K -->|subprocess| S["mav_generate.py\n(existing V3 pipeline)"]
```

---

## 2. Content Discovery — Proven Sources Per Theme

| Theme         | Primary Source           | Bonus Source                 | API                                                                      | Auth |
| ------------- | ------------------------ | ---------------------------- | ------------------------------------------------------------------------ | ---- |
| **Stocks**    | ApeWisdom + Stocktwits   | Yahoo/Nasdaq + Gemini Search | existing `selector.py` + `harvester.py`                                  | None |
| **History**   | Wikipedia "On This Day"  | Google News RSS              | `en.wikipedia.org/api/rest_v1/feed/onthisday/events/{m}/{d}`             | None |
| **Products**  | Google News RSS          | Hacker News API              | `news.google.com/rss/search?q=...`                                       | None |
| **Cars**      | Google News RSS          | —                            | `news.google.com/rss/search?q=...`                                       | None |
| **Geography** | Wikipedia Current Events | Google News RSS              | `en.wikipedia.org/w/api.php?action=parse&page=Portal:Current_events/...` | None |
| **Football**  | Google News RSS          | —                            | `news.google.com/rss/search?q=...`                                       | None |

### Discovery Flow (all non-stock themes)

```
1. User clicks theme → Backend fetches 5-10 trending suggestions
2. UI shows suggestion cards with headlines + sources + dates
3. User picks one (or types custom topic)
4. User adds optional custom angle text
5. Gemini Search Grounding does deep research → grounded_research.txt + facts
6. Existing V3 pipeline: script → audio → timing → scenes → validate → build → QA
```

### Google News RSS Queries Per Theme

```python
THEME_QUERIES = {
    "history": ["this day in history", "historical discovery today"],
    "product_comparison": ["product launch 2026", "tech review comparison", "gadget comparison"],
    "cars": ["new car 2026", "electric vehicle review", "car comparison"],
    "geography": ["geopolitics news today", "infrastructure megaproject", "geography discovery"],
    "football": ["football transfer news", "Premier League news", "Champions League"],
}
```

---

## 3. Project Structure

```
stock-select/                          # existing repo root
├── selector.py                        # existing stock selector
├── harvester.py                       # existing stock harvester
├── template_lab/                      # existing V3 pipeline
│   ├── scripts/mav_generate.py        # existing pipeline orchestrator
│   ├── prompts/                       # existing stock prompts (become "stocks" template)
│   ├── templates/                     # NEW: per-theme prompt sets
│   │   ├── stocks/
│   │   │   ├── config.json
│   │   │   ├── preview.html            # NEW: live animated style preview (HTML/CSS/GSAP)
│   │   │   └── prompts/               # symlinks to existing template_lab/prompts/
│   │   ├── history/
│   │   │   ├── config.json
│   │   │   ├── preview.html
│   │   │   └── prompts/
│   │   ├── product_comparison/
│   │   │   ├── config.json
│   │   │   ├── preview.html
│   │   │   └── prompts/
│   │   ├── cars/
│   │   │   ├── config.json
│   │   │   ├── preview.html
│   │   │   └── prompts/
│   │   ├── geography/
│   │   │   ├── config.json
│   │   │   ├── preview.html
│   │   │   └── prompts/
│   │   └── football/
│   │       ├── config.json
│   │       ├── preview.html
│   │       └── prompts/
│   └── runs/                          # existing run outputs
│
├── mav-studio/                        # NEW: React + Vite frontend
│   ├── package.json
│   ├── vite.config.js
│   ├── index.html
│   └── src/
│       ├── main.jsx
│       ├── App.jsx
│       ├── styles/
│       │   └── index.css              # Dark theme + glassmorphism
│       ├── components/
│       │   ├── Layout/                # Sidebar, Header
│       │   ├── TemplateSelect/        # Theme card grid
│       │   ├── Discovery/             # Trending suggestion cards + topic picker
│       │   ├── Pipeline/              # Step indicator + step panels
│       │   └── Steps/                 # InputStep, ScriptStep, AudioStep, SceneStep, etc.
│       ├── hooks/
│       │   ├── useApi.js
│       │   └── usePipelineStream.js   # SSE hook
│       └── api/
│           └── client.js
│
├── mav-studio-api/                    # NEW: Python FastAPI backend
│   ├── main.py                        # FastAPI app
│   ├── requirements.txt
│   ├── routers/
│   │   ├── templates.py               # Template registry
│   │   ├── discovery.py               # Trending topic fetching
│   │   ├── runs.py                    # Pipeline execution
│   │   └── preview.py                 # Static file serving
│   ├── services/
│   │   ├── discovery_engine.py        # Google News, Wikipedia, HN fetchers
│   │   ├── template_registry.py       # Load template configs
│   │   └── pipeline_runner.py         # Subprocess wrapper for mav_generate.py
│   └── models/
│       ├── template.py                # Pydantic models
│       └── run.py
│
└── discovery.py                       # NEW: standalone discovery module
```

---

## 4. Template Config Schema

Each theme gets a `config.json`:

```json
{
    "id": "history",
    "name": "History Documentary",
    "description": "Dramatic retelling of historical events — Dan Carlin meets Vox",
    "icon": "📜",
    "color": "#c45b28",
    "preview": "preview.html",
    "discovery": {
        "primary": "wikipedia_on_this_day",
        "bonus": ["google_news"],
        "google_news_queries": ["this day in history", "historical discovery today"],
        "needs_custom_harvester": false
    },
    "input_fields": [
        {"key": "topic", "label": "Topic", "type": "text", "source": "discovery"},
        {"key": "custom_angle", "label": "Your angle", "type": "textarea", "required": false}
    ],
    "uses_selector": false,
    "uses_harvester": false,
    "default_duration": 60,
    "default_tone": "dramatic narrative",
    "prompt_overrides": {
        "script_structure": "prompts/script_structure.system.txt",
        "script_writing": "prompts/script_writing.system.txt",
        "v3_design_system": "prompts/v3_design_system.txt",
        "v3_scene_designer_system": "prompts/v3_scene_designer.system.txt"
    }
}
```

---

## 5. API Endpoints

### Discovery
| Method | Endpoint                            | Description                                       |
| ------ | ----------------------------------- | ------------------------------------------------- |
| `GET`  | `/api/templates`                    | List all templates with config                    |
| `GET`  | `/api/discover/{theme_id}`          | Fetch 5-10 trending suggestions                   |
| `POST` | `/api/discover/{theme_id}/research` | Deep research on selected topic via Gemini Search |

### Pipeline
| Method | Endpoint                                      | Description                                        |
| ------ | --------------------------------------------- | -------------------------------------------------- |
| `POST` | `/api/runs`                                   | Create run (template_id, topic, angle, settings)   |
| `GET`  | `/api/runs`                                   | List all runs with status                          |
| `GET`  | `/api/runs/{id}`                              | Run details + artifacts                            |
| `POST` | `/api/runs/{id}/execute`                      | Start/resume pipeline (from_step, stop_after_step) |
| `GET`  | `/api/runs/{id}/stream`                       | SSE progress stream                                |
| `GET`  | `/api/runs/{id}/narration`                    | Get narration for editor                           |
| `PUT`  | `/api/runs/{id}/narration`                    | Update narration paragraphs                        |
| `GET`  | `/api/runs/{id}/scenes`                       | List V3 scenes                                     |
| `POST` | `/api/runs/{id}/scenes/{scene_id}/regenerate` | Regenerate one scene                               |
| `POST` | `/api/runs/{id}/render`                       | Trigger MP4 render                                 |

### Preview
| Method | Endpoint                       | Description                 |
| ------ | ------------------------------ | --------------------------- |
| `GET`  | `/api/preview/{run_id}/{path}` | Static serve for HTML/audio |

---

## 6. Pipeline Integration

### Minimal change to existing code

The pipeline reads prompts via `MAV_PROMPT_DIR` env var:

```python
# In template_lab/prompts/__init__.py — ONE line change
def _prompt_dir() -> Path:
    override = os.environ.get("MAV_PROMPT_DIR")
    if override:
        return Path(override)
    return Path(__file__).parent
```

The API sets this when running the pipeline:

```python
# In pipeline_runner.py
env = os.environ.copy()
env["MAV_PROMPT_DIR"] = str(template_prompts_path)
subprocess.Popen(["python3", "template_lab/scripts/mav_generate.py", ...], env=env)
```

---

## 7. UI Design

**Theme:** Clean Modern Minimalist (Dub.co / Vercel Light aesthetic)
- Background: Warm off-white `#fafafa` with a thin, flat structural grid (`#e5e7eb`).
- Cards: Solid pure white `#ffffff` with a crisp `1px solid #e4e4e7` border.
- Accents: Monochromatic base with bold, flat highlights (e.g., `#2563eb` blue or `#7c3aed` violet) based on template color keys.
- Typography: High typographic hierarchy. Inter for UI copy, Mono font for code and metadata.
- Shadows: Micro-shadows (`box-shadow: 0 1px 2px 0 rgba(0,0,0,0.05)`) instead of heavy glows. Sharp radiuses (6px).

### Key Screens

**1. Template Grid** — 6 flat grid cards. Each card embeds a **live HTML preview** (iframe to `preview.html`) showing an animated mini-scene in that template's visual style. The card border turns sharp black/primary on hover to represent active focus.

**2. Trending Suggestions** — Cards showing headline + source + date, "Select" button, custom topic input, custom angle textarea

**3. Pipeline Runner** — Horizontal 8-step stepper with glowing active step, real-time SSE log, expandable artifact viewers per step

**4. Scene Editor** — Scene card grid with iframe previews, regenerate button per scene

**5. Preview & Render** — Embedded master_v3.html player, MP4 render trigger + download

### Template Preview Pages (`preview.html`)

Each template includes a self-contained HTML page that demonstrates the video output style:

| Template      | Preview Content                                                                                     |
| ------------- | --------------------------------------------------------------------------------------------------- |
| **Stocks**    | Paper background, teal chart line drawing itself, yellow "BUY SIGNAL" stamp slam, ink annotations   |
| **History**   | Aged parchment, sepia map with dotted route drawing, crimson date stamp, manuscript overlay         |
| **Products**  | Dark slate, split-screen spec bars animating, neon cyan comparison highlights, rating grid          |
| **Cars**      | Carbon fiber texture, speedometer needle sweeping, red accent spec sheet reveal, chrome headline    |
| **Geography** | Blue globe gradient, topographic contour lines drawing, trade route animation, orange data callouts |
| **Football**  | Pitch green, tactical formation dots connecting, gold stat counter racing, scoreboard reveal        |

These previews use the exact same design tokens (CSS vars, fonts, colors) and GSAP motion vocabulary that the V3 pipeline will produce, so they're a genuine representation of the output style.

---

## 8. Implementation Phases

### Phase 1: Foundation ← START HERE
- [ ] Scaffold React + Vite app (`mav-studio/`)
- [ ] Scaffold FastAPI backend (`mav-studio-api/`)
- [ ] Build discovery engine (`discovery.py`) — all proven sources
- [ ] Clean minimalist UI shell with sidebar + header
- [ ] **Build 6 HTML preview pages** — one per template with animated mini-scenes
- [ ] Template selection grid (6 themed cards with live preview iframes)
- [ ] Trending suggestions UI (fetch + display + select)
- [ ] Custom topic + angle input

### Phase 2: Pipeline Runner
- [ ] `MAV_PROMPT_DIR` env var support in existing pipeline
- [ ] Pipeline execution via subprocess
- [ ] SSE streaming of pipeline stdout
- [ ] 8-step progress indicator
- [ ] Run history with filesystem persistence

### Phase 3: Step UIs
- [ ] Narration paragraph editor (view/edit/re-generate)
- [ ] Audio player with waveform
- [ ] Scene card grid with iframe previews
- [ ] Validation report viewer
- [ ] Full preview player (master_v3.html embed)
- [ ] MP4 render trigger + download

### Phase 4: Multi-Template Prompts
- [ ] Create prompt sets for History, Products, Cars, Geography, Football
- [ ] Per-template design systems (color palettes, typography, visual vocab)
- [ ] Template-specific input forms
- [ ] Cooldown tracking per theme in `channel_history.db`

---

## 9. Design System Per Template

| Template      | Script Style           | Color Palette                  | Visual Vocabulary            |
| ------------- | ---------------------- | ------------------------------ | ---------------------------- |
| **Stocks**    | Think School / Vox     | Paper + teal/orange/ink        | Charts, stamps, documents    |
| **History**   | Dan Carlin dramatic    | Aged parchment + sepia/crimson | Timelines, maps, manuscripts |
| **Products**  | MKBHD clean review     | Dark slate + neon accents      | Split-screens, spec bars     |
| **Cars**      | Top Gear cinematic     | Carbon fiber + racing red      | Speedometers, spec sheets    |
| **Geography** | Kurzgesagt educational | Blue globe + earth tones       | Maps, topographic layers     |
| **Football**  | ESPN documentary       | Pitch green + gold             | Formations, stat cards       |

---

## 10. Cost Per Video

| Step                      | API                             | Cost       |
| ------------------------- | ------------------------------- | ---------- |
| Topic Discovery           | Free (Google News/Wikipedia/HN) | $0.00      |
| Deep Research             | Gemini 2.5 Flash + Search       | ~$0.005    |
| Script                    | Gemini 2.5 Flash                | ~$0.003    |
| Scene Design (6-8 scenes) | Gemini 2.5 Flash × 8            | ~$0.024    |
| TTS Audio                 | Gemini TTS                      | ~$0.01     |
| **Total**                 |                                 | **~$0.04** |

6 themes × 30 days = **180 videos/month for ~$8 total**.

---

## 11. SaaS UI Design Principles (Minimalist Utility Aesthetic)

To make MAV Studio look like a world-class, modern SaaS application (such as Dub.co, Resend, or Vercel Light), we will enforce the following UX/UI specifications:

*   **Clean High-Contrast Interface:**
    *   Base Theme: Off-white canvas `#fafafa` with light-gray borders `#e5e7eb` and pure white `#ffffff` cards.
    *   No glassmorphism, no blurs, no glowing neon text. Sharp, high-contrast, flat layouts with thin borders.
*   **Active Micro-interactions:**
    *   Hovering template cards triggers a clean border-color transition to neutral-900 (black) and activates the embedded live `preview.html` iframe showing the motion graphics.
    *   Steppers use clean numeric circular badges that fill with primary solid color upon completion.
*   **Sidebar Command Center:**
    *   Collapsible sidebar hosting active workspace, quick-launch command palette, list of recent generation runs, and library of rendered exports.

---

## 12. SaaS User Flows

### Flow A: The "Express Line" Flow (Zero-Config, Rapid Creation)
> Optimized for users who want a high-quality video instantly using automated trending topics.

```mermaid
sequenceDiagram
    actor User
    participant UI as Studio UI
    participant API as FastAPI Backend
    participant Engine as Discovery Engine
    participant Pipe as V3 Subprocess

    User->>UI: Selects Template (e.g. History)
    UI->>API: GET /api/discover/history
    API->>Engine: Fetch Google News & Wiki On-This-Day
    Engine-->>UI: Populate Trending Cards
    User->>UI: Clicks "Generate Express" on a Card
    UI->>API: POST /api/runs (Create & Execute immediately)
    API->>Pipe: Start mav_generate.py
    Note over UI,Pipe: UI transitions to a Minimal Stepper. Progress flows automatically.
    Pipe-->>UI: SSE streams: Script -> Audio -> Scenes -> Render
    Note over UI: UI displays "Export Ready". Download or preview.
```

*   **UI Experience:** The screen locks focus, showing a sleek, animated vertical timeline. The user can simply watch the stages progress, culminating in an MP4 video player page.

---

### Flow B: The "Editorial Override" Flow (Precision Control)
> Designed for professional content creators who want to direct and edit script, voiceover, and visual frames.

```mermaid
sequenceDiagram
    actor User
    participant UI as Studio UI
    participant API as FastAPI Backend
    participant LLM as Gemini

    User->>UI: Selects Template & inputs "Custom Angle"
    User->>UI: Toggles "Pause at Edit Points" ON
    User->>UI: Click "Initiate Draft"
    UI->>API: POST /api/runs/new (Starts step 1 & 2)
    API->>LLM: Perform Grounded Research & Script Draft
    API-->>UI: Script generated -> Pause Pipeline
    Note over UI: UI opens script editor.
    User->>UI: Edits script paragraphs
    User->>UI: Clicks "Approve & Generate Audio"
    API->>UI: Generates voiceover file & returns waveform
    Note over UI: User plays audio, modifies text, and regenerates chunks.
    User->>UI: Click "Generate Scene Designs"
    API->>LLM: Design layout coordinates (Jinja templates)
    API-->>UI: Populate interactive Grid of Scene Cards
    Note over UI: User tweaks design layout in UI & regenerates specific scenes.
    User->>UI: Click "Compile & Render MP4"
    API-->>UI: Delivers finished video asset
```

*   **UI Experience:** Detailed side-by-side editing pane. On the left is the editable script divided into scenes; on the right is a live visual inspector. Changing the script inline highlights the corresponding scene preview card.

---

## 13. Interactive SaaS Components Layout

### Dashboard view (Vercel Light Style)
```
+-----------------------------------------------------------------------------------+
|  [M] MAV STUDIO       [Search Runs... ⌘K]                 [System Status: Normal] |
+-----------------------------------------------------------------------------------+
|  TEMPLATES                                                                        |
|  +-------------------+  +-------------------+  +-------------------+              |
|  | Stocks            |  | History           |  | Products          |              |
|  | [Live Canvas Run] |  | [Live Canvas Run] |  | [Live Canvas Run] |              |
|  | Muted paper style |  | Parchment map     |  | Clean split screen|              |
|  +-------------------+  +-------------------+  +-------------------+              |
|                                                                                   |
|  RECENT EXPORTS                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | ID      | Topic                          | Status    | Duration | Action    |  |
|  | #1094   | Nvidia $3T Market Cap Gamble   | Completed | 01:14    | [Download]|  |
|  | #1093   | Fall of Berlin Wall (1964)     | Scripting | --:--    | [Resume]  |  |
|  +-----------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------+
```

### Active Pipeline Step View (Linear/Resend Light Style)
```
+-----------------------------------------------------------------------------------+
|  [< Back to Dashboard]  Drafting: Nvidia $3T Market Cap Gamble                     |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  GENERATION PROGRESS                                                              |
|  (1) Topic Discovery & Facts Harvested  .................................. [OK]   |
|  (2) Writing Narration Script ............................................ [Active] |
|  (3) Synthesizing Audio .................................................. [Pending]|
|  (4) Designing Scenes .................................................... [Pending]|
|  (5) Validation Checks ................................................... [Pending]|
|  (6) Rendering Video ..................................................... [Pending]|
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | Logs:                                                                       |  |
|  | [18:24:02] Running fact-validation engine...                               |  |
|  | [18:24:04] Writing scene 3 of 8 narration script blocks...                  |  |
|  +-----------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------+
```

