from __future__ import annotations

import sys
from pathlib import Path
from typing import Any


API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from discovery import discover_theme, research_topic


def discover(theme_id: str, *, limit: int = 10) -> list[dict[str, Any]]:
    return discover_theme(theme_id, limit=limit)


def research(theme_id: str, topic: str, custom_angle: str = "") -> dict[str, Any]:
    return research_topic(theme_id, topic, custom_angle=custom_angle)
