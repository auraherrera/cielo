"""Small terminal-aware helpers for readable CLI status output."""

import os
import sys
from typing import TextIO

_COLORS = {"green": "32", "yellow": "33", "red": "31", "cyan": "36", "gray": "90", "bold": "1"}


def colorize(text: str, color: str, stream: TextIO | None = None) -> str:
    """Colorize text only for interactive terminals that allow ANSI colors."""
    target = stream or sys.stdout
    no_color = os.environ.get("NO_COLOR")
    if no_color or os.environ.get("TERM") == "dumb" or not getattr(target, "isatty", lambda: False)():
        return text
    code = _COLORS.get(color)
    return f"\033[{code}m{text}\033[0m" if code else text


def label(value: str) -> str:
    """Return a color-coded status label while keeping its text intact."""
    color = {
        "PRESENT": "green", "READY": "green", "SUCCESS": "green", "COMPLETE": "green",
        "INSTALL": "cyan", "CREATE": "cyan", "ACTION": "cyan", "CHECK": "yellow",
        "PRESERVE": "gray", "FAIL": "red", "ERROR": "red",
    }.get(value, "bold")
    return colorize(value, color)
