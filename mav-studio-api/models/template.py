from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DiscoveryConfig(BaseModel):
    primary: str
    bonus: list[str] = Field(default_factory=list)
    google_news_queries: list[str] = Field(default_factory=list)
    needs_custom_harvester: bool = False


class InputField(BaseModel):
    key: str
    label: str
    type: str = "text"
    source: str | None = None
    required: bool = True


class TemplateConfig(BaseModel):
    id: str
    name: str
    description: str
    icon: str
    color: str
    preview: str
    preview_url: str | None = None
    discovery: DiscoveryConfig
    input_fields: list[InputField] = Field(default_factory=list)
    uses_selector: bool = False
    uses_harvester: bool = False
    default_duration: int = 60
    default_tone: str = "documentary editorial"
    prompt_overrides: dict[str, Any] = Field(default_factory=dict)
