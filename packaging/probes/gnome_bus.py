"""Reproduce the fixture GJS process -> real Qt D-Bus -> Pampi preview path."""
import os
from pathlib import Path
import subprocess

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.game_preview import Preview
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
        print("GJS fixture to Qt: switch, source disappearance, fallback and restart passed")
    finally:
        window.close()
        fixture.stop()


if __name__ == "__main__":
    main()
