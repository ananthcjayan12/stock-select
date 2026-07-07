from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mav_schema import LAB_ROOT, MODEL_CONFIG

PROMPT_MODEL_MAPPING_PATH = LAB_ROOT / "prompts" / "prompt_model_mapping.json"
DEFAULT_MODEL_MAX_TOKENS = 64000
GEMINI_TIMEOUT_MILLISECONDS = 600_000
SUPPORTED_MODEL_PROVIDERS = {"anthropic", "gemini"}


@dataclass(frozen=True)
class ResolvedModelConfig:
    task: str
    provider: str
    model: str
    max_tokens: int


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


def _prompt_model_mapping() -> dict[str, Any]:
    if not PROMPT_MODEL_MAPPING_PATH.exists():
        return {}
    payload = json.loads(PROMPT_MODEL_MAPPING_PATH.read_text(encoding="utf-8"))
    return payload.get("tasks", {})


def configured_models() -> dict[str, Any]:
    return {**MODEL_CONFIG, **_prompt_model_mapping()}


def _normalize_provider(provider: str | None) -> str:
    normalized = (provider or "").strip().lower()
    aliases = {"google": "gemini", "google-gemini": "gemini", "claude": "anthropic"}
    normalized = aliases.get(normalized, normalized)
    if normalized not in SUPPORTED_MODEL_PROVIDERS:
        raise RuntimeError(
            f"Unsupported model provider {provider!r}. "
            f"Supported providers: {', '.join(sorted(SUPPORTED_MODEL_PROVIDERS))}"
        )
    return normalized


def _provider_for_task(task: str) -> str:
    config = configured_models().get(task)
    if not config:
        raise KeyError(f"No model configured for task {task}")

    task_env = config.get("provider_env_var") or f"MAV_{task.upper()}_PROVIDER"
    provider = os.getenv(task_env) or os.getenv("MAV_MODEL_PROVIDER") or config.get("provider") or "anthropic"
    return _normalize_provider(provider)


def _model_for_task(task: str, provider: str) -> str:
    config = configured_models().get(task)
    if not config:
        raise KeyError(f"No model configured for task {task}")

    env_var = config.get("env_var") or f"MAV_{task.upper()}_MODEL"
    provider_model_env = f"MAV_{task.upper()}_{provider.upper()}_MODEL"
    env_model = os.getenv(provider_model_env) or os.getenv(env_var)
    if env_model:
        _raise_if_model_provider_mismatch(env_model, provider, provider_model_env if os.getenv(provider_model_env) else env_var)
        return env_model

    provider_models = config.get("provider_models")
    if isinstance(provider_models, dict) and provider_models.get(provider):
        return provider_models[provider]
    return config["model"]


def _raise_if_model_provider_mismatch(model: str, provider: str, source: str) -> None:
    normalized = model.strip().lower()
    if provider == "gemini" and not (normalized.startswith("gemini-") or normalized.startswith("models/gemini-")):
        raise RuntimeError(f"{source}={model!r} does not look like a Gemini model while provider is gemini")
    if provider == "anthropic" and not normalized.startswith("claude-"):
        raise RuntimeError(f"{source}={model!r} does not look like a Claude model while provider is anthropic")


def _positive_int(value: Any, label: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"{label} must be a positive integer") from exc
    if parsed <= 0:
        raise RuntimeError(f"{label} must be a positive integer")
    return parsed


def _max_tokens_for_task(task: str, provider: str, requested: int | None) -> int:
    task_env = f"MAV_{task.upper()}_MAX_TOKENS"
    provider_env = f"MAV_{provider.upper()}_MAX_TOKENS"
    env_vars = [task_env, "MAV_MODEL_MAX_TOKENS", provider_env]
    if provider == "anthropic":
        env_vars.append("MAV_ANTHROPIC_MAX_TOKENS")
    for env_var in env_vars:
        if os.getenv(env_var):
            return _positive_int(os.environ[env_var], env_var)

    config = configured_models().get(task, {})
    if config.get("max_tokens"):
        return _positive_int(config["max_tokens"], f"max_tokens for {task}")
    return max(requested or 0, DEFAULT_MODEL_MAX_TOKENS)


def model_config_for_task(task: str, *, requested_max_tokens: int | None = None) -> ResolvedModelConfig:
    provider = _provider_for_task(task)
    return ResolvedModelConfig(
        task=task,
        provider=provider,
        model=_model_for_task(task, provider),
        max_tokens=_max_tokens_for_task(task, provider, requested_max_tokens),
    )


def _api_key_for_provider(provider: str) -> str | None:
    load_env()
    if provider == "anthropic":
        return os.getenv("ANTHROPIC_API_KEY")
    if provider == "gemini":
        return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    raise RuntimeError(f"Unsupported model provider {provider!r}")


def _api_key_hint(provider: str) -> str:
    if provider == "anthropic":
        return "ANTHROPIC_API_KEY"
    if provider == "gemini":
        return "GEMINI_API_KEY or GOOGLE_API_KEY"
    return "provider API key"


def provider_available(provider: str) -> bool:
    return bool(_api_key_for_provider(_normalize_provider(provider)))


def anthropic_available() -> bool:
    return provider_available("anthropic")


def gemini_available() -> bool:
    return provider_available("gemini")


def _extract_json(text: str, task: str, provider: str, output_schema: dict[str, Any] | None) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise RuntimeError(f"{provider.title()} {task} call returned no text")

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if output_schema is not None:
            raise RuntimeError(f"{provider.title()} {task} structured output was not valid JSON") from None
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def call_model_json(
    *,
    task: str,
    system: str,
    user: str,
    max_tokens: int | None = None,
    output_schema: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Call the configured provider for one structured JSON object."""
    resolved = model_config_for_task(task, requested_max_tokens=max_tokens)
    if not provider_available(resolved.provider):
        raise RuntimeError(
            f"{resolved.provider.title()} provider selected for {task}, but {_api_key_hint(resolved.provider)} is not set"
        )
    if resolved.provider == "anthropic":
        return _call_anthropic_json(resolved, system=system, user=user, output_schema=output_schema)
    if resolved.provider == "gemini":
        return _call_gemini_json(resolved, system=system, user=user, output_schema=output_schema)
    raise RuntimeError(f"Unsupported model provider {resolved.provider!r}")


def call_model_text(
    *,
    task: str,
    system: str,
    user: str,
    max_tokens: int | None = None,
) -> str | None:
    """Call the configured provider and return raw text instead of JSON."""
    resolved = model_config_for_task(task, requested_max_tokens=max_tokens)
    if not provider_available(resolved.provider):
        raise RuntimeError(
            f"{resolved.provider.title()} provider selected for {task}, but {_api_key_hint(resolved.provider)} is not set"
        )
    if resolved.provider == "anthropic":
        return _call_anthropic_text(resolved, system=system, user=user)
    if resolved.provider == "gemini":
        return _call_gemini_text(resolved, system=system, user=user)
    raise RuntimeError(f"Unsupported model provider {resolved.provider!r}")


def call_anthropic_json(
    *,
    task: str,
    system: str,
    user: str,
    max_tokens: int | None = None,
    output_schema: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Backward-compatible wrapper for older imports."""
    if not anthropic_available():
        return None
    resolved = ResolvedModelConfig(
        task=task,
        provider="anthropic",
        model=_model_for_task(task, "anthropic"),
        max_tokens=_max_tokens_for_task(task, "anthropic", max_tokens),
    )
    return _call_anthropic_json(resolved, system=system, user=user, output_schema=output_schema)


def _call_anthropic_json(
    resolved: ResolvedModelConfig,
    *,
    system: str,
    user: str,
    output_schema: dict[str, Any] | None,
) -> dict[str, Any]:
    payload = {
        "model": resolved.model,
        "max_tokens": resolved.max_tokens,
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
        raise RuntimeError(f"Anthropic {resolved.task} call failed with HTTP {exc.code}: {detail}") from exc

    stop_reason = data.get("stop_reason")
    if stop_reason in {"max_tokens", "refusal"}:
        raise RuntimeError(
            f"Anthropic {resolved.task} call stopped with {stop_reason}; "
            "refusing to use incomplete/non-schema output"
        )

    text = "\n".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
    return _extract_json(text, resolved.task, "anthropic", output_schema)


def _call_anthropic_text(
    resolved: ResolvedModelConfig,
    *,
    system: str,
    user: str,
) -> str:
    payload = {
        "model": resolved.model,
        "max_tokens": resolved.max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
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
        raise RuntimeError(f"Anthropic {resolved.task} call failed with HTTP {exc.code}: {detail}") from exc

    stop_reason = data.get("stop_reason")
    if stop_reason in {"max_tokens", "refusal"}:
        raise RuntimeError(f"Anthropic {resolved.task} call stopped with {stop_reason}")

    return "\n".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")


def _gemini_response_text(response: Any) -> str:
    text = (getattr(response, "text", None) or "").strip()
    if text:
        return text

    parts: list[str] = []
    for candidate in getattr(response, "candidates", []) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", []) or []:
            part_text = getattr(part, "text", None)
            if part_text:
                parts.append(part_text)
    return "\n".join(parts).strip()


def _gemini_finish_reasons(response: Any) -> list[str]:
    reasons = []
    for candidate in getattr(response, "candidates", []) or []:
        reason = getattr(candidate, "finish_reason", None)
        if reason is not None:
            reasons.append(str(reason))
    return reasons


def _call_gemini_json(
    resolved: ResolvedModelConfig,
    *,
    system: str,
    user: str,
    output_schema: dict[str, Any] | None,
) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    http_options = types.HttpOptions(timeout=GEMINI_TIMEOUT_MILLISECONDS)
    config_payload: dict[str, Any] = {
        "system_instruction": system,
        "response_mime_type": "application/json",
        "max_output_tokens": resolved.max_tokens,
        "http_options": http_options,
    }
    if output_schema is not None:
        config_payload["response_json_schema"] = output_schema

    client = genai.Client(api_key=_api_key_for_provider("gemini"), http_options=http_options)
    try:
        response = client.models.generate_content(
            model=resolved.model,
            contents=user,
            config=types.GenerateContentConfig(**config_payload),
        )
    except Exception as exc:
        raise RuntimeError(f"Gemini {resolved.task} call failed: {exc}") from exc

    finish_reasons = _gemini_finish_reasons(response)
    joined_reasons = ",".join(finish_reasons).upper()
    if "MAX_TOKENS" in joined_reasons:
        raise RuntimeError(
            f"Gemini {resolved.task} call stopped with max_tokens; "
            "refusing to use incomplete/non-schema output"
        )
    if any(reason in joined_reasons for reason in ("SAFETY", "RECITATION", "PROHIBITED")):
        raise RuntimeError(f"Gemini {resolved.task} call stopped with {finish_reasons}")

    return _extract_json(_gemini_response_text(response), resolved.task, "gemini", output_schema)


def _call_gemini_text(
    resolved: ResolvedModelConfig,
    *,
    system: str,
    user: str,
) -> str:
    from google import genai
    from google.genai import types

    http_options = types.HttpOptions(timeout=GEMINI_TIMEOUT_MILLISECONDS)
    config_payload: dict[str, Any] = {
        "system_instruction": system,
        "max_output_tokens": resolved.max_tokens,
        "http_options": http_options,
    }

    client = genai.Client(api_key=_api_key_for_provider("gemini"), http_options=http_options)
    try:
        response = client.models.generate_content(
            model=resolved.model,
            contents=user,
            config=types.GenerateContentConfig(**config_payload),
        )
    except Exception as exc:
        raise RuntimeError(f"Gemini {resolved.task} call failed: {exc}") from exc

    finish_reasons = _gemini_finish_reasons(response)
    joined_reasons = ",".join(finish_reasons).upper()
    if "MAX_TOKENS" in joined_reasons:
        raise RuntimeError(f"Gemini {resolved.task} call stopped with max_tokens")
    if any(reason in joined_reasons for reason in ("SAFETY", "RECITATION", "PROHIBITED")):
        raise RuntimeError(f"Gemini {resolved.task} call stopped with {finish_reasons}")

    return _gemini_response_text(response)
