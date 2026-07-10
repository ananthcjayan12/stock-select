from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LAB_ROOT = Path(__file__).resolve().parents[1]
PROJECT_DIR = LAB_ROOT / "project"
RUNS_DIR = LAB_ROOT / "runs"
SVG_MANIFEST_PATH = PROJECT_DIR / "assets" / "editorial_svg" / "manifest.json"
MOTION_GRAMMARS_PATH = PROJECT_DIR / "motion_grammars.json"
CONTINUITY_REGISTRY_PATH = PROJECT_DIR / "continuity_registry.json"

TARGET_DURATION_SECONDS = 50.0
MIN_WORDS = 115
MAX_WORDS = 155
MIN_PARAGRAPHS = 6
MAX_PARAGRAPHS = 8
TIMING_TOLERANCE_SECONDS = 0.10
DATE_RELATIVE_LANGUAGE_PATTERNS = (
    (re.compile(r"\btoday\b", re.IGNORECASE), "today"),
    (re.compile(r"\bright\s+now\b", re.IGNORECASE), "right now"),
    (re.compile(r"\bnow\b", re.IGNORECASE), "now"),
    (re.compile(r"\bcurrently\b", re.IGNORECASE), "currently"),
    (re.compile(r"\bat\s+the\s+moment\b", re.IGNORECASE), "at the moment"),
    (re.compile(r"\bat\s+present\b", re.IGNORECASE), "at present"),
    (re.compile(r"\bthese\s+days\b", re.IGNORECASE), "these days"),
    (re.compile(r"\bthis\s+(week|month|year|season)\b", re.IGNORECASE), "this week/month/year/season"),
    (re.compile(r"\brecent(?:ly)?\b", re.IGNORECASE), "recent/recently"),
    (re.compile(r"\blatest\b", re.IGNORECASE), "latest"),
    (re.compile(r"\bas\s+of\b", re.IGNORECASE), "as of"),
)
DAMAGED_WORD_PATTERN = re.compile(r"\b[A-Za-z]+%[A-Za-z]+\b")

FORBIDDEN_PLANNER_KEYS = {
    "svg",
    "svg_markup",
    "path",
    "path_data",
    "raw_html",
    "raw_css",
    "javascript",
    "script",
}

SCENE_SHELLS = {
    "editorial_stage",
    "data_stage",
    "document_stage",
    "network_stage",
    "timeline_stage",
    "map_stage",
    "full_frame_type_stage",
    "evidence_stage",
    "cause_effect_stage",
}
APPROVED_ACTIONS = {
    "reveal",
    "hide",
    "move",
    "scale",
    "rotate",
    "draw_connection",
    "erase_connection",
    "highlight",
    "underline",
    "annotate",
    "count_to",
    "replace_value",
    "compare_values",
    "group",
    "ungroup",
    "compress",
    "expand",
    "collapse",
    "transform_role",
    "mask_reveal",
    "paper_cover",
    "paper_remove",
    "stamp",
    "interrupt",
    "focus",
    "defocus",
    "bring_forward",
    "send_backward",
    "trace_path",
    "follow_path",
    "split",
    "merge",
    "reorder",
    "carry_to_next_scene",
}
CAMERA_SEQUENCE_INTENTS = {
    "locked",
    "locked_then_focus",
    "follow_target",
    "push_to_transition",
    "zoom_into_detail",
    "camera_follow_axis",
    "controlled_parallax",
}

V2_SAFE_OBJECT_SLOTS = {"hero", "left", "center", "right", "bottom"}
V2_SLOT_BOXES = {
    "headline": (112, 84, 982, 264),
    "supporting": (116, 282, 636, 350),
    "hero": (1035, 260, 1495, 720),
    "left": (350, 455, 650, 755),
    "center": (825, 400, 1155, 730),
    "right": (1305, 455, 1605, 755),
    "bottom": (1050, 690, 1410, 910),
}

MODEL_CONFIG = {
    "script": {"provider": "anthropic", "model": "claude-opus-4-8", "effort": "high"},
    "scene_plan": {"provider": "anthropic", "model": "claude-opus-4-8", "effort": "high", "retry_effort": "xhigh"},
    "plan_repair": {"provider": "anthropic", "model": "claude-sonnet-5", "effort": "medium"},
    "visual_qa": {"provider": "google", "model": "gemini-3.5-flash", "enabled": False},
    "highest_capability_opt_in": {
        "provider": "anthropic",
        "model": "claude-fable-5",
        "enabled": False,
        "requires_workspace_policy_confirmation": True,
    },
}


@dataclass
class Violation:
    code: str
    message: str
    scene_id: str | None = None
    field: str | None = None
    allowed_repairs: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {"code": self.code, "message": self.message}
        if self.scene_id:
            payload["scene_id"] = self.scene_id
        if self.field:
            payload["field"] = self.field
        if self.allowed_repairs:
            payload["allowed_repairs"] = self.allowed_repairs
        return payload


class MavValidationError(ValueError):
    def __init__(self, violations: list[Violation]):
        super().__init__("; ".join(v.message for v in violations))
        self.violations = violations


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "mav-run"


def run_dir(run_id: str) -> Path:
    return RUNS_DIR / slugify(run_id)


def load_manifest() -> dict[str, Any]:
    return read_json(SVG_MANIFEST_PATH)


def load_motion_grammars() -> dict[str, Any]:
    return read_json(MOTION_GRAMMARS_PATH)


def load_continuity_registry() -> dict[str, Any]:
    return read_json(CONTINUITY_REGISTRY_PATH)


def strip_performance_tags(text: str) -> str:
    return re.sub(r"\[[^\]]+\]", " ", text)


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", strip_performance_tags(text)).strip()


def spoken_word_count(text: str) -> int:
    return len(re.findall(r"\b[\w']+\b", strip_performance_tags(text)))


def date_relative_phrases(text: str) -> list[str]:
    found: list[str] = []
    plain = normalize_text(text)
    for pattern, label in DATE_RELATIVE_LANGUAGE_PATTERNS:
        if pattern.search(plain):
            found.append(label)
    return found


def damaged_words(text: str) -> list[str]:
    return sorted(set(DAMAGED_WORD_PATTERN.findall(text)))


def check_forbidden_keys(value: Any, path: str = "$") -> list[Violation]:
    violations: list[Violation] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in FORBIDDEN_PLANNER_KEYS:
                violations.append(Violation("FORBIDDEN_KEY", f"Forbidden planner key {key} at {path}", field=path))
            violations.extend(check_forbidden_keys(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            violations.extend(check_forbidden_keys(child, f"{path}[{index}]"))
    return violations


def facts_by_id(input_payload: dict[str, Any]) -> dict[str, str]:
    facts = {}
    for item in input_payload.get("facts", []):
        fact_id = str(item.get("id", "")).strip()
        text = str(item.get("text", "")).strip()
        if fact_id and text:
            facts[fact_id] = text
    return facts


def validate_run_input(payload: dict[str, Any]) -> list[Violation]:
    violations: list[Violation] = []
    if not str(payload.get("run_id", "")).strip():
        violations.append(Violation("INPUT_RUN_ID", "run_id is required", field="run_id"))
    if not str(payload.get("topic", "")).strip():
        violations.append(Violation("INPUT_TOPIC", "topic is required", field="topic"))
    duration = float(payload.get("target_duration_seconds", TARGET_DURATION_SECONDS) or 0)
    if duration <= 0:
        violations.append(Violation("INPUT_DURATION", "target_duration_seconds must be positive", field="target_duration_seconds"))
    facts = payload.get("facts")
    if not isinstance(facts, list) or not facts:
        violations.append(Violation("INPUT_FACTS", "facts must contain at least one supplied fact", field="facts"))
    else:
        seen = set()
        for index, item in enumerate(facts):
            fact_id = str(item.get("id", "")).strip() if isinstance(item, dict) else ""
            text = str(item.get("text", "")).strip() if isinstance(item, dict) else ""
            if not fact_id or not text:
                violations.append(Violation("INPUT_FACT", f"facts[{index}] must include id and text", field=f"facts[{index}]"))
            if fact_id in seen:
                violations.append(Violation("INPUT_FACT_DUPLICATE", f"Duplicate fact id {fact_id}", field=f"facts[{index}].id"))
            seen.add(fact_id)
    return violations


def validate_narration(narration: dict[str, Any], input_payload: dict[str, Any]) -> list[Violation]:
    violations = check_forbidden_keys(narration)
    paragraphs = narration.get("paragraphs")
    if not isinstance(paragraphs, list) or not MIN_PARAGRAPHS <= len(paragraphs) <= MAX_PARAGRAPHS:
        violations.append(Violation("NARRATION_PARAGRAPH_COUNT", "Narration must contain six to eight paragraphs", field="paragraphs"))
        paragraphs = paragraphs if isinstance(paragraphs, list) else []
    ids: set[str] = set()
    allowed_facts = facts_by_id(input_payload)
    plain_parts: list[str] = []
    for item in paragraphs:
        paragraph_id = str(item.get("id", "")).strip()
        text = str(item.get("text", "")).strip()
        if not paragraph_id or paragraph_id in ids:
            violations.append(Violation("NARRATION_PARAGRAPH_ID", "Paragraph IDs must be present and unique", field="paragraphs.id"))
        ids.add(paragraph_id)
        if not text:
            violations.append(Violation("NARRATION_EMPTY_PARAGRAPH", f"{paragraph_id} has empty text", field=paragraph_id))
        plain_parts.append(text)
        for claim_id in item.get("claim_ids", []):
            fact_root = str(claim_id).split(".", 1)[0]
            if claim_id not in allowed_facts and fact_root not in allowed_facts:
                violations.append(Violation("UNKNOWN_CLAIM_ID", f"{paragraph_id} references unknown fact {claim_id}", field=paragraph_id))
    count = spoken_word_count(" ".join(plain_parts))
    if not MIN_WORDS <= count <= MAX_WORDS:
        violations.append(Violation("NARRATION_WORD_COUNT", f"Spoken word count {count} is outside {MIN_WORDS}-{MAX_WORDS}", field="spoken_word_count"))
    relative_phrases = date_relative_phrases(" ".join([str(narration.get("title", "")), *plain_parts]))
    if relative_phrases:
        phrases = ", ".join(relative_phrases)
        violations.append(
            Violation(
                "NARRATION_DATE_RELATIVE_LANGUAGE",
                f"Narration must stay evergreen; replace date-relative phrasing: {phrases}",
                field="paragraphs.text",
            )
        )
    damaged = damaged_words(" ".join(plain_parts))
    if damaged:
        violations.append(
            Violation(
                "NARRATION_DAMAGED_WORD",
                f"Narration contains symbol-damaged words; replace them with clean ASCII or Unicode text: {', '.join(damaged)}",
                field="paragraphs.text",
            )
        )
    eleven = normalize_text(str(narration.get("elevenlabs_narration", ""))).lower()
    plain = normalize_text(" ".join(plain_parts)).lower()
    if plain and eleven and plain != eleven:
        violations.append(Violation("NARRATION_ELEVENLABS_MISMATCH", "ElevenLabs narration must match paragraphs after tag removal", field="elevenlabs_narration"))
    return violations


def validate_timing(timing: dict[str, Any], narration: dict[str, Any]) -> list[Violation]:
    violations: list[Violation] = []
    paragraphs = timing.get("paragraphs", [])
    narration_ids = [p["id"] for p in narration.get("paragraphs", [])]
    if [p.get("id") for p in paragraphs] != narration_ids:
        violations.append(Violation("TIMING_PARAGRAPH_IDS", "Timing paragraph IDs must match narration order", field="paragraphs"))
    duration = float(timing.get("audio_duration_seconds", 0) or 0)
    if duration <= 0:
        violations.append(Violation("TIMING_DURATION", "Audio duration must be positive", field="audio_duration_seconds"))
    cursor = 0.0
    for item in paragraphs:
        start = float(item.get("start", -1))
        end = float(item.get("end", -1))
        if abs(start - cursor) > TIMING_TOLERANCE_SECONDS:
            violations.append(Violation("TIMING_GAP", f"{item.get('id')} starts at {start}, expected {cursor}", field=item.get("id")))
        if end <= start:
            violations.append(Violation("TIMING_NEGATIVE", f"{item.get('id')} has non-positive duration", field=item.get("id")))
        cursor = end
    if duration and abs(cursor - duration) > TIMING_TOLERANCE_SECONDS:
        violations.append(Violation("TIMING_END", f"Timing ends at {cursor}, audio duration is {duration}", field="audio_duration_seconds"))
    return violations


def _asset_lookup(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in manifest.get("assets", [])}



def _grammar_lookup() -> dict[str, dict[str, Any]]:
    payload = load_motion_grammars()
    return {item["id"]: item for item in payload.get("grammars", [])}


def _continuity_roles() -> set[str]:
    payload = load_continuity_registry()
    return {item["id"] for item in payload.get("roles", [])}


def _last_meaningful_action_at(scene: dict[str, Any]) -> float:
    duration = float(scene.get("duration", 0) or 0)
    actions = scene.get("actions", [])
    if not actions:
        return 0.0
    return max(float(item.get("at", 0) or 0) for item in actions if item.get("action") != "reveal") if any(item.get("action") != "reveal" for item in actions) else max(float(item.get("at", 0) or 0) for item in actions)


def _box_intersection(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    x = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    y = max(0.0, min(ay2, by2) - max(ay1, by1))
    return x * y


def _validate_v2_slot_layout(scene: dict[str, Any]) -> list[Violation]:
    scene_id = str(scene.get("id", "")).strip()
    violations: list[Violation] = []
    seen_slots: set[str] = set()
    boxes: list[tuple[str, tuple[float, float, float, float]]] = [("headline", V2_SLOT_BOXES["headline"])]
    display = scene.get("display_text", {})
    if isinstance(display, dict) and display.get("supporting"):
        boxes.append(("supporting", V2_SLOT_BOXES["supporting"]))
    objects = scene.get("objects", [])
    if not isinstance(objects, list):
        return violations
    for obj in objects:
        slot = str(obj.get("slot", "center"))
        if slot not in V2_SAFE_OBJECT_SLOTS:
            violations.append(Violation("UNSUPPORTED_V2_SLOT", f"Unsupported v2 object slot {slot}", scene_id=scene_id, field="slot"))
            continue
        if slot in seen_slots:
            violations.append(Violation("DUPLICATE_V2_SLOT", f"Multiple objects use slot {slot}", scene_id=scene_id, field="slot"))
        seen_slots.add(slot)
        boxes.append((slot, V2_SLOT_BOXES[slot]))
    for index, (name_a, box_a) in enumerate(boxes):
        for name_b, box_b in boxes[index + 1:]:
            if name_a in {"headline", "supporting"} and name_b in {"headline", "supporting"}:
                continue
            inter = _box_intersection(box_a, box_b)
            area = max(1.0, (box_a[2] - box_a[0]) * (box_a[3] - box_a[1]))
            if inter / area > 0.25:
                violations.append(Violation("V2_SLOT_COLLISION", f"{name_a} collides with {name_b}", scene_id=scene_id, field="slot"))
    return violations


def validate_choreography_plan(plan: dict[str, Any], timing: dict[str, Any], manifest: dict[str, Any] | None = None) -> list[Violation]:
    manifest = manifest or load_manifest()
    violations = check_forbidden_keys(plan)
    assets = _asset_lookup(manifest)
    grammars = _grammar_lookup()
    continuity_roles = _continuity_roles()
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return violations + [Violation("SCENES_REQUIRED", "Choreography plan must include scenes", field="scenes")]
    timing_ids = {item["id"] for item in timing.get("paragraphs", [])}
    cursor = 0.0
    boundary_continuity = 0
    prior_shell = ""
    prior_grammar = ""
    consecutive_same_camera = 0
    prior_camera = ""
    three_card_count = 0
    has_document = False
    has_cause_effect = False
    has_transformation = False
    carried_roles: set[str] = set()
    for scene in scenes:
        scene_id = str(scene.get("id", "")).strip()
        start = float(scene.get("start", -1))
        duration = float(scene.get("duration", -1))
        if abs(start - cursor) > TIMING_TOLERANCE_SECONDS:
            violations.append(Violation("SCENE_GAP", f"{scene_id} starts at {start}, expected {cursor}", scene_id=scene_id))
        if duration <= 0:
            violations.append(Violation("SCENE_DURATION", f"{scene_id} duration must be positive", scene_id=scene_id))
        cursor = start + max(duration, 0)
        if not str(scene.get("visual_thesis", "")).strip():
            violations.append(Violation("VISUAL_THESIS_REQUIRED", "Scene must declare a visual thesis", scene_id=scene_id, field="visual_thesis"))
        shell = scene.get("scene_shell")
        if shell not in SCENE_SHELLS:
            violations.append(Violation("UNKNOWN_SCENE_SHELL", f"Unknown scene shell {shell}", scene_id=scene_id, field="scene_shell"))
        grammar_id = scene.get("motion_grammar")
        grammar = grammars.get(grammar_id)
        if not grammar:
            violations.append(Violation("UNKNOWN_MOTION_GRAMMAR", f"Unknown motion grammar {grammar_id}", scene_id=scene_id, field="motion_grammar"))
        elif shell not in grammar.get("compatible_shells", []):
            violations.append(Violation("GRAMMAR_SHELL_MISMATCH", f"{grammar_id} is not compatible with {shell}", scene_id=scene_id, field="scene_shell"))
        if shell == prior_shell and grammar_id == prior_grammar:
            violations.append(Violation("ADJACENT_SAME_SHELL_GRAMMAR", "Adjacent scenes repeat the same shell and grammar", scene_id=scene_id))
        prior_shell = str(shell)
        prior_grammar = str(grammar_id)
        narration_ids = scene.get("narration_ids", [])
        if not narration_ids or any(item not in timing_ids for item in narration_ids):
            violations.append(Violation("SCENE_NARRATION_IDS", f"{scene_id} has missing or unknown narration IDs", scene_id=scene_id, field="narration_ids"))
        objects = scene.get("objects", [])
        if not isinstance(objects, list):
            violations.append(Violation("OBJECTS_TYPE", "objects must be a list", scene_id=scene_id, field="objects"))
            objects = []
        for obj in objects:
            asset_id = obj.get("element_id")
            asset = assets.get(asset_id)
            if not asset:
                violations.append(Violation("UNKNOWN_SVG", f"Unknown SVG asset {asset_id}", scene_id=scene_id, field="element_id"))
                continue
            if obj.get("variant", "default") not in asset["variants"]:
                violations.append(Violation("UNSUPPORTED_SVG_VARIANT", f"{asset_id} does not support variant", scene_id=scene_id, field="variant"))
            if obj.get("palette", "ink") not in asset["palettes"]:
                violations.append(Violation("UNSUPPORTED_PALETTE", f"{asset_id} does not support palette", scene_id=scene_id, field="palette"))
        violations.extend(_validate_v2_slot_layout(scene))
        actions = scene.get("actions", [])
        if not isinstance(actions, list):
            violations.append(Violation("ACTIONS_TYPE", "actions must be a list", scene_id=scene_id, field="actions"))
            actions = []
        if duration >= 3.0 and len(actions) < 3:
            violations.append(Violation("TOO_FEW_TIMED_ACTIONS", "Major scenes need at least three timed actions", scene_id=scene_id, field="actions"))
        action_names = [item.get("action") for item in actions]
        if all(name == "reveal" for name in action_names if name):
            violations.append(Violation("ONLY_ENTRANCE_ACTIONS", "Scene actions are only entrances", scene_id=scene_id, field="actions"))
        for action in actions:
            if action.get("action") not in APPROVED_ACTIONS:
                violations.append(Violation("UNAPPROVED_ACTION", f"Unapproved action {action.get('action')}", scene_id=scene_id, field="actions"))
            at = float(action.get("at", -1))
            if at < 0 or at > duration + TIMING_TOLERANCE_SECONDS:
                violations.append(Violation("ACTION_OUT_OF_RANGE", f"Action at {at} is outside scene duration", scene_id=scene_id, field="actions"))
        if duration >= 3.0 and _last_meaningful_action_at(scene) < duration * 0.6:
            violations.append(Violation("NO_FINAL_PAYOFF", "Final 40 percent has no meaningful action", scene_id=scene_id, field="actions"))
        display_text = scene.get("display_text", {})
        headline = str(display_text.get("headline", "")).strip()
        if headline and spoken_word_count(headline) > 6:
            violations.append(Violation("EDITORIAL_HEADLINE_TOO_LONG", "Headline should be 2-6 words", scene_id=scene_id, field="display_text.headline"))
        cameras = scene.get("camera_sequence", [])
        if not isinstance(cameras, list) or not cameras:
            violations.append(Violation("CAMERA_SEQUENCE_REQUIRED", "Scene must use camera_sequence", scene_id=scene_id, field="camera_sequence"))
        for camera in cameras:
            intent = camera.get("intent")
            if intent not in CAMERA_SEQUENCE_INTENTS:
                violations.append(Violation("UNSUPPORTED_CAMERA_SEQUENCE", f"Unsupported camera intent {intent}", scene_id=scene_id, field="camera_sequence"))
            if intent == prior_camera:
                consecutive_same_camera += 1
            else:
                consecutive_same_camera = 1
            prior_camera = str(intent)
            if consecutive_same_camera > 2:
                violations.append(Violation("REPEATED_CAMERA_BEHAVIOR", "More than two consecutive camera beats repeat", scene_id=scene_id, field="camera_sequence"))
        continuity_in = scene.get("continuity_in", {})
        if continuity_in is None:
            continuity_in = {}
        if not isinstance(continuity_in, dict):
            violations.append(Violation("CONTINUITY_IN_TYPE", "continuity_in must be an object, not a string", scene_id=scene_id, field="continuity_in"))
            continuity_in = {}
        continuity_out = scene.get("continuity_out", {})
        if continuity_out is None:
            continuity_out = {}
        if not isinstance(continuity_out, dict):
            violations.append(Violation("CONTINUITY_OUT_TYPE", "continuity_out must be an object, not a string", scene_id=scene_id, field="continuity_out"))
            continuity_out = {}
        role = continuity_out.get("transfer_role") or continuity_out.get("role")
        if role:
            if role not in continuity_roles:
                violations.append(Violation("UNKNOWN_CONTINUITY_ROLE", f"Unknown continuity role {role}", scene_id=scene_id, field="continuity_out"))
            else:
                boundary_continuity += 1
                carried_roles.add(role)
        if scene.get("layout_variant") == "three_card_compare":
            three_card_count += 1
        if grammar_id == "document_annotation":
            has_document = True
        if grammar_id == "cause_and_effect":
            has_cause_effect = True
        if "transform_role" in action_names or grammar_id == "object_transformation":
            has_transformation = True
    audio_duration = float(timing.get("audio_duration_seconds", 0) or plan.get("duration", 0) or 0)
    if audio_duration and abs(cursor - audio_duration) > TIMING_TOLERANCE_SECONDS:
        violations.append(Violation("PLAN_END_MISMATCH", f"Plan ends at {cursor}, audio duration is {audio_duration}", field="duration"))
    boundary_count = max(1, len(scenes) - 1)
    if boundary_continuity / boundary_count < 0.5:
        violations.append(Violation("INSUFFICIENT_CONTINUITY", "At least half of scene boundaries need continuity", field="continuity_out"))
    if three_card_count > 1:
        violations.append(Violation("TOO_MANY_THREE_CARD_SCENES", "No more than one three-card layout may appear", field="layout_variant"))
    if not has_document:
        violations.append(Violation("MISSING_DOCUMENT_ANNOTATION", "At least one scene must use document annotation", field="motion_grammar"))
    if not has_cause_effect:
        violations.append(Violation("MISSING_CAUSE_EFFECT", "At least one scene must use cause-and-effect", field="motion_grammar"))
    if not has_transformation:
        violations.append(Violation("MISSING_OBJECT_TRANSFORMATION", "At least one object must transform role", field="actions"))
    if not carried_roles:
        violations.append(Violation("NO_CARRIED_OBJECT", "At least one object/role must carry across scenes", field="continuity_out"))
    return violations


def validation_payload(violations: list[Violation]) -> dict[str, Any]:
    return {
        "status": "passed" if not violations else "failed",
        "violations": [violation.to_dict() for violation in violations],
    }


def raise_if_invalid(violations: list[Violation]) -> None:
    if violations:
        raise MavValidationError(violations)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def dependency_hashes() -> dict[str, str]:
    files = [
        SVG_MANIFEST_PATH,
        PROJECT_DIR / "css" / "common.css",
        PROJECT_DIR / "css" / "editorial_svg.css",
        PROJECT_DIR / "js" / "svg_registry.js",
        PROJECT_DIR / "js" / "svg_renderer.js",
        MOTION_GRAMMARS_PATH,
        CONTINUITY_REGISTRY_PATH,
    ]
    return {str(path.relative_to(LAB_ROOT)): sha256_file(path) for path in files if path.exists()}
