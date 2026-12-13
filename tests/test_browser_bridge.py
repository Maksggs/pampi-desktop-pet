from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import tempfile
import unittest


def load(name):
    file = Path(__file__).resolve().parents[1] / "integrations" / "chromium" / f"{name}.py"
    spec = spec_from_file_location(name, file)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


host = load("native_host")
registration = load("host_manifest")


class BrowserBridgeTests(unittest.TestCase):
    def test_exact_native_manifest_scope(self):
        manifest = registration.manifest("a" * 32, host.__file__)
        self.assertEqual(manifest["allowed_origins"], ["chrome-extension://" + "a" * 32 + "/"])
        with self.assertRaises(ValueError):
            registration.manifest("*", host.__file__)

    def test_only_plain_known_signal_reaches_receiver(self):
        events = []
        messages = [b'{"event":"activity"}', b'{"event":"blur","url":"secret"}',
                    b'{"event":"activity","event":"blur"}', b'{"event":"blur"}']
        framed = b"".join(host.HEADER.pack(len(m)) + m for m in messages)
        writer = BytesIO()
        self.assertEqual(host.run(BytesIO(framed), writer, events.append), 0)
        self.assertEqual(events, ["activity", "blur"])
        self.assertEqual(writer.getvalue().count(b'{"ok":false}'), 2)
        self.assertEqual(host.run(BytesIO(host.HEADER.pack(65)), BytesIO(), events.append), 2)

    @unittest.skipUnless(hasattr(__import__("os"), "getuid"), "Linux bridge")
    def test_endpoint_requires_private_runtime(self):
        with tempfile.TemporaryDirectory() as path:
            self.assertEqual(host.endpoint({"XDG_RUNTIME_DIR": path}).name, "pampi-work-browser.sock")
            Path(path).chmod(0o755)
            with self.assertRaises(ValueError):
                host.endpoint({"XDG_RUNTIME_DIR": path})


@unittest.skipUnless(__import__("sys").platform.startswith("linux"), "Linux bridge")
class NativeStdioToQtTests(unittest.TestCase):
    def test_subprocess_reaches_real_qt_router_with_only_signal_constants(self):
        import os
        import subprocess
        import sys
        from unittest.mock import patch

        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication

        from pampi.work_ipc import WorkPort, linux_work_endpoint
        from pampi.work_signals import Source, WorkScene

        app = QApplication.instance() or QApplication([])
        scene = WorkScene()
        scene.configure(Source.BROWSER, True, 0)
        observed = []

        def receive(source, body):
            pose = scene.signal(source, body, len(observed) * 200)
            observed.append((body, scene.router.current, pose.clip))

        messages = [b'{"event":"activity"}', b'{"event":"activity","query":"fake fixture"}',
                    b'{"event":"blur"}']
        framed = b"".join(host.HEADER.pack(len(m)) + m for m in messages)
        with tempfile.TemporaryDirectory() as runtime, patch.dict(os.environ, {"XDG_RUNTIME_DIR": runtime}):
            port = WorkPort(Source.BROWSER, linux_work_endpoint(Source.BROWSER, runtime), receive)
            try:
                result = subprocess.run([sys.executable, host.__file__], input=framed,
                                        capture_output=True, timeout=3, check=True)
                for _ in range(25):
                    app.processEvents()
                    if len(observed) == 2:
                        break
                    QTest.qWait(8)
            finally:
                port.close()
        self.assertEqual(result.stdout.count(b'{"ok":true}'), 2)
        self.assertEqual(result.stdout.count(b'{"ok":false}'), 1)
        self.assertEqual(observed, [(b'{"event":"activity"}', Source.BROWSER, "browser_input"),
                                    (b'{"event":"blur"}', None, "browser_blur")])

    def test_native_host_drives_ear_in_normal_window_after_opt_in(self):
        import os
        import subprocess
        import sys
        from unittest.mock import patch

        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication

        from pampi.animation import SpriteBank
        from pampi.controller import Controller
        from pampi.platforms import window_mode
        from pampi.work_signals import Source

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as runtime, patch.dict(os.environ, {"XDG_RUNTIME_DIR": runtime}):
            root = Path(runtime)
            bank = SpriteBank.load()
            ctrl = Controller(app, bank, window_mode(app.platformName()), root / "settings.json")
            ticks = [20]
            ctrl.clock = type("Clock", (), {"elapsed": lambda self: ticks[0]})()

            def native_signal(body):
                data = host.HEADER.pack(len(body)) + body
                return subprocess.run([sys.executable, host.__file__], input=data, capture_output=True,
                                      timeout=3, check=True).stdout

            def key(clip, frame):
                return bank.clips[clip][frame].cacheKey()

            try:
                self.assertFalse(ctrl.work_ports)
                self.assertTrue(ctrl.set_work_source(Source.BROWSER, True))
                ctrl.set_work_quiet(False)
                self.assertIn(b'{"ok":true}', native_signal(b'{"event":"activity"}'))
                for _ in range(50):
                    if ctrl.work.router.current is Source.BROWSER:
                        break
                    QTest.qWait(8)
                self.assertIs(ctrl.work.router.current, Source.BROWSER)
                ticks[0] = 220
                ctrl.render()
                self.assertEqual(ctrl.frame_key[0], key("browser_input", 2))
                self.assertIn(b'{"ok":false}', native_signal(b'{"event":"blur","query":"fake fixture"}'))
                ticks[0] = 420
                ctrl.render()
                self.assertEqual(ctrl.frame_key[0], key("browser_input", 3))
                self.assertIn(b'{"ok":true}', native_signal(b'{"event":"blur"}'))
                for _ in range(50):
                    if ctrl.work.router.current is None:
                        break
                    QTest.qWait(8)
                self.assertIsNone(ctrl.work.router.current)
                self.assertEqual(ctrl.frame_key[0], key("browser_blur", 0))
                ticks[0] = 750
                ctrl.render()
                self.assertEqual(ctrl.frame_key[0], key("idle", 3))
            finally:
                ctrl._shutdown()
                ctrl.window.close()
                ctrl.control.close()
