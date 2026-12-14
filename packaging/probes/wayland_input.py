"""Cross-test XTEST input through the private Weston compositor into Qt Wayland."""
import json
import os
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QPainter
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


def capture(directory):
    image_path = directory / "private-output.png"
    subprocess.run([sys.executable, __file__, "--capture", str(image_path)],
                   check=True, timeout=5, env={**os.environ, "QT_QPA_PLATFORM": "xcb"})
    return QImage(str(image_path))


def check_repaints(directory, pet, bank):
    """Compare composited pixels before and after each pose transition."""
    frames = [image.scaled(pet.size()).convertToFormat(QImage.Format.Format_ARGB32)
              for image in (bank.reference, bank.clips["sleep_tucked"][0])]
    blank = QImage(pet.size(), QImage.Format.Format_ARGB32)
    blank.fill(0)
    # A test-only color anchors the rendered surface without querying or
    # assuming the Wayland window position. It is not part of any sprite.
    marker = QColor("#00f9ec")
    for frame in (blank, *frames):
        with QPainter(frame) as painter:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(20, 20, 8, 8, marker)

    def shown_frame(image):
        pet.set_sprite(image)
        QTest.qWait(230)
        shot = capture(directory).convertToFormat(QImage.Format.Format_ARGB32)
        width = shot.width()
        pixels = shot.constBits().cast("I")
        hits = [i for i, pixel in enumerate(pixels) if pixel == marker.rgba()]
        check(len(hits) == 64, "repaint marker did not locate one complete test surface")
        x, y = hits[0] % width - 20, hits[0] // width - 20
        check(0 <= x <= width - pet.width() and 0 <= y <= shot.height() - pet.height(),
              "repaint test surface is clipped")
        return shot.copy(x, y, pet.width(), pet.height())

    background = shown_frame(blank)
    before = shown_frame(frames[0])
    results = []
    for current, following in ((0, 1), (1, 0), (0, 1), (1, 0)):
        old, new = frames[current], frames[following]
        after = shown_frame(new)
        points = [(x, y) for y in range(pet.height()) for x in range(pet.width())
                  if old.pixel(x, y) >> 24 >= 235 and new.pixel(x, y) >> 24 == 0
                  and before.pixel(x, y) != background.pixel(x, y)]
        check(len(points) >= 10, "repaint test did not expose meaningful previous-frame pixels")
        retained = sum(after.pixel(x, y) != background.pixel(x, y) for x, y in points)
        check(retained == 0, f"{retained} previous-frame pixels survived a pose change")
        results.append(len(points))
        before = after
    return results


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
        offset = locate(capture(directory), pet.sprite, 0xFF16A34A)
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
        offset = locate(capture(directory), pet.sprite, 0xFF16A34A)
        pointer.click(offset + inside, 1)
        check(target.clicks == 1 and observed == ["head"], "opaque pixel did not reach Pampi")
        cleared = check_repaints(directory, pet, bank)
        print(json.dumps({"qpa": qpa, "private_weston": True, "outside": "fixture",
                          "inside": "pampi", "scale": 1, "cleared_by_transition": cleared}))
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
