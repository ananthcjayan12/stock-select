# Template Lab

This is an isolated HyperFrames/GSAP motion-design lab for testing whether browser-rendered editorial templates can feel like a tactile documentary sequence. It is not connected to Claude scene planning, asset fetching, voiceover timing, or Modules 1-3.

## Install

```bash
cd template_lab
python3 scripts/make_sample_assets.py
PATH="$HOME/.nvm/versions/node/v22.9.0/bin:$PATH" npm install
```

Node 20 or newer is required. The render scripts prefer the local nvm Node v22.9.0 path when it exists because older `/usr/local/bin/node` builds can fail inside HyperFrames dependencies.

## Preview

```bash
cd template_lab
python3 scripts/serve_lab.py
```

Open `http://127.0.0.1:8765/gallery.html`. The gallery includes template cards, an embedded preview frame, play/pause/restart, direct GSAP seeking, speed controls, a debug overlay toggle, safe-area guides, object outlines, and links to each standalone composition.

## Render

Draft renders are `1280x720` at `15fps`; final renders are `1920x1080` at `30fps`.

```bash
python3 scripts/render_lab.py editorial_title --draft
python3 scripts/render_lab.py document_investigation --draft
python3 scripts/render_lab.py three_subject_collage --draft
python3 scripts/render_lab.py golden_reel --final
python3 scripts/render_lab.py all --draft
```

Outputs go to `renders/draft/` or `renders/final/`. HyperFrames logs are saved under `renders/logs/`.

## Hero Frames

```bash
python3 scripts/capture_hero_frames.py editorial_title --draft
python3 scripts/capture_hero_frames.py document_investigation --draft
python3 scripts/capture_hero_frames.py three_subject_collage --draft
python3 scripts/capture_hero_frames.py golden_reel
```

Frames are written under `renders/hero_frames/<template>/`.

## Configs

Each composition has a small config in `configs/`. Validation checks the composition ID, duration, required content fields, allowed variants, local asset existence, hero-frame timing, and absence of remote URLs.

To add a new template later:

1. Add a config JSON in `configs/`.
2. Add an HTML composition in `project/compositions/`.
3. Register the template in `project/js/template_registry.js` and `scripts/lab_common.py`.
4. Reuse primitives from `project/js/motion_primitives.js`.
5. Add local assets under `project/assets/`.
6. Render a draft and capture a hero frame before considering integration.

## Visual Checklist

Static composition:

- Hero frame looks complete when paused.
- Hierarchy is obvious within one second.
- Text is readable.
- Layout is asymmetric but balanced.
- It avoids a dashboard or presentation look.
- Paper, documents, and cards feel tactile.

Motion:

- Something meaningful changes every few seconds.
- Entrances, readable holds, and exits are present.
- Movement does not interfere with reading.
- Overshoot is restrained.
- Camera movement is subtle.
- Transitions use paper wipes or hard editorial cuts, not slideshow dissolves.

Technical:

- Browser seeking moves the GSAP master timeline directly.
- Assets load locally.
- Animation reaches the full declared duration.
- FFprobe dimensions, fps, and duration match the selected profile.
- No runtime CDN scripts or remote asset URLs.
- Text does not overflow in 16:9 draft or final output.

## Known Limitations

The subject and document imagery are generated SVG placeholders, not real archival sources. The motion language is intentionally stronger than the visual source fidelity. The golden reel proves continuity across the three required templates, but it is not a 45-second production assembly and does not include audio.

## Isolation

This folder is additive. It does not import or modify `module_1_assets.py`, `module_2_render.py`, or `module_3_timeline.py`. The lab uses local configs, local generated assets, one integrated HTML composition per template, and its own render scripts so production scene planning and timeline export remain untouched.

## Verification Commands Used

```bash
python3 scripts/make_sample_assets.py
python3 -m unittest discover -s tests
python3 scripts/render_lab.py all --draft
python3 scripts/render_lab.py golden_reel --final
python3 scripts/capture_hero_frames.py editorial_title --draft
python3 scripts/capture_hero_frames.py document_investigation --draft
python3 scripts/capture_hero_frames.py three_subject_collage --draft
python3 scripts/capture_hero_frames.py golden_reel
python3 scripts/verify_renders.py --profile draft
TEMPLATE_LAB_RENDER_TESTS=1 python3 -m unittest discover -s tests
```
