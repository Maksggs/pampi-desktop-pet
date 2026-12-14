import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pampi.animation import SpriteBank
from pampi.game_preview import Preview
from pampi.motion import Phase


class PreviewTests(unittest.TestCase):
    def test_scene_click_commands_walk_and_note_click_does_not(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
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

    def test_clicking_carried_toy_plays_one_offer_and_places_same_item(self):
        from pampi.props import Kind, Status

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        pid = stage.game.toy(stage.pose.motion.ground_x, ticks[0])
        stage.fresh()
        original = next(item for item in stage.pose.items if item.kind is Kind.TOY)
        ground = stage._item_box(original)
        self.assertIs(original.status, Status.ON_GROUND)
        from pampi.animation import palette
        base = stage.art.bank.reference
        clip = stage.art.bank.clips["toy_pickup"]
        self.assertEqual(len({frame.cacheKey() for frame in clip}), 3)
        self.assertTrue(all(palette(frame) <= palette(base) for frame in clip))
        def floor_pixels(frame):
            lower = frame.copy(0, 162, 256, 94).convertToFormat(QImage.Format.Format_ARGB32)
            return bytes(lower.constBits())
        self.assertTrue(all(floor_pixels(frame) == floor_pixels(base) for frame in clip))
        ticks[0] = 140
        stage.fresh()
        self.assertEqual(stage._placed_frame()[0].image, clip[1])
        self.assertEqual(stage._item_box(stage.game.props.current(pid, stage.game.desk)), ground)
        ticks[0] = 240
        stage.fresh()
        contact = stage.game.props.current(pid, stage.game.desk)
        self.assertIs(contact.status, Status.CARRIED)
        self.assertEqual(stage._item_box(contact), ground)
        ticks[0] = 350
        stage.fresh()
        toy = stage.game.props.current(pid, stage.game.desk)
        self.assertIs(toy.status, Status.CARRIED)
        anchor = stage._anchor()
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=stage._item_box(toy).center())
        self.assertEqual(stage.toy_cue, (pid, stage.game.desk, 350))
        self.assertEqual(stage._anchor(), anchor)
        ticks[0] = 465
        stage.fresh()
        self.assertEqual(stage._toy_visual(465), 115)
        self.assertEqual(stage._placed_frame()[0].image, stage.art.bank.clips["toy_offer"][1])
        toy = stage.game.props.current(pid, stage.game.desk)
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=stage._item_box(toy).center())
        self.assertEqual(stage.toy_cue, (pid, stage.game.desk, 350))
        ticks[0] = 570
        stage.fresh()
        self.assertEqual(stage._placed_frame()[0].image, stage.art.bank.clips["toy_offer"][2])
        self.assertIs(stage.game.props.current(pid, stage.game.desk).status, Status.ON_GROUND)
        ticks[0] = 790
        stage.fresh()
        self.assertIsNone(stage.toy_cue)
        self.assertEqual(stage.status, "Игрушка у лапок.")
        self.assertEqual(stage._anchor(), anchor)
        self.assertFalse(window.grab().isNull())

    def test_missing_bundled_art_leaves_preview_controls_usable(self):
        from unittest.mock import patch

        app = QApplication.instance() or QApplication([])
        with patch("pampi.game_preview.load_draft_atlas", side_effect=ValueError("test damaged sheet")):
            window = Preview(SpriteBank.load(), bundled_art=True)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        self.assertTrue(window.bundled_art_unavailable)
        self.assertIsNone(window.stage.art.atlas)
        QTest.mouseClick(window.stage, Qt.MouseButton.LeftButton, pos=QPoint(370, 130))
        self.assertIs(window.stage.pose.motion.phase, Phase.RISING)
        self.assertFalse(window.grab().isNull())

    def test_drag_release_then_deactivate_only_places_once(self):
        from PySide6.QtCore import QEvent

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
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
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        stage = window.stage
        pos = QPoint(370, 130)
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=pos)
        app.sendEvent(stage, QEvent(QEvent.Type.WindowDeactivate))
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=pos)
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)

    def test_workspace_switch_finishes_jump_and_keeps_carrying_note_on_old_desk(self):
        from pampi.jump import JumpPhase

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load(), simulate_workspaces=True)
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        note = stage.game.note(ticks[0])
        ticks[0] = 90
        stage.simulate_desk("B")
        self.assertFalse(stage.workspace_view.interactive)
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=QPoint(370, 130))
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)
        ticks[0] = 340
        stage.fresh()
        self.assertEqual(stage.game.desk, "B")
        self.assertEqual(stage.pose.items, ())
        self.assertTrue(stage.game.request_jump(ticks[0]))
        ticks[0] = 560
        stage.simulate_desk("A")
        self.assertIs(stage.pose.jump.phase, JumpPhase.AIRBORNE)
        ticks[0] = 810
        stage.fresh()
        self.assertIs(stage.pose.jump.phase, JumpPhase.LANDING)
        self.assertFalse(stage.workspace_view.visible)
        ticks[0] = 940
        stage.fresh()
        self.assertTrue(stage.workspace_view.visible)
        self.assertEqual(stage.game.desk, "A")
        self.assertEqual([item.id for item in stage.pose.items], [note])

    def test_cancelled_workspace_switch_keeps_the_same_travelling_note(self):
        from pampi.props import Kind, Status

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load(), simulate_workspaces=True)
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        pid = stage.game.deliver_note(20)
        ticks[0] = 60
        stage.simulate_overview(True)
        self.assertFalse(stage.workspace_view.interactive)
        self.assertIs(stage.game.props.current(pid, "A").status, Status.CARRIED)
        ticks[0] = 90
        stage.simulate_desk("B")
        ticks[0] = 140
        stage.simulate_desk("A")
        ticks[0] = 150
        stage.simulate_overview(False)
        self.assertIs(stage.game.props.current(pid, "A").status, Status.CARRIED)
        self.assertFalse(stage.workspace_view.interactive)
        ticks[0] = 1000
        stage.fresh()
        self.assertEqual(stage.game.desk, "A")
        self.assertTrue(stage.workspace_view.interactive)
        self.assertIsNone(stage.workspace_reaction)
        ticks[0] = 1300
        stage.fresh()
        self.assertEqual([(i.id, i.status) for i in stage.pose.items if i.kind is Kind.NOTE],
                         [(pid, Status.ON_GROUND)])
        self.assertEqual(stage.game.props.visible_on("B"), ())

    def test_workspace_switch_cancels_drag_without_a_second_drop(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load(), simulate_workspaces=True)
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        start = next(QPoint(x, y) for y in range(75, 135) for x in range(100, 145)
                     if stage._on_pet(QPoint(x, y)))
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=start)
        ticks[0] = 60
        end = start + QPoint(40, -20)
        QTest.mouseMove(stage, end)
        stage.simulate_desk("B")
        self.assertIsNone(stage.press)
        self.assertEqual(stage.carry.released, 60)
        ticks[0] = 100
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=end)
        self.assertEqual(stage.carry.released, 60)
        ticks[0] = 310
        stage.fresh()
        self.assertFalse(stage.workspace_view.visible)
        ticks[0] = 510
        stage.fresh()
        self.assertTrue(stage.workspace_view.visible)
        self.assertEqual(stage.game.desk, "B")
        self.assertIsNone(stage.carry)
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)

    def test_note_right_click_and_cross_zone_release_do_not_walk(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        stage = window.stage
        pid = stage.game.note(0)
        stage.now = type("Clock", (), {"elapsed": lambda self: 500})()
        stage.fresh()
        note = stage.game.props.current(pid, stage.game.desk)
        pos = stage._item_box(note).center()
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=QPoint(370, 130))
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)
        QTest.mouseClick(stage, Qt.MouseButton.RightButton, pos=pos)
        self.assertIsNone(stage.game.props.current(pid, stage.game.desk))
        self.assertEqual(stage.status, "Пампи забрала записку.")
        self.assertIs(stage.pose.motion.phase, Phase.SITTING)

    def test_head_click_paints_a_real_frame_in_the_preview(self):
        app = QApplication.instance() or QApplication([])
        bank = SpriteBank.load()
        window = Preview(bank)
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        start = next(QPoint(x, y) for y in range(75, 135) for x in range(100, 145)
                     if stage._on_pet(QPoint(x, y)))
        before = stage.grab().toImage()
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=start)
        ticks[0] = 140
        stage.fresh()
        frame, rect = stage._placed_frame()
        self.assertIs(frame.image, bank.image_for("idle_pet_head", 1))
        self.assertNotEqual(before.copy(rect), stage.grab().toImage().copy(rect))

    def test_hunt_is_opt_in_and_leaving_scene_does_not_move_cursor(self):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QCursor, QMouseEvent
        from PySide6.QtWidgets import QCheckBox
        from pampi.jump import JumpPhase

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [10]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        option = next(btn for btn in window.findChildren(QCheckBox) if btn.text() == "Охота в сцене")
        def local_move(x, y):
            point = QPoint(x, y)
            event = QMouseEvent(QEvent.Type.MouseMove, QPointF(point),
                                QPointF(stage.mapToGlobal(point)), Qt.MouseButton.NoButton,
                                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            app.sendEvent(stage, event)

        self.assertFalse(option.isChecked())
        local_move(192, 154)
        ticks[0] = 1100
        stage.fresh()
        self.assertIs(stage.pose.jump.phase, JumpPhase.SITTING)
        option.setChecked(True)
        local_move(197, 154)
        ticks[0] = 2099
        stage.fresh()
        self.assertIs(stage.pose.jump.phase, JumpPhase.SITTING)
        ticks[0] = 2100
        stage.fresh()
        self.assertIs(stage.pose.jump.phase, JumpPhase.CROUCH)
        cursor = QCursor.pos()
        app.sendEvent(stage, QEvent(QEvent.Type.Leave))
        self.assertEqual(QCursor.pos(), cursor)
        self.assertIs(stage.pose.jump.phase, JumpPhase.WITHDRAW)

    def test_walking_head_click_requests_pause_but_moved_press_does_not(self):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [0]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        stage.game.walk_to(300, 0)
        ticks[0] = 460
        stage.fresh()
        start = next(QPoint(x, y) for y in range(70, 125) for x in range(105, 160)
                     if stage._on_head(QPoint(x, y)))
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=start)
        moved = start + QPoint(14, 0)
        event = QMouseEvent(QEvent.Type.MouseMove, QPointF(moved), QPointF(stage.mapToGlobal(moved)),
                            Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        app.sendEvent(stage, event)
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=start)
        ticks[0] = 810
        stage.fresh()
        self.assertIs(stage.pose.motion.phase, Phase.SITTING_DOWN)
        self.assertIsNone(stage.carry)
        ticks[0] = 1300
        stage.fresh()
        self.assertEqual(stage.pose.motion.ground_x, 146)
        stage.game.walk_to(300, 1300)
        ticks[0] = 1770
        stage.fresh()
        pos = next(QPoint(x, y) for y in range(70, 125) for x in range(130, 186)
                   if stage._on_head(QPoint(x, y)))
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=pos)
        ticks[0] = 2100
        stage.fresh()
        self.assertIs(stage.pose.motion.phase, Phase.STANDING_PAUSE)
        self.assertEqual(stage.pose.motion.ground_x, 162)

    def test_drag_from_walking_waits_for_support_and_lands_inside_edge_once(self):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [0]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        stage.game.walk_to(300, 0)
        ticks[0] = 450
        stage.fresh()
        start = next(QPoint(x, y) for y in range(75, 135) for x in range(108, 155)
                     if stage._on_pet(QPoint(x, y)))
        QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=start)
        end = QPoint(507, 100)
        event = QMouseEvent(QEvent.Type.MouseMove, QPointF(end), QPointF(stage.mapToGlobal(end)),
                            Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
        ticks[0] = 475
        app.sendEvent(stage, event)
        self.assertTrue(stage.game.waiting_for_lift)
        self.assertIsNone(stage.carry)
        ticks[0] = 800
        stage.fresh()
        self.assertIsNotNone(stage.carry)
        self.assertEqual(stage.carry.x, stage.game.motion.hi)
        self.assertIsNone(stage.game.motion.destination)
        QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=end)
        ticks[0] = 850
        app.sendEvent(stage, QEvent(QEvent.Type.WindowDeactivate))
        self.assertEqual(stage.carry.released, 800)
        ticks[0] = 1250
        stage.fresh()
        self.assertIsNone(stage.carry)
        self.assertEqual(stage.pose.motion.ground_x, stage.game.motion.hi - 8)

    def test_long_scene_route_selects_fast_pace_after_standing(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [10]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=QPoint(400, 130))
        self.assertIs(stage.pose.motion.phase, Phase.RISING)
        self.assertFalse(stage.pose.motion.fast)
        ticks[0] = 410
        stage.fresh()
        self.assertIs(stage.pose.motion.phase, Phase.WALKING)
        self.assertTrue(stage.pose.motion.fast)
        self.assertEqual(stage.pose.motion.support, "left")

    def test_note_handoff_keeps_clicking_pet_separate_from_opening_and_dismissing(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [100]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        pid = stage.game.note(0, carry_for=1000)
        stage.fresh()
        start = next(QPoint(x, y) for y in range(75, 135) for x in range(100, 145)
                     if stage._on_pet(QPoint(x, y)))
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=start)
        self.assertEqual(stage.status, "Пампи кладёт записку.")
        start_frame, start_box = stage._placed_frame()
        ticks[0] = 155
        stage.fresh()
        dip_frame, dip_box = stage._placed_frame()
        self.assertNotEqual(start_frame.image, dip_frame.image)
        self.assertEqual(dip_box.bottom(), start_box.bottom())
        from pampi.animation import palette
        self.assertLessEqual(len(palette(dip_frame.image)), 16)
        self.assertTrue(palette(dip_frame.image) <= palette(stage.art.bank.reference))
        ticks[0] = 210
        stage.fresh()
        item, = stage.pose.items
        self.assertEqual((item.id, item.status.name), (pid, "ON_GROUND"))
        self.assertEqual(stage.pose.note_place, (pid, 220))
        pos = stage._item_box(item).center()
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(stage.status, "Записка: ты сегодня молодец.")
        ticks[0] = 211
        QTest.mouseClick(stage, Qt.MouseButton.RightButton, pos=pos)
        self.assertEqual(stage.status, "Записка закрыта.")
        self.assertFalse(stage.pose.items)
        ticks[0] = 1300
        fresh_pid = stage.game.note(ticks[0])
        ticks[0] = 1750
        stage.fresh()
        item, = stage.pose.items
        self.assertNotEqual(fresh_pid, pid)
        QTest.mouseClick(stage, Qt.MouseButton.RightButton, pos=stage._item_box(item).center())
        self.assertEqual(stage.note_cue[0], "delivery_dismiss")
        self.assertFalse(stage.pose.items)

    def test_workspace_peek_only_at_safe_simulated_edge_and_once_for_last_desk(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load(), simulate_workspaces=True)
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        window._peek(True)
        stage.game.motion.place_at_rest(stage.game.motion.lo + 8, 20)
        stage.fresh()
        start_box = stage._placed_frame()[1]
        stage.simulate_desk("B")
        ticks[0] = 100
        stage.simulate_desk("C")
        ticks[0] = 349
        stage.fresh()
        self.assertIsNone(stage.workspace_reaction)
        self.assertFalse(stage.workspace_view.visible)
        ticks[0] = 350
        stage.fresh()
        self.assertEqual(stage.game.desk, "C")
        self.assertEqual(stage.workspace_reaction, "workspace_peek")
        self.assertLess(stage._placed_frame()[1].x(), start_box.x())
        self.assertFalse(stage.workspace_view.interactive)
        ticks[0] = 800
        stage.fresh()
        self.assertTrue(stage.workspace_view.interactive)
        self.assertEqual(stage._placed_frame()[1], start_box)
        self.assertIsNone(stage.workspace_reaction)
        stage.game.motion.place_at_rest(240, 800)
        ticks[0] = 850
        stage.simulate_desk("A")
        ticks[0] = 1100
        stage.fresh()
        self.assertEqual(stage.workspace_reaction, "workspace_ear")

    def test_workspace_peek_reveals_ear_then_head_and_never_uses_hidden_pixels(self):
        app = QApplication.instance() or QApplication([])
        for direction in (-1, 1):
            with self.subTest(direction=direction):
                window = Preview(SpriteBank.load(), simulate_workspaces=True)
                self.addCleanup(window.close)
                stage = window.stage
                ticks = [20]
                stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
                window._peek(True)
                edge = stage.game.motion.lo + 8 if direction < 0 else stage.game.motion.hi - 8
                stage.game.motion.place_at_rest(edge, ticks[0])
                stage.fresh()
                def draw_pet():
                    canvas = QImage(stage.size(), QImage.Format.Format_ARGB32)
                    canvas.fill(0)
                    frame, box = stage._placed_frame()
                    painter = QPainter(canvas)
                    stage._paint_pet(painter, frame, box, ticks[0])
                    painter.end()
                    return canvas, box
                seated, base = draw_pet()
                stage.simulate_desk("B")
                ticks[0] = 270
                stage.fresh()
                coverages = []
                for i in range(5):
                    ticks[0] = 270 + 90 * i
                    canvas, box = draw_pet()
                    self.assertEqual(box.size(), base.size())
                    self.assertFalse(stage._on_pet(box.center()))
                    # Large bands in source space identify ear/face/body
                    # without depending on the exact shade of individual pixels.
                    points = [(x, y) for y in range(max(0, box.top()), stage.height())
                              for x in range(max(0, box.left()), min(stage.width(), box.right() + 1))
                              if canvas.pixelColor(x, y).alpha() >= 24]
                    coverages.append(len(points))
                    if i < 4:
                        self.assertTrue(all(y <= stage.FLOOR for _, y in points))
                    if i == 0:
                        self.assertLess(max(y - box.y() for _, y in points), 40)
                    if i == 1:
                        self.assertGreater(max(y - box.y() for _, y in points), 52)
                    if i == 4:
                        self.assertEqual(canvas, seated)
                self.assertEqual(coverages, sorted(set(coverages)))
                # Starting a new transition immediately removes the old reveal;
                # a canceled swipe returns to the same desk with no new clip.
                stage.simulate_desk("C")
                self.assertFalse(stage.workspace_view.visible)
                self.assertIsNone(stage.workspace_reaction)
                ticks[0] += 20
                stage.simulate_desk("B")
                ticks[0] += 250
                stage.fresh()
                self.assertTrue(stage.workspace_view.visible)
                self.assertIsNone(stage.workspace_reaction)
                self.assertEqual(draw_pet()[0], seated)

    def test_workspace_pin_returns_to_sleep_without_starting_hunt(self):
        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load(), simulate_workspaces=True)
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [20]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        window.show()
        app.processEvents()
        self.assertTrue(stage.simulate_pin(True))
        window._sleep(True)
        stage.simulate_desk("B")
        ticks[0] = 300
        stage.fresh()
        self.assertFalse(stage.workspace_view.visible)
        stage.simulate_desk("A")
        ticks[0] = 550
        stage.fresh()
        self.assertTrue(stage.workspace_view.visible)
        self.assertTrue(stage.workspace_sleeping)
        self.assertEqual(stage.workspace_reaction, "workspace_sleep_return")
        self.assertFalse(stage.game.ready)
        self.assertIs(stage._placed_frame()[0].image, stage.art.bank.image_for("sleep", 0))
        ticks[0] = 720
        stage.fresh()
        frame, box = stage._placed_frame()
        self.assertNotEqual(frame.image, stage.art.bank.image_for("sleep", 0))
        self.assertEqual(box.height(), stage.SIDE - 2)
        self.assertAlmostEqual(box.y() + frame.anchor[1] * box.height() / 256,
                               stage.FLOOR, delta=0.5)
        ticks[0] = 830
        stage.fresh()
        self.assertIs(stage._placed_frame()[0].image, stage.art.bank.image_for("sleep", 0))
        self.assertTrue(stage.workspace_sleeping)

    def test_only_successful_cursor_catch_triggers_one_seated_cheer(self):
        from pampi.jump import JumpPhase

        app = QApplication.instance() or QApplication([])
        for target, final_phase in ((190, JumpPhase.CHEER), (220, JumpPhase.SITTING)):
            with self.subTest(target=target):
                window = Preview(SpriteBank.load())
                self.addCleanup(window.close)
                stage = window.stage
                ticks = [0]
                stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
                stage.set_hunt(True)
                stage.hunt.observe((target, stage.FLOOR - 2), stage.game, 0)
                ticks[0] = 1000
                stage.fresh()
                self.assertIs(stage.pose.jump.phase, JumpPhase.CROUCH)
                ticks[0] = 1600
                stage.fresh()
                self.assertIs(stage.pose.jump.phase, final_phase)
                if final_phase is JumpPhase.CHEER:
                    landing_x = stage._anchor()[0]
                    ticks[0] = 1915
                    stage.fresh()
                    x, y, _ = stage._anchor()
                    self.assertEqual(x, landing_x)
                    self.assertLess(y, stage.FLOOR)
                    self.assertEqual(stage._placed_frame()[0].image,
                                     stage.art.bank.image_for("celebrate", 3))
                    ticks[0] = 2320
                    stage.fresh()
                    self.assertEqual(stage._anchor()[:2], (landing_x, stage.FLOOR))
                    self.assertIs(stage.pose.jump.phase, JumpPhase.SITTING)
                    stage.fresh()
                    self.assertIs(stage.pose.jump.phase, JumpPhase.SITTING)

    def test_comfort_after_a_cursor_miss_has_its_own_frames_and_cannot_restart(self):
        from pampi.animation import palette
        from pampi.jump import JumpPhase

        app = QApplication.instance() or QApplication([])
        for interrupt in (None, "quiet", "workspace"):
            with self.subTest(interrupt=interrupt):
                bank = SpriteBank.load()
                window = Preview(bank, simulate_workspaces=True)
                self.addCleanup(window.close)
                stage = window.stage
                ticks = [0]
                stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
                stage.set_hunt(True)
                stage.hunt.observe((220, stage.FLOOR - 2), stage.game, 0)
                ticks[0] = 1000
                stage.fresh()
                ticks[0] = 1280
                stage.fresh()
                self.assertIs(stage.pose.jump.phase, JumpPhase.AIRBORNE)
                QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=stage._placed_frame()[1].center())
                self.assertIsNone(stage._comfort_started)
                self.assertIs(stage.pose.jump.phase, JumpPhase.AIRBORNE)
                ticks[0] = 1600
                stage.fresh()
                self.assertIs(stage.pose.jump.phase, JumpPhase.SITTING)
                rest = stage._placed_frame()[1]
                target = next(QPoint(x, y) for y in range(rest.top(), rest.center().y())
                              for x in range(rest.left(), rest.right()) if stage._on_head(QPoint(x, y)))
                cooldown = stage.hunt.cooldown_until
                QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=target)
                self.assertEqual(stage._comfort_started, 1600)
                first, _ = stage._placed_frame()
                self.assertIs(first.image, bank.image_for("miss_comfort", 0))
                self.assertNotEqual(first.image, bank.image_for("idle_pet_head", 0))
                ticks[0] = 1710
                QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=target)
                self.assertEqual(stage._comfort_started, 1600)
                self.assertIs(stage._placed_frame()[0].image, bank.image_for("miss_comfort", 1))
                if interrupt is not None:
                    if interrupt == "quiet":
                        stage.set_quiet(True)
                    else:
                        stage.simulate_desk("B")
                    self.assertIsNone(stage._comfort_started)
                    self.assertEqual(stage._miss_until, 0)
                    continue
                for index in (2, 3):
                    ticks[0] = 1600 + 110 * index
                    stage.fresh()
                    frame, box = stage._placed_frame()
                    self.assertIs(frame.image, bank.image_for("miss_comfort", index))
                    self.assertEqual(box, rest)
                    self.assertLessEqual(palette(frame.image), palette(bank.reference))
                ticks[0] = 2040
                stage.fresh()
                self.assertIsNone(stage._comfort_started)
                self.assertIs(stage._placed_frame()[0].image, bank.reference)
                self.assertEqual(stage.hunt.cooldown_until, cooldown)

    def test_footprint_reaction_covers_only_nearby_live_mark(self):
        from pampi.props import Kind, Status

        app = QApplication.instance() or QApplication([])
        for x, near in ((118, True), (290, False)):
            with self.subTest(x=x):
                window = Preview(SpriteBank.load())
                self.addCleanup(window.close)
                stage = window.stage
                ticks = [20]
                stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
                pid = stage.game.props.add(Kind.FOOTPRINT, stage.game.desk, x, ttl=350)
                stage.fresh()
                box = stage.hit_box(x, Kind.FOOTPRINT)
                QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=box.center())
                self.assertEqual(stage.trail_cue, (pid, stage.game.desk, 20))
                ticks[0] = 250
                stage.fresh()
                self.assertEqual(stage.pose.motion.ground_x, 130)
                self.assertIs(stage.pose.motion.phase, Phase.SITTING)
                self.assertIs(stage._placed_frame()[0].image,
                              stage.art.bank.image_for("trail_click", 2))
                covered = stage.grab().toImage().copy(box)
                cue = stage.trail_cue
                stage.trail_cue = None
                uncovered = stage.grab().toImage().copy(box)
                self.assertEqual(covered != uncovered, near)
                stage.trail_cue = cue
                self.assertEqual(stage.pose.items[0].status, Status.OPEN)
                QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=box.center())
                self.assertEqual(stage.trail_cue, cue)
                ticks[0] = 350
                stage.fresh()
                self.assertIsNone(stage.trail_cue)
                self.assertIsNone(stage.game.props.current(pid, stage.game.desk))

    def test_footprint_click_while_walking_does_not_replace_the_route(self):
        from pampi.props import Kind

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [520]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        pid = stage.game.props.add(Kind.FOOTPRINT, stage.game.desk, 200, ttl=2400)
        stage.game.walk_to(350, 0)
        stage.fresh()
        target = stage.game.motion.destination
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton,
                         pos=stage._item_box(stage.game.props.current(pid, stage.game.desk)).center())
        self.assertIs(stage.pose.motion.phase, Phase.WALKING)
        self.assertEqual(stage.game.motion.destination, target)
        self.assertIsNone(stage.trail_cue)

    def test_note_button_starts_delivery_and_click_on_fox_does_not_open_it(self):
        from PySide6.QtWidgets import QPushButton
        from pampi.props import Kind, Status

        app = QApplication.instance() or QApplication([])
        window = Preview(SpriteBank.load())
        self.addCleanup(window.close)
        stage = window.stage
        ticks = [0]
        stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
        button = next(b for b in window.findChildren(QPushButton) if b.text() == "Записка")
        button.click()
        ticks[0] = 550
        stage.fresh()
        note, = (p for p in stage.pose.items if p.kind is Kind.NOTE)
        self.assertIs(stage.pose.motion.phase, Phase.WALKING)
        self.assertIs(note.status, Status.CARRIED)
        _, box = stage._placed_frame()
        point = next(QPoint(x, y) for y in range(box.top(), box.bottom())
                     for x in range(box.left(), box.right()) if stage._on_head(QPoint(x, y)))
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=point)
        self.assertIsNone(stage.game.motion.destination)
        self.assertIs(stage.game.props.current(note.id, stage.game.desk).status, Status.CARRIED)
        ticks[0] = 800
        stage.fresh()
        ticks[0] = 1240
        stage.fresh()
        ticks[0] = 1350
        stage.fresh()
        ready = stage.game.props.current(note.id, stage.game.desk)
        self.assertIs(ready.status, Status.ON_GROUND)
        QTest.mouseClick(stage, Qt.MouseButton.LeftButton, pos=stage._item_box(ready).center())
        self.assertIs(stage.game.props.current(note.id, stage.game.desk).status, Status.OPEN)

    def test_only_nearby_unread_dismissal_has_a_noninteractive_picture(self):
        from pampi.props import Kind

        app = QApplication.instance() or QApplication([])
        for x, read, expect in ((170, False, True), (280, False, False), (170, True, False)):
            with self.subTest(x=x, read=read):
                window = Preview(SpriteBank.load(), simulate_workspaces=True)
                self.addCleanup(window.close)
                stage = window.stage
                ticks = [20]
                stage.now = type("Clock", (), {"elapsed": lambda self: ticks[0]})()
                pid = stage.game.props.add(Kind.NOTE, stage.game.desk, x, ttl=2000)
                if read:
                    stage.game.props.open_note(pid, stage.game.desk)
                stage.fresh()
                point = stage.hit_box(x, Kind.NOTE).center()
                QTest.mouseClick(stage, Qt.MouseButton.RightButton, pos=point)
                self.assertIsNone(stage.game.props.current(pid, stage.game.desk))
                self.assertIsNone(stage._item_at(point))
                self.assertEqual(stage.closing_note is not None, expect)
                self.assertIsNone(stage.game.motion.destination)
                if expect:
                    ticks[0] = 300
                    stage.fresh()
                    self.assertIsNotNone(stage._note_retrieval(300))
                    stage.simulate_desk("B")
                    self.assertIsNone(stage.closing_note)
                    self.assertIsNone(stage._note_retrieval(300))
