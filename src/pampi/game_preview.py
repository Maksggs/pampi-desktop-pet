"""Opt-in, self-contained sandbox. The OS sees one ordinary, fixed-size window."""
from PySide6.QtCore import QElapsedTimer, QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .game import Game
from .jump import JumpPhase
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

    def fresh(self):
        self.pose = self.game.advance(self.now.elapsed())
        self.update()

    def hit_box(self, x, kind):
        dx = 14
        return QRect(round(x) - dx, self.FLOOR - (18 if kind is Kind.NOTE else 12), 2 * dx, 20)

    def paintEvent(self, event):
        painter = QPainter(self)
        colors = self.palette()
        painter.fillRect(self.rect(), colors.base())
        painter.setPen(colors.mid().color())
        painter.drawLine(18, self.FLOOR, self.width() - 18, self.FLOOR)
        pose = self.pose
        h = 0
        if pose.jump.phase is JumpPhase.AIRBORNE:
            p = pose.jump.progress
            h = round(4 * p * (1 - p) * 35)
        x = round(pose.motion.ground_x)
        painter.drawImage(x - self.SIDE // 2, self.FLOOR - self.feet - h, self.sprite)
        painter.setPen(colors.text().color())
        for item in pose.items:
            if item.status is Status.CARRIED:
                painter.drawText(x + 24, self.FLOOR - 53, "✉")
                continue
            box = self.hit_box(item.x, item.kind)
            painter.fillRect(box, colors.alternateBase())
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter,
                             "✉" if item.kind is Kind.NOTE else "●")
        painter.drawText(16, 20, self.status or
                         f"{pose.action} · кадр {1 + (pose.jump.frame if pose.jump.phase is not JumpPhase.SITTING else pose.motion.frame)}"
                         + (f" · опора {pose.motion.support}" if pose.motion.support else ""))

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        now = self.now.elapsed()
        pos = event.position().toPoint()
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
        layout.addWidget(QLabel("Щёлкни по сцене, чтобы задать цель. Графика поз пока условная."))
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
        self.stage.status = ""
        action(self.stage.now.elapsed())
        self.stage.fresh()

    def _throw(self, now):
        pose = self.stage.game.advance(now)
        self.stage.game.toy(410 if pose.motion.ground_x < 255 else 100, now)
