"""V3 generative scene planner: asks the model for HTML, CSS, and GSAP per scene."""
from __future__ import annotations

import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parents[1]
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

from prompts import load as load_prompt

from mav_schema import read_json, run_dir, write_json


def _log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] MAV V3: {message}", file=sys.stderr, flush=True)


def _load_word_timestamps(run_path: Path, narration_ids: list[str]) -> list[dict[str, Any]]:
    """Load word timestamps for specific narration paragraphs."""
    path = run_path / "audio_word_timestamps.json"
    if not path.exists():
        return []
    payload = read_json(path)
    id_set = set(narration_ids)
    return [word for word in payload.get("words", []) if word.get("paragraph_id") in id_set]


def _format_word_timestamps(words: list[dict[str, Any]]) -> str:
    """Format word timestamps as a compact list for the prompt."""
    if not words:
        return "(no word-level timestamps available; use narration timing)"
    lines = []
    for word in words:
        lines.append(f"  {float(word.get('start', 0)):.2f}s: \"{word.get('word', '')}\"")
    return "\n".join(lines)


def _merge_narration_timing(narration: dict[str, Any], timing: dict[str, Any]) -> list[dict[str, Any]]:
    """Merge narration paragraphs with timing info."""
    timing_by_id = {item["id"]: item for item in timing.get("paragraphs", [])}
    result = []
    for paragraph in narration.get("paragraphs", []):
        timing_item = timing_by_id.get(paragraph["id"], {})
        result.append(
            {
                "id": paragraph["id"],
                "text": paragraph["text"],
                "beat_label": paragraph.get("beat_label", ""),
                "start": float(timing_item.get("start", 0) or 0),
                "end": float(timing_item.get("end", 0) or 0),
                "duration": float(timing_item.get("duration", 0) or 0),
            }
        )
    return result


def _extract_scene_html(response_text: str) -> str | None:
    """Extract the HTML block between scene markers."""
    match = re.search(r"<!--SCENE_HTML_START-->(.*?)<!--SCENE_HTML_END-->", response_text, re.DOTALL)
    if not match:
        return None
    scene_html = match.group(1).strip()
    if "<style" not in scene_html.lower():
        orphan_styles = re.findall(r"<style\b[^>]*>.*?</style>", response_text, flags=re.DOTALL | re.IGNORECASE)
        if orphan_styles:
            scene_html = scene_html.rstrip() + "\n\n" + "\n".join(orphan_styles)
    return scene_html


def _extract_scene_gsap(response_text: str) -> str | None:
    """Extract the GSAP block between scene markers."""
    match = re.search(r"<!--SCENE_GSAP_START-->(.*?)<!--SCENE_GSAP_END-->", response_text, re.DOTALL)
    return match.group(1).strip() if match else None


def _headline_from_text(text: str) -> tuple[str, str]:
    plain = re.sub(r"\[.*?\]", "", text).strip()
    words = re.findall(r"[A-Za-z0-9$%.,'-]+", plain)
    headline = " ".join(words[:4]) if len(words) >= 4 else " ".join(words)
    support = " ".join(words[4:8]).upper() if len(words) > 4 else ""
    return headline, support


def _positive_int_env(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if not raw_value:
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a positive integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be a positive integer")
    return value


def _is_glm_52(provider: str, model: str) -> bool:
    return provider == "zai" and model.strip().lower() == "glm-5.2"


def _scene_generation_concurrency(provider: str, model: str, scene_count: int) -> int:
    if scene_count <= 1:
        return 1
    default_workers = min(scene_count, 4) if _is_glm_52(provider, model) else 1
    return min(scene_count, _positive_int_env("MAV_V3_SCENE_CONCURRENCY", default_workers))


def load_v3_plan_with_scene_files(run_path: Path) -> dict[str, Any]:
    """Load scene_plan_v3.json and apply editable per-scene JSON overrides."""
    plan = read_json(run_path / "scene_plan_v3.json")
    scene_dir = run_path / "v3_scenes"
    if not scene_dir.exists():
        return plan
    merged_scenes = []
    for scene in plan.get("scenes", []):
        scene_path = scene_dir / f"{scene['id']}.json"
        if scene_path.exists():
            override = read_json(scene_path)
            for key in ("id", "paragraph_id", "start", "duration", "beat_label", "narration_text"):
                override.setdefault(key, scene.get(key))
            merged_scenes.append(override)
        else:
            merged_scenes.append(scene)
    plan["scenes"] = merged_scenes
    plan["scene_count"] = len(merged_scenes)
    return plan


def generate_v3_scenes(
    input_payload: dict[str, Any],
    narration: dict[str, Any],
    timing: dict[str, Any],
    *,
    target_scene_id: str | None = None,
) -> dict[str, Any]:
    """Generate V3 scene HTML for each narration paragraph."""
    from mav_models import call_model_text, model_config_for_task

    run_path = run_dir(input_payload["run_id"])
    paragraphs_with_timing = _merge_narration_timing(narration, timing)
    design_system = load_prompt("v3_design_system")
    system_prompt = load_prompt("v3_scene_designer.system", design_system=design_system)
    resolved_model = model_config_for_task("v3_scene_designer", requested_max_tokens=64000)
    scene_regen_instruction = os.getenv("MAV_SCENE_REGEN_INSTRUCTION", "").strip()
    step_regen_instruction = os.getenv("MAV_STEP_REGEN_INSTRUCTION", "").strip()
    director_instruction = scene_regen_instruction or step_regen_instruction

    title = narration.get("title", input_payload.get("topic", ""))
    topic = input_payload.get("topic", "")
    total_scenes = len(paragraphs_with_timing)
    existing_scenes: dict[str, dict[str, Any]] = {}
    if target_scene_id:
        existing_path = run_path / "scene_plan_v3.json"
        if not existing_path.exists():
            raise RuntimeError("--v3-scene-id requires an existing scene_plan_v3.json")
        existing_plan = load_v3_plan_with_scene_files(run_path)
        existing_scenes = {scene["id"]: scene for scene in existing_plan.get("scenes", [])}
        if target_scene_id not in {f"scene_{index + 1:02d}" for index in range(total_scenes)}:
            raise RuntimeError(f"Unknown V3 scene id {target_scene_id!r}; expected scene_01 through scene_{total_scenes:02d}")
    _log(
        "starting scene generation: "
        f"run={input_payload['run_id']} scenes={total_scenes} "
        f"provider={resolved_model.provider} model={resolved_model.model} max_tokens={resolved_model.max_tokens}"
        + (f" target_scene={target_scene_id}" if target_scene_id else "")
    )

    def generate_one_scene(index: int, paragraph: dict[str, Any]) -> dict[str, Any]:
        scene_id = f"scene_{index + 1:02d}"
        scene_number = index + 1
        word_ts = _load_word_timestamps(run_path, [paragraph["id"]])
        word_timestamps = _format_word_timestamps(word_ts)
        previous_summary = paragraphs_with_timing[index - 1]["text"] if index > 0 else "(this is the first scene)"
        next_summary = (
            paragraphs_with_timing[index + 1]["text"] if index < total_scenes - 1 else "(this is the final scene)"
        )
        visual_thesis = f"Visualize the core idea: {paragraph['text'][:120]}"
        headline, support = _headline_from_text(paragraph["text"])

        user_prompt = load_prompt(
            "v3_scene_designer.user",
            scene_id=scene_id,
            start_time=f"{paragraph['start']:.3f}",
            duration=f"{paragraph['duration']:.3f}",
            scene_number=str(scene_number),
            total_scenes=str(total_scenes),
            narration_text=paragraph["text"],
            word_timestamps=word_timestamps,
            title=title,
            topic=topic,
            previous_scene_summary=previous_summary,
            next_scene_summary=next_summary,
            beat_label=paragraph["beat_label"],
            visual_thesis=visual_thesis,
            headline=headline,
            support_text=support,
        )
        if director_instruction:
            user_prompt += (
                "\n\n=== DIRECTOR OVERRIDE FOR THIS REGENERATION ===\n"
                f"{director_instruction}\n"
                "Honor this direction while preserving narration timing, safety rules, output markers, "
                "and the established design system."
            )

        word_count = len(re.findall(r"\b[\w']+\b", paragraph["text"]))
        _log(
            f"{scene_id} ({scene_number}/{total_scenes}): calling model "
            f"start={paragraph['start']:.2f}s duration={paragraph['duration']:.2f}s "
            f"paragraph={paragraph['id']} words={word_count} word_timestamps={len(word_ts)}"
        )
        response = call_model_text(
            task="v3_scene_designer",
            system=system_prompt,
            user=user_prompt,
            max_tokens=64000,
        )
        if not response:
            raise RuntimeError(f"V3 scene designer returned no output for {scene_id}")
        _log(f"{scene_id}: model returned {len(response):,} characters; extracting HTML and GSAP markers")

        scene_html = _extract_scene_html(response)
        scene_gsap = _extract_scene_gsap(response)
        if not scene_html:
            raise RuntimeError(f"V3 scene designer did not return valid HTML for {scene_id}")
        if not scene_gsap:
            raise RuntimeError(f"V3 scene designer did not return valid GSAP for {scene_id}")

        scene = {
            "id": scene_id,
            "paragraph_id": paragraph["id"],
            "start": paragraph["start"],
            "duration": paragraph["duration"],
            "beat_label": paragraph["beat_label"],
            "narration_text": paragraph["text"],
            "scene_html": scene_html,
            "scene_gsap": scene_gsap,
            "raw_response": response,
        }
        write_json(run_path / "v3_scenes" / f"{scene_id}.json", scene)
        _log(
            f"{scene_id}: saved v3_scenes/{scene_id}.json "
            f"(html={len(scene_html):,} chars, gsap={len(scene_gsap):,} chars)"
        )
        return scene

    scenes: list[dict[str, Any] | None] = [None] * total_scenes
    generation_jobs: list[tuple[int, dict[str, Any]]] = []
    for index, paragraph in enumerate(paragraphs_with_timing):
        scene_id = f"scene_{index + 1:02d}"
        if target_scene_id and scene_id != target_scene_id:
            if scene_id not in existing_scenes:
                raise RuntimeError(f"Cannot preserve {scene_id}: missing from existing V3 plan")
            scenes[index] = existing_scenes[scene_id]
            continue
        generation_jobs.append((index, paragraph))

    workers = _scene_generation_concurrency(resolved_model.provider, resolved_model.model, len(generation_jobs))
    _log(f"dispatching {len(generation_jobs)} scene model call(s) with concurrency={workers}")
    if workers == 1:
        for index, paragraph in generation_jobs:
            scenes[index] = generate_one_scene(index, paragraph)
    else:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_index = {
                executor.submit(generate_one_scene, index, paragraph): index for index, paragraph in generation_jobs
            }
            try:
                for future in as_completed(future_to_index):
                    scenes[future_to_index[future]] = future.result()
            except Exception:
                for future in future_to_index:
                    future.cancel()
                raise

    ordered_scenes = [scene for scene in scenes if scene is not None]
    if len(ordered_scenes) != total_scenes:
        raise RuntimeError("V3 scene generation ended with missing scene outputs")

    plan = {
        "version": "3.0",
        "planner_mode": "v3_generative",
        "run_id": input_payload["run_id"],
        "title": title,
        "duration": timing["audio_duration_seconds"],
        "scene_count": len(ordered_scenes),
        "scenes": ordered_scenes,
    }
    write_json(run_path / "scene_plan_v3.json", plan)
    _log(f"wrote scene_plan_v3.json with {len(ordered_scenes)} scenes")
    return plan
