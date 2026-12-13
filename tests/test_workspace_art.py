import unittest

from pampi.animation import SpriteBank, palette
from pampi.workspace_art import WorkspaceArt


class WorkspaceArtTests(unittest.TestCase):
    def test_workspace_ear_keeps_approved_colors_and_the_body_pose(self):
        bank = SpriteBank.load()
        art = WorkspaceArt()
        for tag, base, mid, stop, unchanged_y in (
            ("workspace_ear", bank.reference, 100, 300, 58),
            ("workspace_sleep_return", bank.clips["sleep"][0], 140, 420, 96),
            ("workspace_sleep_return", bank.clips["sleep_tucked"][0], 140, 420, 96),
        ):
            with self.subTest(tag=tag):
                self.assertIs(art.image(tag, 0, base), base)
                active = art.image(tag, mid, base)
                self.assertEqual((active.width(), active.height()), (256, 256))
                self.assertLessEqual(palette(active), palette(bank.reference))
                self.assertEqual(active.copy(0, unchanged_y, 256, 256 - unchanged_y),
                                 base.convertToFormat(active.format()).copy(0, unchanged_y, 256, 256 - unchanged_y))
                self.assertIs(art.image(tag, stop, base), base)
                self.assertIs(art.image(tag, mid, base), active)
