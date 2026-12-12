"""Opt-in, self-contained sandbox. The OS sees one ordinary, fixed-size window."""
from PySide6.QtCore import QEvent, QElapsedTimer, QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .game import Game
from .jump import JumpPhase
from .gestures import Carry, Gesture, Press
from .props import Kind, Status


class Stage(QWidget):
    FLOOR = 162
    SIDE = 128

    def __init__(self, sprite: QImage):
        super().__init__()
        self.setFixedSize(510, 190)
        self.sprite = sprite.scaled(self.SIDE, self.SIDE)
        self.feet = max(y for y in range(self.SIDE) if any(
            self.sprite.pixelColor(x, y).alpha() >= 24 for x in range(self.SIDE)
        ))
        self.game = Game(64, 446, 130)
        self.game.set_enabled(True, 0)
        self.now = QElapsedTimer()
        self.now.start()
        self.pose = self.game.advance(0)
        self.status = ""
        self.press: Press | None = None
        self.background_press = False
        self.carry: Carry | None = None

    def fresh(self):
        now = self.now.elapsed()
        if self.press and self.press.kind is Gesture.PENDING:
            self.press.track(self.press.x, self.press.y, now)
        if self.carry:
            x, _, motion = self.carry.pose(now)
            if motion is None:
                self.game.motion.place_at_rest(x, now)
                self.carry = None
        self.pose = self.game.advance(now)
        self.update()

    def hit_box(self, x, kind):
        dx = 14
        return QRect(round(x) - dx, self.FLOOR - (18 if kind is Kind.NOTE else 12), 2 * dx, 20)

    def _anchor(self):
        if self.carry:
            return self.carry.pose(self.now.elapsed())
        y = self.FLOOR
        if self.pose.jump.phase is JumpPhase.AIRBORNE:
            p = self.pose.jump.progress
            y -= round(4 * p * (1 - p) * 35)
        return self.pose.motion.ground_x, y, None

    def _on_pet(self, pos):
        x, y, _ = self._anchor()
        sx = pos.x() - (round(x) - self.SIDE // 2)
        sy = pos.y() - (round(y) - self.feet)
        return self.sprite.valid(sx, sy) and self.sprite.pixelColor(sx, sy).alpha() >= 24

    def _cancel_press(self):
        self.press = None
        self.background_press = False
        if self.carry is not None:
            self.carry.drop(self.now.elapsed())

    def event(self, event):
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate, QEvent.Type.Hide):
            self._cancel_press()
        return super().event(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        colors = self.palette()
        painter.fillRect(self.rect(), colors.base())
        painter.setPen(colors.mid().color())
        painter.drawLine(18, self.FLOOR, self.width() - 18, self.FLOOR)
        pose = self.pose
        x, y, motion = self._anchor()
        x = round(x)
        painter.drawImage(x - self.SIDE // 2, round(y) - self.feet, self.sprite)
        painter.setPen(colors.text().color())
        for item in pose.items:
            if item.status is Status.CARRIED:
                painter.drawText(x + 24, self.FLOOR - 53, "✉")
                continue
            box = self.hit_box(item.x, item.kind)
            painter.fillRect(box, colors.alternateBase())
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter,
                             "✉" if item.kind is Kind.NOTE else "●")
        holding = self.press is not None and self.press.kind is Gesture.HOLD
        painter.drawText(16, 20, motion or ("поглаживание" if holding else "") or self.status or
                         f"{pose.action} · кадр {1 + (pose.jump.frame if pose.jump.phase is not JumpPhase.SITTING else pose.motion.frame)}"
                         + (f" · опора {pose.motion.support}" if pose.motion.support else ""))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        if self.carry:
            event.accept()
            return
        pos = event.position().toPoint()
        self.fresh()
        item_under_pointer = any(
            item.status is not Status.CARRIED and self.hit_box(item.x, item.kind).contains(pos)
            for item in self.pose.items
        )
        if self._on_pet(pos) and not item_under_pointer:
            if self.pose.action == "sitting":
                self.press = Press(pos.x(), pos.y(), self.now.elapsed())
                self.status = ""
        else:
            self.background_press = True
        event.accept()

    def _follow(self, pos, now):
        if self.press and self.press.track(pos.x(), pos.y(), now) is Gesture.DRAG:
            if self.carry is None:
                x = self.pose.motion.ground_x
                self.carry = Carry.from_press(self.press, x, self.FLOOR, 64, 446, 125)
            self.carry.follow(pos.x(), pos.y())

    def mouseMoveEvent(self, event):
        self._follow(event.position().toPoint(), self.now.elapsed())
        self.fresh()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        now = self.now.elapsed()
        pos = event.position().toPoint()
        if self.press:
            self._follow(pos, now)
            gesture = self.press.release(pos.x(), pos.y(), now)
            self.press = None
            if gesture is Gesture.DRAG and self.carry:
                self.carry.drop(now)
            elif gesture is Gesture.HOLD:
                self.status = "Пампи довольно щурится (переход в работе)."
            elif self._on_pet(pos):
                self.status = "Пампи заметила прикосновение."
            event.accept()
            self.fresh()
            return
        if not self.background_press:
            event.accept()
            return
        self.background_press = False
        pose = self.game.advance(now)
        for item in pose.items:
            if item.status is not Status.CARRIED and self.hit_box(item.x, item.kind).contains(pos):
                if self.game.click_item(item.id, now):
                    self.status = "Записка: ты сегодня молодец."
                event.accept()
                self.fresh()
                return
        self.status = ""
        self.game.walk_to(pos.x(), now)
        self.fresh()
        event.accept()


class Preview(QWidget):
    def __init__(self, reference: QImage):
        super().__init__()
        self.setWindowTitle("Пампи · пробная сцена")
        self.stage = Stage(reference)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("ЛКМ по сцене: идти. На Пампи: клик, удержание или перенос."))
        layout.addWidget(self.stage)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        for caption, action in (
            ("Прыжок", lambda now: self.stage.game.request_jump(now)),
            ("Отменить прыжок", lambda now: self.stage.game.cancel_jump(now)),
            ("Записка", lambda now: self.stage.game.note(now)),
            ("Игрушка", self._throw),
        ):
            button = QPushButton(caption)
            button.clicked.connect(lambda checked=False, a=action: self._action(a))
            buttons.addWidget(button)
        quiet = QCheckBox("Тихо")
        quiet.toggled.connect(lambda on: self._action(lambda now: self.stage.game.set_quiet(on, now)))
        buttons.addWidget(quiet)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.stage.fresh)
        self.timer.start()

    def _action(self, action):
        if self.stage.carry or self.stage.press:
            return
        self.stage.status = ""
        action(self.stage.now.elapsed())
        self.stage.fresh()

    def _throw(self, now):
        pose = self.stage.game.advance(now)
        self.stage.game.toy(410 if pose.motion.ground_x < 255 else 100, now)
