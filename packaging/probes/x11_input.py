"""Use XTEST clicks only on the short-lived Xvfb started by x11_input.sh."""
import ctypes as c
import json
import os
from pathlib import Path
import re

from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from pampi.animation import SpriteBank
from pampi.platforms import window_mode
from pampi.ui_qt import PetWindow


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


class Fixture(QWidget):
    def __init__(self):
        super().__init__()
        self.clicks = 0

    def mouseReleaseEvent(self, event):
        self.clicks += 1
        event.accept()


class PrivateMouse:
    def __init__(self):
        display = os.environ.get("DISPLAY", "")
        auth = Path(os.environ.get("XAUTHORITY", "/"))
        check(os.environ.get("PAMPI_XVFB_PROBE") == "1"
              and re.fullmatch(r":[0-9]+(?:\.0)?", display)
              and auth.is_file() and auth.name == "Xauthority"
              and auth.parent.name.startswith("xvfb-run."),
              "run via x11_input.sh on a private Xvfb")
        self.x11 = c.CDLL("libX11.so.6")
        self.xtst = c.CDLL("libXtst.so.6")
        self.x11.XOpenDisplay.argtypes = [c.c_char_p]
        self.x11.XOpenDisplay.restype = c.c_void_p
        self.x11.XCloseDisplay.argtypes = [c.c_void_p]
        self.x11.XSync.argtypes = [c.c_void_p, c.c_int]
        self.xtst.XTestFakeMotionEvent.argtypes = [c.c_void_p, c.c_int, c.c_int, c.c_int, c.c_ulong]
        self.xtst.XTestFakeButtonEvent.argtypes = [c.c_void_p, c.c_uint, c.c_int, c.c_ulong]
        self.display = self.x11.XOpenDisplay(display.encode("ascii"))
        check(self.display, "unable to open private Xvfb")

    def click(self, point, scale):
        x, y = round(point.x() * scale), round(point.y() * scale)
        check(self.xtst.XTestFakeMotionEvent(self.display, 0, x, y, 0),
              "XTEST motion event failed")
        for down in (1, 0):
            check(self.xtst.XTestFakeButtonEvent(self.display, 1, down, 0),
                  "XTEST button event failed")
        self.x11.XSync(self.display, 0)
        QTest.qWait(70)

    def close(self):
        self.x11.XCloseDisplay(self.display)


def main():
    pointer = PrivateMouse()
    try:
        app = QApplication([])
        check(app.platformName() == "xcb", "probe needs xcb")
        bank = SpriteBank.load()
        target = Fixture()
        target.setGeometry(80, 90, 300, 290)
        target.show()
        qpa = app.platformName()
        pet = PetWindow(bank.reference, window_mode(qpa, probe=True))
        pet.move(110, 125)
        observed = []
        pet.clicked.connect(observed.append)
        pet.show()
        pet.raise_()
        QTest.qWait(100)
        empty = QPoint(5, 5)
        filled = next(QPoint(x, y) for y in range(50, 95) for x in range(45, 98)
                      if pet.area_at(x, y) == "head")
        check(pet.area_at(empty.x(), empty.y()) == "", "probe pixel was not transparent")
        check(not pet.mask().contains(empty) and pet.mask().contains(filled),
              "unexpected mask at fixture points")
        scale = pet.devicePixelRatioF()
        check(scale in (1, 1.5) and pet.screen().geometry().topLeft() == QPoint(0, 0),
              "probe expects one origin-zero Xvfb screen at scale 1 or 1.5")
        pointer.click(pet.mapToGlobal(empty), scale)
        check(target.clicks == 1 and not observed, "X11 click did not pass through transparency")
        pointer.click(pet.mapToGlobal(filled), scale)
        check(target.clicks == 1 and observed == ["head"], "opaque click did not stay on Pampi")
        pet.close()
        check(not pet.isVisible(), "overlay did not close")
        compact = PetWindow(bank.reference, window_mode(qpa))
        compact.move(110, 125)
        compact.show()
        compact.raise_()
        QTest.qWait(70)
        check(not compact.mode.overlay and compact.mask().isEmpty(), "default is not compact")
        pointer.click(compact.mapToGlobal(empty), scale)
        check(target.clicks == 1, "compact window unexpectedly passed through input")
        compact.close()
        target.close()
        check(not compact.isVisible() and not target.isVisible(), "fixture did not close")
        print(json.dumps({"qpa": qpa, "private_xvfb": True, "outside": "fixture",
                          "inside": "pampi", "compact_and_close": True, "scale": scale}))
    finally:
        pointer.close()


if __name__ == "__main__":
    main()
