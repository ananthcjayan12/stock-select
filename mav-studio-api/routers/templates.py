from __future__ import annotations

from fastapi import APIRouter, HTTPException

from services.template_registry import list_templates, load_template


router = APIRouter()


@router.get("")
def all_templates() -> dict[str, object]:
    return {"templates": [template.model_dump() for template in list_templates()]}


@router.get("/{template_id}")
def one_template(template_id: str) -> dict[str, object]:
    try:
        return {"template": load_template(template_id).model_dump()}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
