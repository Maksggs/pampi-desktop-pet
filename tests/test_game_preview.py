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

    def test_drag_release_then_deactivate_only_places_once(self):
        from PySide6.QtCore import QEvent

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load().reference)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        start = next(QPoint(x, y) for y in range(75, 135) for x in range(100, 145)
                     if stage._on_pet(QPoint(x, y)))
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=start)
        ticks[0] = 60
        end = start + QPoint(40, -20)
        QTest.mouseMove(stage, end)
        self.assertIsNotNone(stage.carry)
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=end)
        self.assertIsNone(stage.press)
        self.assertEqual(stage.carry.released, 60)
        ticks[0] = 80
        app.sendEvent(stage, QEvent(QEvent.Type.WindowDeactivate))
        self.assertEqual(stage.carry.released, 60)
        ticks[0] = 510
        stage.fresh()
        self.assertIsNone(stage.carry)
        self.assertEqual(stage.pose.motion.ground_x, 170)
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)

    def test_deactivation_cancels_pending_click_without_walk(self):
        from PySide6.QtCore import QEvent

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load().reference)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        stage = window.stage
        pos = QPoint(370, 130)
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=pos)
        app.sendEvent(stage, QEvent(QEvent.Type.WindowDeactivate))
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=pos)
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)
