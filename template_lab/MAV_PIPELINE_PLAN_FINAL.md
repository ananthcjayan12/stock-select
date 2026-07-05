# MAV Pipeline Plan

Current Template Lab scope: MAV v2 only.

## Flow

1. Read root pipeline inputs:
   - `current_target.txt`
   - `raw_numbers.json`
   - `grounded_research.txt`
2. Generate narration from the existing MAV scripting context.
3. Generate ElevenLabs timed voiceover when explicitly confirmed.
4. Derive paragraph timing from ElevenLabs alignment.
5. Ask Claude for `scene_plan_v2.json` using the fixed schema, motion grammars, continuity registry, and SVG manifest.
6. Validate:
   - schema and forbidden keys
   - approved SVG IDs, variants, palettes, animations
   - timing alignment
   - v2 slot layout
   - continuity
   - presentation-risk checks
7. Build interactive preview:
   - `runs/<run-id>/compositions/master_v2.html`
   - `runs/<run-id>/preview_manifest_v2.json`
8. Serve locally with `scripts/serve_lab.py`.

## Non-Goals

- No production Modules 1-3 integration yet.
- No arbitrary Claude-generated HTML, CSS, JavaScript, SVG paths, or remote assets.
- No local creative fallback for v2 scene choreography.
- No standalone procedural gallery/golden reel surface.
- No MP4 rendering in the normal preview path.

## Paid API Rule

Claude, ElevenLabs, Gemini, and any other paid or external API require explicit user confirmation for that exact run. Local rebuild and QA commands must not call paid APIs.
