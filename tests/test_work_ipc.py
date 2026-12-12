import os
import unittest
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtNetwork import QLocalSocket
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.work_ipc import WorkPort
from pampi.work_signals import Source


class LocalWorkPortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.name = f"pampi-test-{uuid4().hex}"
        self.messages = []
        self.port = WorkPort(Source.EDITOR, self.name, lambda s, b: self.messages.append((s, b)))
        self.addCleanup(self.port.close)

    def _send(self, payload):
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        self.assertTrue(socket.waitForConnected(500))
        socket.write(payload)
        socket.flush()
        for _ in range(25):
            self.app.processEvents()
            if socket.state() is QLocalSocket.LocalSocketState.UnconnectedState:
                break
            QTest.qWait(8)
        socket.abort()
        self.app.processEvents()

    def test_only_accepts_bounded_message_from_the_bound_source(self):
        self._send(b'{"event":"activity"}\n')
        self._send(b'{"event":"activity","text":"unwanted"}\n')
        self._send(b'{"event":"activity"}\n{"event":"blur"}\n')
        self._send(b' ' * 65 + b'\n')
        self.assertEqual(self.messages, [(Source.EDITOR, b'{"event":"activity"}')])

    def test_second_listener_cannot_take_over_live_endpoint(self):
        with self.assertRaises(OSError):
            WorkPort(Source.BROWSER, self.name, lambda *_: None)
        self._send(b'{"event":"blur"}\n')
        self.assertEqual(self.messages, [(Source.EDITOR, b'{"event":"blur"}')])
