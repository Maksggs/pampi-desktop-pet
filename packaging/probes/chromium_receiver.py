"""Receive test-only browser constants from the real Qt socket."""
import os

from PySide6.QtCore import QElapsedTimer
from PySide6.QtWidgets import QApplication

from pampi.work_ipc import WorkPort, linux_work_endpoint
from pampi.work_signals import Source, WorkScene


def main():
    if os.environ.get("PAMPI_CHROMIUM_PROBE") != "1":
        raise RuntimeError("run in the isolated Chromium probe")
    app = QApplication([])
    clock = QElapsedTimer()
    clock.start()
    scene = WorkScene()
    scene.configure(Source.BROWSER, True, 0)
    endpoint = linux_work_endpoint(Source.BROWSER, os.environ["XDG_RUNTIME_DIR"])

    def receive(source, body):
        # Assert exact constants before logging; never print an arbitrary payload.
        expected = {b'{"event":"activity"}': "activity", b'{"event":"blur"}': "blur"}
        if body not in expected:
            print("unexpected", flush=True)
            return
        pose = scene.signal(source, body, clock.elapsed())
        print(expected[body], pose.clip, flush=True)

    port = WorkPort(Source.BROWSER, endpoint, receive)
    try:
        print("ready", flush=True)
        return app.exec()
    finally:
        port.close()


if __name__ == "__main__":
    raise SystemExit(main())
