"""Offscreen compact Pampi window driven by the isolated VS Code host."""
import os
from pathlib import Path

from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.controller import Controller
from pampi.platforms import window_mode
from pampi.work_signals import Source, decode_signal


class FixtureController(Controller):
    def __init__(self, app, directory):
        self.directory = directory
        self.saw_activity = False
        self.saw_blur = False
        super().__init__(app, SpriteBank.load(), window_mode(app.platformName()),
                         directory / "pampi-fixture-settings.json")

    def _work_signal(self, source, body):
        signal = decode_signal(body)
        if body != ('{"event":"%s"}' % signal.value).encode("ascii"):
            print("unexpected fixture payload", flush=True)
            return
        self.saw_activity |= signal.value == "activity"
        if signal.value == "blur":
            self.saw_blur = True
            (self.directory / "paw-rested").unlink(missing_ok=True)
        super()._work_signal(source, body)
        print(signal.value, self.work.router.current is Source.EDITOR, self.work.clip or self.pet.clip,
              flush=True)

    def render(self):
        super().render()
        if self.exiting or not self.saw_activity:
            return
        sprite = self.window.sprite
        scale = lambda image: image.scaled(sprite.size())
        visible_paw = any(sprite == scale(self.bank.image_for("coding", i)) for i in (1, 3, 5))
        if self.work.clip == "coding" and visible_paw:
            (self.directory / "paw-raised").touch()
        if self.saw_blur and self.work.clip is None and self.pet.clip == "idle":
            if sprite == scale(self.bank.image_for("idle", 0)):
                (self.directory / "paw-rested").touch()


def main():
    directory = Path(os.environ["PAMPI_PROBE_ROOT"])
    app = QApplication([])
    controller = FixtureController(app, directory)
    controller.set_work_quiet(False)
    if not controller.set_work_source(Source.EDITOR, True):
        raise SystemExit("fixture socket could not start")
    print("ready", flush=True)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
