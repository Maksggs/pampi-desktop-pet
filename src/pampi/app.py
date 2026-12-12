"""Run the small native-window prototype and expose diagnostic flags."""
import argparse
from importlib.resources import files
import json
import os
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QMenu

from .platforms import window_mode
from .ui_qt import PetWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pampi desktop pet")
    parser.add_argument("--probe-overlay", action="store_true", help="Opt in to a local window experiment")
    parser.add_argument("--smoke", action="store_true", help="Render one frame and exit")
    args = parser.parse_args(argv)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Pampi")
    app.setOrganizationName("Pampi")
    qpa = app.platformName()
    mode = window_mode(qpa, probe=args.probe_overlay)
    src = QImage.fromData(files("pampi").joinpath("assets/idle.png").read_bytes())
    if src.isNull():
        print("Pampi: invalid sprite", file=sys.stderr)
        return 2
    window = PetWindow(src, mode)
    window.quit_requested.connect(app.quit)

    def menu_at(point):
        menu = QMenu(window)
        menu.addAction("Quit Pampi", app.quit)
        menu.exec(point)

    window.menu_requested.connect(menu_at)
    window.show()
    if args.smoke:
        def finish():
            img = window.grab().toImage()
            print(json.dumps({"qpa": qpa, "session": os.environ.get("XDG_SESSION_TYPE"),
                              "mode": mode.label, "sprite": [src.width(), src.height()],
                              "rendered": [img.width(), img.height()]}))
            app.exit(int(img.isNull()))
        QTimer.singleShot(100, finish)
    return app.exec()
