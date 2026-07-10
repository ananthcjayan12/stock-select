from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from models.run import NarrationUpdate, RenderRequest, RunCreate, RunExecuteRequest, RunSettingsUpdate
from services.pipeline_runner import (
    create_run,
    delete_run,
    execute_run,
    get_narration,
    get_run,
    list_runs,
    render_run,
    stop_run,
    stream_logs,
    update_narration,
    update_run_settings,
)


router = APIRouter()


@router.post("")
def create(payload: RunCreate) -> dict[str, object]:
    try:
        return {"run": create_run(payload).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("")
def all_runs() -> dict[str, object]:
    return {"runs": [run.model_dump(mode="json") for run in list_runs()]}


@router.get("/{run_id}")
def one_run(run_id: str) -> dict[str, object]:
    try:
        return {"run": get_run(run_id).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/{run_id}/settings")
def save_settings(run_id: str, payload: RunSettingsUpdate) -> dict[str, object]:
    try:
        return {"run": update_run_settings(run_id, payload.settings).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{run_id}/execute")
def execute(run_id: str, payload: RunExecuteRequest) -> dict[str, object]:
    try:
        return {"run": execute_run(run_id, payload).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{run_id}/stop")
def stop(run_id: str) -> dict[str, object]:
    try:
        return {"run": stop_run(run_id).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{run_id}")
def delete(run_id: str) -> dict[str, object]:
    try:
        return delete_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}/stream")
def stream(run_id: str, tail_bytes: int = 0) -> StreamingResponse:
    return StreamingResponse(stream_logs(run_id, tail_bytes=tail_bytes), media_type="text/event-stream")


@router.get("/{run_id}/narration")
def narration(run_id: str) -> dict[str, object]:
    try:
        return {"narration": get_narration(run_id)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/{run_id}/narration")
def save_narration(run_id: str, payload: NarrationUpdate) -> dict[str, object]:
    try:
        return {"narration": update_narration(run_id, payload)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}/scenes")
def scenes(run_id: str) -> dict[str, object]:
    try:
        return {"scenes": get_run(run_id).artifacts.get("scenes", [])}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{run_id}/scenes/{scene_id}/regenerate")
def regenerate_scene(run_id: str, scene_id: str, payload: RunExecuteRequest | None = None) -> dict[str, object]:
    request = payload or RunExecuteRequest(from_step=5, stop_after_step=8, target_scene_id=scene_id)
    request.from_step = 5
    request.stop_after_step = 8
    request.target_scene_id = scene_id
    try:
        return {"run": execute_run(run_id, request).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{run_id}/render")
def render(run_id: str, payload: RenderRequest) -> dict[str, object]:
    try:
        return {"run": render_run(run_id, payload).model_dump(mode="json")}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
