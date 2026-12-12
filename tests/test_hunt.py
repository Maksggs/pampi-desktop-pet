import unittest

from pampi.game import Game
from pampi.hunt import Hunt
from pampi.jump import JumpPhase


class HuntTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(64, 446, 130)
        self.game.set_enabled(True, 0)
        self.hunt = Hunt()

    def tick(self, t, eligible=True):
        return self.hunt.advance(self.game, t, eligible=eligible, floor=162)

    def aim(self):
        self.hunt.enabled = True
        self.hunt.observe((190, 160), self.game, self.game.jump.now)

    def test_requires_opt_in_and_does_not_repeat_without_new_movement(self):
        self.hunt.observe((190, 160), self.game, 0)
        self.assertIs(self.tick(1000)[0].jump.phase, JumpPhase.SITTING)
        self.aim()
        self.assertIs(self.tick(1999)[0].jump.phase, JumpPhase.SITTING)
        self.assertIs(self.tick(2000)[0].jump.phase, JumpPhase.CROUCH)
        pose, outcome = self.tick(2600)
        self.assertEqual((pose.motion.ground_x, outcome), (190, "landed"))
        self.hunt.observe((194, 160), self.game, 2700)
        self.assertIs(self.tick(6000)[0].jump.phase, JumpPhase.SITTING)

    def test_motion_cancels_preparation_without_changing_position(self):
        self.aim()
        self.tick(1000)
        self.hunt.observe((210, 160), self.game, 1120)
        self.assertIs(self.tick(1120)[0].jump.phase, JumpPhase.WITHDRAW)
        pose, outcome = self.tick(1420)
        self.assertEqual((pose.motion.ground_x, outcome), (130, "withdrawn"))

    def test_pointer_leaves_in_air_finishes_same_landing(self):
        self.aim()
        self.tick(1000)
        pose, _ = self.tick(1300)
        self.assertEqual(self.hunt.x_for(pose), 160)
        self.hunt.observe(None, self.game, 1300)
        pose, _ = self.tick(1410)
        self.assertIs(pose.jump.phase, JumpPhase.LANDING)
        self.assertEqual(self.hunt.x_for(pose), 190)
        pose, outcome = self.tick(1600)
        self.assertEqual((pose.motion.ground_x, outcome), (190, "miss"))

    def test_ineligible_scene_clears_dwell_and_no_stale_tracking_on_new_desk(self):
        self.aim()
        self.tick(900, eligible=False)
        self.assertIs(self.tick(1300)[0].jump.phase, JumpPhase.SITTING)
        self.aim()
        self.tick(2300)
        self.tick(2550, eligible=False)
        self.game.move_workspace("B", 2550)
        pose, outcome = self.tick(3000)
        self.assertEqual((pose.motion.ground_x, outcome), (130, "withdrawn"))
        self.assertIsNone(self.hunt.sample)
