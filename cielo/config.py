"""Project paths and the user-approved installation inventory."""

import os
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_BREWFILE = (PROJECT_ROOT / "config" / "Brewfile").read_text()
FORMULAE = re.findall(r'^brew\s+"([^"]+)"', _BREWFILE, re.MULTILINE)
CASKS = re.findall(r'^cask\s+"([^"]+)"', _BREWFILE, re.MULTILINE)
PROFILE = "personal-work"
CLUSTER_NAME = "cielo"
STATE_ROOT = Path(os.environ.get(
    "CIELO_STATE_DIR",
    os.environ.get(
        "MACBOOK_SETUP_STATE_DIR",
        Path.home() / "Library" / "Application Support" / "cielo" / "runs",
    ),
))


def managed_file_targets() -> dict[str, Path]:
    home = Path.home()
    return {
        "managed-zshrc": home / ".config/cielo/zshrc",
        "zshrc-loader": home / ".zshrc",
        "iterm2-dynamic-profiles": home / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json",
        "catppuccin-zsh-highlighting": home / ".config" / "cielo" / "catppuccin_macchiato-zsh-syntax-highlighting.zsh",
    }
