"""Reproduce the fixture GJS process -> real Qt D-Bus -> Pampi preview path."""
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.controller import Controller
from pampi.core import Event
from pampi.game_preview import Preview
from pampi.platforms import window_mode
from pampi.workspace_feed import OBJECT_PATH, SERVICE
from pampi.workspaces import Follow


def wait_for(predicate, label):
    for _ in range(120):
        if predicate():
            return
        QTest.qWait(15)
    raise RuntimeError("fixture did not reach " + label)


def change_desk(index):
    subprocess.run(["gdbus", "call", "--session", "--timeout", "2",
                    "--dest", SERVICE, "--object-path", OBJECT_PATH,
                    "--method", SERVICE + ".SetDesk", str(index)],
                   capture_output=True, check=True, timeout=3)


class Fixture:
    def __init__(self):
        self.process = None

    def start(self, epoch):
        self.stop()
        script = Path(__file__).with_name("gnome_fixture.mjs")
        self.process = subprocess.Popen(["gjs", "-m", str(script), epoch])

    def stop(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=2)
            self.process = None


def main():
    if os.environ.get("PAMPI_BUS_PROBE") != "1":
        raise RuntimeError("use gnome_bus.sh to provide a private session bus")
    app = QApplication([])
    fixture = Fixture()
    window = Preview(SpriteBank.load(), gnome_workspaces=True)
    stage = window.stage
    settings = Path(os.environ["XDG_CONFIG_HOME"]) / "compact-settings.json"
    ctrl = Controller(app, SpriteBank.load(), window_mode(app.platformName()), settings)
    ctrl.enable_compact_workspaces()
    try:
        window.show()
        wait_for(lambda: stage.game.desk == "fallback" and not window.pin_button.isEnabled(),
                 "usable no-source scene")
        fixture.start("fixture-first")
        wait_for(lambda: stage.game.desk == "fixture-first:desk-1", "first source")
        assert window.pin_button.isEnabled()
        window.pin_button.setChecked(True)
        assert stage.workspaces.mode is Follow.PINNED
        change_desk(1)
        wait_for(lambda: stage.game.desk == "fixture-first:desk-2" and not stage.workspace_view.visible,
                 "away from pinned desk")
        fixture.stop()
        wait_for(lambda: stage.game.desk == "fallback" and stage.workspace_view.visible
                 and not window.pin_button.isEnabled(), "fallback after source exits")
        assert stage.workspaces.mode is Follow.ACTIVE
        fixture.start("fixture-second")
        wait_for(lambda: stage.game.desk == "fixture-second:desk-1" and window.pin_button.isEnabled(),
                 "new source without stale pin")
        assert stage.workspace_view.visible
        assert stage.workspace_reaction is None
        wait_for(lambda: ctrl.desk_view.desk == "fixture-second:desk-1"
                 and ctrl.window.isVisible(), "compact follows read-only source")
        change_desk(1)
        wait_for(lambda: ctrl.desk_reaction is not None, "single awake reaction")
        assert ctrl.desk_reaction[0] == "workspace_ear"
        wait_for(lambda: ctrl.desk_reaction is None, "awake reaction completes")
        change_desk(0)
        wait_for(lambda: ctrl.desk_view.desk == "fixture-second:desk-1"
                 and ctrl.desk_reaction is None, "awake reaction doesn't loop")
        # No live tray on this private bus; model its availability independently
        # of the input and compositor checks so a pinned state is testable.
        with patch("pampi.controller.QSystemTrayIcon.isSystemTrayAvailable", return_value=True):
            assert ctrl.desk_policy.pin(ctrl.clock.elapsed())
            ctrl.dispatch(Event.SLEEP)
            wait_for(lambda: ctrl.pet.clip == "sleep", "compact sleeps on pinned desk")
            sleep_started = ctrl.pet.sleep_started
            change_desk(1)
            wait_for(lambda: ctrl.desk_view.desk == "fixture-second:desk-2"
                     and not ctrl.window.isVisible(), "compact hides away without resetting sleep")
            assert ctrl.pet.sleep_started == sleep_started
            change_desk(0)
            wait_for(lambda: ctrl.window.isVisible() and ctrl.desk_view.desk == "fixture-second:desk-1",
                     "compact returns to pinned desk")
            assert ctrl.pet.sleep_started == sleep_started
            assert ctrl.desk_reaction[0] == "workspace_sleep_return"
            wait_for(lambda: ctrl.desk_reaction is None, "sleep reaction completes")
            assert ctrl.pet.sleep_started == sleep_started
            ctrl.hide()
            fixture.stop()
            wait_for(lambda: ctrl.desk_snapshot is None, "compact falls back")
            assert not ctrl.window.isVisible(), "source loss reopened a manually hidden pet"
            ctrl.show()
            assert ctrl.window.isVisible(), "manual show failed after source loss"
            assert ctrl.desk_policy.mode is Follow.ACTIVE
        assert not settings.exists()
        print("GJS fixture to Qt: preview and compact follow/pin, sleep, fallback and restart passed")
    finally:
        ctrl._shutdown()
        ctrl.window.hide()
        ctrl.control.hide()
        window.close()
        fixture.stop()


if __name__ == "__main__":
    main()
