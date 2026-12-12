"""Single-instance show signal over a user-only local socket."""
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class Instance(QObject):
    show_requested = Signal()

    def __init__(self, directory: Path):
        super().__init__()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = QLockFile(str(directory / "instance.lock"))
        self.lock.setStaleLockTime(0)
        self.name = "pampi-" + sha256(str(directory.resolve()).encode()).hexdigest()[:32]
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.primary = self.lock.tryLock(0)
        if self.primary:
            QLocalServer.removeServer(self.name)
            if not self.server.listen(self.name):
                self.lock.unlock()
                raise RuntimeError("Could not start Pampi's local instance control")
            self.server.newConnection.connect(self._receive)

    def signal_primary(self) -> bool:
        # Merely connecting requests Show; there is no arbitrary command protocol.
        sock = QLocalSocket()
        sock.connectToServer(self.name)
        ok = sock.waitForConnected(900)
        sock.abort()
        return ok

    def _receive(self) -> None:
        while self.server.hasPendingConnections():
            conn = self.server.nextPendingConnection()
            conn.abort()
            conn.deleteLater()
            self.show_requested.emit()

    def close(self) -> None:
        if self.primary:
            self.server.close()
            self.lock.unlock()
            self.primary = False
