"""Resolve window features conservatively; a QPA name is not a test result."""
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowMode:
    overlay: bool
    label: str


def window_mode(qpa: str, *, probe: bool = False) -> WindowMode:
    if probe and qpa.lower() in {"xcb", "windows", "cocoa"}:
        return WindowMode(True, f"Opt-in overlay probe ({qpa})")
    return WindowMode(False, f"Compact fallback ({qpa})")
