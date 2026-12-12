"""One bounded NDJSON event per connection, on current-user-only Qt IPC."""
from hashlib import sha256
from pathlib import Path
import os

from PySide6.QtCore import QLockFile, QObject, QStandardPaths, QTimer
from PySide6.QtNetwork import QLocalServer

from .work_signals import Source, decode_signal


def linux_work_endpoint(source: Source, runtime: str) -> str:
    root = Path(runtime)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("private XDG_RUNTIME_DIR is required")
    info = root.stat()
    if hasattr(os, "getuid") and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError("XDG_RUNTIME_DIR must belong to this user and be private")
    return str(root / f"pampi-work-{source.value}.sock")


class WorkPort(QObject):
    MAX_BYTES = 64
    MAX_PEERS = 4

    def __init__(self, source: Source, name: str, receiver, *, parent=None):
        super().__init__(parent)
        self.server = QLocalServer(self)
        self.server.setMaxPendingConnections(self.MAX_PEERS)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.source = source
        self.receiver = receiver
        self.peers = set()
        self.server.newConnection.connect(self._accept)
        # Qt can replace Unix socket names for UserAccessOption. Cooperating
        # instances must own the lock before invoking listen().
        runtime = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
        if not runtime or not Path(runtime).is_dir():
            raise OSError("work signal runtime directory is unavailable")
        key = sha256(name.encode("utf-8")).hexdigest()
        self.lock = QLockFile(str(Path(runtime) / f"pampi-work-{key}.lock"))
        self.lock.setStaleLockTime(0)
        if not self.lock.tryLock(0):
            raise OSError("work signal endpoint is already owned")
        if not self.server.listen(name):
            self.lock.unlock()
            raise OSError("work signal endpoint is unavailable")

    def _accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if len(self.peers) >= self.MAX_PEERS:
                socket.abort()
                socket.deleteLater()
                continue
            self.peers.add(socket)
            socket.setReadBufferSize(self.MAX_BYTES + 2)
            deadline = QTimer(socket)
            deadline.setSingleShot(True)
            deadline.timeout.connect(lambda s=socket: s.abort())
            deadline.start(1000)
            socket.disconnected.connect(lambda s=socket: self._discard(s))
            socket.readyRead.connect(lambda s=socket: self._read(s))
            self._read(socket)

    def _discard(self, socket):
        self.peers.discard(socket)
        socket.deleteLater()

    def _read(self, socket):
        if socket not in self.peers:
            return
        if socket.bytesAvailable() > self.MAX_BYTES + 1:
            socket.abort()
            return
        if not socket.canReadLine():
            return
        line = bytes(socket.readLine(self.MAX_BYTES + 2))
        if not line.endswith(b"\n") or socket.bytesAvailable():
            socket.abort()
            return
        body = line[:-1]
        try:
            decode_signal(body)
        except ValueError:
            socket.abort()
            return
        self.peers.discard(socket)
        try:
            self.receiver(self.source, body)
        finally:
            socket.disconnectFromServer()

    def close(self):
        self.server.close()
        for socket in tuple(self.peers):
            socket.abort()
        self.lock.unlock()
