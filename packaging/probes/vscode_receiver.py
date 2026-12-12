"""Private fixture receiver for the installed VS Code extension-host test."""
import os

from PySide6.QtCore import QElapsedTimer
from PySide6.QtWidgets import QApplication

from pampi.work_ipc import WorkPort, linux_work_endpoint
from pampi.work_signals import Source, WorkScene, decode_signal


def main():
    app = QApplication([])
    clock = QElapsedTimer()
    clock.start()
    scene = WorkScene()
    scene.configure(Source.EDITOR, True, 0)
    endpoint = linux_work_endpoint(Source.EDITOR, os.environ["XDG_RUNTIME_DIR"])

    def receive(source, body):
        cam = scene.signal(source, body, clock.elapsed())
        signal = decode_signal(body)
        if body != ('{"event":"%s"}' % signal.value).encode("ascii"):
            print("unexpected fixture payload", flush=True)
            return
        print(signal.value, scene.router.current is Source.EDITOR, cam.clip, flush=True)

    port = WorkPort(Source.EDITOR, endpoint, receive)
    try:
        print("ready", flush=True)
        return app.exec()
    finally:
        port.close()


if __name__ == "__main__":
    raise SystemExit(main())
