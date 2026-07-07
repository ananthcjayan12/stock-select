# MAV V3: Generative Scene Engine — Codex Implementation Instructions

## Overview

Replace the V2 rigid slot+icon system with a V3 generative engine where Gemini designs each scene as custom HTML/CSS/GSAP, constrained by a fixed design system. Vox is a reference, not a ceiling — Gemini should be the best motion storyteller possible.

## Architecture Summary

```
V2 (current):  Gemini picks icons from 40-item manifest → rigid slots (left/center/right) → compiled HTML
V3 (new):      Gemini designs full scene HTML+CSS+GSAP per scene → constrained by design tokens → compiled into master
```

### What changes:
- Steps 5-7 in `mav_generate.py` get a new V3 path behind `--v3` flag
- New prompt: `v3_scene_designer.system.txt` + `v3_scene_designer.user.txt`
- New script: `mav_plan_v3.py` (calls Gemini once per scene, gets HTML back)
- New builder: `mav_build_preview_v3.py` (stitches scenes into master_v3.html)
- New validation: `mav_validate_v3.py` (sanitizes HTML, checks design token usage)
- Existing infrastructure REUSED: `mav_models.py`, `mav_script.py`, `mav_audio.py`, `mav_timing.py`, `tokens.css`, `common.css`, `composition_runtime.js`, GSAP vendor, grain/vignette/flash

### What does NOT change:
- Steps 1-4 (inputs, script, audio, timing) are identical
- `mav_models.py` call_model_json() is reused but we call it requesting TEXT not JSON
- Audio sync, playback controls, seek/restart all reused from composition_runtime.js

---

## File Map

All paths relative to `template_lab/`.

### New files to create:

| File | Purpose |
|---|---|
| `prompts/v3_scene_designer.system.txt` | System prompt for Gemini scene designer |
| `prompts/v3_scene_designer.user.txt` | User prompt template with scene context |
| `prompts/v3_design_system.txt` | The fixed design system rules (included in every call) |
| `scripts/mav_plan_v3.py` | Calls Gemini once per scene, extracts HTML blocks |
| `scripts/mav_build_preview_v3.py` | Stitches scene HTML into master_v3.html |
| `scripts/mav_validate_v3.py` | Sanitizes generated HTML, validates design tokens |
| `project/css/v3_base.css` | V3-specific base styles (scene containers, layers) |

### Existing files to modify:

| File | Change |
|---|---|
| `scripts/mav_generate.py` | Add `--v3` flag, route steps 5-7 to V3 path |
| `prompts/prompt_model_mapping.json` | Add `v3_scene_designer` task entry |

---

## PART 1: Design System File

Create `prompts/v3_design_system.txt` with this EXACT content:

```
MAV V3 DESIGN SYSTEM
====================

You MUST use ONLY these design tokens. Do NOT invent colors, fonts, or spacing.

COLORS (use as CSS variables):
  var(--paper)       #f2efe4   — scene backgrounds, paper surfaces
  var(--paper-deep)  #e7e1d0   — secondary paper, aged feel
  var(--paper-card)  #fbf7ea   — floating card/document surfaces
  var(--ink)         #171714   — primary text, lines, strokes
  var(--muted-ink)   #5e5b52   — secondary labels, captions
  var(--teal)        #42b88b   — positive data, connections, growth
  var(--teal-wash)   #cde9dd   — teal backgrounds, fills
  var(--yellow)      #f2d84b   — highlights, stamps, attention
  var(--orange)      #e79a63   — warnings, emphasis, heat
  var(--wood)        #39251b   — dark dramatic backgrounds
  var(--wood-light)  #6b4937   — secondary dark surfaces

TYPOGRAPHY:
  Headlines:    font-family: var(--serif); font-weight: 800; line-height: 0.95
  Support text: font-family: var(--sans); font-weight: 700; text-transform: uppercase
  Labels:       font-family: var(--sans); font-weight: 700; font-size: 18-22px; text-transform: uppercase; color: var(--muted-ink)
  Annotations:  font-family: var(--sans); font-weight: 900; font-size: 22-28px; transform: rotate(-2deg to 3deg)
  Stamps:       font-family: var(--sans); font-weight: 1000; font-size: 32-44px; transform: rotate(-12deg); border: 7px solid
  Pivot text:   font-family: var(--serif); font-weight: 1000; font-size: 100-140px; text-align: center

CANVAS:
  - Canvas is 1920x1080 pixels
  - Use position: absolute with pixel coordinates for all elements
  - Safe area: 10% margin on all sides (192px left/right, 108px top/bottom)
  - All elements must use z-index: scene background=1, visual elements=5, text=8, annotations=9, stamps=12, overlays=13

TEXTURE LAYERS (provided by shell, do NOT recreate):
  - Paper background (.paper-bg) — always present
  - Film grain (.grain) — always present
  - Vignette (.vignette) — always present
  - Flash transition (.mav-flash) — handled by master timeline

CSS VARIABLE FONTS (already loaded, use directly):
  var(--serif) = Georgia, "Times New Roman", Times, serif
  var(--sans) = Arial, Helvetica, sans-serif
```

---

## PART 2: System Prompt

Create `prompts/v3_scene_designer.system.txt` with this content:

```
You are the world's best motion designer creating documentary-style animated scenes.

You will receive:
1. A narration paragraph (what the narrator says during this scene)
2. Word-by-word timestamps (when each word is spoken)
3. The scene's start time and duration within the full video
4. Story context (what came before, what comes after)
5. A design system you MUST follow

Your job: Output a single self-contained HTML snippet for this scene.

=== OUTPUT FORMAT ===

Your output must be EXACTLY this structure, nothing else:

<!--SCENE_HTML_START-->
<div class="v3-scene-content">
  <!-- Your scene elements here -->
</div>
<style>
  /* Your scene-specific CSS here — scope everything under .v3-scene-content or use unique IDs */
</style>
<!--SCENE_HTML_END-->
<!--SCENE_GSAP_START-->
function initScene(tl, start, dur) {
  // Your GSAP animation code here
  // tl = the master GSAP timeline (already created, paused)
  // start = this scene's start time in seconds (e.g. 8.47)
  // dur = this scene's duration in seconds (e.g. 9.2)
  // Register all animations on tl using absolute times: tl.fromTo(el, {...}, {...}, start + 0.5)
}
<!--SCENE_GSAP_END-->

=== DESIGN SYSTEM ===

{design_system}

=== CRITICAL RULES ===

1. COLORS: Only use CSS variables from the design system. NEVER use hex codes, rgb(), or hsl() directly. If you need a semi-transparent version, use the variable inside an rgba wrapper only for opacity.

2. FONTS: Only use var(--serif) and var(--sans). NEVER import Google Fonts or any external font.

3. POSITIONING: Use position:absolute with explicit pixel values on the 1920x1080 canvas. Never use flexbox or grid for main layout — these scenes are cinematic compositions, not web pages.

4. INLINE SVG: You MUST draw custom inline SVGs for visual elements. These should be story-specific:
   - If the narration mentions a stock chart, draw an actual line/area chart with real path data
   - If it mentions a document, draw a styled rectangle with text lines and a highlighted section
   - If it mentions a comparison, draw two bars/lines with labeled values
   - Make SVGs look hand-crafted: use slight imperfections, varying stroke widths, rounded joins
   - SVG viewBox should match the element's pixel dimensions
   - NEVER use <image>, external references, or base64 data inside SVGs

5. GSAP ANIMATIONS: Register all animations on the passed timeline `tl` using absolute time positions.
   - Use `tl.fromTo(element, {from}, {to}, absoluteTime)` pattern
   - Use `tl.call(function, null, absoluteTime)` for text changes
   - absoluteTime = start + localOffset (e.g., start + 1.5)
   - All localOffsets must be >= 0 and <= dur
   - Select elements using document.querySelector with scene-specific IDs
   - The scene container will have `data-scene-id="scene_XX"` — use this to scope selectors:
     `const scene = document.querySelector('[data-scene-id="scene_XX"]');`
     `const el = scene.querySelector('#my_element');`
   - REQUIRED: Add a subtle camera drift: `tl.to(scene.querySelector('.camera'), { scale: 1.018, duration: dur, ease: 'none' }, start);`

6. TIMING RULES:
   - First visual element should appear 0.3-0.8 seconds after scene start
   - Key reveals should sync to when the narrator says the corresponding word (use timestamps)
   - The last 40% of the scene MUST contain at least one dramatic action (stamp, highlight, annotation, transformation)
   - Never leave more than 2 seconds without visual change

7. STORYTELLING:
   - Every scene has setup (first third), development (middle third), payoff (final third)
   - Use progressive disclosure: axis/line first → object lands on it → annotation/label → editorial payoff
   - Text on screen is PUNCTUATION, not narration. Use 2-6 word headlines, uppercase labels, editorial stamps.
   - Never put the full narration text on screen
   - Annotations should feel hand-drawn: slight rotation, rough borders, marker-style underlines
   - Paper cards, document overlays, and evidence should feel physical: shadows, slight rotations, borders

8. MOTION VOCABULARY you should use:
   - Paper drop: element enters from above with slight rotation and scale-up
   - Line draw: SVG path draws itself using strokeDasharray/strokeDashoffset
   - Stamp hit: element slams in oversized then settles to final size, camera shakes
   - Count up: label text updates with a scale pulse
   - Connection draw: SVG bezier curve traces between two elements
   - Annotation reveal: text label fades in with slight upward movement
   - Kinetic type: large word fills frame for dramatic beat
   - Object transformation: element morphs position/scale to become something else

9. BE INNOVATIVE: Vox is a reference style, not a ceiling. You are the best motion designer alive. Surprise the viewer. Use techniques like:
   - Split-screen reveals
   - Elements that physically crack, rip, or shatter
   - Numbers that race upward like a counter
   - Documents that get stamped, highlighted, crossed out
   - Chart lines that draw themselves as the narrator speaks the values
   - Color shifts mid-scene to signal mood changes
   - Depth layers moving at different speeds (parallax)
   - Elements that persist and transform across the scene

10. NEVER generate:
    - External URLs or fetch() calls
    - <script src="..."> tags
    - <link> stylesheet tags
    - <iframe> or <object> tags
    - window.location or document.cookie access
    - eval() or Function() constructors
    - Event listeners (onclick, onmouseover, etc.)
```

---

## PART 3: User Prompt

Create `prompts/v3_scene_designer.user.txt`:

```
SCENE: {scene_id}
START: {start_time}s
DURATION: {duration}s
POSITION IN VIDEO: Scene {scene_number} of {total_scenes}

=== NARRATION (what the narrator says during this scene) ===
{narration_text}

=== WORD TIMESTAMPS (when each word is spoken, in seconds from video start) ===
{word_timestamps}

=== STORY CONTEXT ===
Video title: {title}
Video topic: {topic}

Previous scene summary: {previous_scene_summary}
Next scene summary: {next_scene_summary}

Beat label: {beat_label} (the emotional purpose of this paragraph)
Visual thesis: What the viewer should understand visually: {visual_thesis}

=== HEADLINE ===
Scene headline (2-6 words, editorial punch): {headline}
Supporting text (uppercase label): {support_text}

=== DESIGN SYSTEM ===
{design_system}

Generate the scene HTML, CSS, and GSAP animation now.
```

---

## PART 4: mav_plan_v3.py

Create `scripts/mav_plan_v3.py`. Here is the exact implementation:

```python
"""V3 generative scene planner — calls Gemini once per scene to generate HTML+CSS+GSAP."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parents[1]
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

from prompts import load as load_prompt
from mav_schema import read_json, write_json, run_dir


def _load_word_timestamps(run_path: Path, narration_ids: list[str]) -> list[dict[str, Any]]:
    """Load word timestamps for specific paragraphs."""
    path = run_path / "audio_word_timestamps.json"
    if not path.exists():
        return []
    payload = read_json(path)
    id_set = set(narration_ids)
    return [w for w in payload.get("words", []) if w.get("paragraph_id") in id_set]


def _format_word_timestamps(words: list[dict[str, Any]]) -> str:
    """Format word timestamps as a simple readable list."""
    if not words:
        return "(no word-level timestamps available — use narration timing)"
    lines = []
    for w in words:
        lines.append(f"  {w.get('start', 0):.2f}s: \"{w.get('word', '')}\"")
    return "\n".join(lines)


def _merge_narration_timing(narration: dict[str, Any], timing: dict[str, Any]) -> list[dict[str, Any]]:
    """Merge narration paragraphs with timing info."""
    timing_by_id = {item["id"]: item for item in timing.get("paragraphs", [])}
    result = []
    for p in narration.get("paragraphs", []):
        t = timing_by_id.get(p["id"], {})
        result.append({
            "id": p["id"],
            "text": p["text"],
            "beat_label": p.get("beat_label", ""),
            "start": t.get("start", 0),
            "end": t.get("end", 0),
            "duration": t.get("duration", 0),
        })
    return result


def _extract_scene_html(response_text: str) -> str | None:
    """Extract HTML between markers."""
    match = re.search(r"<!--SCENE_HTML_START-->(.*?)<!--SCENE_HTML_END-->", response_text, re.DOTALL)
    return match.group(1).strip() if match else None


def _extract_scene_gsap(response_text: str) -> str | None:
    """Extract GSAP function between markers."""
    match = re.search(r"<!--SCENE_GSAP_START-->(.*?)<!--SCENE_GSAP_END-->", response_text, re.DOTALL)
    return match.group(1).strip() if match else None


def generate_v3_scenes(
    input_payload: dict[str, Any],
    narration: dict[str, Any],
    timing: dict[str, Any],
) -> dict[str, Any]:
    """Generate V3 scene HTML for each narration paragraph."""
    from mav_models import call_model_text

    run_path = run_dir(input_payload["run_id"])
    paragraphs_with_timing = _merge_narration_timing(narration, timing)
    design_system = load_prompt("v3_design_system")
    system_prompt = load_prompt("v3_scene_designer.system", design_system=design_system)

    title = narration.get("title", input_payload.get("topic", ""))
    topic = input_payload.get("topic", "")
    total_scenes = len(paragraphs_with_timing)
    scenes = []

    for idx, para in enumerate(paragraphs_with_timing):
        scene_id = f"scene_{idx + 1:02d}"
        scene_number = idx + 1

        # Get word timestamps for this paragraph
        word_ts = _load_word_timestamps(run_path, [para["id"]])
        word_ts_formatted = _format_word_timestamps(word_ts)

        # Context from adjacent scenes
        prev_summary = paragraphs_with_timing[idx - 1]["text"] if idx > 0 else "(this is the first scene)"
        next_summary = paragraphs_with_timing[idx + 1]["text"] if idx < total_scenes - 1 else "(this is the final scene)"

        # Generate a visual thesis from the narration
        visual_thesis = f"Visualize the core idea: {para['text'][:120]}"

        # Generate headline (first 4-5 meaningful words as editorial punch)
        import re as _re
        plain = _re.sub(r"\[.*?\]", "", para["text"]).strip()
        words_list = plain.split()[:5]
        headline = " ".join(words_list[:4]) if len(words_list) >= 4 else " ".join(words_list)
        support = " ".join(words_list[4:8]).upper() if len(words_list) > 4 else ""

        user_prompt = load_prompt(
            "v3_scene_designer.user",
            scene_id=scene_id,
            start_time=f"{para['start']:.3f}",
            duration=f"{para['duration']:.3f}",
            scene_number=str(scene_number),
            total_scenes=str(total_scenes),
            narration_text=para["text"],
            word_timestamps=word_ts_formatted,
            title=title,
            topic=topic,
            previous_scene_summary=prev_summary,
            next_scene_summary=next_summary,
            beat_label=para["beat_label"],
            visual_thesis=visual_thesis,
            headline=headline,
            support_text=support,
            design_system=design_system,
        )

        # Call Gemini for text (not JSON) output
        response = call_model_text(
            task="v3_scene_designer",
            system=system_prompt,
            user=user_prompt,
            max_tokens=8000,
        )

        if not response:
            raise RuntimeError(f"V3 scene designer returned no output for {scene_id}")

        scene_html = _extract_scene_html(response)
        scene_gsap = _extract_scene_gsap(response)

        if not scene_html:
            raise RuntimeError(f"V3 scene designer did not return valid HTML for {scene_id}")
        if not scene_gsap:
            raise RuntimeError(f"V3 scene designer did not return valid GSAP for {scene_id}")

        scenes.append({
            "id": scene_id,
            "paragraph_id": para["id"],
            "start": para["start"],
            "duration": para["duration"],
            "beat_label": para["beat_label"],
            "narration_text": para["text"],
            "scene_html": scene_html,
            "scene_gsap": scene_gsap,
            "raw_response": response,
        })

        # Save individual scene for debugging
        write_json(run_path / "v3_scenes" / f"{scene_id}.json", scenes[-1])

    plan = {
        "version": "3.0",
        "planner_mode": "v3_generative",
        "run_id": input_payload["run_id"],
        "title": title,
        "duration": timing["audio_duration_seconds"],
        "scene_count": len(scenes),
        "scenes": scenes,
    }
    write_json(run_path / "scene_plan_v3.json", plan)
    return plan
```

---

## PART 5: call_model_text addition to mav_models.py

Add this function to `scripts/mav_models.py` after the existing `call_model_json` function (around line 198):

```python
def call_model_text(
    *,
    task: str,
    system: str,
    user: str,
    max_tokens: int | None = None,
) -> str | None:
    """Call the configured provider and return raw text (not JSON)."""
    resolved = model_config_for_task(task, requested_max_tokens=max_tokens)
    if not provider_available(resolved.provider):
        raise RuntimeError(
            f"{resolved.provider.title()} provider selected for {task}, but {_api_key_hint(resolved.provider)} is not set"
        )
    if resolved.provider == "gemini":
        return _call_gemini_text(resolved, system=system, user=user)
    if resolved.provider == "anthropic":
        return _call_anthropic_text(resolved, system=system, user=user)
    raise RuntimeError(f"Unsupported model provider {resolved.provider!r}")


def _call_gemini_text(
    resolved: ResolvedModelConfig,
    *,
    system: str,
    user: str,
) -> str:
    from google import genai
    from google.genai import types

    http_options = types.HttpOptions(timeout=GEMINI_TIMEOUT_MILLISECONDS)
    config_payload: dict[str, Any] = {
        "system_instruction": system,
        "max_output_tokens": resolved.max_tokens,
        "http_options": http_options,
    }
    client = genai.Client(api_key=_api_key_for_provider("gemini"), http_options=http_options)
    try:
        response = client.models.generate_content(
            model=resolved.model,
            contents=user,
            config=types.GenerateContentConfig(**config_payload),
        )
    except Exception as exc:
        raise RuntimeError(f"Gemini {resolved.task} call failed: {exc}") from exc
    return _gemini_response_text(response)


def _call_anthropic_text(
    resolved: ResolvedModelConfig,
    *,
    system: str,
    user: str,
) -> str:
    payload = {
        "model": resolved.model,
        "max_tokens": resolved.max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    request = urllib.request.Request(
        os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Anthropic {resolved.task} call failed with HTTP {exc.code}: {detail}") from exc
    return "\n".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
```

---

## PART 6: prompt_model_mapping.json addition

Add this entry to the `"tasks"` object in `prompts/prompt_model_mapping.json`:

```json
"v3_scene_designer": {
  "provider": "gemini",
  "model": "gemini-3.5-flash",
  "provider_models": {
    "gemini": "gemini-3.5-flash",
    "anthropic": "claude-opus-4-8"
  },
  "effort": "high",
  "max_tokens": 8000,
  "provider_env_var": "MAV_V3_SCENE_DESIGNER_PROVIDER",
  "env_var": "MAV_V3_SCENE_DESIGNER_MODEL",
  "prompt_files": [
    "v3_scene_designer.system.txt",
    "v3_scene_designer.user.txt",
    "v3_design_system.txt"
  ],
  "used_in": "scripts/mav_plan_v3.py generate_v3_scenes",
  "output_artifact": "scene_plan_v3.json",
  "rerun_from_step": 5
}
```

---

## PART 7: See V3_CODEX_INSTRUCTIONS_PART2.md for the builder, validator, and mav_generate.py changes.
