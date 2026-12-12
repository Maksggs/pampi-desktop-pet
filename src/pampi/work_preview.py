"""Opt-in test inputs, not an integration with live typing."""
from PySide6.QtCore import QElapsedTimer, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLabel, QPushButton, QWidget

from .core import Event
from .work_signals import Signal, Source, WorkScene


class WorkPreview(QWidget):
    def __init__(self, bank):
        super().__init__()
        self.setWindowTitle("Пампи · симулятор рабочих сигналов")
        self.scene, self.bank = WorkScene(), bank
        self.clock = QElapsedTimer()
        self.clock.start()
        self.sprite = QLabel()
        self.status = QLabel()
        self.frame_key = None
        grid = QGridLayout(self)
        grid.addWidget(QLabel("Кнопки имитируют события. Приложения и клавиши не отслеживаются."), 0, 0, 1, 3)
        grid.addWidget(self.sprite, 1, 0, 1, 3)
        grid.addWidget(self.status, 2, 0, 1, 3)
        for row, (source, name) in enumerate(((Source.BROWSER, "Браузер"), (Source.EDITOR, "VS Code")), 3):
            toggle = QCheckBox(name)
            toggle.toggled.connect(lambda on, s=source: self.set_source(s, on))
            grid.addWidget(toggle, row, 0)
            for column, (caption, signal) in enumerate((("Активность", Signal.ACTIVITY), ("Уход фокуса", Signal.BLUR)), 1):
                button = QPushButton(caption)
                button.setEnabled(False)
                toggle.toggled.connect(button.setEnabled)
                button.clicked.connect(lambda checked=False, s=source, a=signal: self.signal(s, a))
                grid.addWidget(button, row, column)
        for col, (title, event) in enumerate((("Погладить", Event.PET_HEAD), ("Спать", Event.SLEEP), ("Разбудить", Event.WAKE))):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, e=event: self.command(e))
            grid.addWidget(button, 5, col)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.render)
        self.timer.start(33)
        self.render()

    def set_source(self, source, on):
        self.scene.configure(source, on, self.clock.elapsed())
        self.render()

    def signal(self, source, signal):
        self.scene.signal(source, ('{"event":"%s"}' % signal.value).encode("ascii"), self.clock.elapsed())
        self.render()

    def command(self, event):
        self.scene.command(event, self.clock.elapsed())
        self.render()

    def render(self):
        pose = self.scene.advance(self.clock.elapsed())
        frame = self.bank.image_for(pose.clip, pose.frame)
        if frame.cacheKey() != self.frame_key:
            self.sprite.setPixmap(QPixmap.fromImage(frame).scaled(192, 192))
            self.frame_key = frame.cacheKey()
        self.status.setText(f"{pose.clip} · кадр {pose.frame + 1}")
