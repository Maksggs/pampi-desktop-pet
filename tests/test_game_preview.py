import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.game_preview import Preview
from pampi.motion import Phase


class PreviewTests(unittest.TestCase):
    def test_scene_click_commands_walk_and_note_click_does_not(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load().reference)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        stage = window.stage
        pid = stage.game.note(0)
        self.assertIsNotNone(pid)
        stage.now = type("Clock", (), {"elapsed": lambda self: 500})()
        stage.fresh()
        note, = stage.pose.items
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton,
                         pos=stage.hit_box(note.x, note.kind).center())
        self.assertEqual(stage.status, "Записка: ты сегодня молодец.")
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=QPoint(370, 130))
        self.assertIs(stage.pose.motion.phase, Phase.RISING)
        self.assertFalse(window.grab().isNull())
