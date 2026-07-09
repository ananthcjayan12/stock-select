# Prompt Model Mapping

The runtime source of truth is:

```text
template_lab/prompts/prompt_model_mapping.json
```

Edit that JSON file when you want to change which provider, model, or output-token budget a prompt phase uses. Gemini is the default low-cost provider for script and V2 planning tasks; V3 scene design defaults to Z.AI GLM 5.2. Claude remains available through provider overrides.

## Runtime Mapping

| Task Key | Default Provider | Default Model | Claude Fallback | Max Tokens | Env Override | Output Artifact | Re-run |
|---|---|---|---|---|---|---|---|
| `script_structure` | `gemini` | `gemini-3.1-flash-lite` | `claude-sonnet-5` | `64000` | `MAV_SCRIPT_STRUCTURE_MODEL` | `story_skeleton.json` | `--from-step 2` |
| `script_writing` | `gemini` | `gemini-3.1-flash-lite` | `claude-opus-4-8` | `64000` | `MAV_SCRIPT_WRITING_MODEL` | `narration.json` | `--from-step 2` |
| `scene_architect` | `gemini` | `gemini-3.1-flash-lite` | `claude-opus-4-8` | `64000` | `MAV_SCENE_ARCHITECT_MODEL` | `scene_outline.json` | `--from-step 5` |
| `motion_director` | `gemini` | `gemini-3.1-flash-lite` | `claude-opus-4-8` | `64000` | `MAV_MOTION_DIRECTOR_MODEL` | `scene_choreography.json` | `--from-step 5` |
| `asset_placer` | `gemini` | `gemini-3.1-flash-lite` | `claude-opus-4-8` | `64000` | `MAV_ASSET_PLACER_MODEL` | `scene_plan_v2.candidate.json` | `--from-step 5` |
| `plan_repair` | `gemini` | `gemini-3.1-flash-lite` | `claude-sonnet-5` | `64000` | `MAV_PLAN_REPAIR_MODEL` | `scene_plan_v2.repair_candidate.json` | `--from-step 6` |
| `v3_scene_designer` | `zai` | `glm-5.2` | `claude-opus-4-8`; `gemini-3.5-flash` | `64000` | `MAV_V3_SCENE_DESIGNER_MODEL` | `scene_plan_v3.json` | `--from-step 5` |

## Provider Selection

Use Gemini for the normal low-cost path:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --use-gemini \
  --confirm-paid-api \
  --model-plan-repair
```

Use the provider from `prompt_model_mapping.json`:

```bash
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --use-model \
  --confirm-paid-api
```

Temporarily force Claude for every task:

```bash
MAV_MODEL_PROVIDER=anthropic \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --use-model \
  --confirm-paid-api
```

Temporarily force one task to Claude:

```bash
MAV_ASSET_PLACER_PROVIDER=anthropic \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-model \
  --confirm-paid-api
```

V3 scene design uses GLM 5.2 from Z.AI while the rest of the run can stay on Gemini:

```bash
ZAI_API_KEY=... \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --v3 \
  --use-gemini \
  --from-step 5 \
  --confirm-paid-api
```

Temporarily change one model:

```bash
MAV_ASSET_PLACER_MODEL=gemini-3.1-flash-lite \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-model \
  --confirm-paid-api
```

## Token Budgets

Temporary max-token change for every provider:

```bash
MAV_MODEL_MAX_TOKENS=64000 \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-model \
  --confirm-paid-api
```

Temporary max-token change for one provider:

```bash
MAV_GEMINI_MAX_TOKENS=64000 \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-gemini \
  --confirm-paid-api
```

Temporary max-token change for one task:

```bash
MAV_MOTION_DIRECTOR_MAX_TOKENS=64000 \
python3 template_lab/scripts/mav_generate.py \
  --run-id "$RUN_ID" \
  --choreography-v2 \
  --from-step 5 \
  --use-model \
  --confirm-paid-api
```

## Notes

- The JSON file maps prompt phases to provider, model, fallback provider models, and max-token budgets used by `mav_models.call_model_json()`.
- Provider overrides are `MAV_MODEL_PROVIDER` for all tasks or `MAV_<TASK>_PROVIDER` for one task.
- Supported model providers are `gemini`, `anthropic`, and `zai`. The `zai` provider currently maps `v3_scene_designer` to GLM 5.2 (`glm-5.2`) and uses `ZAI_API_KEY`, `ZHIPU_API_KEY`, or `BIGMODEL_API_KEY`.
- Model overrides are `MAV_<TASK>_MODEL` for one task.
- Max-token overrides are `MAV_MODEL_MAX_TOKENS` for all providers, `MAV_GEMINI_MAX_TOKENS`, `MAV_ANTHROPIC_MAX_TOKENS`, or `MAV_ZAI_MAX_TOKENS` for one provider, and `MAV_<TASK>_MAX_TOKENS` for one task.
- V3 full-scene generation runs GLM 5.2 scene calls concurrently. The default is `MAV_V3_SCENE_CONCURRENCY=4`; single-scene regeneration still makes one call.
- Z.AI context caching is automatic. Keep long repeated V3 instructions in the stable system prompt; the runtime logs `cached=` token counts when Z.AI reports cache usage.
- `vox_reference_rules.txt` is a shared snippet, not a standalone model call. It is included in the `scene_architect` phase.
