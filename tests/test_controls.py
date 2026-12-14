from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.controller import Controller
from pampi.instance import Instance
from pampi.platforms import window_mode
from pampi.settings import Preferences


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_settings_validate_and_recover(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            self.assertEqual(Preferences.load(path), Preferences())
            Preferences(128, False).save(path)
            self.assertEqual(Preferences.load(path), Preferences(128, False))
            path.write_bytes(b"[]" * 3000)
            self.assertEqual(Preferences.load(path), Preferences())

    def test_duplicate_instance_requests_show(self):
        with TemporaryDirectory() as d:
            first = Instance(Path(d))
            try:
                second = Instance(Path(d))
                self.assertFalse(second.primary)
                signals = []
                first.show_requested.connect(lambda: signals.append("show"))
                self.assertTrue(second.signal_primary())
                self.app.processEvents()
                self.assertEqual(signals, ["show"])
            finally:
                first.close()

    def test_hide_and_restore_without_tray(self):
        with TemporaryDirectory() as d:
            ctrl = Controller(self.app, SpriteBank.load(), window_mode("offscreen"), Path(d) / "settings.json")
            try:
                ctrl.hide()
                self.assertFalse(ctrl.window.isVisible())
                self.assertTrue(ctrl.control.isVisible())
                ctrl.show()
                self.assertTrue(ctrl.window.isVisible())
                self.assertFalse(ctrl.control.isVisible())
            finally:
                ctrl.timer.stop()
                ctrl.window.close()
                ctrl.control.close()

    def test_game_and_workspace_scene_entry_points_are_not_offered(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from pampi.app import main

        for flag in ("--game-preview", "--workspace-preview", "--gnome-workspace-preview"):
            with self.subTest(flag=flag), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as result:
                    main([flag])
                self.assertEqual(result.exception.code, 2)
        with TemporaryDirectory() as d:
            ctrl = Controller(self.app, SpriteBank.load(), window_mode(self.app.platformName()),
                              Path(d) / "settings.json")
            try:
                labels = [action.text() for action in ctrl.build_context_menu().actions()]
                self.assertIn("Погладить", labels)
                self.assertIn("Рабочие реакции", labels)
                self.assertFalse(any("сцен" in label.lower() or "симулятор" in label.lower() for label in labels))
            finally:
                ctrl._shutdown()
                ctrl.window.close()
                ctrl.control.close()

    @unittest.skipUnless(__import__("sys").platform.startswith("linux"), "Linux work adapters")
    def test_explicit_work_menu_opens_independent_local_source_and_pauses_when_hidden(self):
        import os
        from unittest.mock import patch

        from PySide6.QtNetwork import QLocalSocket
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QMenu

        from pampi.core import Event
        from pampi.work_ipc import linux_work_endpoint
        from pampi.work_signals import Source

        with TemporaryDirectory() as d, patch.dict(os.environ, {"XDG_RUNTIME_DIR": d}):
            root = Path(d)
            ctrl = Controller(self.app, SpriteBank.load(), window_mode(self.app.platformName()),
                              root / "settings.json")
            ticks = [20]
            ctrl.clock = type("Clock", (), {"elapsed": lambda self: ticks[0]})()

            def send(source, payload=b'{"event":"activity"}\n'):
                endpoint = linux_work_endpoint(source, d)
                socket = QLocalSocket()
                socket.connectToServer(endpoint)
                self.assertTrue(socket.waitForConnected(500))
                socket.write(payload)
                socket.flush()
                QTest.qWait(20)
                socket.abort()

            try:
                menu = QMenu(ctrl.window)
                ctrl._work_actions(menu)
                editor, browser, quiet = menu.actions()
                self.assertFalse(editor.isChecked())
                self.assertFalse(browser.isChecked())
                self.assertTrue(quiet.isChecked())
                self.assertFalse(ctrl.work_ports)
                editor.trigger()
                self.assertEqual(set(ctrl.work_ports), {Source.EDITOR})
                send(Source.EDITOR)
                self.assertIsNone(ctrl.work.router.current)
                quiet.trigger()
                send(Source.EDITOR, b'{"event":"activity","text":"ignored"}\n')
                self.assertIsNone(ctrl.work.router.current)
                send(Source.EDITOR)
                self.assertIs(ctrl.work.router.current, Source.EDITOR)
                self.assertIn("VS Code", ctrl.window.accessibleDescription())
                idle_sprite = ctrl.window.sprite
                ticks[0] = 160
                ctrl.render()
                self.assertNotEqual(ctrl.window.sprite, idle_sprite)
                self.assertEqual(ctrl.frame_key[0], ctrl.bank.clips["coding"][1].cacheKey())
                send(Source.EDITOR, b'{"event":"blur"}\n')
                self.assertIsNone(ctrl.work.router.current)
                self.assertEqual(ctrl.frame_key[0], ctrl.bank.clips["coding"][1].cacheKey())
                ticks[0] = 300
                ctrl.render()
                self.assertEqual(ctrl.frame_key[0], ctrl.bank.clips["coding_stop"][0].cacheKey())
                ctrl.hide()
                self.assertIsNone(ctrl.work.router.current)
                send(Source.EDITOR)
                self.assertIsNone(ctrl.work.router.current)
                ctrl.show()
                self.assertIsNone(ctrl.work.router.current)
                browser.trigger()
                send(Source.BROWSER)
                self.assertIs(ctrl.work.router.current, Source.BROWSER)
                ctrl.dispatch(Event.SLEEP)
                ticks[0] = 1300
                ctrl.render()
                send(Source.BROWSER)
                self.assertEqual(ctrl.pet.clip, "sleep")
                browser.trigger()
                self.assertIsNone(ctrl.work.router.current)
                self.assertFalse((root / "pampi-work-browser.sock").exists())
                ctrl._shutdown()
                self.assertFalse((root / "pampi-work-vscode.sock").exists())
            finally:
                ctrl._shutdown()
                ctrl.window.close()
                ctrl.control.close()

    def test_petting_a_tapping_paw_waits_for_contact_in_the_compact_window(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from pampi.work_signals import Source

        with TemporaryDirectory() as d:
            ctrl = Controller(self.app, SpriteBank.load(), window_mode(self.app.platformName()),
                              Path(d) / "settings.json")
            ticks = [20]
            ctrl.clock = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
            try:
                ctrl.set_work_quiet(False)
                ctrl.work.configure(Source.EDITOR, True, 20)
                ctrl._work_signal(Source.EDITOR, b'{"event":"activity"}')
                ticks[0] = 170
                ctrl.render()
                head = next(QPoint(x, y) for y in range(45, 80) for x in range(45, 100)
                            if ctrl.window.area_at(x, y) == "head")
                QTest.mouseClick(ctrl.window, Qt.MouseButton.LeftButton, pos=head)
                self.assertEqual(ctrl.frame_key[0], ctrl.bank.clips["coding"][1].cacheKey())
                ticks[0] = 320
                ctrl.render()
                self.assertEqual(ctrl.frame_key[0], ctrl.bank.reference.cacheKey())
                ticks[0] = 540
                ctrl.render()
                self.assertEqual(ctrl.frame_key[0], ctrl.bank.clips["coding_pet"][2].cacheKey())
                ctrl._work_signal(Source.EDITOR, b'{"event":"blur"}')
                ticks[0] = 760
                ctrl.render()
                self.assertIsNone(ctrl.work.clip)
            finally:
                ctrl._shutdown()
                ctrl.window.close()
                ctrl.control.close()

    def test_lying_sleep_breathes_without_shifting_floor_and_is_not_woken_by_touch(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from pampi.core import Event

        with TemporaryDirectory() as d:
            ctrl = Controller(self.app, SpriteBank.load(), window_mode(self.app.platformName()),
                              Path(d) / "settings.json")
            ticks = [20]
            ctrl.clock = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
            try:
                ctrl.dispatch(Event.SLEEP)
                ticks[0] = 920
                ctrl.render()
                start = ctrl.window.sprite
                ticks[0] = 1620
                ctrl.render()
                breath = ctrl.window.sprite
                self.assertNotEqual(start, breath)

                def floor(img):
                    return max(y for y in range(img.height())
                               if any(img.pixelColor(x, y).alpha() >= 128 for x in range(img.width())))

                self.assertEqual(floor(start), floor(breath))
                height = ctrl.window.height()
                head = next(QPoint(x, y) for y in range(height * 63 // 100, height * 81 // 100)
                            for x in range(35, 100) if ctrl.window.area_at(x, y) == "head")
                QTest.mouseClick(ctrl.window, Qt.MouseButton.LeftButton, pos=head)
                self.assertEqual(ctrl.pet.clip, "rest_no_petting")
                ticks[0] += 2000
                ctrl.render()
                self.assertEqual(ctrl.pet.clip, "sleep_tucked")
                original_lock = ctrl.pet.rest_lock_until
                ctrl.on_click("head")
                self.assertEqual(ctrl.pet.rest_lock_until, original_lock)
                self.assertEqual(ctrl.pet.clip, "sleep_tucked")
                ctrl.dispatch(Event.WAKE)
                self.assertEqual(ctrl.pet.clip, "wake_short_tucked")
            finally:
                ctrl._shutdown()
                ctrl.window.close()
                ctrl.control.close()
