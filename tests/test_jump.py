import unittest

from pampi.jump import Jump, JumpPhase


class JumpTests(unittest.TestCase):
    def test_only_starts_in_play_mode_without_typing_or_another_jump(self):
        jump = Jump()
        self.assertFalse(jump.start(0, play_enabled=False))
        self.assertFalse(jump.start(1, play_enabled=True, typing=True))
        self.assertTrue(jump.start(2, play_enabled=True))
        self.assertFalse(jump.start(3, play_enabled=True))

    def test_cancellation_cutoff_is_first_airborne_frame(self):
        jump = Jump()
        jump.start(0, play_enabled=True)
        self.assertIs(jump.cancel(199).phase, JumpPhase.WITHDRAW)
        self.assertIs(jump.advance(498).phase, JumpPhase.WITHDRAW)
        self.assertIs(jump.advance(499).phase, JumpPhase.SITTING)
        jump.start(500, play_enabled=True)
        self.assertIs(jump.cancel(700).phase, JumpPhase.AIRBORNE)
        self.assertIs(jump.advance(900).phase, JumpPhase.LANDING)
        self.assertIs(jump.advance(1100).phase, JumpPhase.SITTING)

    def test_quiet_in_air_preserves_landing_even_when_a_tick_is_skipped(self):
        jump = Jump()
        jump.start(0, play_enabled=True)
        self.assertIs(jump.set_quiet(True, 280).phase, JumpPhase.AIRBORNE)
        self.assertIs(jump.advance(599).phase, JumpPhase.LANDING)
        self.assertIs(jump.advance(700).phase, JumpPhase.QUIET_SETTLE)
        self.assertIs(jump.advance(900).phase, JumpPhase.SITTING)
        self.assertFalse(jump.start(901, play_enabled=True))
        jump.set_quiet(False, 902)
        self.assertTrue(jump.start(903, play_enabled=True))

    def test_withdraw_remembers_crouch_frame_without_resetting_on_repeat(self):
        for at, index in ((50, 0), (150, 1)):
            with self.subTest(at=at):
                jump = Jump()
                jump.start(0, play_enabled=True)
                pose = jump.cancel(at)
                self.assertEqual((pose.phase, pose.frame, pose.from_crouch),
                                 (JumpPhase.WITHDRAW, 0, index))
                pose = jump.cancel(at + 120)
                self.assertEqual((pose.frame, pose.from_crouch), (1, index))
                self.assertIsNone(jump.advance(at + 300).from_crouch)

    def test_cheer_is_one_shot_and_early_quiet_prevents_takeoff(self):
        jump = Jump()
        self.assertFalse(jump.cheer(0, play_enabled=False))
        self.assertTrue(jump.cheer(0, play_enabled=True))
        self.assertFalse(jump.cheer(90, play_enabled=True))
        quiet = jump.set_quiet(True, 130)
        self.assertEqual((quiet.phase, quiet.frame, quiet.cheer_lift()), (JumpPhase.CHEER, 6, 0))
        self.assertIs(jump.advance(310).phase, JumpPhase.SITTING)
        self.assertFalse(jump.cheer(310, play_enabled=True))

    def test_cheer_finishes_landing_when_quiet_is_enabled_in_air(self):
        jump = Jump()
        self.assertTrue(jump.cheer(0, play_enabled=True))
        self.assertGreater(jump.set_quiet(True, 315).cheer_lift(), 12)
        self.assertEqual(jump.advance(450).cheer_lift(), 0)
        self.assertIs(jump.advance(719).phase, JumpPhase.CHEER)
        self.assertIs(jump.advance(720).phase, JumpPhase.SITTING)
