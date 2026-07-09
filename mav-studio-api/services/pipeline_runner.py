from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from models.run import NarrationUpdate, RenderRequest, RunCreate, RunExecuteRequest, RunRecord
from services.template_registry import load_template, template_prompt_dir


API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parent
DATA_ROOT = API_ROOT / "data"
API_RUNS_ROOT = DATA_ROOT / "runs"
TEMPLATE_LAB_ROOT = REPO_ROOT / "template_lab"
PIPELINE_SCRIPT = TEMPLATE_LAB_ROOT / "scripts" / "mav_generate.py"
RENDER_SCRIPT = TEMPLATE_LAB_ROOT / "scripts" / "mav_render.py"

_processes: dict[str, subprocess.Popen[str]] = {}
_process_lock = threading.Lock()
MODEL_TASKS = {
    "script_structure",
    "script_writing",
    "scene_architect",
    "motion_director",
    "asset_placer",
    "plan_repair",
    "v3_scene_designer",
}
MODEL_PROVIDERS = {"configured", "gemini", "anthropic", "zai"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "mav-run"


def _new_run_id(template_id: str, topic: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{template_id}-{stamp}-{_slugify(topic)[:36]}"


def _api_run_dir(run_id: str) -> Path:
    return API_RUNS_ROOT / _slugify(run_id)


def _record_path(run_id: str) -> Path:
    return _api_run_dir(run_id) / "run.json"


def _log_path(run_id: str) -> Path:
    return _api_run_dir(run_id) / "events.log"


def output_run_dir(run_id: str) -> Path:
    return TEMPLATE_LAB_ROOT / "runs" / _slugify(run_id)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_record(run_id: str) -> RunRecord:
    path = _record_path(run_id)
    if not path.exists():
        raise FileNotFoundError(run_id)
    return RunRecord.model_validate(_read_json(path))


def _save_record(record: RunRecord) -> RunRecord:
    record.updated_at = _now()
    _write_json(_record_path(record.id), record.model_dump(mode="json"))
    return record


def append_log(run_id: str, message: str) -> None:
    path = _log_path(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%H:%M:%S")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {message.rstrip()}\n")


def _facts_for_run(payload: RunCreate) -> list[dict[str, str]]:
    if payload.facts:
        return payload.facts
    facts = [
        {
            "id": "grounded_research",
            "text": f"Topic selected in MAV Studio: {payload.topic}.",
            "source": "mav_studio",
        },
        {
            "id": "current_target",
            "text": payload.topic,
            "source": "mav_studio",
        },
    ]
    if payload.custom_angle.strip():
        facts.append(
            {
                "id": "editorial_angle",
                "text": payload.custom_angle.strip(),
                "source": "mav_studio",
            }
        )
    return facts


def create_run(payload: RunCreate) -> RunRecord:
    load_template(payload.template_id)
    run_id = _new_run_id(payload.template_id, payload.topic)
    record = RunRecord(
        id=run_id,
        template_id=payload.template_id,
        topic=payload.topic.strip(),
        custom_angle=payload.custom_angle.strip(),
        status="created",
        current_step=0,
        created_at=_now(),
        updated_at=_now(),
        settings=payload.settings,
        facts=_facts_for_run(payload),
    )
    _api_run_dir(run_id).mkdir(parents=True, exist_ok=True)
    _write_json(_api_run_dir(run_id) / "facts.json", {"facts": record.facts})
    append_log(run_id, "Run created")
    return _save_record(record)


def list_runs() -> list[RunRecord]:
    records = []
    for path in API_RUNS_ROOT.glob("*/run.json"):
        try:
            records.append(RunRecord.model_validate(_read_json(path)))
        except Exception:
            continue
    return sorted(records, key=lambda item: item.updated_at, reverse=True)


def get_run(run_id: str) -> RunRecord:
    record = _read_record(run_id)
    record.artifacts = build_artifact_snapshot(run_id)
    return record


def _infer_step(line: str, current_step: int) -> int:
    lowered = line.lower()
    match = re.search(r"step\s+(\d+)", lowered)
    if match:
        return max(current_step, int(match.group(1)))
    labels = {
        "script": 2,
        "audio": 3,
        "timing": 4,
        "scene": 5,
        "validat": 6,
        "preview": 7,
        "qa": 8,
    }
    for word, step in labels.items():
        if word in lowered:
            return max(current_step, step)
    return current_step


def _completed_step_from_artifacts(run_id: str, fallback: int) -> int:
    summary_path = output_run_dir(run_id) / "generation_summary.json"
    if not summary_path.exists():
        return fallback
    try:
        summary = _read_json(summary_path)
    except Exception:
        return fallback
    if summary.get("status") == "stopped":
        return int(summary.get("stopped_after_step") or fallback)
    return 8


def _setting_text(settings: dict[str, Any], key: str) -> str:
    value = settings.get(key)
    return str(value).strip() if value is not None else ""


def _task_model_settings(settings: dict[str, Any], task: str) -> dict[str, Any]:
    llm_map = settings.get("llmMap")
    if not isinstance(llm_map, dict):
        return {}
    value = llm_map.get(task)
    return value if isinstance(value, dict) else {}


def _task_provider(settings: dict[str, Any], task: str, fallback: str = "configured") -> str:
    provider = str(_task_model_settings(settings, task).get("provider") or fallback).strip().lower()
    return provider if provider in MODEL_PROVIDERS else fallback


def _task_model(settings: dict[str, Any], task: str) -> str:
    return str(_task_model_settings(settings, task).get("model") or "").strip()


def _v3_scene_provider(settings: dict[str, Any]) -> str:
    provider = _task_provider(settings, "v3_scene_designer", "zai")
    return provider if provider != "configured" else "zai"


def _apply_audio_settings(env: dict[str, str], settings: dict[str, Any]) -> None:
    gemini_voice = _setting_text(settings, "geminiTtsVoice") or _setting_text(settings, "ttsVoice")
    gemini_model = _setting_text(settings, "geminiTtsModel")
    gemini_language = _setting_text(settings, "geminiTtsLanguage")
    eleven_voice = _setting_text(settings, "elevenLabsVoiceId")
    eleven_model = _setting_text(settings, "elevenLabsModel")
    if gemini_voice:
        env["GEMINI_TTS_VOICE"] = gemini_voice
    if gemini_model:
        env["GEMINI_TTS_MODEL"] = gemini_model
    if gemini_language:
        env["GEMINI_TTS_LANGUAGE_CODE"] = gemini_language
    if eleven_voice:
        env["ELEVENLABS_VOICE_ID"] = eleven_voice
    if eleven_model:
        env["ELEVENLABS_MODEL_ID"] = eleven_model


def _apply_model_settings(env: dict[str, str], settings: dict[str, Any]) -> None:
    for task in MODEL_TASKS:
        prefix = f"MAV_{task.upper()}"
        provider = _task_provider(settings, task)
        model = _task_model(settings, task)
        if provider != "configured":
            env[f"{prefix}_PROVIDER"] = provider
        if model:
            env[f"{prefix}_MODEL"] = model
    concurrency = _setting_text(settings, "v3SceneConcurrency")
    if concurrency:
        env["MAV_V3_SCENE_CONCURRENCY"] = concurrency


def _pipeline_command(record: RunRecord, request: RunExecuteRequest) -> list[str]:
    template = load_template(record.template_id)
    provider = _task_provider(record.settings, "script_writing", str(record.settings.get("modelProvider", "gemini")).lower())
    audio_provider = str(record.settings.get("audioProvider", "gemini")).lower()
    duration = float(record.settings.get("duration", template.default_duration))
    tone = str(record.settings.get("tone", template.default_tone))

    command = [
        os.environ.get("MAV_PYTHON", sys.executable),
        str(PIPELINE_SCRIPT),
        "--run-id",
        record.id,
        "--topic",
        record.topic,
        "--facts",
        str(_api_run_dir(record.id) / "facts.json"),
        "--tone",
        tone,
        "--duration",
        str(duration),
        "--v3",
        "--from-step",
        str(request.from_step),
        "--stop-after-step",
        str(request.stop_after_step),
        "--v3-scene-provider",
        _v3_scene_provider(record.settings),
    ]
    if provider == "anthropic":
        command.append("--use-claude")
    else:
        command.append("--use-gemini")
    if audio_provider == "elevenlabs":
        command.append("--use-elevenlabs")
    else:
        command.extend(["--audio-provider", "gemini", "--use-gemini-tts"])
    if request.confirm_paid_api or bool(record.settings.get("confirmPaidApi")):
        command.append("--confirm-paid-api")
    if request.force_paid_api:
        command.append("--force-paid-api")
    if request.from_step == 1:
        command.append("--clean")
    if request.target_scene_id:
        command.extend(["--v3-scene-id", request.target_scene_id])
    return command


def _runner_env(record: RunRecord, request: RunExecuteRequest | None = None) -> dict[str, str]:
    env = os.environ.copy()
    prompt_dir = template_prompt_dir(record.template_id)
    if prompt_dir:
        env["MAV_PROMPT_DIR"] = str(prompt_dir)
    _apply_audio_settings(env, record.settings)
    _apply_model_settings(env, record.settings)
    if request and request.custom_instruction.strip():
        env["MAV_STEP_REGEN_INSTRUCTION"] = request.custom_instruction.strip()
        env["MAV_STEP_REGEN_FROM_STEP"] = str(request.from_step)
        env["MAV_STEP_REGEN_STOP_AFTER_STEP"] = str(request.stop_after_step)
        if request.target_scene_id:
            env["MAV_SCENE_REGEN_INSTRUCTION"] = request.custom_instruction.strip()
    return env


def _run_subprocess(record: RunRecord, command: list[str], env: dict[str, str], *, status: str = "running") -> None:
    record.status = status  # type: ignore[assignment]
    record.error = None
    _save_record(record)
    append_log(record.id, "Executing: " + " ".join(command))
    try:
        process = subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        with _process_lock:
            _processes[record.id] = process
        assert process.stdout is not None
        for line in process.stdout:
            append_log(record.id, line)
            try:
                latest = _read_record(record.id)
                latest.current_step = _infer_step(line, latest.current_step)
                latest.status = status  # type: ignore[assignment]
                _save_record(latest)
            except Exception:
                pass
        return_code = process.wait()
        latest = _read_record(record.id)
        if return_code == 0 and status == "running":
            latest.current_step = _completed_step_from_artifacts(record.id, latest.current_step)
        latest.status = "completed" if return_code == 0 else "failed"
        latest.error = None if return_code == 0 else f"Process exited with code {return_code}"
        latest.artifacts = build_artifact_snapshot(record.id)
        _save_record(latest)
        append_log(record.id, "Process completed" if return_code == 0 else latest.error or "Process failed")
    except Exception as exc:
        latest = _read_record(record.id)
        latest.status = "failed"
        latest.error = str(exc)
        _save_record(latest)
        append_log(record.id, f"Execution failed: {exc}")
    finally:
        with _process_lock:
            _processes.pop(record.id, None)


def execute_run(run_id: str, request: RunExecuteRequest) -> RunRecord:
    record = _read_record(run_id)
    with _process_lock:
        if run_id in _processes and _processes[run_id].poll() is None:
            return get_run(run_id)
    command = _pipeline_command(record, request)
    env = _runner_env(record, request)
    record.current_step = request.from_step
    record.status = "running"
    record.error = None
    _save_record(record)
    append_log(record.id, f"Queued execution from step {request.from_step} to step {request.stop_after_step}")
    if request.custom_instruction.strip():
        target = request.target_scene_id or f"step {request.from_step}"
        append_log(record.id, f"Regeneration note for {target}: {request.custom_instruction.strip()}")
    thread = threading.Thread(
        target=_run_subprocess,
        args=(record, command, env),
        daemon=True,
    )
    thread.start()
    time.sleep(0.1)
    return get_run(run_id)


def stream_logs(run_id: str, *, tail_bytes: int = 0) -> Iterator[str]:
    path = _log_path(run_id)
    last_size = 0
    terminal = {"completed", "failed"}
    while True:
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if last_size == 0 and tail_bytes > 0 and len(text) > tail_bytes:
                last_size = max(0, len(text) - tail_bytes)
            chunk = text[last_size:]
            last_size = len(text)
            for line in chunk.splitlines():
                yield f"data: {json.dumps({'type': 'log', 'line': line})}\n\n"
        try:
            record = get_run(run_id)
            yield f"data: {json.dumps({'type': 'status', 'run': record.model_dump(mode='json')})}\n\n"
            if record.status in terminal:
                break
        except FileNotFoundError:
            yield f"data: {json.dumps({'type': 'error', 'line': 'Run not found'})}\n\n"
            break
        time.sleep(1)


def _relative_if_inside(path: Path, base: Path) -> str | None:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return None


def build_artifact_snapshot(run_id: str) -> dict[str, Any]:
    base = output_run_dir(run_id)
    snapshot: dict[str, Any] = {"run_path": str(base), "files": [], "scenes": []}
    if not base.exists():
        return snapshot

    known_files = [
        "input.json",
        "narration.json",
        "narration.txt",
        "voiceover.mp3",
        "audio_generation.json",
        "audio_timing.json",
        "scene_plan_v3.json",
        "preview_manifest_v3.json",
        "generation_summary.json",
        "render_report.json",
        "renders/master_v3.mp4",
    ]
    files = []
    for relative in known_files:
        path = base / relative
        if path.exists():
            files.append(
                {
                    "path": relative,
                    "url": f"/api/preview/{run_id}/{relative}",
                    "size": path.stat().st_size,
                }
            )
    snapshot["files"] = files

    manifest_path = base / "preview_manifest_v3.json"
    if manifest_path.exists():
        manifest = _read_json(manifest_path)
        master = manifest.get("master")
        if master:
            snapshot["preview_url"] = f"/api/preview/{run_id}/{master}"
        audio = manifest.get("audio")
        if audio:
            snapshot["audio_url"] = f"/api/preview/{run_id}/{audio}"
        snapshot["scenes"] = [
            {
                **scene,
                "url": f"/api/preview/{run_id}/{scene['path']}",
            }
            for scene in manifest.get("scenes", [])
            if scene.get("path")
        ]

    render_report_path = base / "render_report.json"
    if render_report_path.exists():
        report = _read_json(render_report_path)
        output = report.get("output")
        if output:
            relative_output = _relative_if_inside(Path(output), base)
            if relative_output:
                snapshot["mp4_url"] = f"/api/preview/{run_id}/{relative_output}"
    return snapshot


def get_narration(run_id: str) -> dict[str, Any]:
    path = output_run_dir(run_id) / "narration.json"
    if not path.exists():
        raise FileNotFoundError("narration.json")
    return _read_json(path)


def update_narration(run_id: str, payload: NarrationUpdate) -> dict[str, Any]:
    run_path = output_run_dir(run_id)
    narration_path = run_path / "narration.json"
    if not narration_path.exists():
        raise FileNotFoundError("narration.json")
    narration = _read_json(narration_path)
    if payload.title:
        narration["title"] = payload.title
    narration["paragraphs"] = payload.paragraphs
    joined = " ".join(re.sub(r"\[[^\]]+\]", "", item.get("text", "")).strip() for item in payload.paragraphs)
    narration["elevenlabs_narration"] = re.sub(r"\s+", " ", joined).strip()
    narration["spoken_word_count"] = len(re.findall(r"\b[\w']+\b", narration["elevenlabs_narration"]))
    _write_json(narration_path, narration)
    (run_path / "narration.txt").write_text(
        "\n\n".join(item.get("text", "") for item in payload.paragraphs) + "\n",
        encoding="utf-8",
    )
    (run_path / "narration_elevenlabs.txt").write_text(narration["elevenlabs_narration"] + "\n", encoding="utf-8")
    append_log(run_id, "Narration updated from Studio")
    return narration


def render_run(run_id: str, payload: RenderRequest) -> RunRecord:
    record = _read_record(run_id)
    command = [
        os.environ.get("MAV_PYTHON", sys.executable),
        str(RENDER_SCRIPT),
        "--run-id",
        run_id,
        "--fps",
        str(payload.fps),
        "--quality",
        payload.quality,
        "--workers",
        str(payload.workers),
    ]
    record.status = "rendering"
    record.error = None
    _save_record(record)
    append_log(run_id, "Queued MP4 render")
    thread = threading.Thread(
        target=_run_subprocess,
        args=(record, command, os.environ.copy()),
        kwargs={"status": "rendering"},
        daemon=True,
    )
    thread.start()
    time.sleep(0.1)
    return get_run(run_id)
