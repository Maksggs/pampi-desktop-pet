import unittest

from pampi.game import Game
from pampi.jump import JumpPhase
from pampi.motion import Phase
from pampi.props import Status


class GameTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(0, 100, 25, desk="A")

    def test_explicit_opt_in_and_no_concurrent_walk_jump(self):
        g = self.game
        self.assertFalse(g.request_jump(0))
        self.assertIs(g.walk_to(80, 0).motion.phase, Phase.SITTING)
        g.set_enabled(True, 1)
        self.assertIs(g.walk_to(80, 1).motion.phase, Phase.RISING)
        self.assertFalse(g.request_jump(700))
        self.assertIsNone(g.note(700))

    def test_latest_intent_waits_for_landing(self):
        g = self.game
        g.set_enabled(True, 0)
        self.assertTrue(g.request_jump(0))
        self.assertIs(g.walk_to(90, 300).jump.phase, JumpPhase.AIRBORNE)
        self.assertIs(g.walk_to(3, 450).motion.phase, Phase.SITTING)
        pose = g.advance(600)
        self.assertEqual(pose.action, "rising")
        self.assertEqual(pose.motion.facing, -1)

    def test_workspace_switch_clears_queued_walk_preserves_landing(self):
        g = self.game
        g.set_enabled(True, 0)
        g.request_jump(0)
        g.walk_to(98, 210)
        self.assertIs(g.move_workspace("B", 300).jump.phase, JumpPhase.AIRBORNE)
        self.assertEqual(g.advance(480).action, "landing")
        self.assertEqual(g.advance(600).action, "sitting")
        self.assertIsNone(g.queued)

    def test_typing_cancels_note_before_but_not_after_release(self):
        g = self.game
        g.set_enabled(True, 0)
        first = g.note(0)
        self.assertEqual(g.advance(100).action, "carrying")
        self.assertFalse(g.click_item(first, 200))
        self.assertEqual(g.set_typing(True, 300).items, ())
        self.assertIsNone(g.toy(5, 800))
        g.set_typing(False, 800)
        new = g.note(800)
        g.advance(1240)
        placed, = g.set_typing(True, 1250).items
        self.assertEqual((placed.id, placed.status), (new, Status.ON_GROUND))
        self.assertTrue(g.click_item(new, 1250))

    def test_quiet_or_hide_clears_intent_and_preserves_safe_exit(self):
        g = self.game
        g.set_enabled(True, 0)
        g.request_jump(0)
        g.walk_to(85, 200)
        self.assertEqual(g.set_quiet(True, 300).action, "airborne")
        self.assertFalse(g.set_visible(False, 420).visible)
        self.assertEqual(g.advance(600).action, "quiet_settle")
        self.assertEqual(g.set_visible(True, 870).action, "sitting")
        self.assertIsNone(g.queued)

    def test_expired_deferred_target_does_not_restart_on_late_tick(self):
        g = self.game
        g.set_enabled(True, 0)
        g.request_jump(0)
        g.walk_to(90, 205)
        self.assertEqual(g.advance(2000).action, "sitting")
        self.assertEqual(g.motion.x, 25)
