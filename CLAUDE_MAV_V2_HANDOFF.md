# MAV V2 Handoff For Next Claude Agent

## User Goal

The user wants the Template Lab MAV system to produce continuous Vox-style editorial motion sequences, not animated presentation slides.

The current v2 attempt technically works, but the user judged it creatively poor. Do not defend the current output. Treat it as a failed creative draft with useful infrastructure.

## Hard Constraints

- Do not modify production Modules 1-3 yet:
  - `module_1_assets.py`
  - `module_2_render.py`
  - `module_3_timeline.py`
- Preserve the fixed SVG library:
  - `template_lab/project/assets/editorial_svg/`
- Do not generate arbitrary HTML, CSS, JavaScript, SVG paths, remote assets, or one-off semantic artwork.
- Do not solve quality by adding decoration, cards, shadows, more icons, or slow pushes.
- Do not create deterministic/local creative fallback plans. The video plan must come from analysis of the script, research, numbers, and timing.
- API cost rule: do not run Claude, ElevenLabs, Gemini, or any paid/external API without explicit user confirmation for that exact run.

## Source Inputs

Use the existing pipeline inputs, not invented script/fact files:

- `writer.py`
- `voiceover.py`
- `raw_numbers.json`
- `grounded_research.txt`
- `current_target.txt`

Current live MAV run:

- `template_lab/runs/memory-chip-live-001/`
- Existing narration: `template_lab/runs/memory-chip-live-001/narration.json`
- Existing audio: `template_lab/runs/memory-chip-live-001/voiceover.mp3`
- Existing timing: `template_lab/runs/memory-chip-live-001/audio_timing.json`

Do not regenerate narration or audio unless the user explicitly asks and confirms paid API usage.

## Reference Video

Reference file:

- `Turn Canva Into a Vox-Level Editing Machine.mp4`

The previous agent sampled and analyzed the first two minutes and created:

- `template_lab/VOX_REFERENCE_MOTION_ANALYSIS.md`

Important observations from that analysis:

- The reference uses timeline/object continuity, not hard resets.
- Objects become evidence and then become the next transition.
- Text is punctuation, not a slide heading.
- Numbers and charts build progressively.
- Camera moves follow an axis, object, document, or reveal.
- Payoffs often happen in the final third of a scene.
- Document/photo/film/paper layers interrupt and then rejoin the main timeline.

## Gap Analysis

Created:

- `template_lab/MAV_GAP_ANALYSIS.md`

Main current-system gaps:

- Schema still allowed template/headline/icon thinking.
- Old output used static labeled SVGs as nouns.
- Scenes reset each paragraph.
- Motion was mostly entrances.
- Camera was generic.
- Validation passed technical safety but not editorial motion quality.

The handoff file includes a gap-closure matrix, but treat it as infrastructure, not proof of quality.

## Current V2 Artifacts

Live Claude scene planner was run once with user approval.

Created:

- `template_lab/runs/memory-chip-live-001/scene_plan_v2.candidate.json`
- `template_lab/runs/memory-chip-live-001/scene_plan_v2.json`
- `template_lab/runs/memory-chip-live-001/compositions/master_v2.html`
- `template_lab/runs/memory-chip-live-001/preview_manifest_v2.json`
- `template_lab/runs/memory-chip-live-001/validation/plan_validation_v2.json`
- `template_lab/runs/memory-chip-live-001/validation/layout_validation_v2.json`
- `template_lab/runs/memory-chip-live-001/validation/presentation_risk.json`

Preview URL, if server is running:

```text
http://127.0.0.1:8766/runs/memory-chip-live-001/compositions/master_v2.html
```

Current server was observed on port `8766`.

## What Passed Technically

Commands run locally:

```bash
cd template_lab
python3 -m unittest discover -s tests
```

Result:

```text
28 tests OK, 1 skipped
```

Browser smoke test passed:

- `master_v2.html` loaded.
- No console errors.
- In-page QA passed.
- Play button advanced timeline and audio together to about `3.7s`.

Validation status:

- Plan validation: passed
- Layout QA: passed
- Presentation-risk QA: passed

Again: these checks did not guarantee good editorial motion. The user still disliked the result.

## Files Added Or Heavily Changed

New analysis/docs:

- `CLAUDE_MAV_V2_HANDOFF.md`
- `template_lab/VOX_REFERENCE_MOTION_ANALYSIS.md`
- `template_lab/MAV_GAP_ANALYSIS.md`

New registries:

- `template_lab/project/motion_grammars.json`
- `template_lab/project/continuity_registry.json`

Changed/added MAV scripts:

- `template_lab/scripts/mav_schema.py`
- `template_lab/scripts/mav_plan.py`
- `template_lab/scripts/mav_generate.py`
- `template_lab/scripts/mav_build_preview.py`
- `template_lab/scripts/mav_layout_qa.py`
- `template_lab/scripts/mav_visual_qa.py`
- `template_lab/scripts/mav_presentation_risk.py`

New tests:

- `template_lab/tests/test_motion_grammars.py`
- `template_lab/tests/test_continuity.py`
- `template_lab/tests/test_presentation_risk.py`

## Important Implementation Notes

### V2 Planner

`template_lab/scripts/mav_plan.py` now has:

- `plan_choreography_scenes(...)`

This intentionally refuses local generation when `use_model=False`.

The v2 planner is supposed to call Claude and return:

```json
{
  "version": "2.0",
  "planner_mode": "choreography_v2",
  "run_id": "...",
  "title": "...",
  "duration": 0,
  "scenes": [
    {
      "id": "s1",
      "start": 0,
      "duration": 0,
      "narration_ids": ["p1"],
      "visual_thesis": "...",
      "scene_shell": "...",
      "layout_variant": "...",
      "motion_grammar": "...",
      "initial_state": {},
      "objects": [],
      "actions": [],
      "display_text": {},
      "continuity_in": {},
      "continuity_out": {},
      "camera_sequence": [],
      "transition_out": {}
    }
  ]
}
```

### Renderer

`template_lab/scripts/mav_build_preview.py` has:

- `build_preview_v2(...)`
- `_v2_scene_html(...)`

The renderer currently supports v2 action primitives in a broad but still somewhat generic way:

- `reveal`
- `count_to`
- `replace_value`
- `draw_connection`
- `trace_path`
- `compare_values`
- `highlight`
- `annotate`
- `underline`
- `stamp`
- `interrupt`
- `paper_cover`
- `compress`
- `expand`
- `scale`
- `transform_role`
- `carry_to_next_scene`
- `collapse`

Likely problem: renderer actions are still too generic and not composition-specific enough. The next agent should make the renderer produce actual editorial choreography from the finite grammar, not just apply generic effects to generic positions.

### Validation

`validate_choreography_plan(...)` in `mav_schema.py` checks:

- visual thesis required
- approved scene shells
- approved motion grammars
- approved SVGs/palettes/variants
- approved action vocabulary
- at least three timed actions for major scenes
- not only entrance actions
- final 40 percent has meaningful action
- headline length
- camera sequence required
- continuity ratio
- document annotation exists
- cause-and-effect exists
- object transformation exists

`mav_presentation_risk.py` checks:

- too few state changes
- front-loaded actions
- no final payoff
- three labeled static objects
- generic camera
- only entrances
- repeated grammar/shell
- full scene reset runs

Likely problem: these checks are necessary but not sufficient. They can be satisfied by bad content.

## Current Creative Failure

The current `scene_plan_v2.json` still feels bad because:

- It uses SVG nouns with action labels rather than designing a full visual sentence.
- The renderer makes many actions feel like UI effects, not editorial logic.
- Objects do not truly preserve spatial identity across scene cuts; continuity is mostly declared in JSON.
- The current shells are too generic and do not create a board/timeline/document system that accumulates over time.
- The output still reads as "headline plus objects" too often.
- The final scene does not really stage "three signals" with a scan/collapse/payoff; it remains symbolic.

## Recommended Next-Agent Plan

1. Re-watch the first two minutes of the Vox reference.
2. Open `template_lab/VOX_REFERENCE_MOTION_ANALYSIS.md` and verify/expand it.
3. Open the current control and v2 previews:

```text
http://127.0.0.1:8766/runs/memory-chip-live-001/compositions/master.html
http://127.0.0.1:8766/runs/memory-chip-live-001/compositions/master_v2.html
```

4. Do not trust the current v2 plan. Use it only as a negative example.
5. Improve the planner prompt so Claude must return scene-level choreography with:
   - persistent stage/system across scenes
   - actual object handoff mechanics
   - specific setup/development/payoff actions
   - fewer headline/object layouts
   - visual evidence before text labels
6. Improve renderer shells before another expensive planner run:
   - one shared editorial board/timeline layer across the whole master
   - persistent carried objects rendered between scene boundaries
   - scene shells with concrete spatial semantics
   - action primitives tied to geometry, not generic DOM effects
   - document/timeline/data stages that visually accumulate
7. Only after local renderer/shell improvements, ask the user for explicit approval to run Claude again.

## Suggested Prompt Direction For Next Claude Planner

Tell Claude:

```text
You are not selecting icons.
You are directing an evidence board over time.

For each narration beat:
- State the visual claim.
- Choose the persistent object or axis entering from the prior beat.
- Define what new evidence is introduced.
- Define what physically changes on screen.
- Define the exact payoff in the final third.
- Define what object/shape/line exits into the next beat.

Avoid:
- headline plus three objects
- static symbolic icons
- generic reveal/scale/highlight as the whole scene
- continuity that only exists in JSON
- labels that explain what the motion should have explained
```

## Local-Only Commands

Safe local commands:

```bash
cd template_lab
python3 -m unittest discover -s tests
python3 scripts/mav_build_preview.py --run-id memory-chip-live-001 --v2
python3 scripts/mav_layout_qa.py --run-id memory-chip-live-001 --v2
PYTHONPATH=scripts python3 scripts/mav_presentation_risk.py --run-id memory-chip-live-001
```

Do not run paid/API commands unless user confirms.

## Paid/API Commands

The next Claude planner call should only happen after explicit user approval.

Do not run this casually:

```bash
cd template_lab
python3 scripts/mav_generate.py \
  --run-id memory-chip-live-001 \
  --choreography-v2 \
  --use-claude \
  --confirm-paid-api
```

Also be careful: the full generator path may touch narration/audio depending on flags and cache state. Prefer a narrow planner-only script that reuses:

- existing `input.json`
- existing `narration.json`
- existing `audio_timing.json`
- existing `voiceover.mp3`

## User Sentiment

The user is frustrated. They care about:

- API cost discipline
- no fake deterministic creative plans
- professional motion quality
- not wasting time with technically passing but visually poor previews

Be direct. If the system is not good, say it is not good and fix the actual cause.
