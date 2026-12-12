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
