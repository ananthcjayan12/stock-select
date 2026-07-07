# MAV V3: Codex Instructions Part 2 — Builder, Validator, Pipeline Integration

## PART 7: HTML Sanitizer / Validator

Create `scripts/mav_validate_v3.py`:

```python
"""V3 HTML sanitizer and validator."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass
class V3Violation:
    code: str
    message: str
    scene_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {"code": self.code, "message": self.message}
        if self.scene_id:
            d["scene_id"] = self.scene_id
        return d


# Patterns that MUST NOT appear in generated HTML
FORBIDDEN_PATTERNS = [
    (r"<script\b", "SCRIPT_TAG", "Generated HTML contains <script> tag"),
    (r"<iframe\b", "IFRAME_TAG", "Generated HTML contains <iframe> tag"),
    (r"<object\b", "OBJECT_TAG", "Generated HTML contains <object> tag"),
    (r"<embed\b", "EMBED_TAG", "Generated HTML contains <embed> tag"),
    (r"<link\b", "LINK_TAG", "Generated HTML contains <link> tag"),
    (r"javascript:", "JS_URI", "Generated HTML contains javascript: URI"),
    (r"on\w+\s*=", "EVENT_HANDLER", "Generated HTML contains inline event handler"),
    (r"eval\s*\(", "EVAL", "Generated GSAP contains eval()"),
    (r"Function\s*\(", "FUNCTION_CONSTRUCTOR", "Generated GSAP contains Function()"),
    (r"fetch\s*\(", "FETCH", "Generated code contains fetch()"),
    (r"XMLHttpRequest", "XHR", "Generated code contains XMLHttpRequest"),
    (r"window\.location", "LOCATION", "Generated code accesses window.location"),
    (r"document\.cookie", "COOKIE", "Generated code accesses document.cookie"),
    (r"<image\b", "SVG_IMAGE", "SVG contains <image> tag (external raster)"),
    (r"base64", "BASE64", "Generated content contains base64 data"),
    (r"url\s*\(\s*[\"']?https?:", "EXTERNAL_URL", "CSS references external URL"),
]

# Hardcoded colors that should be CSS variables instead
HARDCODED_COLOR_PATTERN = re.compile(
    r"(?:color|background|background-color|fill|stroke|border-color|border)\s*:\s*#[0-9a-fA-F]{3,8}",
    re.IGNORECASE,
)

ALLOWED_HARDCODED = {
    "#fff8e8",  # paper card border (from common.css)
}


def validate_scene_html(scene_html: str, scene_id: str) -> list[V3Violation]:
    """Validate a single scene's generated HTML."""
    violations = []

    for pattern, code, message in FORBIDDEN_PATTERNS:
        if re.search(pattern, scene_html, re.IGNORECASE):
            violations.append(V3Violation(code, message, scene_id))

    # Check for hardcoded colors (should use CSS variables)
    for match in HARDCODED_COLOR_PATTERN.finditer(scene_html):
        color = re.search(r"#[0-9a-fA-F]{3,8}", match.group())
        if color and color.group().lower() not in ALLOWED_HARDCODED:
            violations.append(V3Violation(
                "HARDCODED_COLOR",
                f"Hardcoded color {color.group()} found — use CSS variables instead",
                scene_id,
            ))

    return violations


def validate_scene_gsap(scene_gsap: str, scene_id: str, start: float, duration: float) -> list[V3Violation]:
    """Validate a scene's GSAP function."""
    violations = []

    if "function initScene" not in scene_gsap:
        violations.append(V3Violation(
            "MISSING_INIT_FUNCTION",
            "GSAP code does not contain initScene function",
            scene_id,
        ))

    # Check that it references the timeline
    if "tl." not in scene_gsap and "tl," not in scene_gsap:
        violations.append(V3Violation(
            "NO_TIMELINE_USAGE",
            "GSAP code does not use the timeline parameter",
            scene_id,
        ))

    return violations


def sanitize_html(html: str) -> str:
    """Remove dangerous patterns from generated HTML."""
    # Remove any <script> tags
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    # Remove inline event handlers
    html = re.sub(r"\s+on\w+\s*=\s*[\"'][^\"']*[\"']", "", html, flags=re.IGNORECASE)
    # Remove javascript: URIs
    html = re.sub(r"javascript\s*:", "blocked:", html, flags=re.IGNORECASE)
    return html


def validate_v3_plan(plan: dict[str, Any]) -> list[V3Violation]:
    """Validate an entire V3 scene plan."""
    violations = []
    scenes = plan.get("scenes", [])

    if not scenes:
        violations.append(V3Violation("NO_SCENES", "V3 plan has no scenes"))
        return violations

    for scene in scenes:
        sid = scene.get("id", "unknown")
        html = scene.get("scene_html", "")
        gsap = scene.get("scene_gsap", "")
        start = float(scene.get("start", 0))
        duration = float(scene.get("duration", 0))

        if not html:
            violations.append(V3Violation("EMPTY_HTML", "Scene has no HTML", sid))
        else:
            violations.extend(validate_scene_html(html, sid))

        if not gsap:
            violations.append(V3Violation("EMPTY_GSAP", "Scene has no GSAP code", sid))
        else:
            violations.extend(validate_scene_gsap(gsap, sid, start, duration))

    return violations
```

---

## PART 8: Preview Builder

Create `scripts/mav_build_preview_v3.py`:

```python
"""V3 preview builder — stitches generative scene HTML into master_v3.html."""
from __future__ import annotations

import html as html_mod
from pathlib import Path
from typing import Any

from mav_schema import read_json, write_json, sha256_file, sha256_text
from mav_validate_v3 import sanitize_html


def _scene_section(scene: dict[str, Any]) -> str:
    """Wrap a scene's HTML in the standard section container."""
    sid = html_mod.escape(scene["id"])
    start = scene["start"]
    duration = scene["duration"]
    scene_html = sanitize_html(scene["scene_html"])

    return f"""
      <section class="mav-scene mav-v3-scene" data-scene-id="{sid}" data-start="{start}" data-duration="{duration}" style="--scene-start:{start}s;--scene-duration:{duration}s">
        <div class="paper-bg"></div>
        <div class="camera">
          {scene_html}
        </div>
        <div class="grain"></div>
        <div class="vignette"></div>
      </section>
    """


def _gsap_init_calls(scenes: list[dict[str, Any]]) -> str:
    """Generate the JavaScript that registers each scene's initScene on the timeline."""
    blocks = []
    for scene in scenes:
        sid = scene["id"]
        gsap_code = scene.get("scene_gsap", "")
        if not gsap_code:
            continue
        # Wrap each scene's initScene in an IIFE to avoid name collisions
        blocks.append(f"""
      // === {sid} ===
      (function() {{
        {gsap_code}
        initScene(tl, {scene['start']}, {scene['duration']});
      }})();
""")
    return "\n".join(blocks)


def _master_html(*, title: str, body: str, gsap_inits: str, project_prefix: str, duration: float, audio_src: str | None) -> str:
    audio = f'<audio id="mav-audio" src="{html_mod.escape(audio_src)}" preload="auto"></audio>' if audio_src else ""
    controls = ""
    if audio_src:
        controls = f"""
        <div class="mav-controls" data-html2canvas-ignore="true">
          <button type="button" id="mav-play">Play</button>
          <button type="button" id="mav-pause">Pause</button>
          <button type="button" id="mav-restart">Restart</button>
          <input id="mav-seek" type="range" min="0" max="{duration}" step="0.01" value="0">
          <span id="mav-time">0.00s</span>
          <button type="button" id="mav-mute">Mute</button>
        </div>
        """

    return f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{html_mod.escape(title)} — MAV V3</title>
    <link rel="icon" href="data:,">
    <link rel="stylesheet" href="{project_prefix}/css/tokens.css">
    <link rel="stylesheet" href="{project_prefix}/css/common.css">
    <style>
      body {{ margin:0; background:#28251f; overflow:hidden; }}
      .mav-scene {{ position:absolute; inset:0; overflow:hidden; opacity:0; background:var(--paper); }}
      .mav-scene:first-of-type {{ opacity:1; }}
      .mav-flash {{ position:absolute; inset:0; background:var(--yellow); opacity:0; z-index:40; }}
      .mav-controls {{ position:fixed; left:50%; bottom:18px; z-index:9999; transform:translateX(-50%); display:flex; align-items:center; gap:10px; width:min(980px, calc(100vw - 32px)); padding:10px 12px; background:rgba(23,23,20,.88); color:#f6f0df; border:1px solid rgba(246,240,223,.18); border-radius:6px; box-shadow:0 12px 32px rgba(0,0,0,.24); font:14px/1 var(--sans); }}
      .mav-controls button {{ border:1px solid rgba(246,240,223,.25); border-radius:5px; background:#f2efe4; color:#171714; padding:8px 10px; font:700 13px/1 var(--sans); cursor:pointer; }}
      .mav-controls input {{ flex:1 1 auto; min-width:160px; }}
      .mav-controls span {{ min-width:64px; text-align:right; }}
      body.mav-render-mode .mav-controls {{ display:none; }}
      .camera {{ position:absolute; inset:0; transform-origin:center center; }}
      .v3-scene-content {{ position:absolute; inset:0; overflow:hidden; }}
    </style>
  </head>
  <body class="composition-body">
    <div class="composition-root" data-duration="{duration}" data-scene-id="master">
      <div class="stage">
        {body}
        <div class="mav-flash"></div>
      </div>
      {audio}
    </div>
    {controls}
    <script src="{project_prefix}/vendor/gsap.min.js"></script>
    <script type="module">
      import {{ scaleToViewport, registerTimeline }} from "{project_prefix}/js/composition_runtime.js";
      const root = document.querySelector(".composition-root");
      if (new URLSearchParams(location.search).get("render") === "1") document.body.classList.add("mav-render-mode");
      scaleToViewport(root);
      const tl = gsap.timeline({{ paused: true }});
      const scenes = Array.from(document.querySelectorAll(".mav-scene"));

      // Scene visibility switching
      scenes.forEach((scene, index) => {{
        const start = Number(scene.dataset.start || 0);
        const dur = Number(scene.dataset.duration || 5);
        tl.set(scene, {{ opacity: 1 }}, start);
        if (index > 0) tl.set(scenes[index - 1], {{ opacity: 0 }}, start);
        if (index < scenes.length - 1) {{
          tl.fromTo(".mav-flash", {{ opacity: 0 }}, {{ opacity: 0.42, duration: 0.04, yoyo: true, repeat: 1 }}, start + dur - 0.16);
        }}
      }});

      // Register each scene's custom animations
      {gsap_inits}

      tl.set({{}}, {{}}, {duration});
      registerTimeline("mav_master", tl, {duration});
      tl.pause().time(Math.min(0.75, {duration} - 0.1));

      // Audio + playback controls (same as V2)
      const audio = document.querySelector("#mav-audio");
      const play = document.querySelector("#mav-play");
      const pause = document.querySelector("#mav-pause");
      const restart = document.querySelector("#mav-restart");
      const seek = document.querySelector("#mav-seek");
      const time = document.querySelector("#mav-time");
      const mute = document.querySelector("#mav-mute");
      let syncing = false;
      function syncUi() {{
        if (!seek || !time) return;
        seek.value = String(tl.time());
        time.textContent = `${{tl.time().toFixed(2)}}s`;
      }}
      function seekTo(value) {{
        const next = Math.max(0, Math.min({duration}, Number(value) || 0));
        tl.time(next);
        if (audio) audio.currentTime = next;
        syncUi();
      }}
      play?.addEventListener("click", async () => {{
        if (tl.time() >= {duration} - 0.05) seekTo(0);
        if (audio) {{
          audio.currentTime = tl.time();
          try {{ await audio.play(); }} catch (err) {{}}
        }}
        tl.play();
      }});
      pause?.addEventListener("click", () => {{
        tl.pause();
        audio?.pause();
        syncUi();
      }});
      restart?.addEventListener("click", async () => {{
        seekTo(0);
        if (audio) {{ try {{ await audio.play(); }} catch (err) {{}} }}
        tl.play(0);
      }});
      seek?.addEventListener("input", () => {{
        tl.pause();
        audio?.pause();
        seekTo(seek.value);
      }});
      mute?.addEventListener("click", () => {{
        if (!audio) return;
        audio.muted = !audio.muted;
        mute.textContent = audio.muted ? "Unmute" : "Mute";
      }});
      audio?.addEventListener("timeupdate", () => {{
        if (syncing || audio.paused) return;
        syncing = true;
        if (Math.abs(tl.time() - audio.currentTime) > 0.08) tl.time(audio.currentTime);
        syncUi();
        syncing = false;
      }});
      tl.eventCallback("onUpdate", syncUi);
      tl.eventCallback("onComplete", () => audio?.pause());
      if (new URLSearchParams(location.search).get("autoplay") === "1") {{
        seekTo(0); audio?.pause(); tl.play(0);
      }}
      syncUi();
      window.__templateLabReady = true;
    </script>
  </body>
</html>
"""


def build_preview_v3(run_path: Path) -> dict[str, Any]:
    """Build the V3 master preview HTML."""
    plan = read_json(run_path / "scene_plan_v3.json")
    timing = read_json(run_path / "audio_timing.json")
    duration = float(timing["audio_duration_seconds"])

    composition_dir = run_path / "compositions"
    composition_dir.mkdir(parents=True, exist_ok=True)

    body = "\n".join(_scene_section(s) for s in plan["scenes"])
    gsap_inits = _gsap_init_calls(plan["scenes"])

    master_html = _master_html(
        title=f"{plan['title']} V3",
        body=body,
        gsap_inits=gsap_inits,
        project_prefix="../../../project",
        duration=duration,
        audio_src="../voiceover.mp3",
    )

    master_path = composition_dir / "master_v3.html"
    master_path.write_text(master_html, encoding="utf-8")

    manifest = {
        "run_id": plan["run_id"],
        "title": plan["title"],
        "duration": duration,
        "version": "3.0",
        "scene_count": len(plan["scenes"]),
        "master": "compositions/master_v3.html",
        "audio": "voiceover.mp3",
        "hashes": {
            "scene_plan": sha256_file(run_path / "scene_plan_v3.json"),
            "master_composition": sha256_text(master_html),
            "audio": sha256_file(run_path / "voiceover.mp3") if (run_path / "voiceover.mp3").exists() else "",
        },
    }
    write_json(run_path / "preview_manifest_v3.json", manifest)
    return manifest
```

---

## PART 9: Pipeline Integration (mav_generate.py changes)

### 9a. Add `--v3` flag to `parse_args()` (around line 351, after `--choreography-v2`):

```python
parser.add_argument("--v3", action="store_true", help="Use V3 generative scene engine (Gemini designs each scene as custom HTML/CSS/GSAP)")
```

### 9b. In `generate_preview()`, after the V2 choreography check (around line 148), add:

```python
    v3_mode = bool(getattr(args, "v3", False))
```

### 9c. Replace the step 5-7 section. After step 4 (timing), add this V3 branch:

In the section that currently starts around line 249 (`candidate_name = "scene_plan_v2.candidate.json"`), wrap the existing V2 code in an `if not v3_mode:` block and add the V3 alternative:

```python
    if v3_mode:
        # V3 generative path
        from mav_plan_v3 import generate_v3_scenes
        from mav_build_preview_v3 import build_preview_v3
        from mav_validate_v3 import validate_v3_plan

        if from_step <= 5:
            v3_plan = generate_v3_scenes(input_payload, narration, timing)
        else:
            v3_plan = _read_cached_json(path / "scene_plan_v3.json", "V3 scene plan")

        if stop_after_step == 5:
            return _step_summary(input_payload, path, 5, ["scene_plan_v3.json"], scenes=v3_plan["scene_count"])

        # Step 6: validate
        if from_step <= 6:
            v3_violations = validate_v3_plan(v3_plan)
            v3_report = {"status": "passed" if not v3_violations else "failed", "violations": [v.to_dict() for v in v3_violations]}
            write_json(path / "validation" / "plan_validation_v3.json", v3_report)
            if v3_violations:
                raise RuntimeError(f"V3 validation failed: {[v.message for v in v3_violations]}")

        if stop_after_step == 6:
            return _step_summary(input_payload, path, 6, ["validation/plan_validation_v3.json", "scene_plan_v3.json"])

        # Step 7: build preview
        if from_step <= 7:
            manifest_payload = build_preview_v3(path)
        else:
            manifest_payload = _read_cached_json(path / "preview_manifest_v3.json", "V3 preview manifest")

        if stop_after_step == 7:
            return _step_summary(input_payload, path, 7, ["preview_manifest_v3.json", manifest_payload["master"]])

        # Step 8: QA (simplified for V3 — layout QA is visual-only)
        summary = {
            "run_id": input_payload["run_id"],
            "mode": "v3_generative",
            "run_path": str(path),
            "audio_duration_seconds": timing["audio_duration_seconds"],
            "scenes": v3_plan["scene_count"],
            "preview": str(path / manifest_payload["master"]),
        }
        write_json(path / "generation_summary.json", summary)
        return summary
    else:
        # Existing V2 choreography path (unchanged)
        ...
```

### 9d. The `--v3` flag should also set `use_model = True` automatically. In `_model_requested()` (line 44):

```python
def _model_requested(args: argparse.Namespace) -> bool:
    return bool(args.use_model or args.use_gemini or args.use_claude or getattr(args, "v3", False))
```

---

## PART 10: End-to-End Command

```bash
RUN_ID=memory-chip-live-002

python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --v3 \
  --use-gemini \
  --use-gemini-tts \
  --confirm-paid-api \
  --from-step 5
```

This reuses the existing narration, audio, and timing from the V2 run, and only regenerates steps 5-7 using the V3 engine. The output will be at:

```
template_lab/runs/memory-chip-live-002/compositions/master_v3.html
```

Preview with:

```bash
python3 template_lab/scripts/mav_preview.py --run-id "$RUN_ID" --port 8766
```

---

## Verification Checklist

After implementation, verify:

1. `python3 -m py_compile template_lab/scripts/mav_plan_v3.py` — no syntax errors
2. `python3 -m py_compile template_lab/scripts/mav_build_preview_v3.py` — no syntax errors
3. `python3 -m py_compile template_lab/scripts/mav_validate_v3.py` — no syntax errors
4. `python3 -m py_compile template_lab/scripts/mav_models.py` — no syntax errors after adding call_model_text
5. `python3 -m py_compile template_lab/scripts/mav_generate.py` — no syntax errors after adding --v3
6. All prompt .txt files exist in `template_lab/prompts/`
7. `prompt_model_mapping.json` is valid JSON after adding v3_scene_designer
8. Run `--v3 --from-step 5 --stop-after-step 5` to test scene generation only
9. Run `--v3 --from-step 7 --stop-after-step 7` to test HTML compilation only
10. Open `master_v3.html` in browser — scenes switch, audio plays, animations run
