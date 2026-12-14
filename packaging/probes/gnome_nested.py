"""Receive a snapshot from the packaged extension in the private GNOME Shell."""
import json
import os
from pathlib import Path
import re
import subprocess

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from pampi.workspace_dbus import WorkspaceSource


def wait_for(predicate, capture, what):
    for _ in range(60):
        if capture and capture[-1] is not None and predicate(capture[-1]):
            return capture[-1]
        QTest.qWait(50)
    raise RuntimeError(f"GNOME probe did not observe {what}; last state {capture[-1:]}")


def main():
    auth = Path(os.environ["XAUTHORITY"])
    if not (os.environ["WAYLAND_DISPLAY"] == "pampi-nested-gnome"
            and re.fullmatch(r":[0-9]+(?:\.0)?", os.environ["DISPLAY"])
            and auth.is_file() and auth.name == "Xauthority"
            and auth.parent.name.startswith("xvfb-run.")):
        raise RuntimeError("run inside gnome_nested.sh, never on a real desktop")
    app = QApplication([])
    if app.platformName() != "wayland":
        raise RuntimeError("probe requires native Qt Wayland")
    # Keep a Wayland surface mapped so the outer window receives focus.
    window = QWidget()
    window.resize(320, 150)
    window.show()
    received = []
    source = WorkspaceSource(received.append)
    try:
        boot = wait_for(lambda value: len(value.workspaces) == 3, received, "a three-desktop snapshot")
        # This Xvfb has one X window from the nested shell; no user X server.
        windows = subprocess.check_output(
            ["xdotool", "search", "--onlyvisible", "--pid", os.environ["PAMPI_NESTED_SHELL_PID"]], text=True).split()
        if len(windows) != 1:
            raise RuntimeError("expected one outer GNOME window")
        subprocess.run(["xdotool", "windowfocus", windows[0], "key", "ctrl+alt+2"], check=True)
        changed = wait_for(lambda value: value.active != boot.active, received, "a private workspace switch")
        if changed.workspaces != boot.workspaces or changed.epoch != boot.epoch:
            raise RuntimeError("workspace identities changed across private switch")
        subprocess.run(["xdotool", "key", "ctrl+alt+o"], check=True)
        wait_for(lambda value: value.overview and value.active == changed.active, received, "overview open")
        subprocess.run(["xdotool", "windowfocus", windows[0], "key", "Escape"], check=True)
        wait_for(lambda value: not value.overview and value.active == changed.active,
                 received, "overview closed")
        print(json.dumps({"qpa": app.platformName(), "nested_shell": True,
                          "workspace_count": len(changed.workspaces), "switch": True,
                          "overview_roundtrip": True}))
    finally:
        source.close()
        window.close()


if __name__ == "__main__":
    main()
