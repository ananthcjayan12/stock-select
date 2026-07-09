from __future__ import annotations

import json
from pathlib import Path

from models.template import TemplateConfig


API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parent
TEMPLATES_ROOT = REPO_ROOT / "template_lab" / "templates"
TEMPLATE_ORDER = ["stocks", "history", "product_comparison", "cars", "geography", "football"]


def _config_path(template_id: str) -> Path:
    return TEMPLATES_ROOT / template_id / "config.json"


def load_template(template_id: str) -> TemplateConfig:
    path = _config_path(template_id)
    if not path.exists():
        raise FileNotFoundError(f"Unknown template: {template_id}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["preview_url"] = f"/api/template-previews/{template_id}/{payload.get('preview', 'preview.html')}"
    return TemplateConfig.model_validate(payload)


def list_templates() -> list[TemplateConfig]:
    templates: list[TemplateConfig] = []
    if not TEMPLATES_ROOT.exists():
        return []
    seen = set()
    for template_id in TEMPLATE_ORDER:
        if _config_path(template_id).exists():
            templates.append(load_template(template_id))
            seen.add(template_id)
    for path in sorted(TEMPLATES_ROOT.glob("*/config.json")):
        if path.parent.name not in seen:
            templates.append(load_template(path.parent.name))
    return templates


def template_prompt_dir(template_id: str) -> Path | None:
    prompt_dir = TEMPLATES_ROOT / template_id / "prompts"
    return prompt_dir if prompt_dir.exists() else None


def template_preview_path(template_id: str, relative_path: str) -> Path:
    base = (TEMPLATES_ROOT / template_id).resolve()
    target = (base / relative_path).resolve()
    if not str(target).startswith(str(base)):
        raise FileNotFoundError(relative_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(relative_path)
    return target
