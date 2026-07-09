from __future__ import annotations

from pydantic import BaseModel
from fastapi import APIRouter

from services.discovery_engine import discover, research


router = APIRouter()


class ResearchRequest(BaseModel):
    topic: str
    custom_angle: str = ""


@router.get("/{theme_id}")
def discover_theme_endpoint(theme_id: str, limit: int = 10) -> dict[str, object]:
    return {"theme_id": theme_id, "suggestions": discover(theme_id, limit=limit)}


@router.post("/{theme_id}/research")
def research_theme_endpoint(theme_id: str, payload: ResearchRequest) -> dict[str, object]:
    return {"theme_id": theme_id, **research(theme_id, payload.topic, payload.custom_angle)}
