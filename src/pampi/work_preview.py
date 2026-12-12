"""Opt-in test inputs, not an integration with live typing."""
import os
import sys

from PySide6.QtCore import QElapsedTimer, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLabel, QPushButton, QWidget

from .core import Event
from .work_ipc import WorkPort, linux_work_endpoint
from .work_signals import Signal, Source, WorkScene


class WorkPreview(QWidget):
    def __init__(self, bank, *, editor_events=False):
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
            if source is Source.EDITOR:
                self.editor_toggle = toggle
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
        self.editor_port = None
        if editor_events:
            if not sys.platform.startswith("linux"):
                raise RuntimeError("The live editor adapter is an experimental Linux feature")
            endpoint = linux_work_endpoint(Source.EDITOR, os.environ.get("XDG_RUNTIME_DIR", ""))
            self.editor_port = WorkPort(Source.EDITOR, endpoint, self._external, parent=self)
            grid.addWidget(QLabel("VS Code: локальный приём включён (эксперимент)."), 6, 0, 1, 3)
            self.editor_toggle.setChecked(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.render)
        self.timer.start(33)
        self.render()

    def _external(self, source, payload):
        self.scene.signal(source, payload, self.clock.elapsed())
        self.render()

    def closeEvent(self, event):
        if self.editor_port is not None:
            self.editor_port.close()
        super().closeEvent(event)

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
