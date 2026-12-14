"""Palette-preserving, anchored ear reactions for both window types."""
from PySide6.QtGui import QImage

WORKSPACE_FRAMES = {"workspace_ear": (3, 100), "workspace_peek": (5, 90),
                    "workspace_sleep_return": (3, 140)}
WORKSPACE_MS = {tag: count * duration for tag, (count, duration) in WORKSPACE_FRAMES.items()}


def _ear_tilt(base: QImage, *, left: int, right: int, top: int, base_y: int,
              shift: int) -> QImage:
    """A nearest-pixel shear of the tall ear only; zero motion at its root."""
    image = base.copy()
    for y in range(top, base_y):
        offset = round(shift * (base_y - y) / (base_y - top))
        if not offset:
            continue
        for x in range(left, right):
            source_x = x - offset
            pixel = base.pixel(source_x, y) if left <= source_x < right else base.pixel(left, y)
            image.setPixel(x, y, pixel)
    return image


class WorkspaceArt:
    def __init__(self):
        self._ear_images: dict[tuple[int, bool, int], QImage] = {}

    def looking_sideways(self, base: QImage, direction: int) -> QImage:
        return self._tilted(base, False, 6 if direction > 0 else -6)

    def _tilted(self, base: QImage, sleeping: bool, shift: int) -> QImage:
        key = base.cacheKey(), sleeping, shift
        if key not in self._ear_images:
            area = (104, 173, 64, 96) if sleeping else (108, 183, 10, 58)
            left, right, top, base_y = area
            self._ear_images[key] = _ear_tilt(
                base.convertToFormat(QImage.Format.Format_ARGB32),
                left=left, right=right, top=top, base_y=base_y, shift=shift)
        return self._ear_images[key]

    def image(self, tag: str, elapsed: int, base: QImage) -> QImage:
        count, duration = WORKSPACE_FRAMES[tag]
        if not 0 <= elapsed < count * duration:
            return base
        index = elapsed // duration
        if index not in ((1, 2) if tag == "workspace_peek" else (1,)):
            return base
        sleeping = tag == "workspace_sleep_return"
        return self._tilted(base, sleeping, -4 if sleeping else 6)
