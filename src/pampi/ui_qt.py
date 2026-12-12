"""Sprite window, with a conservative compact fallback."""
from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QRegion
from PySide6.QtWidgets import QWidget

from .platforms import WindowMode


def input_region(img: QImage, threshold: int = 24) -> QRegion:
    """Combine contiguous visible pixels in each row into widget-space runs."""
    region = QRegion()
    for y in range(img.height()):
        start = None
        for x in range(img.width() + 1):
            visible = x != img.width() and img.pixelColor(x, y).alpha() >= threshold
            if visible and start is None:
                start = x
            elif not visible and start is not None:
                region += QRegion(QRect(start, y, x - start, 1))
                start = None
    return region


class PetWindow(QWidget):
    clicked = Signal(str)
    hover_area = Signal(str)
    show_requested = Signal()
    hide_requested = Signal()
    menu_requested = Signal(object)
    quit_requested = Signal()

    def __init__(self, base: QImage, mode: WindowMode, size: int = 192):
        super().__init__()
        self.mode = mode
        self.setWindowTitle("Pampi")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        if mode.overlay:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.WindowDoesNotAcceptFocus
                | Qt.WindowType.Tool
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFixedSize(size, size)
        self._mask_key = None
        self.set_sprite(base)

    def set_sprite(self, sprite: QImage) -> None:
        self.sprite = sprite.scaled(self.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.FastTransformation)
        if self.mode.overlay:
            key = sprite.cacheKey(), self.width()
            if key != self._mask_key:
                self.setMask(input_region(self.sprite))
                self._mask_key = key
        self.update()

    def area_at(self, x: int, y: int) -> str:
        if not self.sprite.valid(x, y) or self.sprite.pixelColor(x, y).alpha() < 24:
            return ""
        if y * 100 < self.height() * 62:
            return "head"
        if x * 100 > self.width() * 57:
            return "tail"
        return "body"

    def paintEvent(self, event):
        painter = QPainter(self)
        if not self.mode.overlay:
            painter.fillRect(self.rect(), self.palette().window())
        painter.drawImage(0, 0, self.sprite)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            area = self.area_at(int(event.position().x()), int(event.position().y()))
            if area:
                self.clicked.emit(area)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        self.hover_area.emit(self.area_at(int(event.position().x()), int(event.position().y())))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover_area.emit("")
        super().leaveEvent(event)

    def closeEvent(self, event):
        self.quit_requested.emit()
        super().closeEvent(event)

    def contextMenuEvent(self, event):
        self.menu_requested.emit(event.globalPos())
