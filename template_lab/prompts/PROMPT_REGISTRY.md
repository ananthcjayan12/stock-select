# MAV Prompt Registry

All LLM prompts used in the MAV video pipeline live in `template_lab/prompts/`.

Every prompt is a plain `.txt` file that can be edited without touching Python code.
The `prompts/__init__.py` module provides `load("name")` to read and substitute variables.

For a more operational edit guide, including which step to re-run after each prompt change, see `PROMPT_MAPPING.md`.
For prompt-to-model mapping, edit `prompt_model_mapping.json` and see `PROMPT_MODEL_MAPPING.md`.

## Prompt Map

| # | Prompt File | Used In | LLM | Phase | Purpose |
|---|---|---|---|---|---|
| 1 | `script_structure.system.txt` | `mav_script.py` → Phase 1 | Gemini Flash-Lite | Script Gen | Design 6-beat narrative skeleton from financial data |
| 2 | `script_structure.user.txt` | `mav_script.py` → Phase 1 | Gemini Flash-Lite | Script Gen | Provides topic, research, facts to the architect |
| 3 | `script_writing.system.txt` | `mav_script.py` → Phase 2 | Gemini Flash-Lite | Script Gen | Expand skeleton into 105-120 word spoken narration |
| 4 | `script_writing.user.txt` | `mav_script.py` → Phase 2 | Gemini Flash-Lite | Script Gen | Provides the skeleton + topic to the writer |
| 5 | `scene_architect.system.txt` | `mav_plan.py` → Phase 1 | Gemini Flash-Lite | Scene Plan | Determine scene boundaries and visual theses |
| 6 | `scene_architect.user.txt` | `mav_plan.py` → Phase 1 | Gemini Flash-Lite | Scene Plan | Provides narration, timing, Vox rules |
| 7 | `motion_director.system.txt` | `mav_plan.py` → Phase 2 | Gemini Flash-Lite | Scene Plan | Choose grammars, camera, continuity, transitions |
| 8 | `motion_director.user.txt` | `mav_plan.py` → Phase 2 | Gemini Flash-Lite | Scene Plan | Provides scene outline + grammar/continuity registries |
| 9 | `asset_placer.system.txt` | `mav_plan.py` → Phase 3 | Gemini Flash-Lite | Scene Plan | Bind SVG assets, slots, timed actions, display text |
| 10 | `asset_placer.user.txt` | `mav_plan.py` → Phase 3 | Gemini Flash-Lite | Scene Plan | Provides choreography + full SVG manifest |
| 11 | `plan_repair.system.txt` | `mav_plan.py` → Repair | Gemini Flash-Lite | Plan Repair | Fix specific validation violations |
| 12 | `plan_repair.user.txt` | `mav_plan.py` → Repair | Gemini Flash-Lite | Plan Repair | Provides violations + candidate + contracts |
| 13 | `vox_reference_rules.txt` | Shared snippet | — | — | Vox visual rules included in scene planning prompts |

## How to Edit Prompts

1. Open any `.txt` file in this directory
2. Edit the text directly — it's plain English
3. Variables use `{curly_braces}` and are substituted at runtime
4. Run the pipeline — changes take effect immediately, no code changes needed

## Variable Reference

### Script Prompts
- `{topic}` — Stock ticker + catalyst summary
- `{tone}` — e.g., "investigative editorial"
- `{narrative_mode}` — e.g., "sector_wave", "bull_breakout"
- `{target_duration}` — e.g., 50
- `{raw_numbers}` — Structured Yahoo Finance fundamentals JSON
- `{grounded_research}` — Catalyst research text
- `{fact_lines}` — Formatted pipeline fact handles
- `{story_skeleton}` — Output from Phase 1 (JSON)

### Scene Planning Prompts
- `{vox_reference_rules}` — Content of vox_reference_rules.txt
- `{narration_with_timing}` — Paragraphs with start/end times
- `{audio_duration}` — Total audio length in seconds
- `{scene_shells}` — Comma-separated approved shell names
- `{motion_grammars_summary}` — Grammar IDs with required roles
- `{motion_grammars_full}` — Complete motion_grammars.json
- `{continuity_roles}` — Continuity role IDs
- `{continuity_registry}` — Complete continuity_registry.json
- `{scene_outline}` — Output from Phase 1 (JSON)
- `{choreography_plan}` — Output from Phase 2 (JSON)
- `{assets_json}` — SVG manifest assets array
- `{run_id}` — Current run identifier
- `{input_payload}` — Full input context
- `{output_schema_summary}` — Scene plan v2 schema description

### Repair Prompts
- `{violations}` — List of validation violations
- `{candidate_plan}` — The scene plan that failed validation
- All scene planning variables also available

## Multi-Prompt Pipeline Flow

```
Script Generation:
  Phase 1: script_structure  →  6-beat skeleton (Gemini, fast)
  Phase 2: script_writing    →  Full narration (Gemini, quality)
  Phase 3: Local validation  →  Word count repair (no LLM)

Scene Planning:
  Phase 1: scene_architect   →  Scene boundaries + visual theses (Gemini)
  Phase 2: motion_director   →  Grammars, camera, continuity (Gemini)
  Phase 3: asset_placer      →  SVG binding, actions, text (Gemini)

Plan Repair (if validation fails):
  plan_repair               →  Fix specific violations (Gemini, fast)
```
