# MAV Prompt Mapping

This file maps every prompt file to the pipeline phase that uses it, the variables it receives, the artifact it influences, and the command step to re-run after edits.

For prompt-to-model mapping, edit `prompt_model_mapping.json` and see `PROMPT_MODEL_MAPPING.md`.

Prompt files are plain text. Edit the `.txt` files directly; no Python change is needed unless you rename a prompt file or add/remove a placeholder.

Important substitution rule: only exact placeholders like `{topic}` are replaced. Example JSON braces inside prompts are safe.

## Quick Edit Guide

| If You Want To Change | Edit These Prompts | Re-run |
|---|---|---|
| Story structure, beat order, narrative arc | `script_structure.system.txt`, `script_structure.user.txt` | `--from-step 2 --use-model --confirm-paid-api --force-paid-api` |
| Narrator voice, word count behavior, paragraph style | `script_writing.system.txt`, `script_writing.user.txt` | `--from-step 2 --use-model --confirm-paid-api --force-paid-api` |
| Scene count, scene boundaries, visual thesis | `scene_architect.system.txt`, `scene_architect.user.txt`, `vox_reference_rules.txt` | `--from-step 5 --use-model --confirm-paid-api` |
| Motion grammar, camera, continuity, transitions | `motion_director.system.txt`, `motion_director.user.txt`, `vox_reference_rules.txt` | `--from-step 5 --use-model --confirm-paid-api` |
| SVG asset choice, slots, timed actions, display text | `asset_placer.system.txt`, `asset_placer.user.txt` | `--from-step 5 --use-model --confirm-paid-api` |
| Validation repair behavior | `plan_repair.system.txt`, `plan_repair.user.txt` | `--from-step 6 --model-plan-repair --force-model-plan-repair --confirm-paid-api` |

## Pipeline Map

```text
generate_narration()
  script_structure.system + script_structure.user
    -> story_skeleton.json
  script_writing.system + script_writing.user
    -> narration.json

plan_choreography_scenes()
  vox_reference_rules
  scene_architect.system + scene_architect.user
    -> scene_outline.json
  motion_director.system + motion_director.user
    -> scene_choreography.json
  asset_placer.system + asset_placer.user
    -> scene_plan_v2.candidate.json

repair_choreography_scenes_with_model()
  plan_repair.system + plan_repair.user
    -> scene_plan_v2.repair_candidate.json
    -> scene_plan_v2.json after validation
```

## Prompt Details

| Prompt File | Python Call | Phase | Receives | Influences |
|---|---|---|---|---|
| `script_structure.system.txt` | `mav_script.py` `generate_narration()` | Script phase 1 system | No variables | Rules for the 6-8 beat story skeleton |
| `script_structure.user.txt` | `mav_script.py` `generate_narration()` | Script phase 1 user | `{topic}`, `{tone}`, `{narrative_mode}`, `{target_duration}`, `{raw_numbers}`, `{grounded_research}`, `{fact_lines}` | `story_skeleton.json` |
| `script_writing.system.txt` | `mav_script.py` `generate_narration()` | Script phase 2 system | No variables | Narrator voice, word count, paragraph contract |
| `script_writing.user.txt` | `mav_script.py` `generate_narration()` | Script phase 2 user | `{story_skeleton}`, `{topic}`, `{tone}`, `{target_duration}` | `narration.json`, `narration.txt`, `narration_elevenlabs.txt` |
| `vox_reference_rules.txt` | `mav_plan.py` `plan_choreography_scenes()` | Shared scene planning snippet | No variables | Injected into `scene_architect.user.txt`; steers Vox-style motion rules |
| `scene_architect.system.txt` | `mav_plan.py` `plan_choreography_scenes()` | Scene phase 1 system | No variables | Scene count, boundaries, visual thesis, narrative arc |
| `scene_architect.user.txt` | `mav_plan.py` `plan_choreography_scenes()` | Scene phase 1 user | `{vox_reference_rules}`, `{narration_with_timing}`, `{audio_duration}` | `scene_outline.json` |
| `motion_director.system.txt` | `mav_plan.py` `plan_choreography_scenes()` | Scene phase 2 system | `{scene_shells}`, `{motion_grammars_summary}`, `{continuity_roles}` | Motion grammar, camera, continuity rules |
| `motion_director.user.txt` | `mav_plan.py` `plan_choreography_scenes()` | Scene phase 2 user | `{scene_outline}`, `{motion_grammars_full}`, `{continuity_registry}`, `{narration_with_timing}` | `scene_choreography.json` |
| `asset_placer.system.txt` | `mav_plan.py` `plan_choreography_scenes()` | Scene phase 3 system | `{output_schema_summary}` | Asset binding, slots, action timing, display text rules |
| `asset_placer.user.txt` | `mav_plan.py` `plan_choreography_scenes()` | Scene phase 3 user | `{choreography_plan}`, `{scene_outline}`, `{narration_with_timing}`, `{input_payload}`, `{assets_json}`, `{run_id}`, `{audio_duration}` | `scene_plan_v2.candidate.json` |
| `plan_repair.system.txt` | `mav_plan.py` `repair_choreography_scenes_with_model()` | Repair system | No variables | Repair policy for validation and presentation-risk failures |
| `plan_repair.user.txt` | `mav_plan.py` `repair_choreography_scenes_with_model()` | Repair user | `{violations}`, `{candidate_plan}`, `{input_payload}`, `{narration}`, `{timing}`, `{assets_json}`, `{motion_grammars}`, `{continuity_registry}` | `scene_plan_v2.repair_candidate.json` |

## Variable Reference

| Variable | Meaning | Source |
|---|---|---|
| `{topic}` | Topic/ticker/catalyst summary | `build_input()` / pipeline inputs |
| `{tone}` | Narration tone | CLI `--tone`, default `investigative editorial` |
| `{narrative_mode}` | Classified story mode | `mav_inputs.classify_narrative_mode()` |
| `{target_duration}` | Target duration in seconds | CLI `--duration`, default `50` |
| `{raw_numbers}` | Structured fundamentals JSON | `raw_numbers.json` |
| `{grounded_research}` | Research text | `grounded_research.txt` |
| `{fact_lines}` | Bullet list of fact IDs and text | Built in `mav_script.py` |
| `{story_skeleton}` | JSON output from script phase 1 | `story_skeleton.json` |
| `{vox_reference_rules}` | Motion rules snippet | `vox_reference_rules.txt` |
| `{narration_with_timing}` | Narration paragraphs merged with start/end/duration | `narration.json` + `audio_timing.json` |
| `{audio_duration}` | Total audio duration | `audio_timing.json` |
| `{scene_shells}` | Approved scene shell IDs | `mav_schema.SCENE_SHELLS` |
| `{motion_grammars_summary}` | Short grammar list with required roles | `project/motion_grammars.json` |
| `{motion_grammars_full}` | Full grammar registry JSON | `project/motion_grammars.json` |
| `{continuity_roles}` | Continuity role IDs | `project/continuity_registry.json` |
| `{continuity_registry}` | Full continuity registry JSON | `project/continuity_registry.json` |
| `{scene_outline}` | JSON output from scene phase 1 | `scene_outline.json` |
| `{choreography_plan}` | JSON output from scene phase 2 | `scene_choreography.json` |
| `{input_payload}` | Full normalized run input | `input.json` |
| `{assets_json}` | Available SVG assets and allowed variants/palettes/animations | `project/assets/editorial_svg/manifest.json` |
| `{run_id}` | Current run id | CLI `--run-id` |
| `{output_schema_summary}` | Short description of final scene-plan schema | Built in `mav_plan.py` |
| `{violations}` | Validation/presentation issues to repair | `validate_choreography_plan()` + `presentation_risk_for_plan()` |
| `{candidate_plan}` | Failed candidate scene plan | `scene_plan_v2.candidate.json` |
| `{narration}` | Full narration JSON | `narration.json` |
| `{timing}` | Full timing JSON | `audio_timing.json` |

## Editing Safety Rules

- Keep required JSON output instructions in system prompts unless you also update validators.
- Do not remove placeholders from user prompts unless the related context is truly no longer needed.
- Do not rename placeholders unless you also update the matching `load_prompt(...)` call.
- Asset prompts must keep the rule that `element_id`, `variant`, `palette`, and `animation` come from `manifest.json`.
- Scene prompts should not ask for HTML, CSS, JavaScript, raw SVG, coordinates, or external asset URLs.
- After prompt edits, inspect the intermediate artifact for that phase before judging the final preview.
