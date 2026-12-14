"""Cross-test XTEST input through the private Weston compositor into Qt Wayland."""
import json
import os
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.platforms import window_mode
from pampi.ui_qt import PetWindow
from x11_input import Fixture, PrivateMouse, check


def locate(shot, sprite, background):
    """Match the sprite silhouette in Xvfb without assuming Wayland coordinates."""
    shot = shot.convertToFormat(QImage.Format.Format_ARGB32)
    sprite = sprite.convertToFormat(QImage.Format.Format_ARGB32)
    values = shot.bits().cast("I")
    sw, sh = sprite.width(), sprite.height()
    dw, dh = shot.width(), shot.height()
    # Ignore the surrounding desktop decoration and use the largest
    # non-green component inside the green fixture (the cursor is smaller).
    green = [index for index, value in enumerate(values) if value == background]
    check(bool(green), "green fixture not found in private output")
    min_x, max_x = min(i % dw for i in green), max(i % dw for i in green)
    min_y, max_y = green[0] // dw, green[-1] // dw
    remaining = {y * dw + x for y in range(min_y + 2, max_y - 1)
                 for x in range(min_x + 2, max_x - 1)
                 if values[y * dw + x] != background}
    largest = []
    while remaining:
        component = [remaining.pop()]
        for pos in component:
            for neighbor in (pos - 1, pos + 1, pos - dw, pos + dw):
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    component.append(neighbor)
        if len(component) > len(largest):
            largest = component
    check(len(largest) > 1_000, "Pampi silhouette not found over fixture")
    opaque = [(x, y) for y in range(sh) for x in range(sw) if sprite.pixel(x, y) >> 24 >= 24]
    approx_x = min(i % dw for i in largest) - min(x for x, _ in opaque)
    approx_y = min(i // dw for i in largest) - min(y for _, y in opaque)
    samples = [(x, y, sprite.pixel(x, y) >> 24 >= 24)
               for y in range(4, sh - 4, 4) for x in range(4, sw - 4, 4)]
    scores = []
    for y in range(approx_y - 4, approx_y + 5):
        for x in range(approx_x - 4, approx_x + 5):
            if (0 <= x <= dw - sw and 0 <= y <= dh - sh
                    and values[(y + 5) * dw + x + 5] == background):
                score = sum(visible == (values[(y + sy) * dw + x + sx] != background)
                            for sx, sy, visible in samples)
                scores.append((score, x, y))
    scores.sort(reverse=True)
    check(len(scores) >= 2 and scores[0][0] > scores[1][0]
          and scores[0][0] * 100 >= 97 * len(samples), "could not match a unique compositor position")
    return QPoint(*scores[0][1:])


def run(directory):
    check(os.environ.get("WAYLAND_DISPLAY") == "pampi-private-wayland"
          and Path(os.environ["XDG_RUNTIME_DIR"]).parent == directory
          and (directory / "runtime" / "pampi-private-wayland").is_socket(),
          "probe needs its own nested compositor socket")
    pointer = PrivateMouse()
    target = pet = None
    try:
        app = QApplication([])
        qpa = app.platformName()
        check(qpa == "wayland", "probe requires Qt Wayland, not XWayland")
        bank = SpriteBank.load()
        target = Fixture()
        target.setStyleSheet("background: #16a34a;")
        target.showMaximized()
        QTest.qWait(450)
        pet = PetWindow(bank.reference, window_mode(qpa, silhouette=True))
        observed = []
        pet.clicked.connect(observed.append)
        pet.show()
        QTest.qWait(450)
        check(target.isVisible() and pet.isVisible() and pet.devicePixelRatioF() == 1,
              "fixture windows were not exposed at scale 1")
        image_path = directory / "private-output.png"
        subprocess.run([sys.executable, __file__, "--capture", str(image_path)],
                       check=True, timeout=5, env={**os.environ, "QT_QPA_PLATFORM": "xcb"})
        shot = QImage(str(image_path))
        offset = locate(shot, pet.sprite, 0xFF16A34A)
        outside = QPoint(5, 5)
        inside = next(QPoint(x, y) for y in range(50, 95) for x in range(45, 98)
                      if pet.area_at(x, y) == "head")
        check(not pet.input_mask.contains(outside) and pet.input_mask.contains(inside),
              "unexpected private input mask")
        pointer.click(offset + outside, 1)
        check(target.clicks == 1 and not observed, "clear pixel did not reach underlying Wayland window")
        # A click-through may raise the fixture. The second probe is only
        # valid while Pampi is above it; map it again if the shell raised it.
        pet.hide()
        QTest.qWait(100)
        pet.show()
        QTest.qWait(350)
        subprocess.run([sys.executable, __file__, "--capture", str(image_path)],
                       check=True, timeout=5, env={**os.environ, "QT_QPA_PLATFORM": "xcb"})
        offset = locate(QImage(str(image_path)), pet.sprite, 0xFF16A34A)
        pointer.click(offset + inside, 1)
        check(target.clicks == 1 and observed == ["head"], "opaque pixel did not reach Pampi")
        print(json.dumps({"qpa": qpa, "private_weston": True, "outside": "fixture",
                          "inside": "pampi", "scale": 1}))
    finally:
        if pet is not None:
            pet.close()
        if target is not None:
            target.close()
        pointer.close()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--capture":
        pointer = PrivateMouse()
        pointer.close()
        app = QApplication([])
        check(app.platformName() == "xcb", "capture requires the private Xvfb")
        check(app.primaryScreen().grabWindow(0).save(sys.argv[2]), "capture failed")
    else:
        run(Path(sys.argv[1]).resolve())
