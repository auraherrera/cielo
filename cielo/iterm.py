"""Install the Cielo-owned iTerm2 Dynamic Profiles file."""

import json
from pathlib import Path
from typing import Any

from . import config
from .shell import write_managed_file


def profile_file() -> Path:
    return Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json"


def ensure_iterm_profiles(journal: dict[str, Any]) -> None:
    source = config.PROJECT_ROOT / "config" / "iterm2" / "dynamic_profiles.json"
    document = json.loads(source.read_text(encoding="utf-8"))
    if document.get("_CieloManaged") is not True or not document.get("Profiles"):
        raise RuntimeError(f"Invalid Cielo iTerm2 profile configuration: {source}")
    content = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    write_managed_file(
        journal,
        "iterm2-dynamic-profiles",
        profile_file(),
        content,
        ownership_marker=b'"_CieloManaged": true',
    )
