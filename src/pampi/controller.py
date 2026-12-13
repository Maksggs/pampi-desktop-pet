"""Connect the baseline state machine and local controls to the Qt window."""
from dataclasses import replace
import os
from pathlib import Path
import sys

from PySide6.QtCore import QElapsedTimer, QObject, QSignalBlocker, QTimer, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMenu, QMessageBox, QPushButton, QSystemTrayIcon, QVBoxLayout

from .animation import SpriteBank
from .core import Event
from .work_signals import Source, WorkScene
from .platforms import WindowMode
from .settings import Preferences
from .ui_qt import PetWindow
from .workspace_art import WORKSPACE_MS, WorkspaceArt
from .workspaces import Decision, Follow, Workspaces


class Controller(QObject):
    def __init__(self, app: QApplication, bank: SpriteBank, mode: WindowMode, prefs: Path):
        super().__init__(app)
        self.app, self.bank, self.prefs_path = app, bank, prefs
        self.prefs = Preferences.load(prefs)
        self.preview = None
        self.desk_policy = None
        self.desk_snapshot = None
        self.desk_source = None
        self.desk_view = Decision(True, True, None)
        self.desk_reaction = None
        self.desk_art = WorkspaceArt()
        self.exiting = False
        self.app.aboutToQuit.connect(self._shutdown)
        self.clock = QElapsedTimer()
        self.clock.start()
        self.work = WorkScene()
        self.pet = self.work.pet
        self.work_ports = {}
        self.work.suspend(self.prefs.quiet, self.clock.elapsed())
        self._work_label = ""
        self.window = PetWindow(bank.reference, mode, self.prefs.size)
        self.icon = QIcon(QPixmap.fromImage(bank.reference))
        self.window.setWindowIcon(self.icon)
        self.window.clicked.connect(self.on_click)
        self.window.hold_started.connect(lambda: self.dispatch(Event.PET_HOLD_START))
        self.window.hold_ended.connect(lambda: self.dispatch(Event.PET_HOLD_END))
        self.window.hover_area.connect(self._hover)
        self.window.menu_requested.connect(self.context_menu)
        self.window.quit_requested.connect(self.quit)
        self.app.setQuitOnLastWindowClosed(False)
        self.frame_key = None
        self.shortcuts = [QShortcut(QKeySequence(key), self.window)
                          for key in ("Shift+F10", "Menu")]
        for shortcut in self.shortcuts:
            shortcut.activated.connect(lambda: self.context_menu(self.window.mapToGlobal(self.window.rect().center())))
        self.control = QDialog()
        self.control.setWindowTitle("Управление Пампи")
        self.control.setWindowIcon(self.icon)
        box = QVBoxLayout(self.control)
        box.addWidget(QLabel("Пампи сейчас скрыта."))
        show = QPushButton("Показать Пампи")
        show.clicked.connect(self.show)
        box.addWidget(show)
        quit_button = QPushButton("Закрыть приложение")
        quit_button.clicked.connect(self.quit)
        box.addWidget(quit_button)
        self.control.finished.connect(self._control_closed)
        self.tray = None
        self.tray_menu = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.icon, self)
            self.tray.setToolTip("Пампи")
            self.tray_menu = QMenu()
            self.tray_menu.addAction("Показать Пампи", self.show)
            self._game_actions(self.tray_menu)
            self._desk_actions(self.tray_menu.addMenu("Проба рабочих столов"))
            work_menu = self.tray_menu.addMenu("Рабочие реакции")
            work_menu.aboutToShow.connect(lambda: self._work_actions(work_menu))
            self.tray_menu.addAction("Закрыть Пампи", self.quit)
            self.tray.setContextMenu(self.tray_menu)
            self.tray.activated.connect(self._tray_action)
            self.tray.show()
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.render)
        self.timer.start()
        self.show()

    def _tray_action(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show()

    def _work_actions(self, menu: QMenu):
        menu.clear()
        if not sys.platform.startswith("linux"):
            menu.addAction("Локальные адаптеры пока доступны только на Linux").setEnabled(False)
            return
        for source, label in ((Source.EDITOR, "Принимать сигналы VS Code"),
                              (Source.BROWSER, "Принимать сигналы Chromium")):
            item = menu.addAction(label)
            item.setCheckable(True)
            item.setChecked(source in self.work_ports)
            item.toggled.connect(lambda on, s=source, a=item: self._toggle_work_action(a, s, on))
        quiet = menu.addAction("Тихий режим рабочих реакций")
        quiet.setCheckable(True)
        quiet.setChecked(self.prefs.quiet)
        quiet.toggled.connect(self.set_work_quiet)

    def _toggle_work_action(self, action, source: Source, enabled: bool):
        if not self.set_work_source(source, enabled):
            with QSignalBlocker(action):
                action.setChecked(source in self.work_ports)

    def _sync_work(self, now: int):
        return self.work.suspend(self.exiting or self.prefs.quiet or not self.pet.visible
                                 or self.preview is not None or not self.desk_view.interactive, now)

    def set_work_source(self, source: Source, enabled: bool) -> bool:
        if self.exiting or not sys.platform.startswith("linux"):
            return False
        if enabled and source not in self.work_ports:
            from .work_ipc import WorkPort, linux_work_endpoint

            try:
                endpoint = linux_work_endpoint(source, os.environ.get("XDG_RUNTIME_DIR", ""))
                self.work_ports[source] = WorkPort(source, endpoint, self._work_signal, parent=self)
            except (OSError, ValueError):
                QMessageBox.warning(self.window, "Пампи", "Локальный источник недоступен. "
                                    "Возможно, он уже открыт в пробном окне.")
                return False
        elif not enabled and source in self.work_ports:
            port = self.work_ports.pop(source)
            port.close()
            port.deleteLater()
        now = self.clock.elapsed()
        self.work.configure(source, enabled, now)
        self.render()
        return True

    def _work_signal(self, source: Source, payload: bytes):
        self.work.signal(source, payload, self.clock.elapsed())
        self.render()

    def set_work_quiet(self, quiet: bool):
        self.prefs = replace(self.prefs, quiet=quiet)
        self.save()
        self.render()

    def _game_actions(self, menu: QMenu):
        menu.addAction("Пробная игровая сцена", self.open_game)
        menu.addAction("Пробная сцена с черновыми анимациями", lambda: self.open_game(drafts=True))

    def _desk_actions(self, menu: QMenu):
        menu.addAction("Симулятор A / B / C", lambda: self.open_game(workspaces="simulated"))
        if sys.platform.startswith("linux"):
            menu.addAction("GNOME, если источник доступен", lambda: self.open_game(workspaces="gnome"))
            menu.aboutToShow.connect(lambda: self._desk_pin_menu(menu))

    def _desk_pin_menu(self, menu: QMenu):
        # The static preview actions stay in place. These ephemeral actions
        # only exist for an explicitly enabled compact bridge.
        for action in menu.actions()[2:]:
            menu.removeAction(action)
            action.deleteLater()
        if self.desk_policy is None:
            return
        if self.tray is None or not QSystemTrayIcon.isSystemTrayAvailable():
            menu.addAction("Для закрепления нужен системный трей").setEnabled(False)
            return
        if self.desk_policy.mode is Follow.PINNED:
            menu.addAction("Следовать за рабочим столом", self._follow_compact)
        else:
            action = menu.addAction("Закрепить Пампи здесь", self._pin_compact)
            action.setEnabled(self.desk_policy.available and self.desk_view.interactive)

    def enable_compact_workspaces(self):
        from .workspace_dbus import WorkspaceSource

        self.desk_policy = Workspaces()
        self.desk_source = WorkspaceSource(self.receive_desk_snapshot, parent=self)
        self.desk_source.query()

    def _pin_compact(self):
        if self.desk_policy is not None and self.tray is not None and QSystemTrayIcon.isSystemTrayAvailable():
            self.desk_policy.pin(self.clock.elapsed())
            self.render()

    def _follow_compact(self):
        if self.desk_policy is not None:
            self.desk_policy.follow(self.clock.elapsed())
            self.render()

    def receive_desk_snapshot(self, snapshot):
        if self.exiting or self.desk_policy is None:
            return
        now = self.clock.elapsed()
        policy, previous = self.desk_policy, self.desk_snapshot
        sleeping = self.pet.clip in ("sleep", "sleep_tucked")
        if snapshot is None:
            if previous is not None:
                policy.detach(now)
        else:
            if previous is None or previous.epoch != snapshot.epoch:
                policy.detach(now)
                policy.attach(snapshot.active, now)
            else:
                for desk in previous.workspaces - snapshot.workspaces:
                    policy.remove(desk, now)
                if snapshot.active != previous.active:
                    policy.confirmed(snapshot.active, now, sleeping=sleeping)
            if previous is None or previous.epoch != snapshot.epoch or previous.overview != snapshot.overview:
                policy.overview_changed(snapshot.overview, now)
        self.desk_snapshot = snapshot
        self.render()

    def _sync_desk_window(self, now):
        if self.desk_policy is None:
            return
        # If the tray disappears, never leave an invisible pinned window
        # that has no UI for returning to ordinary follow mode.
        if self.desk_policy.mode is Follow.PINNED and not QSystemTrayIcon.isSystemTrayAvailable():
            self.desk_policy.follow(now)
        self.desk_view = self.desk_policy.tick(
            now, sleeping=self.pet.clip in ("sleep", "sleep_tucked"), settled_body=True)
        visible = self.pet.visible and self.preview is None and self.desk_view.visible
        if not visible or self.desk_snapshot is None:
            self.desk_reaction = None
        elif self.desk_view.reaction is not None:
            self.desk_reaction = (self.desk_view.reaction, now)
        if not visible and self.window.isVisible():
            self.window.hide()
        elif visible and not self.window.isVisible() and not self.exiting:
            self.window.show()

    def open_game(self, *, drafts: bool = False, workspaces: str | None = None):
        if self.exiting:
            return
        if self.preview is not None:
            self.preview.show()
            return
        from .game_preview import Preview

        try:
            bank, atlas = self.bank, None
            if drafts:
                from .atlas import load_draft_atlas

                bank = SpriteBank.load(drafts=True)
                atlas = load_draft_atlas(bank.reference)
            preview = Preview(bank, atlas=atlas, return_to_pet=True,
                              simulate_workspaces=workspaces == "simulated",
                              gnome_workspaces=workspaces == "gnome")
        except (OSError, ValueError):
            QMessageBox.warning(self.window, "Пампи", "Не удалось открыть ресурсы пробной сцены.")
            return
        if drafts:
            preview.setWindowTitle("Пампи · пробная сцена с черновыми анимациями")
        preview.setWindowIcon(self.icon)
        self.preview = preview
        preview.closed.connect(self._game_closed)
        self.dispatch(Event.HIDE)
        self.window.hide()
        with QSignalBlocker(self.control):
            self.control.hide()
        preview.show()

    def _game_closed(self):
        preview, self.preview = self.preview, None
        if preview is None:
            return
        preview.hide()
        preview.deleteLater()
        if not self.exiting:
            self.show()

    def _shutdown(self):
        self.exiting = True
        self.timer.stop()
        if self.desk_source is not None:
            self.desk_source.close()
        self._sync_work(self.clock.elapsed())
        for port in self.work_ports.values():
            port.close()
            port.deleteLater()
        self.work_ports.clear()
        if self.preview is not None:
            self.preview.close()

    def quit(self):
        self._shutdown()
        self.app.quit()

    def _control_closed(self, result):
        # The corner-case when a hidden pet would become unrecoverable.
        if not self.window.isVisible() and self.tray is None:
            self.show()

    def dispatch(self, event: Event):
        self.work.command(event, self.clock.elapsed())
        self.render()

    def _hover(self, area: str):
        if area == "head" and self.pet.clip == "pet_me":
            self.dispatch(Event.HOVER_HEAD)

    def on_click(self, area: str):
        if area == "head":
            self.dispatch(Event.PET_HEAD)
        elif area == "tail":
            self.dispatch(Event.PET_TAIL)

    def hide(self):
        self.dispatch(Event.HIDE)
        self.window.hide()
        if self.tray is None:
            self.control.show()

    def show(self):
        if self.exiting:
            return
        if self.preview is not None:
            self.preview.show()
            return
        self.dispatch(Event.SHOW)
        with QSignalBlocker(self.control):
            self.control.hide()
        if self.desk_view.visible:
            self.window.show()

    def set_size(self, size: int):
        self.prefs = replace(self.prefs, size=size)
        self.save()
        self.window.setFixedSize(size, size)
        self.frame_key = None
        self.render()

    def save(self):
        try:
            self.prefs.save(self.prefs_path)
        except OSError:
            self.window.setToolTip("Не удалось сохранить настройки")

    def render(self):
        now = self.clock.elapsed()
        self._sync_desk_window(now)
        pose = self._sync_work(now)
        source = self.work.router.current
        label = ("Пампи: сигнал от VS Code" if source is Source.EDITOR else
                 "Пампи: сигнал от Chromium" if source is Source.BROWSER else "Пампи")
        if label != self._work_label:
            self.window.setAccessibleDescription(label)
            self._work_label = label
        if not pose.visible:
            return
        # Unfinished work artwork must not override natural blinking or pose.
        if pose.clip not in self.bank.clips:
            pose = self.pet.pose(now)
        frame = self.bank.image_for(pose.clip, pose.frame)
        asleep = pose.clip in ("sleep", "sleep_tucked")
        breath = (0, 1, 2, 1)[pose.frame] if asleep else 0
        if self.desk_reaction is not None:
            tag, started = self.desk_reaction
            age = now - started
            eligible = asleep if tag == "workspace_sleep_return" else pose.clip == "idle"
            if age >= WORKSPACE_MS[tag] or not eligible:
                self.desk_reaction = None
            else:
                frame = self.desk_art.image(tag, age, frame)
        low_head = (asleep or pose.clip in ("rest_no_petting", "settling_pet_curled")
                    or (pose.clip in ("wake_short_tucked", "stretch_tucked") and pose.frame == 0)
                    or (pose.clip == "fall_asleep" and pose.frame >= 2)
                    or (pose.clip == "settling_pet" and pose.frame != 1)
                    or (pose.clip in ("settling_pet_half", "settling_pet_closed") and pose.frame >= 2))
        key = frame.cacheKey(), self.window.width(), breath, low_head
        if key != self.frame_key:
            self.window.set_sprite(frame, vertical_inset=breath, low_head=low_head)
            self.frame_key = key

    def context_menu(self, point):
        menu = self.build_context_menu()
        try:
            menu.exec(point)
        finally:
            menu.deleteLater()

    def build_context_menu(self):
        menu = QMenu(self.window)
        menu.addAction("Погладить", lambda: self.dispatch(Event.PET_HEAD))
        menu.addAction("Попросить посмотреть на меня", lambda: self.dispatch(Event.ASK_FOR_PETS))
        menu.addAction("Спать", lambda: self.dispatch(Event.SLEEP))
        menu.addAction("Разбудить", lambda: self.dispatch(Event.WAKE))
        sizes = menu.addMenu("Размер")
        for size in (128, 192, 256):
            entry = sizes.addAction(f"{size} px", lambda checked=False, s=size: self.set_size(s))
            entry.setCheckable(True)
            entry.setChecked(size == self.prefs.size)
        menu.addSeparator()
        self._game_actions(menu)
        self._desk_actions(menu.addMenu("Проба рабочих столов"))
        self._work_actions(menu.addMenu("Рабочие реакции"))
        menu.addAction("Скрыть", self.hide)
        menu.addAction("Закрыть Пампи", self.quit)
        return menu
