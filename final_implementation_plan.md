# MAV Pipeline Revamp — Final Implementation Plan

> **Goal:** Transform template_lab from a fragile 15-file sprawl with monolithic LLM prompts into a maintainable, multi-prompt pipeline that produces Vox-style videos.
>
> **Prompts are already written** in `template_lab/prompts/` (15 files). This plan wires them in.

---

## Project Context

- **Repo root:** `/Users/ananthu/Desktop/new_repos/stock-select/`
- **Template lab:** `template_lab/`
- **Prompt files (ALREADY CREATED):** `template_lab/prompts/`
- **Scripts to modify:** `template_lab/scripts/`
- **Frontend assets (DO NOT MODIFY):** `template_lab/project/`

---

## Task Execution Order

```
Task 1 → Task 2 → Task 3 → Task 4 → Task 5 → Task 6 → Task 7
```

All tasks are sequential. Each task's tests must pass before moving to the next.

---

## Task 1: Wire Prompts into `mav_script.py`

**File:** `template_lab/scripts/mav_script.py`
**Prompts used:** `script_structure.system.txt`, `script_structure.user.txt`, `script_writing.system.txt`, `script_writing.user.txt`

### What to change

Replace the single `generate_narration()` function (lines 43-168) with a 2-phase multi-prompt approach.

### Current behavior (REPLACE)
```python
# Line 43-96: One Claude call with inline system prompt, retry on failure
def generate_narration(input_payload, *, use_model=False):
    if use_model:
        system = ("You are the same elite business documentarian...")  # ~800 char inline
        user = (f"Topic: {input_payload['topic']}...")
        generated = call_anthropic_json(task="script", system=system, user=user)
        # On failure: retry by appending violations to same prompt
```

### New behavior (IMPLEMENT)

```python
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prompts import load as load_prompt

def generate_narration(input_payload: dict, *, use_model: bool = False) -> dict:
    if not use_model:
        return _local_fallback_narration(input_payload)  # Keep existing lines 98-168

    # PHASE 1: Story structure (use Sonnet — fast, cheap)
    fact_lines = "\n".join(f"- {f['id']}: {f['text']}" for f in input_payload.get("facts", []))
    skeleton = call_anthropic_json(
        task="script",  # Uses MODEL_CONFIG["script"]
        system=load_prompt("script_structure.system"),
        user=load_prompt("script_structure.user",
            topic=input_payload["topic"],
            tone=input_payload.get("tone", "investigative editorial"),
            narrative_mode=input_payload.get("narrative_mode", "sector_wave"),
            target_duration=input_payload.get("target_duration_seconds", 50),
            raw_numbers=input_payload.get("raw_numbers", ""),
            grounded_research=input_payload.get("grounded_research", ""),
            fact_lines=fact_lines,
        ),
    )
    if skeleton is None:
        return _local_fallback_narration(input_payload)

    # Save intermediate artifact
    write_json(run_dir(input_payload["run_id"]) / "story_skeleton.json", skeleton)

    # PHASE 2: Script writing (use Opus — quality)
    narration = call_anthropic_json(
        task="script",
        system=load_prompt("script_writing.system"),
        user=load_prompt("script_writing.user",
            story_skeleton=json.dumps(skeleton, indent=2),
            topic=input_payload["topic"],
            tone=input_payload.get("tone", "investigative editorial"),
            target_duration=input_payload.get("target_duration_seconds", 50),
        ),
    )
    if narration is None:
        return _local_fallback_narration(input_payload)

    # PHASE 3: Local validation (no LLM)
    violations = validate_narration(narration, input_payload)
    if violations:
        narration = repair_narration_word_count(narration)
    else:
        narration = repair_narration_word_count(narration)
    return narration

def _local_fallback_narration(input_payload: dict) -> dict:
    # Move existing lines 98-168 into this function unchanged
    ...
```

### Acceptance criteria
- [ ] `generate_narration(payload, use_model=True)` makes 2 Claude calls (not 1)
- [ ] `story_skeleton.json` is saved in the run directory
- [ ] If Phase 1 fails, falls back to local template (no crash)
- [ ] If Phase 2 fails, falls back to local template (no crash)
- [ ] `validate_narration()` still passes on the output
- [ ] Local fallback (`use_model=False`) is unchanged
- [ ] Existing tests in `tests/` still pass

---

## Task 2: Wire Prompts into `mav_plan.py` (3-Phase Scene Planning)

**File:** `template_lab/scripts/mav_plan.py`
**Prompts used:** `scene_architect.system.txt`, `scene_architect.user.txt`, `motion_director.system.txt`, `motion_director.user.txt`, `asset_placer.system.txt`, `asset_placer.user.txt`, `vox_reference_rules.txt`

### What to change

Replace the single `plan_choreography_scenes()` function (lines 203-268) with a 3-phase multi-prompt chain.

### Current behavior (REPLACE)
```python
# Lines 203-268: One massive Claude call with ~3500 word system + user prompt
def plan_choreography_scenes(input_payload, narration, timing, *, use_model=False):
    generated = call_anthropic_json(
        task="scene_plan",
        system=("You are the MAV motion director..."),  # ~2000 char inline
        user=(f"{_vox_reference_rules()}...{_choreography_contract_text(manifest)}..."),  # ~1500 char
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
```

### New behavior (IMPLEMENT)

```python
def plan_choreography_scenes(input_payload, narration, timing, *, use_model=False):
    manifest = load_manifest()
    if not use_model:
        raise RuntimeError("Choreography v2 requires an AI scene planner.")

    run_path = run_dir(input_payload["run_id"])
    from prompts import load as load_prompt

    # Build shared context
    narration_with_timing = _merge_narration_timing(narration, timing)
    vox_rules = load_prompt("vox_reference_rules")

    # ── PHASE 1: Story Architect ──
    scene_outline = call_anthropic_json(
        task="scene_plan",
        system=load_prompt("scene_architect.system"),
        user=load_prompt("scene_architect.user",
            vox_reference_rules=vox_rules,
            narration_with_timing=json.dumps(narration_with_timing, indent=2),
            audio_duration=timing["audio_duration_seconds"],
        ),
        max_tokens=4000,
    )
    if scene_outline is None:
        raise RuntimeError("Scene Architect (Phase 1) returned no output.")
    write_json(run_path / "scene_outline.json", scene_outline)

    # ── PHASE 2: Motion Director ──
    grammars = load_motion_grammars()
    continuity = load_continuity_registry()
    grammar_summary = ", ".join(
        f"{g['id']} (requires: {g['required_roles']})" for g in grammars["grammars"]
    )
    choreography = call_anthropic_json(
        task="scene_plan",
        system=load_prompt("motion_director.system",
            scene_shells=", ".join(sorted(SCENE_SHELLS)),
            motion_grammars_summary=grammar_summary,
            continuity_roles=", ".join(r["id"] for r in continuity["roles"]),
        ),
        user=load_prompt("motion_director.user",
            scene_outline=json.dumps(scene_outline, indent=2),
            motion_grammars_full=json.dumps(grammars, indent=2),
            continuity_registry=json.dumps(continuity, indent=2),
            narration_with_timing=json.dumps(narration_with_timing, indent=2),
        ),
        max_tokens=6000,
    )
    if choreography is None:
        raise RuntimeError("Motion Director (Phase 2) returned no output.")
    write_json(run_path / "scene_choreography.json", choreography)

    # ── PHASE 3: Asset Placer ──
    assets_for_prompt = [
        {"id": a["id"], "variants": a["variants"], "palettes": a["palettes"],
         "animation_presets": a["animation_presets"], "tags": a.get("tags", [])}
        for a in manifest["assets"]
    ]
    schema_summary = (
        "version, planner_mode, run_id, title, duration, scenes[]. "
        "Each scene: id, start, duration, narration_ids, visual_thesis, scene_shell, "
        "layout_variant, motion_grammar, initial_state, objects[], actions[], "
        "display_text{headline,support}, continuity_in, continuity_out, "
        "camera_sequence[], transition_out."
    )
    final_plan = call_anthropic_json(
        task="scene_plan",
        system=load_prompt("asset_placer.system",
            output_schema_summary=schema_summary,
        ),
        user=load_prompt("asset_placer.user",
            choreography_plan=json.dumps(choreography, indent=2),
            scene_outline=json.dumps(scene_outline, indent=2),
            narration_with_timing=json.dumps(narration_with_timing, indent=2),
            input_payload=json.dumps(input_payload),
            assets_json=json.dumps(assets_for_prompt, indent=2),
            run_id=input_payload["run_id"],
            audio_duration=timing["audio_duration_seconds"],
        ),
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
    if final_plan is None:
        raise RuntimeError("Asset Placer (Phase 3) returned no output.")
    return final_plan


def _merge_narration_timing(narration, timing):
    """Merge narration paragraphs with their timing for prompt context."""
    result = []
    timing_by_id = {p["id"]: p for p in timing.get("paragraphs", [])}
    for para in narration.get("paragraphs", []):
        t = timing_by_id.get(para["id"], {})
        result.append({
            "id": para["id"],
            "text": para["text"],
            "beat_label": para.get("beat_label", ""),
            "start": t.get("start", 0),
            "end": t.get("end", 0),
            "duration": t.get("duration", 0),
        })
    return result
```

### Also update `repair_choreography_scenes_with_model()` (lines 271-314)

```python
def repair_choreography_scenes_with_model(candidate, violations, input_payload, narration, timing):
    manifest = load_manifest()
    from prompts import load as load_prompt

    violation_payload = [v.to_dict() if hasattr(v, "to_dict") else v for v in violations]
    assets_for_prompt = [
        {"id": a["id"], "variants": a["variants"], "palettes": a["palettes"],
         "animation_presets": a["animation_presets"]}
        for a in manifest["assets"]
    ]
    generated = call_anthropic_json(
        task="scene_plan",
        system=load_prompt("plan_repair.system"),
        user=load_prompt("plan_repair.user",
            violations=json.dumps(violation_payload, indent=2),
            candidate_plan=json.dumps(candidate, indent=2),
            input_payload=json.dumps(input_payload),
            narration=json.dumps(narration),
            timing=json.dumps(timing),
            assets_json=json.dumps(assets_for_prompt, indent=2),
            motion_grammars=json.dumps(load_motion_grammars(), indent=2),
            continuity_registry=json.dumps(load_continuity_registry(), indent=2),
        ),
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
    if generated is None:
        raise RuntimeError("Plan repair returned no JSON.")
    return generated
```

### Delete these functions (no longer needed)
- `_choreography_contract_text()` (lines 11-38) — replaced by prompt files
- `_vox_reference_rules()` (lines 41-54) — replaced by `vox_reference_rules.txt`

### Acceptance criteria
- [ ] `plan_choreography_scenes()` makes 3 Claude calls (not 1)
- [ ] `scene_outline.json` and `scene_choreography.json` saved as intermediates
- [ ] `repair_choreography_scenes_with_model()` uses prompt files
- [ ] `_choreography_contract_text()` and `_vox_reference_rules()` are deleted
- [ ] Final output passes `validate_choreography_plan()` unchanged
- [ ] Existing tests still pass

---

## Task 3: Update `mav_generate.py` for Step Resumability

**File:** `template_lab/scripts/mav_generate.py`

### What to change

Add `--from-step` CLI flag. Refactor `generate_preview()` into discrete steps with cache checks.

### New CLI arg
```python
parser.add_argument("--from-step", type=int, default=1, choices=range(1, 9),
    help="Resume from step N (1=inputs, 2=script, 3=audio, 4=timing, 5=plan, 6=validate, 7=build, 8=qa)")
```

### Refactored `generate_preview()`

```python
def generate_preview(args):
    input_payload = build_input(args)
    raise_if_invalid(validate_run_input(input_payload))
    path = run_dir(input_payload["run_id"])
    path.mkdir(parents=True, exist_ok=True)
    write_json(path / "input.json", input_payload)
    from_step = getattr(args, "from_step", 1)

    # Step 2: Script
    if from_step <= 2:
        if args.use_claude and (path / "narration.json").exists() and not args.force_paid_api:
            narration = read_json(path / "narration.json")
        else:
            narration = generate_narration(input_payload, use_model=args.use_claude)
        raise_if_invalid(validate_narration(narration, input_payload))
        write_json(path / "narration.json", narration)
        # ... write narration.txt and narration_elevenlabs.txt
    else:
        narration = read_json(path / "narration.json")

    # Step 3: Audio
    if from_step <= 3:
        audio_report = generate_audio(path, narration, ...)
    else:
        audio_report = read_json(path / "audio_generation.json")

    # Step 4: Timing
    if from_step <= 4:
        timing = derive_timing(path, narration, fallback_duration=...)
    else:
        timing = read_json(path / "audio_timing.json")

    # Step 5: Scene Plan
    if from_step <= 5:
        candidate = plan_choreography_scenes(input_payload, narration, timing, use_model=args.use_claude)
        write_json(path / "scene_plan_v2.candidate.json", candidate)
    else:
        candidate = read_json(path / "scene_plan_v2.candidate.json")

    # Step 6: Validate + Repair (same logic as current, using cached candidate)
    # Step 7: Build preview
    # Step 8: QA gate
    # ... (keep remaining logic identical)
```

### Acceptance criteria
- [ ] `--from-step 5` skips script, audio, timing and re-runs planning from cache
- [ ] Each step reads from disk if `from_step > step_number`
- [ ] `--from-step 7` re-builds HTML from existing `scene_plan_v2.json`

---

## Task 4: Add `import json` to `mav_plan.py`

**File:** `template_lab/scripts/mav_plan.py`

The new code in Task 2 uses `json.dumps()` but the file doesn't import `json`.

```python
# Add at line 1, after existing imports:
import json
```

Also ensure the `SCENE_SHELLS` import is present (already imported via `mav_schema`).

---

## Task 5: Local Repair for Deterministic Violations

**File:** `template_lab/scripts/mav_plan.py` (add new function)

### Add `local_repair()` before the LLM repair function

```python
LOCALLY_FIXABLE = {
    "DUPLICATE_V2_SLOT",
    "UNSUPPORTED_V2_SLOT",
    "EDITORIAL_HEADLINE_TOO_LONG",
    "ACTION_OUT_OF_RANGE",
}

def local_repair(plan: dict, violations: list) -> tuple[dict, list]:
    """Fix deterministic violations without an LLM call. Returns (plan, remaining_violations)."""
    remaining = []
    for v in violations:
        code = v.code if hasattr(v, "code") else v.get("code", "")
        scene_id = v.scene_id if hasattr(v, "scene_id") else v.get("scene_id")
        if code == "EDITORIAL_HEADLINE_TOO_LONG" and scene_id:
            for scene in plan.get("scenes", []):
                if scene["id"] == scene_id:
                    headline = scene.get("display_text", {}).get("headline", "")
                    scene["display_text"]["headline"] = " ".join(headline.split()[:6])
        elif code == "UNSUPPORTED_V2_SLOT" and scene_id:
            for scene in plan.get("scenes", []):
                if scene["id"] == scene_id:
                    used = {o.get("slot") for o in scene.get("objects", [])}
                    for obj in scene.get("objects", []):
                        if obj.get("slot") not in V2_SAFE_OBJECT_SLOTS:
                            for fallback in ["center", "right", "left", "bottom", "hero"]:
                                if fallback not in used:
                                    obj["slot"] = fallback
                                    used.add(fallback)
                                    break
        elif code == "ACTION_OUT_OF_RANGE" and scene_id:
            for scene in plan.get("scenes", []):
                if scene["id"] == scene_id:
                    dur = float(scene.get("duration", 0))
                    for action in scene.get("actions", []):
                        action["at"] = max(0, min(float(action.get("at", 0)), dur))
        else:
            remaining.append(v)
    return plan, remaining
```

### Wire into `mav_generate.py` repair flow (around line 106)

```python
# After: violations = validate_choreography_plan(candidate, timing, manifest)
# Before the LLM repair call, try local fix first:
if violations:
    candidate, violations = local_repair(candidate, violations)

# Then existing LLM repair for remaining violations
risk_report_for_repair = presentation_risk_for_plan(candidate)
repair_issues = list(violations) + risk_report_for_repair.get("warnings", [])
if repair_issues and claude_plan_repair:
    repaired = repair_choreography_scenes_with_model(...)
```

### Acceptance criteria
- [ ] Headlines >6 words are truncated locally without an API call
- [ ] Invalid slots are reassigned locally
- [ ] Out-of-range action timestamps are clamped locally
- [ ] Only non-fixable violations reach the LLM repair

---

## Task 6: Update Tests

**File:** `template_lab/tests/test_mav_schema.py` (update existing)

### Add test for prompt loading
```python
def test_prompt_loading(self):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from prompts import load, list_prompts

    names = list_prompts()
    self.assertIn("script_structure.system", names)
    self.assertIn("scene_architect.system", names)
    self.assertIn("vox_reference_rules", names)

    # Variable substitution works
    text = load("script_structure.user", topic="TEST_TOPIC")
    self.assertIn("TEST_TOPIC", text)
    self.assertNotIn("{topic}", text)

    # Missing variables left as-is (no crash)
    text = load("script_structure.user")
    self.assertIn("{topic}", text)
```

### Add test for local repair
```python
def test_local_repair_headline_truncation(self):
    plan = {"scenes": [{"id": "s1", "display_text": {"headline": "This Is A Very Long Headline That Exceeds Six Words Limit", "support": ""}}]}
    from mav_plan import local_repair
    from mav_schema import Violation
    violations = [Violation("EDITORIAL_HEADLINE_TOO_LONG", "too long", scene_id="s1")]
    repaired, remaining = local_repair(plan, violations)
    headline = repaired["scenes"][0]["display_text"]["headline"]
    self.assertLessEqual(len(headline.split()), 6)
    self.assertEqual(remaining, [])
```

---

## Task 7: Update `PROMPT_REGISTRY.md` and `README.md`

**File:** `template_lab/prompts/PROMPT_REGISTRY.md` — already complete, no changes needed.

**File:** `template_lab/README.md` — add section:

```markdown
## Prompt System

All LLM prompts live in `prompts/`. Edit `.txt` files to change prompt behavior
without modifying Python code. See `prompts/PROMPT_REGISTRY.md` for the full map.

```bash
# List all prompts
python3 -c "from prompts import list_prompts; print(list_prompts())"
```
```

---

## Files Changed Summary

| File                       | Action                                                                                                                                           | Lines Changed |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | ------------- |
| `scripts/mav_script.py`    | **Rewrite** `generate_narration()`                                                                                                               | ~80 lines     |
| `scripts/mav_plan.py`      | **Rewrite** `plan_choreography_scenes()`, `repair_...()`, add `local_repair()`, delete `_choreography_contract_text()`, `_vox_reference_rules()` | ~180 lines    |
| `scripts/mav_generate.py`  | **Add** `--from-step`, refactor `generate_preview()`                                                                                             | ~40 lines     |
| `tests/test_mav_schema.py` | **Add** prompt + repair tests                                                                                                                    | ~25 lines     |
| `README.md`                | **Add** prompt section                                                                                                                           | ~8 lines      |

**Files NOT changed:** `mav_audio.py`, `mav_timing.py`, `mav_inputs.py`, `mav_models.py`, `mav_schema.py`, `mav_build_preview.py`, `mav_layout_qa.py`, `mav_presentation_risk.py`, `mav_visual_qa.py`, `mav_approve.py`, `mav_preview.py`, `serve_lab.py`, and everything under `project/`.

---

## Execution Checklist

```
[ ] Task 1: Wire prompts into mav_script.py (2-phase script gen)
[ ] Task 4: Add `import json` to mav_plan.py
[ ] Task 2: Wire prompts into mav_plan.py (3-phase scene planning)
[ ] Task 5: Add local_repair() to mav_plan.py
[ ] Task 3: Add --from-step to mav_generate.py
[ ] Task 6: Update tests
[ ] Task 7: Update README.md
[ ] Run: python3 -m pytest template_lab/tests/ -v
[ ] Run: python3 -c "from prompts import list_prompts; print(list_prompts())"
```
