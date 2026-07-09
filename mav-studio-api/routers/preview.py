from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from services.pipeline_runner import output_run_dir
from services.template_registry import REPO_ROOT, template_preview_path


router = APIRouter()


@router.get("/template-previews/{template_id}/{path:path}")
def template_preview(template_id: str, path: str) -> FileResponse:
    try:
        return FileResponse(template_preview_path(template_id, path))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/template-assets/{path:path}")
def template_asset(path: str) -> FileResponse:
    base = (REPO_ROOT / "template_lab" / "project").resolve()
    target = (base / path).resolve()
    if not str(target).startswith(str(base)) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Template asset not found")
    return FileResponse(target)


@router.get("/project/{path:path}")
def project_asset(path: str) -> FileResponse:
    base = (REPO_ROOT / "template_lab" / "project").resolve()
    target = (base / path).resolve()
    if not str(target).startswith(str(base)) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Project asset not found")
    return FileResponse(target)


@router.get("/preview/{run_id}/{path:path}")
def run_preview(run_id: str, path: str) -> FileResponse:
    base = output_run_dir(run_id).resolve()
    target = (base / path).resolve()
    if not str(target).startswith(str(base)) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found")
    return FileResponse(target)
