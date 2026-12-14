"""Async current-session reader. Imported only in the opt-in GNOME demo."""
from PySide6.QtCore import QObject, QTimer
from PySide6.QtDBus import QDBusConnection, QDBusMessage, QDBusPendingCallWatcher

from .workspace_feed import OBJECT_PATH, SERVICE, parse_snapshot


class WorkspaceSource(QObject):
    def __init__(self, receive, *, parent=None):
        super().__init__(parent)
        self.receive = receive
        self.bus = QDBusConnection.sessionBus()
        self.pending = None
        self.closed = False
        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.query)
        self.timer.start()

    def query(self):
        if self.pending is not None or self.closed:
            return
        if not self.bus.isConnected():
            self.receive(None)
            return
        message = QDBusMessage.createMethodCall(SERVICE, OBJECT_PATH, SERVICE, "GetSnapshot")
        message.setAutoStartService(False)
        self.pending = QDBusPendingCallWatcher(self.bus.asyncCall(message, 600), self)
        self.pending.finished.connect(self._finish)

    def _finish(self, watcher):
        self.pending = None
        try:
            if self.closed:
                return
            reply = watcher.reply()
            values = reply.arguments()
            try:
                snapshot = parse_snapshot(values[0]) if reply.type() == QDBusMessage.MessageType.ReplyMessage and len(values) == 1 else None
            except (ValueError, RecursionError):
                snapshot = None
            self.receive(snapshot)
        finally:
            watcher.deleteLater()

    def close(self):
        self.closed = True
        self.timer.stop()
