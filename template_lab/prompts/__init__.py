"""Centralized prompt registry for the MAV video pipeline.

Every LLM prompt used in the pipeline lives here as a plain-text file.
This module provides a single `load(name)` function that reads and returns
the prompt content, with optional variable substitution.

Usage:
    from prompts import load
    system_prompt = load("script_structure")
    user_prompt = load("script_writing", topic="AAPL", facts="...")
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

PROMPTS_DIR = Path(__file__).resolve().parent


def load(name: str, **variables: Any) -> str:
    """Load a prompt template by name and substitute variables.

    Args:
        name: Filename without extension (e.g., "script_structure").
        **variables: Key-value pairs to substitute into the template.
            Only exact `{key}` placeholders are replaced, so example JSON
            braces inside prompt files remain untouched.

    Returns:
        The prompt text with variables substituted.
    """
    path = PROMPTS_DIR / f"{name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    text = path.read_text(encoding="utf-8")
    for key, value in variables.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def list_prompts() -> list[str]:
    """List all available prompt template names."""
    return sorted(p.stem for p in PROMPTS_DIR.glob("*.txt"))


def prompt_path(name: str) -> Path:
    """Return the filesystem path for a prompt template."""
    return PROMPTS_DIR / f"{name}.txt"
