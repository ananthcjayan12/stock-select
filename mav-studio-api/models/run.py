from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


RunStatus = Literal["created", "queued", "running", "completed", "failed", "rendering", "stopped"]


class RunCreate(BaseModel):
    template_id: str
    topic: str
    custom_angle: str = ""
    settings: dict[str, Any] = Field(default_factory=dict)
    facts: list[dict[str, str]] = Field(default_factory=list)


class RunExecuteRequest(BaseModel):
    from_step: int = Field(default=1, ge=1, le=8)
    stop_after_step: int = Field(default=8, ge=1, le=8)
    confirm_paid_api: bool = False
    force_paid_api: bool = False
    target_scene_id: str | None = None
    custom_instruction: str = ""


class NarrationUpdate(BaseModel):
    title: str | None = None
    paragraphs: list[dict[str, Any]]


class RunSettingsUpdate(BaseModel):
    settings: dict[str, Any] = Field(default_factory=dict)


class RunRecord(BaseModel):
    id: str
    template_id: str
    topic: str
    custom_angle: str = ""
    status: RunStatus = "created"
    current_step: int = 0
    created_at: datetime
    updated_at: datetime
    settings: dict[str, Any] = Field(default_factory=dict)
    facts: list[dict[str, str]] = Field(default_factory=list)
    error: str | None = None
    artifacts: dict[str, Any] = Field(default_factory=dict)


class RenderRequest(BaseModel):
    fps: int = 30
    quality: Literal["draft", "standard", "high"] = "standard"
    workers: int = 1
