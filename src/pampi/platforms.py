"""Resolve window features conservatively; a QPA name is not a test result."""
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowMode:
    overlay: bool
    label: str
    silhouette: bool = False

    @property
    def transparent(self) -> bool:
        return self.overlay or self.silhouette


def window_mode(qpa: str, *, probe: bool = False, silhouette: bool = False) -> WindowMode:
    if silhouette and qpa.lower() in {"wayland", "wayland-egl"}:
        return WindowMode(False, f"Opt-in Wayland silhouette ({qpa})", silhouette=True)
    if probe and qpa.lower() in {"xcb", "windows", "cocoa"}:
        return WindowMode(True, f"Opt-in overlay probe ({qpa})")
    return WindowMode(False, f"Compact fallback ({qpa})")
