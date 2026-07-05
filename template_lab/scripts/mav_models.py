from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from mav_schema import LAB_ROOT, MODEL_CONFIG


def load_env() -> None:
    for path in (LAB_ROOT / ".env", LAB_ROOT.parent / ".env"):
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def configured_models() -> dict[str, Any]:
    return MODEL_CONFIG


def anthropic_available() -> bool:
    load_env()
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def call_anthropic_json(
    *,
    task: str,
    system: str,
    user: str,
    max_tokens: int = 6000,
    output_schema: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Call Anthropic for one structured JSON object.

    The lab uses Anthropic's structured output payload instead of relying on
    prompt-only "return JSON" instructions. This keeps the expensive call
    responsible for the actual schema shape and avoids local creative repair.
    """
    if not anthropic_available():
        return None
    model = os.getenv(f"MAV_{task.upper()}_MODEL", MODEL_CONFIG[task]["model"])
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    if output_schema is not None:
        payload["output_config"] = {
            "format": {
                "type": "json_schema",
                "schema": output_schema,
            }
        }
    request = urllib.request.Request(
        os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Anthropic {task} call failed with HTTP {exc.code}: {detail}") from exc

    stop_reason = data.get("stop_reason")
    if stop_reason in {"max_tokens", "refusal"}:
        raise RuntimeError(f"Anthropic {task} call stopped with {stop_reason}; refusing to use incomplete/non-schema output")

    text = "\n".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text").strip()
    if not text:
        raise RuntimeError(f"Anthropic {task} call returned no text")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if output_schema is not None:
            raise RuntimeError(f"Anthropic {task} structured output was not valid JSON; stop_reason={stop_reason}") from None
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))
