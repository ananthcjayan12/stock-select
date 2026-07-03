# Vox-Style Daily Video Engine — Final Implementation Plan

> **Scope**: Four Python modules that consume the existing stock-select pipeline outputs
> (`narration.txt`, `voiceover_full.mp3`, `tts_chunks.json`) and produce a fully-assembled
> multi-track timeline ready for CapCut Desktop or Final Cut Pro.

---

## 0. Plan Review: What is Solid ✅ and What Needs Refinement 🔧

### Solid decisions in the original spec
| Decision                                | Why it holds                                            |
| --------------------------------------- | ------------------------------------------------------- |
| 4-file module split                     | Matches existing micro-app pattern in this repo         |
| Claude → JSON only, Python renders HTML | Eliminates hallucinated layout; deterministic output    |
| Global vs dynamic asset split           | Prevents re-downloading brand assets across runs        |
| `tenacity` retries for network calls    | Wikimedia / Pexels are unreliable at scale              |
| `pydantic` for manifest validation      | Already in spirit of the typed approach in `writer.py`  |
| OTIO + FCP7 fallback                    | FCPXML adapter availability is not guaranteed           |
| `--skip-fetch` / `--skip-render` flags  | Critical for iterating on timeline without re-rendering |

### Refinements made in this plan
| Original spec gap                                                    | Refined decision                                                                                                                                                                                                |
| -------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `tts_chunks.json` has **two chunk sets** (ElevenLabs + Google Cloud) | `timing_manifest.json` must be derived from `elevenlabs_quality_chunks`, since those are the actual spoken segments used by `voiceover.py`. Scene count and timing windows must align to those 15 chunks.       |
| Script says "voiceover_full.mp3" → run folder                        | Must also handle `voiceover.py`'s per-chunk folder (`voiceover_chunks/`). Module 1 only copies the master mp3; chunk files stay in root.                                                                        |
| `tts_chunks.json` has **no word-level timestamps**                   | Module 1 must run `ffprobe`+`whisper` OR derive approximate timestamps from chunk `characters` counts × WPM constant (150 WPM from `writer.py`). Add `whisper` as optional dep; fall back to proportional math. |
| Claude model hardcoded as `claude-opus-4-8` in `writer.py`           | Respect the `--model` CLI flag; default to `claude-sonnet-4-5` in the video engine to keep cost down for structured JSON tasks.                                                                                 |
| No `.env` key list defined                                           | Add `WIKIMEDIA_EMAIL`, `PEXELS_API_KEY` to `.env` alongside existing `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`.                                                                                                 |
| Scene plan duration tolerance                                        | Use ±2 s tolerance (not ±5 s) to avoid sync drift in 7-9 min videos.                                                                                                                                            |
| HyperFrames not verified to exist                                    | `module_2_render.py` must do a `npx hyperframes --version` probe on startup; gate all render calls behind it.                                                                                                   |
| `requirements.txt` already has `google-genai`                        | Do NOT remove it — it's used by upstream `harvester.py`. Add the video-engine deps as an additive block.                                                                                                        |

---

## 1. Repository Layout After the Engine Is Added

```
stock-select/
│
├── narration.txt                  ← upstream output (writer.py)
├── narration_elevenlabs.txt       ← upstream output (writer.py)
├── voiceover_full.mp3             ← upstream output (voiceover.py)
├── tts_chunks.json                ← upstream output (writer.py)
│
├── assets/                        ← GLOBAL PERMANENT ASSETS (never auto-deleted)
│   └── global/
│       ├── paper_texture.jpg
│       ├── grid_bg.png
│       ├── fonts/
│       └── brand_colors.json
│
├── runs/
│   └── 2026-07-02/
│       ├── script.txt             ← copy of narration.txt (plain, no EL tags)
│       ├── voiceover.mp3          ← copy of voiceover_full.mp3
│       ├── timing_manifest.json   ← derived from tts_chunks.json
│       ├── asset_manifest.json    ← written by module_1_assets.py
│       ├── scene_plan.json        ← written by module_2_render.py
│       ├── render_manifest.json   ← written by module_2_render.py
│       ├── assets/
│       │   ├── global/            ← symlink → ../../assets/global/
│       │   └── dynamic/           ← downloaded per-run images
│       ├── html/
│       │   ├── scene_001_background.html
│       │   ├── scene_001_text.html
│       │   └── ...
│       ├── rendered_stems/
│       │   ├── background_layer.mp4
│       │   ├── text_layer.webm    ← alpha channel
│       │   ├── charts_layer.webm  ← alpha channel
│       │   └── captions_layer.webm
│       ├── timeline.otio
│       ├── timeline_fcp7.xml
│       └── timeline.fcpxml        ← only if adapter available
│
├── module_1_assets.py
├── module_2_render.py
├── module_3_timeline.py
├── make_daily_video.py
├── requirements.txt               ← additive video engine deps appended
│
└── components/                    ← VOX COMPONENT DESIGN SYSTEM (new, permanent)
    ├── base.j2                    ← HTML shell: head, CSS vars, GSAP CDN
    ├── vox_background.j2
    ├── vox_paper_texture.j2
    ├── archival_photo.j2
    ├── vox_headline.j2
    ├── vox_caption.j2
    ├── vox_highlight.j2
    ├── vox_stat_card.j2
    ├── vox_data_grid.j2
    ├── vox_axis_chart.j2
    └── vox_lower_third.j2
```

---

## 2. Data Flow Diagram

```
narration.txt ──────────────────────────────────────────────┐
voiceover_full.mp3 ──────────────────────────────────────── │
tts_chunks.json (15 EL chunks, 2 Google chunks) ─────────── │
                                                             ▼
                                              ┌─────────────────────────┐
                                              │   module_1_assets.py    │
                                              │                         │
                                              │  1. Create run dir      │
                                              │  2. Normalize inputs    │
                                              │     → timing_manifest   │
                                              │  3. Claude → queries[]  │
                                              │  4. Fetch Wikimedia     │
                                              │  5. Fetch Pexels        │
                                              │  6. Write asset_manifest│
                                              └─────────┬───────────────┘
                                                        │ asset_manifest.json
                                                        ▼
                                              ┌─────────────────────────┐
                                              │   module_2_render.py    │
                                              │                         │
                                              │  1. Claude → scene_plan │
                                              │  2. Validate plan       │
                                              │  3. Python renders HTML │
                                              │  4. HyperFrames → stems │
                                              │  5. ffprobe verify      │
                                              │  6. Write render_mfst   │
                                              └─────────┬───────────────┘
                                                        │ rendered_stems/ + render_manifest.json
                                                        ▼
                                              ┌─────────────────────────┐
                                              │  module_3_timeline.py   │
                                              │                         │
                                              │  1. Read render_manifest│
                                              │  2. Build OTIO timeline │
                                              │  3. Export .otio        │
                                              │  4. Export FCP7 XML     │
                                              │  5. Export FCPXML if ok │
                                              └─────────────────────────┘
```

---

## 3. Module 1 — `module_1_assets.py`

### 3.1 Public API (functions called by orchestrator)

```python
def prepare_run(
    date: str,                    # "YYYY-MM-DD"
    script_src: Path,             # narration.txt (plain, no EL tags)
    voiceover_src: Path,          # voiceover_full.mp3
    chunks_src: Path,             # tts_chunks.json
    skip_fetch: bool = False,
    model: str = "claude-sonnet-4-5",
) -> RunPaths:
    """
    Returns a RunPaths dataclass with all resolved paths for downstream modules.
    Side-effects: creates run dir, writes timing_manifest.json, asset_manifest.json.
    """
```

### 3.2 Pydantic / Dataclass Models

```python
@dataclass
class RunPaths:
    run_dir: Path
    script: Path
    voiceover: Path
    timing_manifest: Path
    asset_manifest: Path
    global_assets: Path
    dynamic_assets: Path

class TimingSegment(BaseModel):
    index: int
    text: str
    start_seconds: float       # derived from proportional WPM or Whisper
    end_seconds: float
    duration_seconds: float
    characters: int

class AssetRecord(BaseModel):
    asset_id: str              # deterministic: sha1(url)[:12]
    local_path: str
    source: Literal["wikimedia", "pexels", "manual"]
    original_url: str
    query: str
    title: str
    author: str | None = None
    license: str | None = None
    width: int | None = None
    height: int | None = None
```

### 3.3 Timing Manifest Derivation — Whisper Only (No Approximation)

`tts_chunks.json` has no word-level timestamps. **Use OpenAI Whisper with forced alignment — this is mandatory, not optional.** Proportional WPM math is explicitly rejected because even a 3% drift compounds to 15+ seconds of sync error over a 9-minute video.

```python
import whisper
from whisper.utils import get_writer

def derive_timing_manifest(voiceover_path: Path, chunks_src: Path, out_path: Path) -> list[TimingSegment]:
    """
    Run Whisper transcription on the master voiceover mp3.
    Map the resulting word-level segments back to the 15 ElevenLabs narrative chunks
    by matching the chunk text against Whisper's transcript spans.
    """
    # Step 1: Load Whisper model (use 'base' for speed; 'small' for better accuracy)
    model = whisper.load_model("base")

    # Step 2: Transcribe with word-level timestamps
    result = model.transcribe(
        str(voiceover_path),
        word_timestamps=True,
        language="en",
        verbose=False,
    )

    # Step 3: Load the 15 ElevenLabs chunk texts from tts_chunks.json
    chunks = load_elevenlabs_chunks(chunks_src)  # strips EL tags first

    # Step 4: Align each chunk to Whisper's word-level output
    # Strategy: find the first word of chunk N in the transcript, track until
    # last word matches. Use fuzzy matching (difflib.SequenceMatcher) for
    # ElevenLabs tag-stripped text vs Whisper transcript.
    segments = align_chunks_to_transcript(chunks, result["segments"])

    # Step 5: Write timing_manifest.json
    out_path.write_text(json.dumps([s.dict() for s in segments], indent=2))
    return segments
```

**Whisper model selection guideline**:
| Model   | Size   | Speed    | When to use                     |
| ------- | ------ | -------- | ------------------------------- |
| `tiny`  | 39 MB  | fastest  | CI / dry runs                   |
| `base`  | 74 MB  | fast     | **default for daily runs**      |
| `small` | 244 MB | moderate | when transcript quality matters |

> **Why Whisper only**: The voiceover is already spoken English at a controlled pace. Whisper `base`
> achieves ~95% word-level accuracy on clean TTS audio. Chunk-level start/end precision will be
> within ±0.2 s, which is imperceptible in final video sync.

### 3.4 Claude Search Query Contract

**System prompt** (abbreviated — full text in code):
```
You are a visual research assistant. Return ONLY a JSON array of 8-12 search queries.
Each query must be a string suitable for an image archive search.
Focus on: archival photography, financial data visualization, corporate/industry settings.
Do NOT include ticker symbols in queries — use company names and descriptions.
Output format: ["query one", "query two", ...]
```

**Validation**:
- Must be a JSON array
- 4 ≤ len ≤ 15
- Each entry is a non-empty string ≤ 80 chars
- If invalid: retry once, then fall back to 5 hardcoded queries from script keywords

### 3.5 Asset Fetching

**Wikimedia Commons** (`commons.wikimedia.org/w/api.php`):
- `action=query&list=search&srnamespace=6&srsearch={query}&srinfo=totalhits&srprop=size&srlimit=3`
- Then `action=query&titles={title}&prop=imageinfo&iiprop=url|dimensions|extmetadata`
- Filter: only `image/jpeg`, `image/png` ≥ 800px wide
- Download: `requests.get(url, stream=True, timeout=15)` with `tenacity` (3 retries, exp backoff)

**Pexels** (`api.pexels.com/v1/search`):
- Params: `query={q}&per_page=3&orientation=landscape`
- Use `large2x` photo URL
- Requires `PEXELS_API_KEY` in env; skip gracefully if missing

**Deduplication**: maintain `seen_urls: set[str]` in the session; skip if `sha1(url)` already in `asset_manifest.json`.

**Never download into `assets/global/`**.

---

### 3.6 Image Post-Processing — Vox-Style Visual Treatment

Every downloaded asset must be processed through the Vox treatment pipeline **before** being written to `asset_manifest.json`. The raw download is kept as `{asset_id}_raw.jpg`; the treated version is `{asset_id}.jpg` and is the one referenced in the manifest.

#### What Vox actually does to archival photos

From motion design research, the Vox signature treatment has three layers:

1. **Duotone color grade** — convert to grayscale, map shadows to a deep brand color and highlights to a warm accent color. This unifies mixed archival sources into one cohesive palette.
2. **Subtle grain + paper texture overlay** — prevents the digital sterility of stock images; makes footage feel archival and editorial.
3. **Subject isolation (optional)** — for close-up portrait/headshot assets, remove the background with `rembg` so the subject can be composited over a branded background in the HTML layer.

#### Implementation in Module 1

```python
from PIL import Image, ImageOps, ImageFilter, ImageEnhance
import numpy as np

# Brand colors — loaded from assets/global/brand_colors.json
# Vox defaults:
VOX_SHADOW_COLOR = (26, 26, 26)      # near-black (matches bg_dark)
VOX_HIGHLIGHT_COLOR = (255, 215, 0)  # gold accent
VOX_MIDTONE_TINT = (180, 140, 80)    # warm amber for mid-range


def apply_vox_treatment(
    raw_path: Path,
    out_path: Path,
    brand_colors: dict,
    subject_isolation: bool = False,
) -> Path:
    """
    Full Vox-style image treatment pipeline.

    subject_isolation=True triggers rembg background removal.
    Use only for portrait/headshot assets — NOT for full-scene archival photos.
    """
    img = Image.open(raw_path).convert("RGB")

    # ── Step 1: Exposure + contrast lift (editorial punch) ────────────────────
    img = ImageEnhance.Contrast(img).enhance(1.25)
    img = ImageEnhance.Brightness(img).enhance(0.92)   # slight underexposure = gritty
    img = ImageEnhance.Sharpness(img).enhance(1.1)

    # ── Step 2: Duotone mapping ───────────────────────────────────────────────
    # Convert to grayscale as the source luminance map
    gray = ImageOps.grayscale(img)
    shadow_rgb = brand_colors.get("bg_dark_rgb", VOX_SHADOW_COLOR)
    highlight_rgb = brand_colors.get("accent_rgb", VOX_HIGHLIGHT_COLOR)

    palette = []
    for i in range(256):
        t = i / 255.0
        r = int(shadow_rgb[0] + (highlight_rgb[0] - shadow_rgb[0]) * t)
        g = int(shadow_rgb[1] + (highlight_rgb[1] - shadow_rgb[1]) * t)
        b = int(shadow_rgb[2] + (highlight_rgb[2] - shadow_rgb[2]) * t)
        palette.extend([r, g, b])

    gray_p = gray.convert("P")
    gray_p.putpalette(palette)
    duotone = gray_p.convert("RGB")

    # Blend duotone 65% + original 35% — preserves recognisable detail
    # while applying the editorial colour wash
    treated = Image.blend(img.convert("RGB"), duotone, alpha=0.65)

    # ── Step 3: Film grain overlay (subtle — σ=8) ─────────────────────────────
    grain = np.random.normal(0, 8, (treated.height, treated.width, 3)).astype(np.int16)
    arr = np.array(treated).astype(np.int16)
    arr = np.clip(arr + grain, 0, 255).astype(np.uint8)
    treated = Image.fromarray(arr)

    # ── Step 4: Vignette (darkens edges by 40%) ───────────────────────────────
    vignette = Image.new("L", treated.size, 0)
    # Radial gradient from centre (255) to edge (150)
    # Use a simple numpy radial mask
    cx, cy = treated.width / 2, treated.height / 2
    Y, X = np.ogrid[:treated.height, :treated.width]
    dist = np.sqrt((X - cx)**2 + (Y - cy)**2)
    max_dist = np.sqrt(cx**2 + cy**2)
    mask = np.clip(255 - (dist / max_dist) * 105, 150, 255).astype(np.uint8)
    vignette = Image.fromarray(mask)
    treated = Image.composite(treated, Image.new("RGB", treated.size, (0, 0, 0)), vignette)

    # ── Step 5 (optional): Background removal ────────────────────────────────
    if subject_isolation:
        try:
            from rembg import remove as rembg_remove
            rgba = treated.convert("RGBA")
            treated = rembg_remove(rgba)   # returns RGBA with transparent bg
            out_path = out_path.with_suffix(".png")  # must be PNG to preserve alpha
        except ImportError:
            logging.warning(
                "rembg not installed — skipping background removal for %s. "
                "Install with: pip install rembg",
                raw_path.name,
            )

    treated.save(out_path, quality=95)
    return out_path
```

#### When to apply subject isolation

Claude's search queries will occasionally specify portrait-type queries (e.g. "CEO headshot", "executive portrait"). Module 1 should detect these heuristically:

```python
PORTRAIT_KEYWORDS = {"ceo", "executive", "founder", "headshot", "portrait", "chairman"}

def _is_portrait_query(query: str) -> bool:
    return any(kw in query.lower() for kw in PORTRAIT_KEYWORDS)
```

For portrait assets: `subject_isolation=True` → save as PNG with transparent background.
For all other assets: `subject_isolation=False` → save as JPEG, full scene treatment only.

#### Asset record update

The `AssetRecord` model gains two new fields:

```python
class AssetRecord(BaseModel):
    ...  # existing fields
    raw_path: str              # original download before treatment
    treated_path: str          # post-processed Vox-style version
    subject_isolated: bool = False   # True if rembg was applied
```

> **Performance note**: The grain step uses NumPy, which adds ~50 ms per image. For a typical run
> of 20-30 downloaded assets this is ~1.5 s total — entirely acceptable. `rembg` with U-2-Net takes
> ~2–4 s per image on CPU; ~0.5 s on Apple Silicon MPS. It is only invoked for portrait queries.

---

## 4. Module 2 — `module_2_render.py`

### 4.1 Public API

```python
def render_stems(
    run_paths: RunPaths,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    model: str = "claude-sonnet-4-5",
) -> RenderManifest:
```

### 4.2 Scene Plan JSON Contract

Claude receives **structured context**, not the raw script, and returns this exact schema:

```json
{
  "project": {
    "width": 1920, "height": 1080, "fps": 30, "duration": 521.4
  },
  "scenes": [
    {
      "id": "scene_001",
      "start": 0.0,
      "duration": 34.2,
      "background": {
        "type": "archival_photo",
        "asset_id": "abc123def456",
        "motion": "slow_push"
      },
      "text": [
        {
          "content": "The market changed overnight",
          "start": 0.4,
          "duration": 2.5,
          "style": "vox_headline",
          "animation": "highlight_reveal"
        }
      ],
      "charts": [],
      "lower_thirds": []
    }
  ]
}
```

**Claude system prompt key constraint**:
```
You must only use asset_ids that exist in the provided asset_manifest.
You must only use background types from: [archival_photo, vox_background, paper_texture].
You must only use text styles from: [vox_headline, vox_caption, vox_stat_card, vox_lower_third].
You must only use motion values from: [slow_push, slow_pan_left, slow_pan_right, hard_cut, fade_in, fade_out].
You must only use animation values from: [highlight_reveal, type_on, number_tick, slide_up, lower_third_reveal, fade_in, fade_out].
```

### 4.3 Scene Plan Validation (Pydantic)

```python
class ScenePlan(BaseModel):
    project: ProjectConfig
    scenes: List[Scene]

    @validator("scenes")
    def validate_scenes(cls, scenes, values):
        # 1. No scene start+duration > project.duration
        # 2. No gaps > 0.1s between consecutive scenes
        # 3. All asset_ids exist in asset_manifest
        # 4. All text.content len < 120 chars
        # 5. Sum of scene durations within ±2s of voiceover duration
        # 6. Reject unknown component types and animation names
        ...
```

### 4.4 Component Design System — Full Definition

**Location**: `components/` folder at the repo root (permanent, version-controlled, never deleted).

This is the creative heart of the engine. Claude decides *which* components appear and *what data* they show. Python instantiates the approved Jinja2 templates with that data. HyperFrames renders the result. **Claude never touches HTML directly.**

---

#### 4.4.1 File Layout

```
components/
├── base.j2              ← HTML shell all components inherit from
├── vox_background.j2    ← full-bleed background layer (color or image)
├── vox_paper_texture.j2 ← grain/texture overlay (composited above background)
├── archival_photo.j2    ← treated archival/stock image with Ken Burns motion
├── vox_headline.j2      ← large bold statement text with highlight bar
├── vox_caption.j2       ← smaller explanatory text, left-aligned
├── vox_highlight.j2     ← animated yellow highlighter stroke over text
├── vox_stat_card.j2     ← single number + label card (e.g. "$41.46B Revenue")
├── vox_data_grid.j2     ← 2×N comparison table (Estimate vs Actual)
├── vox_axis_chart.j2    ← bar or line chart rendered in pure CSS/SVG
└── vox_lower_third.j2   ← name/title bar that slides up from bottom
```

#### 4.4.2 `base.j2` — The HTML Shell

Every component page inherits this shell. It sets up CSS design tokens from `brand_colors.json` and loads GSAP.

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=1920,height=1080">
  <style>
    /* ── Design tokens from brand_colors.json ── */
    :root {
      --color-bg:        {{ brand.bg_dark   | default('#1a1a1a') }};
      --color-primary:   {{ brand.primary   | default('#FFD700') }};
      --color-accent:    {{ brand.accent    | default('#FF4136') }};
      --color-text:      {{ brand.text      | default('#f0f0f0') }};
      --color-muted:     {{ brand.muted     | default('#888888') }};

      --font-headline:   'Helvetica Neue', Arial, sans-serif;
      --font-body:       'Inter', 'Helvetica Neue', sans-serif;

      --radius-card:     4px;
      --highlight-color: rgba(255, 215, 0, 0.55);  /* Vox yellow */
    }
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body {
      width: {{ project.width }}px;
      height: {{ project.height }}px;
      background: transparent;   /* transparent by default — background layer is separate */
      overflow: hidden;
      font-family: var(--font-body);
      color: var(--color-text);
    }
  </style>
  <!-- GSAP for animation hooks that HyperFrames captures frame-by-frame -->
  <script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>
</head>
<body>
  {% block content %}{% endblock %}
  <script>
    {% block animations %}{% endblock %}
  </script>
</body>
</html>
```

---

#### 4.4.3 Component Catalogue

Each component below is a Jinja2 `{% extends "base.j2" %}` template. Python passes a context dict built from the validated scene plan.

---

**`vox_background.j2`** — Solid colour or gradient background (opaque, V1 layer)

```html
{% extends "base.j2" %}
{% block content %}
<div id="bg" style="
  width:100%; height:100%;
  background: {{ bg_color | default('var(--color-bg)') }};
  {% if gradient %}
  background: linear-gradient({{ gradient.angle }}deg,
    {{ gradient.from }}, {{ gradient.to }});
  {% endif %}
"></div>
{% endblock %}
{% block animations %}
gsap.from("#bg", { opacity: 0, duration: {{ fade_duration | default(0.3) }} });
{% endblock %}
```
*Python context keys*: `bg_color`, `gradient{angle,from,to}`, `fade_duration`

---

**`archival_photo.j2`** — Treated image with Ken Burns motion (background layer)

```html
{% extends "base.j2" %}
{% block content %}
<div id="photo-wrap" style="width:100%;height:100%;overflow:hidden;position:relative;">
  <img id="photo"
    src="{{ asset_path }}"
    style="width:110%;height:110%;object-fit:cover;position:absolute;
           top:-5%;left:-5%;will-change:transform;"
  >
  <!-- dark overlay for text readability -->
  <div style="position:absolute;inset:0;
    background:linear-gradient(to bottom,
      rgba(0,0,0,0.1) 0%, rgba(0,0,0,0.55) 100%);"></div>
</div>
{% endblock %}
{% block animations %}
/* Ken Burns — motion type comes from scene_plan.background.motion */
{% if motion == "slow_push" %}
gsap.from("#photo", { scale: 1.08, duration: {{ duration }}, ease: "none" });
{% elif motion == "slow_pan_left" %}
gsap.from("#photo", { x: 80, duration: {{ duration }}, ease: "none" });
{% elif motion == "slow_pan_right" %}
gsap.from("#photo", { x: -80, duration: {{ duration }}, ease: "none" });
{% endif %}
{% endblock %}
```
*Python context keys*: `asset_path`, `motion`, `duration`

---

**`vox_paper_texture.j2`** — Grain overlay (transparent, sits above background)

```html
{% extends "base.j2" %}
{% block content %}
<div style="
  width:100%; height:100%;
  background-image: url('{{ texture_path }}');
  background-size: cover;
  opacity: {{ opacity | default(0.07) }};
  mix-blend-mode: overlay;
  pointer-events: none;
"></div>
{% endblock %}
```
*Python context keys*: `texture_path` (→ `assets/global/paper_texture.jpg`), `opacity`

---

**`vox_headline.j2`** — Large statement text with animated highlight bar

```html
{% extends "base.j2" %}
{% block content %}
<div id="headline-wrap" style="
  position:absolute;
  left: {{ x | default(80) }}px;
  top:  {{ y | default(480) }}px;
  max-width: {{ max_width | default(1100) }}px;
">
  <!-- Yellow highlight bar (Vox signature) -->
  <div id="hl-bar" style="
    height:8px; background:var(--color-primary);
    width:0; margin-bottom:18px;
  "></div>
  <h1 id="headline" style="
    font-family: var(--font-headline);
    font-size: {{ font_size | default(72) }}px;
    font-weight: 800;
    line-height: 1.1;
    color: var(--color-text);
    letter-spacing: -1px;
    opacity: 0;
  ">{{ content }}</h1>
</div>
{% endblock %}
{% block animations %}
/* animation = "highlight_reveal" */
var tl = gsap.timeline({ delay: {{ start | default(0) }} });
{% if animation == "highlight_reveal" %}
tl.to("#hl-bar",    { width: "{{ bar_width | default('640px') }}", duration: 0.4, ease: "power2.out" })
  .to("#headline",  { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, "-=0.1");
{% elif animation == "fade_in" %}
tl.to("#headline",  { opacity: 1, duration: 0.6 });
{% elif animation == "slide_up" %}
gsap.from("#headline", { y: 60, opacity: 0, duration: 0.6, ease: "power3.out",
  delay: {{ start | default(0) }} });
{% endif %}
{% endblock %}
```
*Python context keys*: `content`, `x`, `y`, `font_size`, `animation`, `start`, `duration`, `max_width`, `bar_width`

---

**`vox_caption.j2`** — Secondary explanatory text

```html
{% extends "base.j2" %}
{% block content %}
<p id="caption" style="
  position:absolute;
  left: {{ x | default(80) }}px;
  top:  {{ y | default(600) }}px;
  max-width: {{ max_width | default(860) }}px;
  font-size: {{ font_size | default(32) }}px;
  font-weight: 400;
  color: var(--color-muted);
  line-height: 1.5;
  opacity: 0;
">{{ content }}</p>
{% endblock %}
{% block animations %}
gsap.to("#caption", { opacity: 1, duration: 0.5, delay: {{ start | default(0.3) }} });
{% endblock %}
```

---

**`vox_highlight.j2`** — Animated yellow marker stroke drawn over a word/phrase

```html
{% extends "base.j2" %}
{% block content %}
<div style="position:absolute; left:{{ x }}px; top:{{ y }}px;">
  <span id="hl-text" style="
    font-size:{{ font_size | default(56) }}px;
    font-weight:700; color:var(--color-text); position:relative;
  ">{{ content }}
    <span id="hl-stroke" style="
      position:absolute; left:0; bottom:2px;
      height:14px; width:0;
      background:var(--color-primary); opacity:0.6;
      z-index:-1;
    "></span>
  </span>
</div>
{% endblock %}
{% block animations %}
var tl = gsap.timeline({ delay: {{ start | default(0) }} });
tl.to("#hl-stroke", { width: "100%", duration: 0.35, ease: "power2.out" });
{% endblock %}
```

---

**`vox_stat_card.j2`** — Single big number with label (e.g. EPS beat)

```html
{% extends "base.j2" %}
{% block content %}
<div id="stat-card" style="
  position:absolute; left:{{ x }}px; top:{{ y }}px;
  background: rgba(255,255,255,0.06);
  border: 1px solid rgba(255,215,0,0.3);
  border-radius: var(--radius-card);
  padding: 32px 48px;
  min-width: 320px;
  opacity: 0;
">
  <div style="font-size:14px; font-weight:600; letter-spacing:2px;
    text-transform:uppercase; color:var(--color-primary); margin-bottom:12px;">
    {{ label }}
  </div>
  <div id="stat-number" style="
    font-size: {{ number_size | default(80) }}px;
    font-weight: 800; font-family: var(--font-headline);
    color: var(--color-text); line-height:1;
  ">{{ prefix | default('') }}{{ value }}{{ suffix | default('') }}</div>
  {% if subtext %}
  <div style="font-size:18px; color:var(--color-muted); margin-top:10px;">{{ subtext }}</div>
  {% endif %}
</div>
{% endblock %}
{% block animations %}
/* animation = "number_tick" counts up from 0 to value */
{% if animation == "number_tick" %}
gsap.to("#stat-card", { opacity: 1, duration: 0.4, delay: {{ start | default(0) }} });
var obj = { val: 0 };
gsap.to(obj, {
  val: {{ raw_value }}, duration: 1.2, ease: "power2.out",
  delay: {{ start | default(0) }} + 0.3,
  onUpdate: function() {
    document.getElementById("stat-number").textContent =
      "{{ prefix | default('') }}" + obj.val.toFixed({{ decimals | default(2) }}) + "{{ suffix | default('') }}";
  }
});
{% else %}
gsap.to("#stat-card", { opacity: 1, y: 0, duration: 0.5,
  delay: {{ start | default(0) }} });
{% endif %}
{% endblock %}
```
*Python context keys*: `label`, `value`, `raw_value`, `prefix`, `suffix`, `subtext`, `animation`, `start`, `x`, `y`, `number_size`, `decimals`

---

**`vox_data_grid.j2`** — Estimate vs Actual comparison table

```html
{% extends "base.j2" %}
{% block content %}
<div id="data-grid" style="
  position:absolute; left:{{ x | default(80) }}px; top:{{ y | default(300) }}px;
  opacity:0;
">
  <table style="border-collapse:collapse; font-size:28px;">
    <thead>
      <tr>
        {% for col in columns %}
        <th style="padding:12px 32px; text-align:right;
          font-size:13px; letter-spacing:2px; text-transform:uppercase;
          color:var(--color-primary); border-bottom:1px solid rgba(255,255,255,0.15);">
          {{ col }}
        </th>
        {% endfor %}
      </tr>
    </thead>
    <tbody>
      {% for row in rows %}
      <tr id="row-{{ loop.index }}">
        {% for cell in row %}
        <td style="padding:16px 32px; text-align:right;
          color:{% if loop.last %}var(--color-primary){% else %}var(--color-text){% endif %};
          font-weight:{% if loop.last %}700{% else %}400{% endif %};">
          {{ cell }}
        </td>
        {% endfor %}
      </tr>
      {% endfor %}
    </tbody>
  </table>
</div>
{% endblock %}
{% block animations %}
gsap.to("#data-grid", { opacity:1, duration:0.4, delay: {{ start | default(0) }} });
/* Stagger rows in */
gsap.from("[id^='row-']", {
  x: -30, opacity: 0, duration: 0.4,
  stagger: 0.1, delay: {{ start | default(0) }} + 0.3
});
{% endblock %}
```
*Python context keys*: `columns` (list of header strings), `rows` (list of lists), `x`, `y`, `start`

---

**`vox_axis_chart.j2`** — SVG bar chart (pure SVG, no external lib)

```html
{% extends "base.j2" %}
{% block content %}
<div id="chart-wrap" style="position:absolute;left:{{ x }}px;top:{{ y }}px;opacity:0;">
  <div style="font-size:14px;letter-spacing:2px;text-transform:uppercase;
    color:var(--color-primary);margin-bottom:16px;">{{ title }}</div>
  <svg width="{{ svg_width | default(700) }}" height="{{ svg_height | default(320) }}">
    {% set max_val = bars | map(attribute='value') | max %}
    {% for bar in bars %}
    {% set bar_h = (bar.value / max_val) * 260 %}
    {% set bar_x = loop.index0 * (( svg_width | default(700)) / bars|length) + 20 %}
    <rect id="bar-{{ loop.index }}"
      x="{{ bar_x }}" y="{{ 280 - bar_h }}"
      width="{{ (svg_width | default(700)) / bars|length - 24 }}" height="0"
      fill="{% if bar.highlight %}var(--color-primary){% else %}rgba(255,255,255,0.25){% endif %}"
      rx="2"
    />
    <text x="{{ bar_x + 30 }}" y="310"
      text-anchor="middle" fill="var(--color-muted)" font-size="14">
      {{ bar.label }}
    </text>
    {% endfor %}
  </svg>
</div>
{% endblock %}
{% block animations %}
gsap.to("#chart-wrap", { opacity:1, duration:0.4, delay: {{ start | default(0) }} });
{% for bar in bars %}
{% set bar_h = (bar.value / bars | map(attribute='value') | max) * 260 %}
gsap.to("#bar-{{ loop.index }}", {
  height: {{ bar_h }},
  y: -{{ bar_h }},
  duration: 0.7, ease: "power2.out",
  delay: {{ start | default(0) }} + {{ loop.index0 * 0.08 }}
});
{% endfor %}
{% endblock %}
```
*Python context keys*: `title`, `bars` (list of `{label, value, highlight}`), `x`, `y`, `svg_width`, `svg_height`, `start`

---

**`vox_lower_third.j2`** — Sliding name/title bar from bottom

```html
{% extends "base.j2" %}
{% block content %}
<div id="l3" style="
  position:absolute;
  left:0; bottom:{{ bottom | default(80) }}px;
  display:flex; align-items:stretch;
  transform: translateY(120px);
  opacity:0;
">
  <!-- Accent bar -->
  <div style="width:6px; background:var(--color-primary);"></div>
  <!-- Text block -->
  <div style="background:rgba(0,0,0,0.78);padding:18px 32px;">
    <div style="font-size:{{ name_size | default(28) }}px;
      font-weight:700; color:var(--color-text);">{{ name }}</div>
    {% if title %}
    <div style="font-size:{{ title_size | default(18) }}px;
      color:var(--color-muted); margin-top:4px;">{{ title }}</div>
    {% endif %}
  </div>
</div>
{% endblock %}
{% block animations %}
/* animation = "lower_third_reveal" */
var tl = gsap.timeline({ delay: {{ start | default(0) }} });
tl.to("#l3", { y: 0, opacity: 1, duration: 0.45, ease: "power3.out" });
/* Hold for duration, then slide back out */
tl.to("#l3", { y: 120, opacity: 0, duration: 0.3, ease: "power2.in" },
  "+={{ hold_duration | default(3.0) }}");
{% endblock %}
```
*Python context keys*: `name`, `title`, `start`, `hold_duration`, `bottom`, `name_size`, `title_size`

---

#### 4.4.4 How Python Assembles Per-Scene HTML

Module 2 never writes raw HTML — it calls this assembler:

```python
from jinja2 import Environment, FileSystemLoader

COMPONENTS_DIR = Path(__file__).parent / "components"

def _render_component(
    template_name: str,
    context: dict,
    brand_colors: dict,
    project: dict,
) -> str:
    """
    Instantiate one Jinja2 component template and return rendered HTML string.
    brand_colors and project config are injected into every template automatically.
    """
    env = Environment(
        loader=FileSystemLoader(str(COMPONENTS_DIR)),
        autoescape=False,  # intentional: we control all template inputs
    )
    env.globals["brand"] = brand_colors
    env.globals["project"] = project
    tmpl = env.get_template(template_name)
    return tmpl.render(**context)


def build_scene_html(scene: dict, assets: dict, brand: dict, project: dict, out_dir: Path) -> dict:
    """
    Given one validated scene from scene_plan.json, write all HTML layer files.
    Returns a dict mapping layer name → html path for HyperFrames to consume.
    """
    sid = scene["id"]
    files = {}

    # ── Background layer (always present) ────────────────────────────────────
    bg = scene["background"]
    if bg["type"] == "archival_photo":
        asset = assets[bg["asset_id"]]
        html = _render_component("archival_photo.j2", {
            "asset_path": asset["treated_path"],
            "motion":     bg["motion"],
            "duration":   scene["duration"],
        }, brand, project)
    elif bg["type"] == "vox_background":
        html = _render_component("vox_background.j2", {
            "bg_color": bg.get("color", None),
            "gradient": bg.get("gradient", None),
        }, brand, project)
    elif bg["type"] == "paper_texture":
        html = _render_component("vox_paper_texture.j2", {
            "texture_path": str(Path("assets/global/paper_texture.jpg")),
            "opacity": bg.get("opacity", 0.07),
        }, brand, project)

    bg_path = out_dir / f"{sid}_background.html"
    bg_path.write_text(html)
    files["background"] = bg_path

    # ── Text layer (headlines + captions) ────────────────────────────────────
    text_parts = []
    for item in scene.get("text", []):
        if item["style"] == "vox_headline":
            text_parts.append(_render_component("vox_headline.j2", item, brand, project))
        elif item["style"] == "vox_caption":
            text_parts.append(_render_component("vox_caption.j2", item, brand, project))
        elif item["style"] == "vox_highlight":
            text_parts.append(_render_component("vox_highlight.j2", item, brand, project))

    if text_parts:
        # Wrap all text components inside one transparent base shell
        combined = _wrap_layers(text_parts, project)
        txt_path = out_dir / f"{sid}_text.html"
        txt_path.write_text(combined)
        files["text"] = txt_path

    # ── Charts layer (stat cards, grids, axis charts) ─────────────────────────
    chart_parts = []
    for item in scene.get("charts", []):
        tmpl = {
            "vox_stat_card":  "vox_stat_card.j2",
            "vox_data_grid":  "vox_data_grid.j2",
            "vox_axis_chart": "vox_axis_chart.j2",
        }.get(item["type"])
        if tmpl:
            chart_parts.append(_render_component(tmpl, item, brand, project))

    if chart_parts:
        chart_path = out_dir / f"{sid}_charts.html"
        chart_path.write_text(_wrap_layers(chart_parts, project))
        files["charts"] = chart_path

    # ── Lower thirds ─────────────────────────────────────────────────────────
    for item in scene.get("lower_thirds", []):
        lt_html = _render_component("vox_lower_third.j2", item, brand, project)
        lt_path = out_dir / f"{sid}_lower_third.html"
        lt_path.write_text(lt_html)
        files["lower_third"] = lt_path

    return files
```

#### 4.4.5 Component Validation Rules (enforced before rendering)

| Rule                                                                     | What it prevents                                 |
| ------------------------------------------------------------------------ | ------------------------------------------------ |
| `template_name` must be in `APPROVED_COMPONENTS` set                     | Claude hallucinating unsupported component names |
| All `asset_id` refs cross-checked against `asset_manifest.json`          | Broken image paths crashing HyperFrames          |
| `content` text ≤ 120 chars per text element                              | Overflow outside canvas bounds                   |
| `animation` value must be in `APPROVED_ANIMATIONS` set                   | GSAP animation names that don't exist            |
| `start` + `duration` ≤ `scene.duration`                                  | Text appearing after scene ends                  |
| `x`, `y` coordinates within `[0, project.width]` / `[0, project.height]` | Off-canvas elements                              |

```python
APPROVED_COMPONENTS = {
    "vox_background", "vox_paper_texture", "archival_photo",
    "vox_headline", "vox_caption", "vox_highlight",
    "vox_stat_card", "vox_data_grid", "vox_axis_chart", "vox_lower_third",
}

APPROVED_ANIMATIONS = {
    "slow_push", "slow_pan_left", "slow_pan_right",
    "hard_cut", "fade_in", "fade_out",
    "highlight_reveal", "type_on", "number_tick",
    "slide_up", "lower_third_reveal",
}
```

### 4.5 HyperFrames Invocation

```python
def _check_hyperframes() -> None:
    """Probe for npx and hyperframes before any render attempt."""
    result = subprocess.run(["npx", "hyperframes", "--version"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(
            "HyperFrames CLI not found. Run: npm install -g hyperframes\n"
            "Requires Node.js ≥18 and npx in PATH."
        )

def _render_webm(html_path: Path, output_path: Path, duration: float) -> None:
    """WebM alpha fallback — exact command shape from spec."""
    subprocess.run([
        "npx", "hyperframes", "render",
        "--input", str(html_path),
        "--output", str(output_path),
        "--format", "webm",
        "--duration", str(duration),
        "--fps", str(fps),
        "--width", str(width),
        "--height", str(height),
    ], check=True, timeout=300)
```

**Render strategy**:
1. Background: attempt ProRes 4444 MOV → fall back to H.264 MP4 (opaque)
2. Text/Charts/Captions: attempt WebM alpha → log warning if HyperFrames doesn't support alpha on this platform

### 4.6 ffprobe Verification

After each render, run:
```python
def _ffprobe_verify(path: Path, expected_fps: int, expected_duration: float) -> dict:
    result = subprocess.run([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", str(path)
    ], capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    # Assert: duration within ±1s, fps matches, resolution matches
    # Check codec_name for "prores" or alpha streams (pix_fmt contains "a")
    return data
```

---

## 5. Module 3 — `module_3_timeline.py`

### 5.1 Public API

```python
def build_timeline(run_paths: RunPaths) -> TimelineExports:
    """Returns paths to .otio, fcp7.xml, and optionally .fcpxml."""
```

### 5.2 OTIO Track Stack (top → bottom in editor)

```
V4  captions_layer.webm   — transparent overlay  (optional, add if file exists)
V3  text_layer.webm       — transparent overlay
V2  charts_layer.webm     — transparent overlay
V1  background_layer.mp4  — opaque video
A1  voiceover.mp3         — audio only, no video
```

> **Why this order matters for CapCut/FCP-style editors**: Higher V-tracks composite over lower
> tracks. Background must be opaque so editors don't show a black void beneath transparent stems.
> Text must sit above charts so stat cards never occlude subtitles. Captions sit highest because
> they must always be legible regardless of the visual layer beneath.

### 5.3 OTIO Construction

```python
import opentimelineio as otio

timeline = otio.schema.Timeline(name=f"Vox Daily {date}")
stack = otio.schema.Stack()

# A1 audio
audio_track = otio.schema.Track(name="A1_voiceover", kind=otio.schema.TrackKind.Audio)
audio_clip = otio.schema.Clip(
    name="voiceover",
    media_reference=otio.schema.ExternalReference(target_url=str(voiceover_path)),
    source_range=otio.opentime.TimeRange(
        start_time=otio.opentime.RationalTime(0, fps),
        duration=otio.opentime.RationalTime(total_frames, fps),
    )
)
audio_track.append(audio_clip)

# V1-V4 video tracks (pattern repeats per stem)
# ...

stack.append(audio_track)
timeline.tracks = stack

# Export
otio.adapters.write_to_file(timeline, str(otio_path))       # .otio
otio.adapters.write_to_file(timeline, str(fcp7_path))        # fcp7xml adapter
# FCPXML: try/except ImportError or adapter lookup failure → log warning, skip
```

### 5.4 Timecode Consistency Rule

All clips must use the **same rational time base** as the project `fps`. Never mix 29.97 and 30.
Use `otio.opentime.RationalTime(frames, fps)` everywhere. Avoid float seconds directly.

---

## 6. Module 4 — `make_daily_video.py`

### 6.1 CLI Interface

```
python make_daily_video.py [OPTIONS]

Options:
  --date YYYY-MM-DD          Run date (default: today)
  --script PATH              Override source narration.txt
  --voiceover PATH           Override source voiceover_full.mp3
  --timing PATH              Override source tts_chunks.json
  --skip-fetch               Skip asset downloading (use existing dynamic/)
  --skip-render              Skip HyperFrames rendering (use existing stems)
  --model MODEL              Claude model (default: claude-sonnet-4-5)
  --fps INT                  Frame rate (default: 30)
  --width INT                Width (default: 1920)
  --height INT               Height (default: 1080)
```

### 6.2 Execution Sequence with Gate Checks

```python
def main():
    args = parse_args()
    log = setup_logging()

    # Gate 1: verify upstream outputs exist
    assert_upstream_outputs(args)

    # Stage 1: Asset preparation
    log.info("=== STAGE 1: Asset Preparation ===")
    run_paths = module_1_assets.prepare_run(...)
    log.info("Run directory: %s", run_paths.run_dir)

    # Stage 2: Visual rendering
    if not args.skip_render:
        log.info("=== STAGE 2: Visual Rendering ===")
        render_manifest = module_2_render.render_stems(run_paths, ...)
    else:
        log.warning("--skip-render: using existing stems in %s", run_paths.run_dir / "rendered_stems")
        render_manifest = load_existing_render_manifest(run_paths)

    # Stage 3: Timeline assembly
    log.info("=== STAGE 3: Timeline Assembly ===")
    exports = module_3_timeline.build_timeline(run_paths)

    # Final summary
    print("\n✅ Video engine complete.")
    print(f"   Run dir:  {run_paths.run_dir}")
    print(f"   OTIO:     {exports.otio}")
    print(f"   FCP7 XML: {exports.fcp7_xml}")
    if exports.fcpxml:
        print(f"   FCPXML:   {exports.fcpxml}")
```

---

## 7. Requirements Additions

Add this block to the **end** of `requirements.txt` (do not remove existing lines):

```
# ── Video Engine ──────────────────────────────────────────────────────────────
opentimelineio>=0.16.0,<1.0.0
pydantic>=2.7.0,<3.0.0
tenacity>=8.3.0,<10.0.0
Jinja2>=3.1.0,<4.0.0
openai-whisper>=20231117          # mandatory for word-level timestamp alignment
numpy>=1.26.0,<3.0.0             # image grain + vignette processing
Pillow>=10.3.0,<12.0.0           # Vox-style image treatment pipeline
# rembg>=2.0.57,<3.0.0           # optional: background removal for portrait assets
#   install with: pip install rembg
#   requires: pip install onnxruntime (CPU) or onnxruntime-silicon (Apple Silicon)
```

> **Note**: `requests`, `python-dotenv`, and `anthropic` are already present.
> `google-genai` is kept untouched — it is used by upstream `harvester.py`.

---

## 8. `.env` Keys Required

```bash
# Existing (upstream pipeline)
ANTHROPIC_API_KEY=sk-ant-...
ELEVENLABS_API_KEY=...

# New (video engine)
PEXELS_API_KEY=...          # free tier: 200 req/hour
WIKIMEDIA_EMAIL=you@domain.com   # required by Wikimedia API policy (User-Agent)
```

---

## 9. Build Sequence (Prioritized)

Build in this order to preserve testability at each gate:

| Phase  | What to build                                                                | Test condition                                                                                   |
| ------ | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| **P0** | `RunPaths` dataclass + run-dir creation in M1                                | `python module_1_assets.py` creates `runs/YYYY-MM-DD/`                                           |
| **P1** | Whisper transcription + chunk alignment → `timing_manifest.json`             | 15 segments with `start_seconds`, `end_seconds`; total duration ≤ ±0.5 s of ffprobe mp3 duration |
| **P2** | Claude search query call + Wikimedia fetch + Vox treatment                   | At least 3 images in `dynamic/`, each with `_raw` + treated version                              |
| **P3** | Pexels fetch + portrait detection + rembg (optional) + `asset_manifest.json` | Manifest has `treated_path`, `subject_isolated` fields                                           |
| **P4** | Claude scene plan generation (M2)                                            | Valid JSON output matching `ScenePlan` schema                                                    |
| **P5** | Jinja2 HTML template rendering                                               | `html/` folder contains per-scene HTML files                                                     |
| **P6** | HyperFrames probe + render call (with `--skip-render` bypass)                | `rendered_stems/background_layer.mp4` exists + ffprobe pass                                      |
| **P7** | OTIO timeline construction (M3)                                              | `timeline.otio` loads without error in Python                                                    |
| **P8** | FCP7 XML + FCPXML export                                                     | XML files open without parse errors                                                              |
| **P9** | `make_daily_video.py` orchestrator + CLI flags                               | Full `python make_daily_video.py --skip-render` runs end-to-end                                  |

---

## 10. Critical Integration Notes for This Repo

1. **`tts_chunks.json` format**: the video engine must consume `elevenlabs_quality_chunks.chunks[]` 
   (the 15 narrative segments), **not** `google_cloud_sync_chunks` (which are just byte-capped splits
   of the same text without semantic meaning).

2. **ElevenLabs tags must be stripped** before writing `script.txt` into the run folder.
   Use the existing `writer.strip_elevenlabs_tags()` function — import it from `writer.py`.

3. **`voiceover_full.mp3` is ~7.8 MB** (verified). ffprobe will give the ground-truth duration
   (approximately 7-9 minutes based on `writer.py`'s WPM target). Use this duration as the
   authoritative `project.duration` for the scene plan.

4. **The `narrative_mode.txt` file** (produced by `writer.py`) should be read in Module 2 to
   influence the visual tone: `bear_pressure` → darker palette, more red data cards;
   `bull_breakout` → warmer tones, growth chart emphasis. Pass the mode into the Claude scene
   plan prompt for tonal consistency.

5. **Do not import `selector.py`, `harvester.py`, or `voiceover.py`** from the video engine.
   The engine is purely a consumer of their artifacts, not a peer module.

6. **`assets/global/`** does not exist yet in this repo. Module 1 must create it if absent
   and write a default `brand_colors.json` with Vox-style palette on first run:
   ```json
   {"primary": "#FFD700", "bg_dark": "#1a1a1a", "text": "#f0f0f0", "accent": "#FF4136"}
   ```
