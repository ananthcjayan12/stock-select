# Claude Code Task: Rebuild the MAV Planner and Template Lab to Match the Motion Language of the Attached Vox-Style Reference Video

## Context

You are being given:

1. A long Vox-style reference video.
2. The current Template Lab project.
3. The current MAV pipeline plan.
4. The current `mav_plan.py`.
5. A generated `scene_plan.json`.
6. The current browser preview output, which works technically but looks like an animated presentation.

Your job is not to copy the reference video shot-for-shot.

Your job is to study its visual language, editing grammar, pacing, transitions, information hierarchy, motion design, and scene construction, then modify the Template Lab MAV system so future generated previews feel like editorial motion design rather than presentation slides.

The current fixed-SVG architecture must remain.

Do not replace the system with arbitrary Claude-generated HTML, arbitrary SVG generation, remote images, or one-off animation code.

The target is:

```text
Fixed SVG library
+ deterministic templates
+ deterministic motion primitives
+ richer scene choreography
+ object continuity
+ editorial pacing
```

---

# Primary problem to solve

The current output feels like a presentation because it follows this pattern:

```text
Narration paragraph
→ choose a template
→ place one to three icons
→ add a headline
→ apply a slow push
→ cut to another layout
```

The new system must follow this pattern:

```text
Narration idea
→ identify the visual claim
→ stage a sequence of actions
→ reveal information progressively
→ transform or connect objects
→ create a payoff
→ carry an object or visual motif into the next scene
```

The goal is not simply to improve styling.

The goal is to change the planning grammar from:

```text
static layout selection
```

to:

```text
editorial motion choreography
```

---

# Phase 1: Analyze the attached reference video

Watch the entire attached reference video before changing code.

Do not rely only on the title or transcript.

Create a structured analysis document:

```text
VOX_REFERENCE_MOTION_ANALYSIS.md
```

## Analyze at three levels

### A. Macro structure

Identify:

- Average shot or composition duration
- Number of major visual sections
- How often the composition fully resets
- How often an object persists across scenes
- How often text is used as the main visual
- How often diagrams, documents, charts, maps, or icons appear
- How often the camera moves
- How often the scene changes without a hard cut
- How often visual information is introduced progressively

### B. Scene grammar

For at least 20 representative sequences, record:

```text
Timestamp
Narration idea
Visual thesis
Initial state
Action 1
Action 2
Action 3
Payoff
Transition into next scene
Objects carried forward
Text used
Camera behavior
```

Example format:

```json
{
  "timestamp": "01:12–01:18",
  "narration_idea": "A few suppliers control the market",
  "visual_thesis": "Many buyers depend on three nodes",
  "initial_state": "Multiple buyer icons appear",
  "actions": [
    "buyers connect to three supplier nodes",
    "supplier nodes grow",
    "other nodes fade",
    "connection lines compress into a bottleneck"
  ],
  "payoff": "three nodes visually dominate the system",
  "transition": "the bottleneck line becomes the next chart axis",
  "camera": "slow push toward the bottleneck",
  "text": ["THREE SUPPLIERS"]
}
```

### C. Motion vocabulary

Create a list of recurring motion techniques.

Look for patterns such as:

- sequential reveal
- object build
- object transformation
- visual substitution
- comparison animation
- diagram tracing
- timeline interruption
- document annotation
- zoom into detail
- object-to-object transition
- text as transition
- masking
- wiping through an object
- camera follow
- focus shift
- scale contrast
- controlled parallax
- foreground/background layering
- object persistence
- staged emphasis
- number counting
- data morphing
- visual metaphor

Do not describe motion vaguely.

Avoid phrases such as:

```text
nice animation
smooth transition
dynamic movement
```

Describe the actual visual operation.

---

# Phase 2: Compare the current MAV output against the reference

Create:

```text
MAV_GAP_ANALYSIS.md
```

Compare the current output with the attached reference.

Use the current `mav_plan.py`, generated `scene_plan.json`, current templates, and preview.

Explicitly identify:

- Where the current system creates presentation layouts
- Where it displays icons instead of creating visual actions
- Where scenes reset instead of maintaining continuity
- Where on-screen text sounds like financial presentation copy
- Where motion presets are only entrances rather than storytelling actions
- Where template contracts are too rigid
- Where all scenes use conservative `compact` variants
- Where camera options are too limited
- Where three-card layouts cause slide-like composition
- Where static labels replace visual explanation
- Where the current fallback planner generates non-creative results
- Where the validator encourages safe but visually generic output

Do not begin implementation until this comparison is complete.

---

# Phase 3: Redesign the planning schema

The current scene schema is too shallow.

It mostly describes:

```text
template
objects
headline
camera intent
transition
```

Replace or extend it with a choreography-based schema.

## Required scene fields

Every scene must include:

```json
{
  "id": "scene_03",
  "start": 12.4,
  "duration": 7.8,
  "narration_ids": ["p3"],
  "visual_thesis": "Three suppliers control the flow of advanced memory",
  "scene_shell": "editorial_stage",
  "layout_variant": "asymmetric_network",
  "initial_state": {},
  "actions": [],
  "display_text": {},
  "continuity_in": {},
  "continuity_out": {},
  "camera_sequence": [],
  "transition_out": {}
}
```

## `visual_thesis`

This must explain the visual meaning in one sentence.

Bad:

```text
Show three companies
```

Good:

```text
Many buyers depend on only three supplier nodes
```

The visual thesis must describe a relationship, contrast, transformation, or consequence.

## `initial_state`

Defines what exists at scene start.

Example:

```json
{
  "objects": [
    {
      "id": "supplier_a",
      "element_id": "technology.semiconductor_chip",
      "slot": "left"
    }
  ]
}
```

## `actions`

Each scene must contain at least three timed internal actions unless the scene is intentionally a short transition.

Example:

```json
[
  {
    "at": 0.0,
    "action": "reveal",
    "target": "supplier_a",
    "preset": "paper_drop"
  },
  {
    "at": 0.8,
    "action": "reveal",
    "target": "supplier_b",
    "preset": "paper_drop"
  },
  {
    "at": 1.6,
    "action": "draw_connection",
    "from": "buyer_group",
    "to": "supplier_group"
  },
  {
    "at": 3.0,
    "action": "compress_network",
    "target": "supplier_group"
  },
  {
    "at": 4.2,
    "action": "annotate",
    "target": "supplier_group",
    "text": "ONLY THREE"
  }
]
```

## `continuity_in` and `continuity_out`

At least half the scenes should carry a visual object, line, number, shape, or motif between scenes.

Example:

```json
{
  "continuity_out": {
    "object_id": "revenue_line",
    "next_role": "timeline_axis"
  }
}
```

## `camera_sequence`

Do not use one camera intent for the whole scene.

Allow a sequence:

```json
[
  {
    "from": 0.0,
    "to": 2.5,
    "intent": "locked"
  },
  {
    "from": 2.5,
    "to": 5.5,
    "intent": "follow_target",
    "target": "bottleneck"
  },
  {
    "from": 5.5,
    "to": 7.8,
    "intent": "push_to_transition",
    "target": "timeline_axis"
  }
]
```

The renderer owns exact transforms and GSAP implementation.

---

# Phase 4: Build a finite motion-grammar registry

Do not let Claude create arbitrary animation instructions.

Create a reviewed motion-grammar registry.

Suggested file:

```text
project/motion_grammars.json
```

Implement at least the following grammars:

```text
reveal_evidence
compare_values
count_and_break
trace_system
build_then_break
concentrate_nodes
timeline_interruption
document_annotation
zoom_into_detail
cause_and_effect
before_after
question_then_reveal
object_transformation
network_bottleneck
map_to_chart
chart_to_timeline
number_to_object
object_to_transition
collapse_to_symbol
expand_from_symbol
sequence_of_three
headline_takeover
```

Each grammar must define:

- required input roles
- allowed object counts
- approved action sequence
- approved camera patterns
- approved transitions
- timing constraints
- readable hold requirements
- compatible templates or scene shells

Example:

```json
{
  "id": "compare_values",
  "required_roles": [
    "baseline",
    "result"
  ],
  "optional_roles": [
    "annotation"
  ],
  "actions": [
    "reveal_baseline",
    "reveal_result",
    "show_difference",
    "annotate_difference",
    "transform_result_forward"
  ],
  "compatible_shells": [
    "editorial_stage",
    "data_stage"
  ]
}
```

---

# Phase 5: Replace slide-shaped templates with scene shells

Keep deterministic layout control, but reduce dependence on slide templates.

Use flexible scene shells such as:

```text
editorial_stage
data_stage
document_stage
network_stage
timeline_stage
map_stage
full_frame_type_stage
evidence_stage
```

A scene shell defines:

- safe area
- text zones
- object zones
- layering
- clipping
- camera bounds
- background treatment

The motion grammar defines what happens inside the shell.

Avoid making the planner choose between many rigid slide layouts such as:

```text
three_card_compare
title_stack
market_chart
```

Those may remain as legacy templates or safe fallbacks, but should not dominate creative planning.

---

# Phase 6: Expand approved action vocabulary

Create deterministic renderer support for actions such as:

```text
reveal
hide
move
scale
rotate
draw_connection
erase_connection
highlight
underline
annotate
count_to
replace_value
compare_values
group
ungroup
compress
expand
collapse
transform_role
mask_reveal
paper_cover
paper_remove
stamp
interrupt
focus
defocus
bring_forward
send_backward
trace_path
follow_path
split
merge
reorder
carry_to_next_scene
```

Claude may select only approved actions.

The renderer must own:

- exact GSAP calls
- easing
- timing defaults
- transform origins
- clipping
- Z-order
- DOM structure

---

# Phase 7: Rewrite the Opus planning prompt

The motion-director prompt must emphasize choreography, not object selection.

It should say:

```text
Do not create a slide.

Do not place several icons beside a headline and stop.

Every scene must change meaningfully over time.

Every scene must contain:
1. a visual setup,
2. a development,
3. a visual payoff.

Use progressive disclosure.

Prefer one focal idea at a time.

Use SVG assets as actors in a visual sentence.

Use text sparingly.

Use numbers as animated evidence, not as static presentation headings.

Carry objects, lines, or shapes between scenes when possible.

Choose motion grammars before choosing assets.

Do not reset the full composition at every paragraph.

Do not use three-card compare unless the narration is genuinely comparing three parallel entities.

Do not use slow push as the primary source of motion.

Do not repeat the same shell or motion grammar in adjacent scenes.

At least half of transitions must be motivated by an object already on screen.

Return strict JSON only.
```

The prompt must also include selected examples from the reference analysis.

Do not merely describe the reference as “Vox style.”

Translate the observed techniques into explicit planner rules.

---

# Phase 8: Rewrite the fallback planner

The current round-robin fallback is not a creative planner.

It cycles templates and assets and creates presentation-like scenes.

Change its role.

## New fallback behavior

When the model is unavailable:

- generate only a safe diagnostic preview
- mark the plan as `diagnostic_fallback`
- use a clear warning in the preview UI
- do not present it as a creative result
- do not use it for final quality evaluation

The fallback may use:

```text
safe_editorial_card
```

for every narration beat.

Its purpose is only to test:

- timing
- audio
- registry loading
- schema
- browser preview
- export path

Do not use it to judge visual quality.

---

# Phase 9: Rewrite display-text rules

On-screen copy must be editorial, short, and visual.

Bad:

```text
Q3 EPS $25.11 vs $20.83 estimate
```

Better:

```text
EXPECTATIONS:
BEATEN
```

Then animate:

```text
$20.83
→
$25.11
```

Bad:

```text
June 30: antitrust lawsuit filed
```

Better:

```text
SIX DAYS LATER—
THE LAWSUIT
```

Bad:

```text
Watch guidance, pricing, lawsuit timeline
```

Better:

```text
NOW WATCH
THREE SIGNALS
```

Rules:

- headline is usually 2–6 words
- supporting line is usually 2–8 words
- numerical details should be separate animated evidence
- do not repeat the narration sentence on screen
- do not create earnings-slide language
- do not make every scene headline + subtitle + labeled icons
- some scenes may use no headline after the initial reveal

---

# Phase 10: Add continuity planning

Create a continuity registry for transferable visual roles.

Examples:

```text
chart_line
timeline_axis
connection_line
underline
highlight_box
paper_card
number_counter
chip
document
warning_stamp
circle_node
```

The planner may declare:

```json
{
  "continuity_out": {
    "source_object": "actual_eps",
    "transfer_role": "chart_line",
    "next_scene_target": "revenue_curve"
  }
}
```

The renderer maps this to a tested transition.

At least 50 percent of scene boundaries should use:

- object continuity
- shape continuity
- line continuity
- color continuity
- mask continuity
- camera continuity

Do not use a hard reset at every boundary.

---

# Phase 11: Improve visual QA

Add checks beyond technical overflow.

## Deterministic checks

Detect:

- scene has fewer than two meaningful state changes
- all scene objects appear within the first 20 percent of the scene
- scene remains visually unchanged for more than 2.5 seconds
- three or more labeled cards remain visible simultaneously without transformation
- adjacent scenes use the same shell and grammar
- more than two consecutive scenes use `slow_push`
- scene contains headline plus three static labeled objects
- no continuity object is used across three consecutive boundaries
- every action happens only as an entrance
- final 40 percent of scene has no meaningful action

Create warnings such as:

```text
PRESENTATION_RISK_STATIC_LAYOUT
PRESENTATION_RISK_THREE_LABELED_CARDS
PRESENTATION_RISK_NO_INTERNAL_PAYOFF
PRESENTATION_RISK_GENERIC_CAMERA
PRESENTATION_RISK_FULL_SCENE_RESET
```

## Subjective visual review

Ask the visual QA model:

- Does this feel like editorial motion design or a presentation?
- Is information revealed over time?
- Do objects perform explanatory actions?
- Is the focal point clear at each moment?
- Does the scene have a visual payoff?
- Is the transition motivated?
- Does the scene visually explain the narration?
- Is there excessive reliance on cards, labels, and icons?

---

# Phase 12: Rebuild the current test plan

Use the current Micron narration and timing.

Create a new scene plan using the revised choreography schema.

Do not change the spoken audio unless absolutely required.

The new preview should specifically improve these existing scenes:

## Earnings beat

Current:

```text
calendar card
coin stack card
bar-chart card
```

New:

```text
calendar stamps the date
estimate value appears
actual EPS overtakes estimate
difference is highlighted
actual value transforms into the next revenue line
```

## AI demand beat

Current:

```text
AI brain
data center
banknote
```

New:

```text
AI node multiplies
connections flow into server racks
memory-chip demand intensifies
capacity line narrows
revenue figure emerges from the system
```

## Valuation beat

Current:

```text
line chart and balance-scale icons
```

New:

```text
trailing multiple appears
forward multiple drops below it
the distance between them expands
a question annotation appears
the lower value becomes visually conditional
```

## Lawsuit beat

Current:

```text
gavel
handshake
warning triangle
```

New:

```text
earnings timeline advances to June 30
legal document interrupts the timeline
company nodes connect
connection turns into alleged coordination
gavel strikes the connection
warning stamp partially covers the earnings story
```

## Conclusion beat

Current:

```text
magnifying glass and clock
```

New:

```text
three signals appear one at a time
guidance
pricing
lawsuit timeline
magnifying glass moves between them
all three collapse into one unresolved tension mark
```

---

# Required deliverables

Create or update:

```text
VOX_REFERENCE_MOTION_ANALYSIS.md
MAV_GAP_ANALYSIS.md
project/motion_grammars.json
project/continuity_registry.json
scripts/mav_schema.py
scripts/mav_plan.py
scripts/mav_validate.py
scripts/mav_build_preview.py
scripts/mav_layout_qa.py
scripts/mav_visual_qa.py
tests/test_motion_grammars.py
tests/test_presentation_risk.py
tests/test_continuity.py
```

Also generate:

```text
runs/<run_id>/scene_plan_v2.json
runs/<run_id>/validation/presentation_risk.json
runs/<run_id>/compositions/master_v2.html
```

---

# Acceptance criteria

The revised preview passes only when:

1. Every major scene has setup, development, and payoff.
2. Every major scene has at least three meaningful timed actions.
3. At least half of scene boundaries use visual continuity.
4. No more than two consecutive scenes use the same camera behavior.
5. No more than one scene uses a three-card layout.
6. Three-card layout is used only for a true parallel comparison.
7. Static labeled icons are not the main explanatory mechanism.
8. Numerical information is animated as evidence.
9. At least one object changes role across scenes.
10. At least one scene uses document annotation.
11. At least one scene uses a cause-and-effect diagram.
12. At least one scene uses object transformation.
13. The final 40 percent of each major scene still contains meaningful visual development.
14. Browser QA reports no overflow or illegal collision.
15. Presentation-risk checks pass.
16. The full preview feels like one continuous editorial sequence rather than six separate slides.
17. No arbitrary HTML, CSS, JS, or semantic SVG is generated by Claude.
18. The exact same composition remains compatible with later HyperFrames export.

---

# Final instruction

Do not begin by adding more decorative styling.

Do not solve the problem with more icons, more cards, more shadows, or more camera pushes.

First change the planning grammar.

The reference video should be treated as a motion-design textbook.

Extract its editorial techniques, convert those techniques into finite deterministic motion grammars, and then rebuild the current test preview using those grammars.

The fixed SVG library remains the visual vocabulary.

The new motion grammar is what must make that vocabulary behave like a designed video rather than a presentation.
