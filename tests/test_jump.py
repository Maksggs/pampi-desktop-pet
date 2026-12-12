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
