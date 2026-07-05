# Template Lab Cleanup Scan

Current product surface: MAV v2 scene planning and interactive HTML preview using the fixed editorial SVG library.

Kept:
- `scripts/mav_*.py` pipeline modules for inputs, narration, audio, timing, Claude planning, validation, preview building, presentation-risk checks, and local preview serving.
- `project/assets/editorial_svg/` fixed SVG asset library and manifest.
- `project/js/svg_*.js`, `project/js/composition_runtime.js`, `project/css/tokens.css`, `project/css/common.css`, `project/css/editorial_svg.css`, and `project/vendor/gsap.min.js` required by generated previews.
- `project/motion_grammars.json` and `project/continuity_registry.json` used by the v2 planner and validator.
- MAV and SVG validation tests.

Removed:
- Generated run outputs under `runs/`.
- Rendered MP4/PNG/log artifacts under `renders/`.
- `node_modules/`, package lock, and HyperFrames render tooling.
- Old standalone procedural compositions, configs, gallery, contact-sheet scripts, render scripts, and tests.
- `.DS_Store` and `__pycache__` noise.

Reason:
The old procedural/golden-reel lab was a control/experiment surface. The active system is now a generated MAV v2 preview pipeline. Keeping both created duplicate paths, misleading docs, stale tests, and confusing URLs.
