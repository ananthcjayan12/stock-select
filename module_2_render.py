#!/usr/bin/env python3
"""Module 2: Claude scene planning, HTML layer generation, and HyperFrames render."""

from __future__ import annotations

import argparse
import html
import json
import logging
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, model_validator

from module_1_assets import RunPaths


REPO_ROOT = Path(__file__).resolve().parent
COMPONENTS_DIR = REPO_ROOT / "components"
APPROVED_BACKGROUNDS = {"archival_photo", "vox_background", "paper_texture"}
APPROVED_TEXT_STYLES = {"vox_headline", "vox_caption", "vox_highlight", "vox_stat_card", "vox_lower_third"}
APPROVED_CHARTS = {"vox_stat_card", "vox_data_grid", "vox_axis_chart"}
APPROVED_MOTIONS = {"slow_push", "slow_pan_left", "slow_pan_right", "hard_cut", "fade_in", "fade_out"}
APPROVED_ANIMATIONS = {
    "highlight_reveal",
    "type_on",
    "number_tick",
    "slide_up",
    "lower_third_reveal",
    "fade_in",
    "fade_out",
}
SCENE_CONTINUITY_TOLERANCE = 0.75


@dataclass(frozen=True)
class RenderManifest:
    run_dir: Path
    stems: dict[str, Path]
    html: dict[str, Path]
    duration_seconds: float
    fps: int
    width: int
    height: int


class ProjectConfig(BaseModel):
    width: int
    height: int
    fps: int
    duration: float = Field(gt=0)


class BackgroundSpec(BaseModel):
    type: Literal["archival_photo", "vox_background", "paper_texture"]
    asset_id: str | None = None
    motion: str = "slow_push"
    color: str | None = None
    opacity: float | None = None


class TextItem(BaseModel):
    content: str = Field(min_length=1, max_length=120)
    start: float = Field(ge=0)
    duration: float = Field(gt=0)
    style: Literal["vox_headline", "vox_caption", "vox_highlight", "vox_stat_card", "vox_lower_third"]
    animation: str = "fade_in"
    x: int | None = None
    y: int | None = None
    max_width: int | None = None
    font_size: int | None = None


class ChartItem(BaseModel):
    type: Literal["vox_stat_card", "vox_data_grid", "vox_axis_chart"]
    start: float = Field(ge=0)
    duration: float = Field(gt=0)
    animation: str = "fade_in"
    title: str | None = None
    label: str | None = None
    value: str | float | int | None = None
    raw_value: float | None = None
    rows: list[list[str]] | None = None
    columns: list[str] | None = None
    bars: list[dict[str, Any]] | None = None
    x: int | None = None
    y: int | None = None


class LowerThirdItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    title: str | None = None
    start: float = Field(ge=0)
    duration: float = Field(gt=0)
    animation: str = "lower_third_reveal"


class Scene(BaseModel):
    id: str
    start: float = Field(ge=0)
    duration: float = Field(gt=0)
    background: BackgroundSpec
    text: list[TextItem] = Field(default_factory=list)
    charts: list[ChartItem] = Field(default_factory=list)
    lower_thirds: list[LowerThirdItem] = Field(default_factory=list)


class ScenePlan(BaseModel):
    project: ProjectConfig
    scenes: list[Scene]

    @model_validator(mode="after")
    def validate_scene_order(self) -> "ScenePlan":
        if not self.scenes:
            raise ValueError("Scene plan must contain at least one scene")
        prev_end = 0.0
        for scene in self.scenes:
            if scene.start + scene.duration > self.project.duration + 0.1:
                raise ValueError(f"{scene.id} exceeds project duration")
            if abs(scene.start - prev_end) > SCENE_CONTINUITY_TOLERANCE:
                raise ValueError(f"Gap or overlap before {scene.id}: expected {prev_end}, got {scene.start}")
            if scene.background.motion not in APPROVED_MOTIONS:
                raise ValueError(f"Unsupported motion: {scene.background.motion}")
            for item in scene.text:
                if item.animation not in APPROVED_ANIMATIONS:
                    raise ValueError(f"Unsupported text animation: {item.animation}")
                if item.start + item.duration > scene.duration + 0.1:
                    raise ValueError(f"Text item exceeds scene duration in {scene.id}")
                if item.x is not None and not 0 <= item.x <= self.project.width:
                    raise ValueError(f"Text x off canvas in {scene.id}")
                if item.y is not None and not 0 <= item.y <= self.project.height:
                    raise ValueError(f"Text y off canvas in {scene.id}")
            for item in scene.charts:
                if item.animation not in APPROVED_ANIMATIONS:
                    raise ValueError(f"Unsupported chart animation: {item.animation}")
                if item.start + item.duration > scene.duration + 0.1:
                    raise ValueError(f"Chart item exceeds scene duration in {scene.id}")
            prev_end = scene.start + scene.duration
        if abs(prev_end - self.project.duration) > 2.0:
            raise ValueError(f"Scene durations end at {prev_end}; expected {self.project.duration}")
        return self


def _model_dump(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()  # pragma: no cover


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _extract_anthropic_text(message: Any) -> str:
    return "\n".join(
        getattr(block, "text", "")
        for block in getattr(message, "content", []) or []
        if getattr(block, "type", None) == "text"
    ).strip()


def _read_brand(run_paths: RunPaths) -> dict[str, Any]:
    brand_path = run_paths.global_assets / "brand_colors.json"
    if brand_path.exists():
        return _load_json(brand_path)
    return {"primary": "#FFD700", "bg_dark": "#1a1a1a", "text": "#f0f0f0", "accent": "#FF4136", "muted": "#888888"}


def _audio_duration_from_timing(run_paths: RunPaths) -> float:
    data = _load_json(run_paths.timing_manifest)
    return float(data.get("audio_duration_seconds") or data["segments"][-1]["end_seconds"])


def _asset_map(run_paths: RunPaths) -> dict[str, dict[str, Any]]:
    manifest = _load_json(run_paths.asset_manifest)
    return {record["asset_id"]: record for record in manifest.get("records", [])}


def _narrative_mode() -> str:
    path = REPO_ROOT / "narrative_mode.txt"
    return path.read_text(encoding="utf-8").strip() if path.exists() else "unknown"


def _fallback_scene_plan(
    *,
    timing: dict[str, Any],
    assets: dict[str, dict[str, Any]],
    width: int,
    height: int,
    fps: int,
) -> ScenePlan:
    asset_ids = list(assets.keys())
    scenes: list[dict[str, Any]] = []
    cursor = 0.0
    audio_duration = float(timing["audio_duration_seconds"])
    segments = timing["segments"]
    for idx, segment in enumerate(segments, start=1):
        asset_id = asset_ids[(idx - 1) % len(asset_ids)] if asset_ids else None
        bg: dict[str, Any] = {"type": "vox_background", "motion": "fade_in", "color": "#1a1a1a"}
        if asset_id:
            bg = {"type": "archival_photo", "asset_id": asset_id, "motion": "slow_push" if idx % 2 else "slow_pan_left"}
        if idx == len(segments):
            scene_duration = max(0.5, audio_duration - cursor)
        else:
            next_start = float(segments[idx]["start_seconds"])
            scene_duration = max(0.5, next_start - cursor)
        text = segment["text"].split(".")[0][:110]
        scenes.append(
            {
                "id": f"scene_{idx:03d}",
                "start": round(cursor, 3),
                "duration": round(scene_duration, 3),
                "background": bg,
                "text": [
                    {
                        "content": text,
                        "start": 0.3,
                        "duration": min(4.5, max(1.5, float(segment["duration_seconds"]) - 0.8)),
                        "style": "vox_headline",
                        "animation": "highlight_reveal",
                        "x": 90,
                        "y": 820,
                        "max_width": 1100,
                    }
                ],
                "charts": [],
                "lower_thirds": [],
            }
        )
        cursor += scene_duration
    if scenes:
        scenes[-1]["duration"] = round(audio_duration - float(scenes[-1]["start"]), 3)
    return ScenePlan(project={"width": width, "height": height, "fps": fps, "duration": audio_duration}, scenes=scenes)


def _generate_scene_plan_with_claude(
    run_paths: RunPaths,
    width: int,
    height: int,
    fps: int,
    model: str,
) -> ScenePlan:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is required for scene plan generation")
    timing = _load_json(run_paths.timing_manifest)
    assets = list(_asset_map(run_paths).values())
    duration = _audio_duration_from_timing(run_paths)
    script = run_paths.script.read_text(encoding="utf-8")[:9000]
    context = {
        "project": {"width": width, "height": height, "fps": fps, "duration": duration},
        "timing_segments": timing.get("segments", []),
        "asset_manifest": assets,
        "narrative_mode": _narrative_mode(),
        "script_excerpt": script,
    }
    system = (
        "You are a Vox-style documentary motion-graphics director. Your job is NOT to create "
        "corporate presentations — it is to create editorial, journalistic video in the exact "
        "visual grammar of Vox YouTube videos. Follow these rules absolutely:\n\n"
        "TYPOGRAPHY:\n"
        "- Headlines must be SHORT (3-7 words max), UPPERCASE, left-aligned.\n"
        "- Position all text in the lower-third zone: y between 780 and 900 for 1080p.\n"
        "- NEVER center text horizontally. Always anchor to the left at x=80-120.\n"
        "- max_width must be at most 1100px so text does not span the full canvas.\n"
        "- Use style='vox_headline' with animation='highlight_reveal' for every primary text item.\n"
        "- Do NOT use vox_caption or vox_stat_card unless the script explicitly states a number or quote.\n\n"
        "BACKGROUNDS:\n"
        "- Use 'archival_photo' for EVERY scene that has an asset_id available.\n"
        "- Alternate motion between 'slow_pan_left' and 'slow_pan_right' every scene. Use 'slow_push' rarely.\n"
        "- Use 'vox_background' only when NO asset exists (dark solid fallback).\n\n"
        "SCENE TRANSITIONS:\n"
        "- Use 'hard_cut' as the primary transition. Avoid 'fade_in'/'fade_out' between scenes.\n"
        "- Reserve fades only for the very first and very last scene.\n\n"
        "CHARTS AND DATA:\n"
        "- Only add a vox_stat_card or vox_axis_chart if the script sentence contains a percentage, "
        "dollar figure, or explicit number.\n"
        "- Never add decorative stat cards just to fill space.\n\n"
        "LOWER THIRDS:\n"
        "- Use a lower_third ONLY when introducing a named company, person, or proper noun for the first time.\n\n"
        "ASSET USAGE:\n"
        "- Use only asset_ids provided in the asset_manifest. Never invent asset_ids.\n"
        "- Distribute assets evenly; don't reuse the same asset_id twice in a row.\n\n"
        "Output exactly one scene per timing segment using the create_scene_plan tool."
    )
    tools = [
        {
            "name": "create_scene_plan",
            "description": "Create the validated Vox-style video scene plan.",
            "input_schema": ScenePlan.model_json_schema(),
        }
    ]
    client = Anthropic(api_key=api_key)
    message = client.messages.create(
        model=model,
        max_tokens=6000,
        temperature=0.25,
        system=system,
        tools=tools,
        tool_choice={"type": "tool", "name": "create_scene_plan"},
        messages=[{"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
    )
    for block in getattr(message, "content", []) or []:
        if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == "create_scene_plan":
            return _coerce_scene_plan_payload(getattr(block, "input", {}) or {}, timing, width, height, fps)
    text = _extract_anthropic_text(message)
    if text:
        return _coerce_scene_plan_payload(json.loads(text), timing, width, height, fps)
    raise ValueError(f"Claude did not return a scene plan; stop_reason={getattr(message, 'stop_reason', None)}")


def _unwrap_scene_plan_payload(payload: Any) -> dict[str, Any]:
    """Handle common Claude tool payload shapes before validation."""
    if not isinstance(payload, dict):
        raise ValueError("Scene plan payload is not an object")
    for key in ("scene_plan", "plan", "input"):
        nested = payload.get(key)
        if isinstance(nested, dict) and ("project" in nested or "scenes" in nested):
            return nested
    return payload


def _repair_scene_plan_payload(
    payload: dict[str, Any],
    timing: dict[str, Any],
    width: int,
    height: int,
    fps: int,
) -> dict[str, Any]:
    """Snap Claude's creative choices onto authoritative audio timing."""
    payload = dict(payload)
    project = dict(payload.get("project") or {})
    audio_duration = float(timing.get("audio_duration_seconds") or project.get("duration") or 0)
    project.update({"width": int(project.get("width") or width), "height": int(project.get("height") or height), "fps": int(project.get("fps") or fps), "duration": audio_duration})
    payload["project"] = project

    raw_scenes = payload.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ValueError("Scene plan payload is missing scenes")

    timing_segments = timing.get("segments") or []
    repaired: list[dict[str, Any]] = []
    cursor = 0.0
    for idx, scene_obj in enumerate(raw_scenes):
        if not isinstance(scene_obj, dict):
            continue
        scene = dict(scene_obj)
        if idx < len(timing_segments):
            if idx + 1 < len(timing_segments):
                next_start = float(timing_segments[idx + 1]["start_seconds"])
                duration = max(0.5, next_start - cursor)
            else:
                duration = max(0.5, audio_duration - cursor)
        elif idx == len(raw_scenes) - 1:
            duration = max(0.5, audio_duration - cursor)
        else:
            duration = max(0.5, min(float(scene.get("duration") or 1.0), audio_duration - cursor))

        scene["id"] = scene.get("id") or f"scene_{idx + 1:03d}"
        scene["start"] = round(cursor, 3)
        scene["duration"] = round(duration, 3)
        scene.setdefault("background", {"type": "vox_background", "motion": "fade_in", "color": "#1a1a1a"})
        scene.setdefault("text", [])
        scene.setdefault("charts", [])
        scene.setdefault("lower_thirds", [])

        for collection_name in ("text", "charts", "lower_thirds"):
            items = scene.get(collection_name) or []
            if not isinstance(items, list):
                scene[collection_name] = []
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_start = max(0.0, float(item.get("start") or 0.0))
                if item_start >= duration:
                    item_start = max(0.0, duration - 0.15)
                item_duration = max(0.1, float(item.get("duration") or min(2.0, duration)))
                if item_start + item_duration > duration:
                    item_duration = max(0.05, duration - item_start - 0.05)
                item["start"] = round(item_start, 3)
                item["duration"] = round(item_duration, 3)

        repaired.append(scene)
        cursor += duration
        if cursor >= audio_duration:
            break

    if repaired:
        repaired[-1]["duration"] = round(max(0.5, audio_duration - float(repaired[-1]["start"])), 3)
    payload["scenes"] = repaired
    return payload


def _coerce_scene_plan_payload(
    payload: Any,
    timing: dict[str, Any],
    width: int,
    height: int,
    fps: int,
) -> ScenePlan:
    return ScenePlan(**_repair_scene_plan_payload(_unwrap_scene_plan_payload(payload), timing, width, height, fps))


def generate_scene_plan(run_paths: RunPaths, width: int, height: int, fps: int, model: str, force: bool = False) -> ScenePlan:
    load_dotenv(dotenv_path=REPO_ROOT / ".env")
    plan_path = run_paths.run_dir / "scene_plan.json"
    if plan_path.exists() and not force:
        logging.info("Using existing scene plan: %s", plan_path)
        return ScenePlan(**_load_json(plan_path))
    if plan_path.exists() and force:
        logging.info("Regenerating scene plan via Claude: %s", plan_path)
    timing = _load_json(run_paths.timing_manifest)
    assets = _asset_map(run_paths)
    for attempt in range(2):
        try:
            plan = _generate_scene_plan_with_claude(run_paths, width, height, fps, model)
            _validate_assets(plan, assets)
            _write_json(plan_path, _model_dump(plan))
            return plan
        except Exception as exc:
            logging.warning("Claude scene plan attempt %d failed: %s", attempt + 1, exc)
    logging.warning("Falling back to deterministic scene plan")
    plan = _fallback_scene_plan(timing=timing, assets=assets, width=width, height=height, fps=fps)
    _validate_assets(plan, assets)
    _write_json(plan_path, _model_dump(plan))
    return plan


def _validate_assets(plan: ScenePlan, assets: dict[str, dict[str, Any]]) -> None:
    for scene in plan.scenes:
        bg = scene.background
        if bg.type == "archival_photo" and (not bg.asset_id or bg.asset_id not in assets):
            raise ValueError(f"{scene.id} references missing asset_id {bg.asset_id}")


def _ensure_components():
    try:
        from jinja2 import Environment, FileSystemLoader, select_autoescape
    except ImportError as exc:
        raise RuntimeError("Jinja2 is required for HTML rendering. Install with `pip install -r requirements.txt`.") from exc

    if not COMPONENTS_DIR.exists():
        raise FileNotFoundError("components/ folder is missing")
    return Environment(
        loader=FileSystemLoader(str(COMPONENTS_DIR)),
        autoescape=select_autoescape(enabled_extensions=("j2", "html")),
    )


def _rel_url(path: str | Path, base: Path) -> str:
    p = Path(path)
    if not p.is_absolute():
        p = (REPO_ROOT / p).resolve()
    try:
        return p.relative_to(base).as_posix()
    except ValueError:
        return p.as_uri()


def _prepare_html_assets(run_paths: RunPaths, html_dir: Path) -> None:
    """Expose run assets inside the HyperFrames-served html project.

    HyperFrames serves the project directory through a local web server. Chrome
    refuses file:// images from outside that server root, so compositions must
    reference assets through html/assets/... instead.
    """
    source = run_paths.run_dir / "assets"
    target = html_dir / "assets"
    if target.exists() or target.is_symlink():
        return
    try:
        rel = os.path.relpath(source, target.parent)
        target.symlink_to(rel, target_is_directory=True)
    except OSError:
        shutil.copytree(source, target, dirs_exist_ok=True)


def _asset_url_for_html(asset_path: str | Path, run_paths: RunPaths, composition_dir: Path) -> str:
    p = Path(asset_path)
    if not p.is_absolute():
        p = (REPO_ROOT / p).resolve()
    run_assets = (run_paths.run_dir / "assets").resolve()
    try:
        rel_inside_assets = p.resolve().relative_to(run_assets)
        served_path = run_paths.run_dir / "html" / "assets" / rel_inside_assets
        return os.path.relpath(served_path, composition_dir).replace(os.sep, "/")
    except ValueError:
        return _rel_url(p, composition_dir)


def _scene_style(scene: Scene) -> str:
    return (
        f"position:absolute;inset:0;opacity:1;"
        f"--scene-start:{scene.start}s;--scene-duration:{scene.duration}s;"
    )


def _render_background_content(
    scene: Scene,
    assets: dict[str, dict[str, Any]],
    run_paths: RunPaths,
    composition_dir: Path,
) -> str:
    bg = scene.background
    if bg.type == "archival_photo" and bg.asset_id:
        asset = assets[bg.asset_id]
        asset_path = _asset_url_for_html(asset.get("treated_path") or asset["local_path"], run_paths, composition_dir)
        motion = html.escape(bg.motion)
        return f"""
<div class="clip scene background-scene" data-start="{scene.start}" data-duration="{scene.duration}" style="{_scene_style(scene)}">
  <img class="archival-photo {motion}" src="{asset_path}" alt="" />
  <div class="bg-readable-gradient"></div>
</div>"""
    if bg.type == "paper_texture":
        texture = _asset_url_for_html(run_paths.run_dir / "assets" / "global" / "paper_texture.jpg", run_paths, composition_dir)
        opacity = bg.opacity if bg.opacity is not None else 0.07
        return f"""
<div class="clip scene background-scene" data-start="{scene.start}" data-duration="{scene.duration}" style="{_scene_style(scene)}">
  <div class="vox-background"></div>
  <div class="vox-paper-texture" style="background-image:url('{texture}');opacity:{opacity};"></div>
</div>"""
    color = html.escape(bg.color or "#1a1a1a")
    return f"""
<div class="clip scene background-scene" data-start="{scene.start}" data-duration="{scene.duration}" style="{_scene_style(scene)}">
  <div class="vox-background" style="background:{color};"></div>
</div>"""


def _item_style(item: Any, default_x: int, default_y: int) -> str:
    x = item.x if item.x is not None else default_x
    y = item.y if item.y is not None else default_y
    max_width = getattr(item, "max_width", None) or 1000
    font_size = getattr(item, "font_size", None)
    font = f"font-size:{font_size}px;" if font_size else ""
    return f"left:{x}px;top:{y}px;max-width:{max_width}px;{font}"


def _render_text_content(scene: Scene) -> str:
    parts: list[str] = []
    for item in scene.text:
        cls = html.escape(item.style)
        animation = html.escape(item.animation)
        content = html.escape(item.content)
        parts.append(
            f"""
<div class="clip scene-item {cls} {animation}" data-start="{scene.start + item.start}" data-duration="{item.duration}" style="{_item_style(item, 90, 650)}">
  <span class="vox-highlight"></span>
  <span class="content">{content}</span>
</div>"""
        )
    for item in scene.lower_thirds:
        parts.append(
            f"""
<div class="clip scene-item vox-lower-third lower_third_reveal" data-start="{scene.start + item.start}" data-duration="{item.duration}">
  <div class="accent"></div><div class="copy"><strong>{html.escape(item.name)}</strong><span>{html.escape(item.title or '')}</span></div>
</div>"""
        )
    return "\n".join(parts)


def _render_chart_content(scene: Scene) -> str:
    parts: list[str] = []
    for item in scene.charts:
        x = item.x if item.x is not None else 1050
        y = item.y if item.y is not None else 300
        if item.type == "vox_stat_card":
            label = html.escape(item.label or item.title or "Signal")
            value = html.escape(str(item.value if item.value is not None else ""))
            parts.append(
                f"""
<div class="clip scene-item vox-stat-card {html.escape(item.animation)}" data-start="{scene.start + item.start}" data-duration="{item.duration}" style="left:{x}px;top:{y}px;">
  <div class="label">{label}</div><div class="value">{value}</div>
</div>"""
            )
        elif item.type == "vox_data_grid":
            columns = item.columns or []
            rows = item.rows or []
            header = "".join(f"<th>{html.escape(c)}</th>" for c in columns)
            body = "".join("<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>" for row in rows)
            parts.append(
                f"""
<table class="clip scene-item vox-data-grid {html.escape(item.animation)}" data-start="{scene.start + item.start}" data-duration="{item.duration}" style="left:{x}px;top:{y}px;">
  <thead><tr>{header}</tr></thead><tbody>{body}</tbody>
</table>"""
            )
        elif item.type == "vox_axis_chart":
            bars = item.bars or []
            max_val = max([float(bar.get("value", 0) or 0) for bar in bars] or [1])
            rects = []
            for idx, bar in enumerate(bars):
                val = float(bar.get("value", 0) or 0)
                h = 260 * (val / max_val if max_val else 0)
                rects.append(
                    f'<rect class="bar" x="{idx * 86}" y="{280 - h}" width="54" height="{h}" />'
                    f'<text x="{idx * 86 + 27}" y="315">{html.escape(str(bar.get("label", "")))}</text>'
                )
            parts.append(
                f"""
<div class="clip scene-item vox-axis-chart {html.escape(item.animation)}" data-start="{scene.start + item.start}" data-duration="{item.duration}" style="left:{x}px;top:{y}px;">
  <div class="title">{html.escape(item.title or '')}</div><svg width="700" height="330">{''.join(rects)}</svg>
</div>"""
            )
    return "\n".join(parts)


def _render_layer_html(
    *,
    layer: str,
    plan: ScenePlan,
    run_paths: RunPaths,
    assets: dict[str, dict[str, Any]],
    brand: dict[str, Any],
) -> Path:
    env = _ensure_components()
    html_dir = run_paths.run_dir / "html"
    compositions_dir = html_dir / "compositions"
    compositions_dir.mkdir(parents=True, exist_ok=True)
    _prepare_html_assets(run_paths, html_dir)
    if layer == "background":
        body = "\n".join(_render_background_content(scene, assets, run_paths, compositions_dir) for scene in plan.scenes)
        opaque = True
    elif layer == "text":
        body = "\n".join(_render_text_content(scene) for scene in plan.scenes)
        opaque = False
    elif layer == "charts":
        body = "\n".join(_render_chart_content(scene) for scene in plan.scenes)
        opaque = False
    elif layer == "captions":
        body = ""
        opaque = False
    else:
        raise ValueError(layer)
    template = env.get_template("base.j2")
    path = compositions_dir / f"{layer}_layer.html"
    path.write_text(
        template.render(project=_model_dump(plan.project), brand=brand, layer=layer, body=body, opaque=opaque),
        encoding="utf-8",
    )
    return path


def _check_hyperframes() -> None:
    if not shutil.which("npx"):
        raise RuntimeError("npx not found. Install Node.js >=18 before running HyperFrames.")
    result = subprocess.run(["npx", "hyperframes", "--version"], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            "HyperFrames CLI not found. Install it or make it available through npx. "
            "Probe command failed: npx hyperframes --version"
        )


def _run_hyperframes(html_path: Path, output_path: Path, duration: float, fps: int, width: int, height: int, fmt: str) -> None:
    resolution = "1080p" if (width, height) == (1920, 1080) else "landscape"
    project_dir = html_path.parent.parent if html_path.parent.name == "compositions" else html_path.parent
    composition_arg = html_path.relative_to(project_dir).as_posix()
    index_path = project_dir / "index.html"
    if not index_path.exists():
        index_path.write_text(
            (
                '<!DOCTYPE html><html lang="en" data-composition-id="index" '
                f'data-width="{width}" data-height="{height}" data-duration="{duration}">'
                '<head><meta charset="UTF-8">'
                '<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>'
                '</head><body><div class="clip" data-start="0" data-duration="0.01"></div>'
                '<script>window.__timelines=window.__timelines||{};'
                'window.__timelines.index=gsap.timeline({paused:true});</script>'
                '</body></html>'
            ),
            encoding="utf-8",
        )
    cmd = [
        "npx",
        "hyperframes",
        "render",
        "-c",
        composition_arg,
        "-o",
        str(output_path),
        "--format",
        fmt,
        "--fps",
        str(fps),
        "--browser-timeout",
        "180",
        "--protocol-timeout",
        "600000",
        "--player-ready-timeout",
        "120000",
        "--low-memory-mode",
        "--workers",
        "1",
        "--quiet",
        str(project_dir),
    ]
    if fmt == "mp4":
        cmd[cmd.index("--browser-timeout") : cmd.index("--browser-timeout")] = ["--resolution", resolution]
    _run_command_with_heartbeat(cmd, label=f"HyperFrames {output_path.name}", output_path=output_path, timeout=1800)


def _run_command_with_heartbeat(
    cmd: list[str],
    *,
    label: str,
    output_path: Path | None = None,
    timeout: int = 900,
) -> None:
    """Run a long media command and log a heartbeat so the terminal never feels stuck."""
    started = time.monotonic()
    last_report = started
    process = subprocess.Popen(cmd)
    while True:
        return_code = process.poll()
        now = time.monotonic()
        if return_code is not None:
            if return_code != 0:
                raise subprocess.CalledProcessError(return_code, cmd)
            elapsed = now - started
            logging.info("%s complete in %.1fs", label, elapsed)
            return
        if now - started > timeout:
            process.kill()
            raise TimeoutError(f"{label} timed out after {timeout}s")
        if now - last_report >= 30:
            size = ""
            if output_path and output_path.exists():
                size = f", output {output_path.stat().st_size / (1024 * 1024):.1f} MB"
            logging.info("%s still running after %.0fs%s", label, now - started, size)
            last_report = now
        time.sleep(2)


def _ffmpeg_escape_concat_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "'\\''")


def _ffmpeg_color(value: str) -> str:
    value = value.strip()
    if value.startswith("#") and len(value) == 7:
        return f"0x{value[1:]}"
    return value


def _scene_background_source(scene: Scene, assets: dict[str, dict[str, Any]]) -> Path | None:
    if scene.background.type != "archival_photo" or not scene.background.asset_id:
        return None
    asset = assets.get(scene.background.asset_id)
    if not asset:
        return None
    candidate = Path(asset.get("treated_path") or asset.get("local_path") or "")
    if not candidate.is_absolute():
        candidate = (REPO_ROOT / candidate).resolve()
    return candidate if candidate.exists() else None


def _render_background_ffmpeg(
    *,
    plan: ScenePlan,
    assets: dict[str, dict[str, Any]],
    output_path: Path,
    fps: int,
    width: int,
    height: int,
) -> dict[str, Any]:
    """Render the opaque background with FFmpeg instead of browser frame capture.

    Backgrounds are still images or solid colors, so FFmpeg can assemble them much
    faster than HyperFrames/Chrome while preserving exact scene durations.
    """
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found; cannot render fast background layer")

    temp_dir = output_path.parent / "_background_segments"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    segment_paths: list[Path] = []
    total = len(plan.scenes)
    for index, scene in enumerate(plan.scenes, start=1):
        segment_path = temp_dir / f"segment_{index:03d}.mp4"
        source = _scene_background_source(scene, assets)
        logging.info(
            "Background segment %d/%d: %.2fs from %s",
            index,
            total,
            scene.duration,
            source.name if source else scene.background.type,
        )
        if source:
            # Use zoompan for Ken Burns motion: slow zoom-out from 1.04x to 1.0x
            zoom_frames = max(1, int(scene.duration * fps))
            zoom_expr = f"zoom=if(eq(on\\,1)\\,1.04\\,max(1.0\\,zoom-0.04/{zoom_frames}))"
            cmd = [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-t",
                f"{scene.duration:.3f}",
                "-i",
                str(source),
                "-vf",
                (
                    f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
                    f"crop={width * 2}:{height * 2},"
                    f"{zoom_expr}:x=iw/2-(iw/zoom/2):y=ih/2-(ih/zoom/2):d={zoom_frames}:s={width}x{height}:fps={fps},"
                    f"format=yuv420p"
                ),
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                str(segment_path),
            ]
        else:
            color = _ffmpeg_color(scene.background.color or "#1a1a1a")
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={width}x{height}:r={fps}",
                "-t",
                f"{scene.duration:.3f}",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                str(segment_path),
            ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        segment_paths.append(segment_path)

    concat_path = temp_dir / "concat.txt"
    concat_path.write_text(
        "".join(f"file '{_ffmpeg_escape_concat_path(path)}'\n" for path in segment_paths),
        encoding="utf-8",
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_path),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    _run_command_with_heartbeat(cmd, label=f"FFmpeg {output_path.name}", output_path=output_path, timeout=900)
    shutil.rmtree(temp_dir, ignore_errors=True)
    return {"renderer": "ffmpeg", "segments": total}


def _ffprobe_verify(path: Path, expected_fps: int, expected_duration: float, expected_width: int, expected_height: int) -> dict[str, Any]:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video:
        if int(video.get("width") or 0) != expected_width or int(video.get("height") or 0) != expected_height:
            raise RuntimeError(f"{path} has wrong resolution")
        rate = video.get("avg_frame_rate") or "0/1"
        num, den = [float(x) for x in rate.split("/")]
        actual_fps = num / den if den else 0
        if abs(actual_fps - expected_fps) > 0.5:
            raise RuntimeError(f"{path} fps {actual_fps} does not match {expected_fps}")
    duration = float(data.get("format", {}).get("duration") or 0)
    if abs(duration - expected_duration) > 1.0:
        raise RuntimeError(f"{path} duration {duration} differs from expected {expected_duration}")
    return data


def render_stems(
    run_paths: RunPaths,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    model: str = "claude-sonnet-4-5",
    regenerate_plan: bool = False,
    background_renderer: str = "ffmpeg",
) -> RenderManifest:
    load_dotenv()
    plan = generate_scene_plan(run_paths, width, height, fps, model, force=regenerate_plan)
    brand = _read_brand(run_paths)
    assets = _asset_map(run_paths)
    stems_dir = run_paths.run_dir / "rendered_stems"
    stems_dir.mkdir(parents=True, exist_ok=True)

    html_paths = {
        layer: _render_layer_html(layer=layer, plan=plan, run_paths=run_paths, assets=assets, brand=brand)
        for layer in ("background", "text", "charts", "captions")
    }
    duration = plan.project.duration
    stem_specs = {
        "background": (stems_dir / "background_layer.mp4", "mp4"),
        "text": (stems_dir / "text_layer.webm", "webm"),
        "charts": (stems_dir / "charts_layer.webm", "webm"),
        "captions": (stems_dir / "captions_layer.webm", "webm"),
    }
    probes: dict[str, Any] = {}
    stems: dict[str, Path] = {}
    for layer, (out_path, fmt) in stem_specs.items():
        if layer == "captions":
            logging.info("Skipping captions_layer.webm because captions are optional and no captions are generated yet")
            continue
        if out_path.exists():
            try:
                probes[layer] = {
                    "render": {"renderer": "existing"},
                    "ffprobe": _ffprobe_verify(out_path, fps, duration, width, height),
                }
                stems[layer] = out_path
                logging.info("Reusing existing verified stem: %s", out_path)
                continue
            except Exception as exc:
                logging.warning("Existing stem failed verification and will be regenerated: %s (%s)", out_path, exc)
        render_info: dict[str, Any]
        if layer == "background" and background_renderer == "ffmpeg":
            render_info = _render_background_ffmpeg(
                plan=plan,
                assets=assets,
                output_path=out_path,
                fps=fps,
                width=width,
                height=height,
            )
        else:
            _check_hyperframes()
            _run_hyperframes(html_paths[layer], out_path, duration, fps, width, height, fmt)
            render_info = {"renderer": "hyperframes"}
        probes[layer] = {"render": render_info, "ffprobe": _ffprobe_verify(out_path, fps, duration, width, height)}
        stems[layer] = out_path

    manifest = RenderManifest(
        run_dir=run_paths.run_dir,
        stems=stems,
        html=html_paths,
        duration_seconds=duration,
        fps=fps,
        width=width,
        height=height,
    )
    _write_json(
        run_paths.run_dir / "render_manifest.json",
        {
            "duration_seconds": duration,
            "fps": fps,
            "width": width,
            "height": height,
            "stems": {k: str(v) for k, v in stems.items()},
            "html": {k: str(v) for k, v in html_paths.items()},
            "ffprobe": probes,
        },
    )
    return manifest


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render HyperFrames stems for a run.")
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--model", default="claude-sonnet-4-5")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--regenerate-plan", action="store_true", help="Ignore existing scene_plan.json and ask Claude again")
    parser.add_argument("--plan-only", action="store_true", help="Generate/validate scene_plan.json without rendering stems")
    parser.add_argument(
        "--background-renderer",
        choices=("ffmpeg", "hyperframes"),
        default="ffmpeg",
        help="Render opaque background with fast FFmpeg path or HyperFrames",
    )
    return parser.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args()
    run_dir = REPO_ROOT / "runs" / args.date
    paths = RunPaths(
        run_dir=run_dir,
        script=run_dir / "script.txt",
        voiceover=run_dir / "voiceover.mp3",
        timing_manifest=run_dir / "timing_manifest.json",
        asset_manifest=run_dir / "asset_manifest.json",
        global_assets=run_dir / "assets" / "global",
        dynamic_assets=run_dir / "assets" / "dynamic",
    )
    if args.plan_only:
        plan = generate_scene_plan(paths, args.width, args.height, args.fps, args.model, force=args.regenerate_plan)
        print(f"Scene plan OK: {paths.run_dir / 'scene_plan.json'} ({len(plan.scenes)} scenes)")
    else:
        render_stems(
            paths,
            fps=args.fps,
            width=args.width,
            height=args.height,
            model=args.model,
            regenerate_plan=args.regenerate_plan,
            background_renderer=args.background_renderer,
        )
