# Claude Code implementation brief: HyperFrames editorial-motion Template Lab

## Your role

You are the senior motion-systems engineer and front-end animation engineer for this task. You are working inside an existing Python video-generation repository. Your immediate assignment is **not** to integrate AI scene planning, asset fetching, voiceover alignment, or editor exports. Your assignment is to build a small, isolated **Template Lab** that proves whether our proposed HTML/GSAP/HyperFrames visual language can reproduce the editorial motion style shown in the supplied visual references.

Treat this as a motion-design prototype, not as a generic UI, slide deck, dashboard, or website.

Before editing anything:

1. Read all files in `source_files/`.
2. Inspect every image in `visual_references/`.
3. If the original reference video is also supplied to you, inspect approximately `00:00–02:32`; use it only as a visual-motion reference.
4. Summarize the current repository architecture and your intended implementation plan.
5. Then implement the Template Lab in a new isolated folder without breaking existing production modules.

Do not skip the inspection step. Do not begin by rewriting `module_2_render.py`.

---

# 1. Existing repository context

The supplied source files are:

- `source_files/module_1_assets.py`
- `source_files/module_2_render.py`
- `source_files/module_3_timeline.py`
- `source_files/courtroom_45s_prototype_plan.json`

Their current responsibilities are approximately:

### Module 1

`module_1_assets.py` prepares run folders, voiceover timing data, the asset manifest, downloaded imagery, global brand assets and editorial image treatment.

### Module 2

`module_2_render.py` currently:

- asks Claude for a scene plan;
- validates and repairs that plan;
- converts scene items into separate HTML compositions;
- renders background, subject, text and chart stems;
- uses FFmpeg for the default background and HyperFrames for HTML overlay layers;
- verifies video metadata with FFprobe.

The current structure is useful, but it is too tightly coupled to scene planning and mostly supports a static “headline on left, image on right” layout. Do not use that existing planning path for the Template Lab.

### Module 3

`module_3_timeline.py` builds OTIO/FCP-style editor timelines from rendered stems and the voiceover. It is downstream and is irrelevant to this first visual experiment.

### Important constraint

The Template Lab must be additive and isolated. Do not break or redesign Modules 1–3 during this task. You may read them for utilities and conventions, but the lab should run independently.

---

# 2. Purpose of this task

We need to answer one narrow question:

> Can a browser-based composition rendered by HyperFrames look and move like a polished editorial documentary sequence rather than a presentation or slideshow?

To answer that, create three individually testable motion templates and one short combined reel:

1. `editorial_title`
2. `document_investigation`
3. `three_subject_collage`
4. `golden_reel`, which joins those three templates into a continuous 20-second sequence

Use fixed local sample assets and hard-coded demo copy. Do not call Claude, Whisper, image APIs, Wikimedia, Pexels, or any other network service.

Do not build the full 45-second video yet. Do not automate template selection yet. Do not integrate the supplied 45-second JSON yet, except possibly as documentation for future work.

The output of this task is a reviewed and reusable visual system.

---

# 3. Visual reference: what “Vox-style editorial motion” means here

The agent does not need to imitate a brand logo or copy exact content. It must reproduce the **visual grammar** and pacing visible in the supplied contact sheets.

Inspect:

- `visual_references/01_timeline_and_archival_collage.jpg`
- `visual_references/02_cutouts_movement_and_chart.jpg`
- `visual_references/03_document_highlight_and_question_card.jpg`

## 3.1 Overall visual character

The visual world should feel like a tactile editorial explainer assembled from:

- warm ivory or aged-paper backgrounds;
- black ink typography;
- muted green/teal editorial accents;
- occasional yellow evidence highlights;
- dashed lines and borders;
- thin hand-drawn arrows;
- crosshatch or registration-mark decorations;
- archival photographs;
- isolated cutout objects and people;
- paper cards with subtle rotation and shadows;
- old documents and newspaper clippings;
- wood-desk collage scenes;
- filmstrip or archival-media frames;
- simple data graphics;
- slow camera movement over otherwise flat 2D compositions.

It should feel authored, historical, editorial and tactile. It must **not** resemble:

- a SaaS landing page;
- a corporate PowerPoint;
- a glassmorphism UI;
- a social-media template with generic bounce presets;
- a modern dashboard;
- a collection of unrelated entrance animations.

## 3.2 Color system

Create CSS design tokens. Suggested defaults:

- paper background: `#F2EFE4` or similar warm ivory;
- ink: `#171714`;
- muted ink: `#5E5B52`;
- editorial teal/green: `#42B88B`;
- pale teal wash: `#CDE9DD`;
- evidence yellow: `#F2D84B`;
- muted orange for secondary chart/data accents: `#E79A63`;
- dark desk wood: use a local texture or create a CSS approximation when no texture is available;
- shadow: soft, broad and low-opacity rather than glossy.

Avoid pure white as the main background. Avoid neon saturation. Avoid gradients unless they simulate paper lighting or vignette.

## 3.3 Typography

The reference combines editorial serif display typography with restrained sans-serif labels.

Use dependable local/system fonts so rendering does not depend on a CDN:

- display/title: Georgia, Times New Roman, or another locally available editorial serif;
- labels/captions: Arial, Helvetica, or system sans-serif;
- annotation style: small sans-serif or handwritten-like treatment only when a local safe font exists.

Typography rules:

- large titles should have strong hierarchy and generous line height;
- labels should remain small and precise;
- avoid center alignment for every composition; use asymmetric layouts;
- use uppercase sparingly and intentionally;
- use green underlines or small green rules as editorial emphasis;
- keep text readable during movement;
- no headline may be visible for less than two seconds in the demos;
- do not put several competing primary headlines onscreen simultaneously.

## 3.4 Paper and collage treatment

Paper cards and archival photos should feel physically placed:

- use slight rotations, usually within about `-5deg` to `+5deg`;
- add off-white borders or card mats;
- use soft shadows with slight vertical offset;
- add subtle grain/noise overlays;
- use clipping and masks to avoid perfect digital rectangles when appropriate;
- include small source labels or date labels;
- keep object placement intentionally imperfect but visually balanced.

## 3.5 Line art and editorial decorations

The reference repeatedly uses:

- dashed vertical and horizontal timeline lines;
- dashed borders around editorial questions;
- circles/nodes attached to timelines;
- thin arrows drawn toward an object or document line;
- green underlines;
- crosshatched corner marks;
- page-edge marks and tiny registration marks.

Create reusable SVG/CSS primitives for these. Animate SVG lines by changing `stroke-dashoffset`, not by fading the complete line in.

## 3.6 Motion character

The sequence feels dynamic because something meaningful changes every few seconds, not because every object constantly bounces.

Motion principles:

- visual changes approximately every `1.5–4.0` seconds;
- each important object should have an entrance, a readable hold and an exit/transition;
- use sequential staging rather than making all elements enter at once;
- use small overshoot only for paper/card drops;
- use `power2.out`, `power3.out`, `expo.out`, restrained `back.out`, and linear movement where appropriate;
- avoid excessive elastic/bounce effects;
- use hard editorial cuts, paper wipes, zoom-through-document moves and object match cuts;
- subtle continuous camera motion should usually be only `2–6%` scale or a small pan;
- the entire composition should never feel completely frozen for a long period;
- animation must be deterministic and seekable by HyperFrames.

## 3.7 Camera model

Every template should have a camera wrapper around its content:

```html
<div class="camera">
  <div class="scene-content">...</div>
</div>
```

Animate the camera wrapper separately from individual objects.

Supported camera ideas for this lab:

- slow push-in;
- very small pan left/right;
- zoom toward a highlighted document region;
- pull back to reveal a collage;
- continuation of movement into a transition.

Do not use aggressive 3D perspective or spinning camera effects.

## 3.8 Relevant moments in the contact sheets

Use these descriptions as implementation guidance:

### Contact sheet 1

- opening editorial question on ivory paper;
- title builds with green underline and dashed frame;
- vertical dashed timeline appears;
- year nodes and historical cutout machines are placed around the timeline;
- hand-drawn arrow and label point to the machine;
- scene changes to a dark wood tabletop;
- archival photos and a filmstrip layer overlap with rotation and shadows.

### Contact sheet 2

- timeline continues with a historical car cutout and date;
- label text is placed beside the object;
- multiple cutout objects and a portrait form a collage;
- historical factory photos are layered on a desk;
- a modern vehicle travels horizontally while backgrounds change;
- a simple editorial bar chart appears on the paper background.

### Contact sheet 3

- chart occupies most of the composition with a large editorial label beneath it;
- sketched illustration and annotations appear on graph paper;
- article/document fills the frame;
- yellow highlight marks important sentences;
- editorial question appears inside a dashed frame with small iconography and a green underline.

Do not copy the car subject matter. Use the structure, texture, hierarchy and motion language.

---

# 4. Technical direction

## 4.1 Required technology

Use:

- HTML;
- CSS;
- JavaScript;
- GSAP for deterministic animation timelines;
- HyperFrames CLI for rendering;
- Python only for serving, validating and invoking renders where helpful;
- FFprobe for output verification.

Do not add React, Vue, Svelte, Next.js or a large bundler unless an existing repository constraint absolutely requires one. The lab should be easy to inspect and debug.

## 4.2 Offline and deterministic behavior

Do not depend on CDNs at runtime.

If GSAP is already installed locally, use it. Otherwise add it as a pinned local dependency in a small `package.json` inside the lab. Use a lockfile. The HyperFrames version should also be pinned locally if practical.

Rendering should work after dependency installation without additional network calls.

## 4.3 HyperFrames timeline contract

Every composition must:

- declare a stable composition ID;
- declare width, height and duration;
- create one paused GSAP master timeline;
- register it in `window.__timelines` using the exact composition ID expected by HyperFrames;
- extend the timeline to the full declared duration;
- be deterministic when seeking to any time;
- avoid relying on real-time intervals, requestAnimationFrame loops that are not controlled by the timeline, random values without a fixed seed, or asynchronous asset behavior after readiness.

Use one integrated master composition for each demo. Do not render separate text, subject and background stems in the lab.

## 4.4 Draft and final render modes

Provide two modes:

### Draft

- `1280x720`
- `15 fps`
- optimized for iteration

### Final

- `1920x1080`
- `30 fps`

The browser preview can use CSS scaling while retaining the composition coordinate system.

## 4.5 Asset loading

Use local fixed assets under `template_lab/assets/`.

Create or include:

- one sample document image;
- three sample subjects/cards;
- one generic archival photo;
- optional local paper/wood/noise textures.

If suitable images are not in the repository, generate simple placeholder assets locally with Python/Pillow or SVG. Do not fetch online images.

The placeholders must be visually useful: labelled subjects, fake document paragraphs, date stamps and obvious highlight regions. Plain grey boxes are acceptable only during the first implementation step, not in the finished lab.

---

# 5. Required directory structure

Create an isolated structure similar to this. You may adjust minor details, but keep responsibilities separated.

```text
template_lab/
├── README.md
├── package.json
├── package-lock.json
├── project/
│   ├── index.html
│   ├── gallery.html
│   ├── compositions/
│   │   ├── editorial_title.html
│   │   ├── document_investigation.html
│   │   ├── three_subject_collage.html
│   │   └── golden_reel.html
│   ├── css/
│   │   ├── tokens.css
│   │   ├── common.css
│   │   └── templates.css
│   ├── js/
│   │   ├── composition_runtime.js
│   │   ├── motion_primitives.js
│   │   ├── template_registry.js
│   │   ├── preview_controls.js
│   │   └── deterministic_noise.js
│   └── assets/
│       ├── sample_document.*
│       ├── subject_1.*
│       ├── subject_2.*
│       ├── subject_3.*
│       ├── paper_texture.*
│       └── wood_texture.*
├── configs/
│   ├── editorial_title.json
│   ├── document_investigation.json
│   ├── three_subject_collage.json
│   └── golden_reel.json
├── scripts/
│   ├── serve_lab.py
│   ├── render_lab.py
│   ├── make_sample_assets.py
│   ├── capture_hero_frames.py
│   └── verify_renders.py
├── renders/
│   ├── draft/
│   ├── final/
│   └── hero_frames/
└── tests/
    ├── test_config_validation.py
    └── test_render_metadata.py
```

Do not place generated render output in source directories.

---

# 6. Browser Template Lab requirements

Create a `gallery.html` page that allows visual testing before HyperFrames rendering.

It must provide:

- a card or link for each template;
- an embedded preview frame or dedicated preview route;
- play;
- pause;
- restart;
- seek slider;
- current-time display;
- playback speed options at least `0.25x`, `0.5x`, and `1x`;
- a debug overlay toggle;
- safe-area guides;
- element-bound outlines;
- a button or link to open the composition by itself;
- a visible template name and duration.

The seek slider must seek the GSAP master timeline directly. Do not fake seeking by restarting the animation.

The debug overlay should optionally display:

- `10%` title-safe margins;
- center lines;
- bounding boxes for main objects;
- current beat label;
- current timeline time.

The gallery is the primary development interface. HyperFrames renders should happen only after the browser preview is correct.

---

# 7. Shared visual primitives to implement

Create reusable functions/classes rather than duplicating raw animation code in each composition.

At minimum implement:

1. `buildTextLines`
   - reveals title lines sequentially;
   - uses vertical movement plus opacity;
   - maintains readable timing.

2. `drawUnderline`
   - scales or draws a teal underline from left to right.

3. `drawDashedFrame`
   - animates a dashed SVG/HTML frame around title content.

4. `paperDrop`
   - introduces a document/photo card with a slight fall, rotation and restrained overshoot.

5. `drawArrow`
   - animates an SVG arrow path followed by its arrowhead and label.

6. `highlightSweep`
   - reveals a rectangular yellow or teal highlight behind/over text.

7. `drawConnectionLine`
   - draws a line between two collage subjects.

8. `slowCameraPush`
   - animates the scene camera wrapper by a subtle amount.

9. `slowCardDrift`
   - very small movement during the hold period, controlled by the master timeline.

10. `paperWipeTransition`
    - uses a paper-colored layer or mask to transition between templates.

11. `editorialHardCut`
    - supports an optional one-to-two-frame accent flash but avoids a normal dissolve.

12. `grainOverlay`
    - use a deterministic texture or a fixed SVG/CSS noise pattern; do not generate new randomness per frame.

All motion primitives must accept a timeline and absolute start time so the full composition remains seekable.

Recommended function style:

```javascript
export function paperDrop(tl, element, start, options = {}) {
  // Add deterministic animation to the supplied timeline.
}
```

Do not let each primitive create and play its own independent real-time timeline.

---

# 8. Template 1: `editorial_title`

## Purpose

A six-second editorial opening inspired by the ivory-paper question cards and timeline opening in the references.

## Duration

Exactly `6.0` seconds.

## Required content

Use demo copy such as:

- line 1: `PICTURE A COURTROOM`
- line 2: `IN 2026`
- optional small kicker: `A MEMORY-CHIP CASE`

Use a small generic chip, gavel or document icon. The asset may be a locally generated SVG.

## Layout

- warm ivory paper background;
- title positioned around the left-center or center-left, not perfectly centered on every axis;
- strong serif title;
- teal underline beneath one important phrase;
- incomplete dashed frame around the title;
- small icon sitting on or near the frame;
- vertical dashed line extending out of the frame to hint at a timeline;
- two or three faint crosshatch marks in corners;
- subtle paper grain.

## Animation timing

Suggested sequence:

- `0.00–0.20`: paper background and grain already visible;
- `0.20–0.65`: first title line rises and resolves;
- `0.55–1.00`: second line rises and resolves;
- `0.90–1.40`: teal underline draws left-to-right;
- `1.10–1.85`: dashed frame draws in sections;
- `1.55–2.05`: icon enters with a small paper-like pop;
- `1.70–2.30`: vertical timeline line extends;
- `0.00–5.20`: camera performs an extremely subtle push-in;
- `2.20–5.20`: hold the complete readable hero composition;
- `5.20–6.00`: transition out using paper wipe or continuation of the vertical line.

## Hero frame

Capture at approximately `2.8s`.

The hero frame must look complete and intentional when paused.

## Failure conditions

Reject the implementation if:

- it resembles a centered presentation title slide;
- the title is only faded in;
- the dashed frame simply appears instead of drawing;
- motion is overly bouncy;
- there is no readable hold;
- the camera movement is obvious or distracting.

---

# 9. Template 2: `document_investigation`

## Purpose

A seven-second evidence/document composition inspired by the article and highlighted-document moments in the references.

## Duration

Exactly `7.0` seconds.

## Required content

Use a locally generated fake legal/news document containing multiple lines of readable placeholder copy. Include:

- a document title;
- a date line;
- several paragraphs;
- one important sentence area that can be highlighted;
- a small source tag.

Demo headline:

- `A CASE ABOUT MEMORY CHIPS`

Annotation label:

- `THE KEY CLAIM`

## Layout

- warm paper or muted desk background;
- large document occupies approximately `55–70%` of the frame;
- document is slightly rotated;
- headline sits separately and does not cover the important document region;
- yellow evidence highlight crosses one sentence;
- hand-drawn black arrow points to the highlighted region;
- small source/date label;
- subtle edge shadow and paper grain;
- include one secondary paper strip or clipped note for depth, but avoid visual clutter.

## Animation timing

Suggested sequence:

- `0.00–0.30`: background visible;
- `0.30–0.90`: document drops/slides in and settles with slight rotation;
- `0.80–1.30`: headline reveals;
- `1.35–2.00`: evidence highlight sweeps across the selected sentence;
- `1.90–2.55`: annotation arrow draws toward the highlighted sentence;
- `2.30–2.80`: annotation label appears;
- `2.60–5.70`: slow camera push toward the evidence region;
- `2.80–5.70`: document remains readable with subtle physical drift only;
- `5.70–7.00`: camera zooms farther into the highlighted evidence and transitions out.

The transition-out frame should be usable as a bridge into a following composition.

## Hero frame

Capture at approximately `3.2s`.

## Failure conditions

Reject the implementation if:

- the document is too small to read visually;
- the yellow highlight covers the text completely;
- the arrow fades in rather than drawing;
- the card spins or bounces dramatically;
- the composition resembles a browser article screenshot with no tactile treatment;
- the highlight and arrow do not clearly direct attention.

---

# 10. Template 3: `three_subject_collage`

## Purpose

A seven-second sequential collage inspired by the historical cutouts, cars, portraits, factories and desk-photo combinations in the references.

## Duration

Exactly `7.0` seconds.

## Required content

Use three locally generated or supplied sample subjects representing:

- company/subject 1;
- company/subject 2;
- company/subject 3.

Demo labels:

- `MICRON`
- `SAMSUNG`
- `SK HYNIX`

Demo headline:

- `THREE CHIPMAKERS`

## Layout

- paper or dark wood background, whichever produces the better collage;
- three cards/cutouts at different sizes and small rotations;
- subjects should overlap slightly but remain individually readable;
- headline occupies a separate editorial area;
- each subject gets a concise label;
- thin connection lines or brackets visually group the three subjects;
- optional small date/source stickers;
- include a small empty area to preserve visual breathing room;
- use realistic card shadows and paper borders.

## Animation timing

Suggested sequence:

- `0.00–0.35`: background visible;
- `0.35–0.90`: subject 1 enters;
- `0.80–1.35`: subject 2 enters;
- `1.25–1.80`: subject 3 enters;
- `1.55–2.10`: labels reveal sequentially;
- `1.80–2.40`: main headline reveals;
- `2.10–2.85`: connection lines draw;
- `2.60–6.10`: cards perform extremely subtle independent drift and the camera pans a small amount;
- `5.00–6.10`: optional secondary phrase such as `ACCUSED OF COLLUSION` begins to stage for the next scene, but do not overcrowd the template;
- `6.10–7.00`: paper wipe or editorial hard cut out.

## Hero frame

Capture at approximately `3.4s`.

## Failure conditions

Reject the implementation if:

- all three subjects enter simultaneously;
- cards use identical scale and rotation;
- labels overlap subjects;
- the composition looks like three profile cards in a web UI;
- subjects move continuously in a distracting loop;
- the headline competes with all labels.

---

# 11. Combined composition: `golden_reel`

## Purpose

Prove that the templates can form one continuous editorial sequence rather than three isolated demos.

## Duration

Exactly `20.0` seconds.

## Sequence

- `0.0–6.0`: editorial title;
- `6.0–13.0`: document investigation;
- `13.0–20.0`: three-subject collage.

## Transition requirements

### Title to document

Use a connected transition, preferably:

- the vertical timeline/dashed line extends downward;
- a paper wipe follows that movement;
- the document enters from the direction established by the wipe.

Avoid a normal crossfade.

### Document to collage

Use one of:

- zoom into highlighted region, then pull back to reveal a tabletop collage;
- document exits as if physically moved aside, revealing the collage below;
- evidence highlight becomes a color block that wipes into the collage.

The transition should take approximately `0.5–1.0` seconds and preserve continuity.

## Audio

No audio is required for this lab. The render should be silent.

## Hero-frame captures

Capture at least:

- `2.8s`;
- `9.2s`;
- `16.4s`;
- one transition frame around `6.0s`;
- one transition frame around `13.0s`.

---

# 12. Configuration model

Use small JSON configuration files for demo content. The code should not hard-code all copy and asset paths inside the animation functions.

Example shape:

```json
{
  "id": "editorial_title",
  "duration": 6.0,
  "theme": "paper_editorial",
  "content": {
    "line_1": "PICTURE A COURTROOM",
    "line_2": "IN 2026",
    "kicker": "A MEMORY-CHIP CASE",
    "icon": "assets/gavel.svg"
  },
  "variant": "timeline_frame",
  "accent": "teal"
}
```

Create validation in Python or JavaScript. At minimum validate:

- composition ID;
- positive duration;
- required text fields;
- referenced local assets exist;
- allowed variants;
- no remote URLs;
- hero-frame timestamp is inside the composition duration.

Do not create an enormous generic schema. The goal is to learn what each template actually needs.

---

# 13. Rendering scripts

Create a CLI similar to:

```bash
python template_lab/scripts/render_lab.py editorial_title --draft
python template_lab/scripts/render_lab.py document_investigation --draft
python template_lab/scripts/render_lab.py three_subject_collage --final
python template_lab/scripts/render_lab.py golden_reel --final
python template_lab/scripts/render_lab.py all --draft
```

Required behavior:

1. Validate dependencies.
2. Validate the selected config.
3. Resolve the correct HTML composition.
4. Invoke the locally pinned HyperFrames CLI.
5. Save output under `template_lab/renders/draft` or `template_lab/renders/final`.
6. Run FFprobe after rendering.
7. Verify duration, width, height and frame rate.
8. Print a clear summary and output path.
9. On failure, preserve logs and print the final useful error lines.

Do not use `--quiet` without capturing a detailed log file.

Provide a separate hero-frame capture command. It can use HyperFrames snapshot support if available, or FFmpeg extraction from a rendered file.

Example:

```bash
python template_lab/scripts/capture_hero_frames.py golden_reel
```

---

# 14. Tests and quality checks

## Automated tests

Add lightweight tests for:

- config validation;
- missing asset detection;
- duration metadata;
- draft/final resolution settings;
- stable composition IDs;
- output file existence after an optional integration render;
- FFprobe duration tolerance;
- no remote asset URLs inside configs or generated HTML.

Do not require a full HyperFrames render for every normal unit-test run. Mark render tests separately if needed.

## Visual inspection checklist

Document a manual checklist in `template_lab/README.md`:

### Static composition

- hero frame looks good when paused;
- hierarchy is obvious within one second;
- text is readable;
- composition is asymmetric but balanced;
- no web-dashboard appearance;
- paper and archival materials feel tactile.

### Motion

- something meaningful changes every few seconds;
- entrance, hold and exit are all present;
- movement does not interfere with readability;
- no excessive bounce;
- camera motion is subtle;
- transitions feel editorial, not like slideshow dissolves.

### Technical

- browser seeking matches render seeking;
- assets load locally;
- final animation is not cut off;
- render dimensions/FPS/duration are correct;
- no JavaScript errors;
- no text overflow at 16:9 draft or final resolution.

---

# 15. README requirements

The README must explain:

1. What the Template Lab is and is not.
2. Installation commands.
3. How to start the browser preview.
4. How to render one template.
5. How to render all templates.
6. How to capture hero frames.
7. The draft versus final profiles.
8. Where outputs and logs are saved.
9. How each template is configured.
10. How to add a new template later.
11. Known limitations.
12. Why this lab is intentionally isolated from Modules 1–3.
13. The exact command sequence used to verify completion.

---

# 16. Scope controls

Do not do any of the following in this task:

- do not call Claude or any LLM;
- do not modify the production scene-plan schema;
- do not rewrite asset fetching;
- do not integrate voiceover timing;
- do not generate the 45-second final clip;
- do not add Module 3 timeline export;
- do not create separate text/subject/chart stems;
- do not build more than the three required templates plus the combined reel;
- do not introduce a full front-end framework;
- do not use remote fonts or runtime CDN scripts;
- do not hide rendering failures;
- do not claim success without producing actual draft renders and hero frames.

---

# 17. Implementation strategy

Use this sequence:

## Phase A: inspect and plan

- inspect supplied modules and visual references;
- confirm HyperFrames/Node/Python assumptions;
- write a concise implementation plan;
- identify reusable behavior from `module_2_render.py` without changing production code.

## Phase B: static hero frames

- create design tokens and common CSS;
- generate local sample assets;
- implement all three templates as static hero compositions first;
- confirm layouts before animation.

## Phase C: motion primitives

- implement and test shared GSAP primitives;
- ensure all primitives accept a shared timeline and absolute start time;
- add deterministic camera and grain behavior.

## Phase D: browser preview

- implement preview controls and debug overlays;
- verify seeking;
- ensure no runtime network dependencies.

## Phase E: HyperFrames render

- implement draft/final render CLI;
- render three demos;
- capture hero frames;
- verify output metadata.

## Phase F: golden reel

- assemble the 20-second continuous composition;
- implement connected transitions;
- render draft and final versions;
- capture transition and hero frames.

## Phase G: documentation and final report

- complete README;
- run tests;
- provide exact output locations;
- report compromises and remaining visual issues honestly.

---

# 18. Definition of done

The task is complete only when all of the following exist and work:

- isolated `template_lab/` folder;
- browser gallery with preview controls;
- three independent compositions;
- one 20-second golden reel;
- local design tokens and reusable motion primitives;
- no runtime CDN dependencies;
- draft render of each template;
- final render of the golden reel;
- hero-frame PNGs for each template and transition frames for the reel;
- FFprobe verification output;
- unit/config tests;
- README with reproducible commands;
- no changes that break existing Modules 1–3.

Visual acceptance criteria:

- hero frames resemble the tactile editorial language of the references;
- visual hierarchy is strong;
- dashed frames/lines actually draw;
- document highlighting clearly directs attention;
- three collage subjects enter sequentially and remain readable;
- camera motion is subtle;
- there is no generic slideshow fade sequence;
- the combined reel feels like one authored piece.

---

# 19. Required final response from you

After implementation, respond with:

1. A short architecture summary.
2. A file tree of everything created.
3. Exact commands to install, preview, render and test.
4. Paths to all draft/final renders and hero frames.
5. FFprobe verification summary.
6. A list of production files changed, if any.
7. A frank visual-quality assessment:
   - what matches the reference well;
   - what still feels weak;
   - what should be refined before building the 45-second prototype.
8. Any blockers or environment limitations.

Do not merely provide code snippets in the final response. Actually create the files and run the available checks.
