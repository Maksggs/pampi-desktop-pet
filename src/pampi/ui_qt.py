"""Sprite window, with a conservative compact fallback."""
from PySide6.QtCore import QElapsedTimer, QEvent, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QRegion
from PySide6.QtWidgets import QWidget

from .gestures import Gesture, Press
from .platforms import WindowMode


def input_region(img: QImage, threshold: int = 24) -> QRegion:
    """Combine contiguous visible pixels in each row into widget-space runs."""
    region = QRegion()
    if img.isNull():
        return region
    # RGBA8888 is byte-ordered on all architectures, unlike ARGB32.
    # Read the alpha channel once, without a Qt call for every pixel.
    pixels = img.convertToFormat(QImage.Format.Format_RGBA8888)
    width = pixels.width()
    stride = pixels.bytesPerLine()
    alpha = bytes(pixels.constBits())[3::4]
    for y in range(pixels.height()):
        row = alpha[y * (stride // 4):y * (stride // 4) + width]
        start = None
        for x in range(width + 1):
            visible = x != width and row[x] >= threshold
            if visible and start is None:
                start = x
            elif not visible and start is not None:
                region += QRegion(QRect(start, y, x - start, 1))
                start = None
    return region


class PetWindow(QWidget):
    clicked = Signal(str)
    hover_area = Signal(str)
    hold_started = Signal()
    hold_ended = Signal()
    show_requested = Signal()
    hide_requested = Signal()
    menu_requested = Signal(object)
    quit_requested = Signal()

    def __init__(self, base: QImage, mode: WindowMode, size: int = 192):
        super().__init__()
        self.mode = mode
        self._pressed: Press | None = None
        self._press_area = ""
        self._holding = False
        self._mouse_clock = QElapsedTimer()
        self._mouse_clock.start()
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._hold_timer.timeout.connect(self._hold_timeout)
        self.setWindowTitle("Pampi")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        if mode.overlay:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.WindowDoesNotAcceptFocus
                | Qt.WindowType.Tool
            )
        elif mode.silhouette:
            # Stay a normal compositor-managed top-level. No fake global
            # coordinates or always-on-top promise on Wayland.
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        if mode.transparent:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFixedSize(size, size)
        self._mask_key = None
        self.input_mask = QRegion()
        self.set_sprite(base)

    def set_sprite(self, sprite: QImage, *, vertical_inset: int = 0, low_head: bool = False) -> None:
        inset = min(max(vertical_inset, 0), self.height() - 1)
        self.low_head = low_head
        self.sprite = sprite.scaled(self.width(), self.height() - inset, Qt.AspectRatioMode.IgnoreAspectRatio,
                                    Qt.TransformationMode.FastTransformation)
        if inset:
            canvas = QImage(self.size(), QImage.Format.Format_ARGB32)
            canvas.fill(Qt.GlobalColor.transparent)
            with QPainter(canvas) as painter:
                painter.drawImage(0, inset, self.sprite)
            self.sprite = canvas
        if self.mode.transparent:
            key = sprite.cacheKey(), self.width(), inset
            if key != self._mask_key:
                self.input_mask = input_region(self.sprite)
                if self.mode.silhouette:
                    self._apply_wayland_input_mask()
                else:
                    self.setMask(self.input_mask)
                self._mask_key = key
        self.update()

    def _apply_wayland_input_mask(self):
        # QWidget.setMask also clips its paint region. On Wayland, set the
        # region on the underlying surface instead so transparent pixels can
        # clear the old frame while the compositor still routes input.
        surface = self.windowHandle()
        if surface is not None:
            surface.setMask(self.input_mask)

    def showEvent(self, event):
        super().showEvent(event)
        if self.mode.silhouette:
            self._apply_wayland_input_mask()

    def area_at(self, x: int, y: int) -> str:
        if not self.sprite.valid(x, y) or self.sprite.pixelColor(x, y).alpha() < 24:
            return ""
        if self.low_head:
            if x * 100 <= self.width() * 60 and y * 100 < self.height() * 82:
                return "head"
        elif y * 100 < self.height() * 62:
            return "head"
        if x * 100 > self.width() * 57:
            return "tail"
        return "body"

    def paintEvent(self, event):
        with QPainter(self) as painter:
            self.paint_frame(painter)

    def paint_frame(self, painter):
        if self.mode.transparent:
            # Replace alpha as well as color, including fully transparent pixels
            # that used to belong to the previous animation frame.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        else:
            painter.fillRect(self.rect(), self.palette().window())
        painter.drawImage(0, 0, self.sprite)

    def _cancel_press(self):
        self._hold_timer.stop()
        self._pressed = None
        self._press_area = ""
        if self._holding:
            self._holding = False
            self.hold_ended.emit()

    def _start_hold(self):
        if not self._holding:
            self._holding = True
            self.hold_started.emit()

    def _hold_timeout(self):
        press = self._pressed
        if press is None or self._press_area != "head":
            return
        now = self._mouse_clock.elapsed()
        if press.track(press.x, press.y, now) is Gesture.HOLD:
            self._start_hold()
        elif press.kind is Gesture.PENDING:
            self._hold_timer.start(max(1, press.started + Press.HOLD_MS - now))

    def event(self, event):
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate, QEvent.Type.Hide):
            self._cancel_press()
        return super().event(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            x, y = event.position().x(), event.position().y()
            area = self.area_at(int(x), int(y))
            if area in ("head", "tail") or (area == "body" and self.mode.silhouette):
                self._cancel_press()
                self._pressed = Press(x, y, self._mouse_clock.elapsed())
                self._press_area = area
                if area == "head":
                    self._hold_timer.start(Press.HOLD_MS)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._pressed is not None:
            x, y = event.position().x(), event.position().y()
            area = self._press_area
            if area == "body":
                self._cancel_press()
                event.accept()
                return
            press = self._pressed
            same_zone = self.area_at(int(x), int(y)) == area
            near_press = press.near(x, y)
            gesture = press.release(x, y, self._mouse_clock.elapsed())
            if gesture is Gesture.HOLD and area == "head" and same_zone and near_press:
                self._start_hold()
            self._cancel_press()
            if near_press and same_zone and (gesture is Gesture.CLICK or
                                             (gesture is Gesture.HOLD and area == "tail")):
                self.clicked.emit(area)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _start_system_move(self) -> bool:
        window = self.windowHandle()
        return window is not None and window.startSystemMove()

    def mouseMoveEvent(self, event):
        x, y = event.position().x(), event.position().y()
        area = self.area_at(int(x), int(y))
        if self._pressed is not None and self._press_area == "body":
            if not (event.buttons() & Qt.MouseButton.LeftButton):
                self._cancel_press()
            elif not self._pressed.near(x, y):
                # Wayland gets a genuine user gesture, not a cursor warp or a
                # guessed global position. Don't retry a rejected request.
                self._cancel_press()
                self._start_system_move()
            event.accept()
            return
        if self._pressed is not None:
            if not self._pressed.near(x, y) or (not self._holding and area != self._press_area):
                self._cancel_press()
            else:
                self._hold_timeout()
        else:
            self.hover_area.emit(area)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._cancel_press()
        self.hover_area.emit("")
        super().leaveEvent(event)

    def closeEvent(self, event):
        self.quit_requested.emit()
        super().closeEvent(event)

    def contextMenuEvent(self, event):
        self._cancel_press()
        self.menu_requested.emit(event.globalPos())
