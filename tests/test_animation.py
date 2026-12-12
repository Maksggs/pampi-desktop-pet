import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from pampi.animation import SpriteBank, palette


class SourceSpriteTests(unittest.TestCase):
    def test_canonical_sprite_dimensions_and_palette(self):
        bank = SpriteBank.load()
        self.assertEqual((bank.reference.width(), bank.reference.height()), (256, 256))
        self.assertLessEqual(len(palette(bank.reference)), 16)
        self.assertEqual(bank.reference, bank.image_for("sleep", 3))

    def test_draft_clips_are_opt_in_and_share_approved_palette(self):
        default = SpriteBank.load()
        drafts = SpriteBank.load(drafts=True)
        self.assertNotIn("blink", default.clips)
        self.assertIn("blink", drafts.clips)
        self.assertFalse(drafts.image_for("sleep", 0) == default.reference)
        self.assertTrue(palette(drafts.image_for("sleep", 0)) <= palette(default.reference))

    def test_reject_wrong_size_and_missing_transparency(self):
        with self.assertRaises(ValueError):
            palette(QImage(32, 32, QImage.Format.Format_ARGB32))
        opaque = QImage(256, 256, QImage.Format.Format_ARGB32)
        opaque.fill(QColor("pink"))
        with self.assertRaises(ValueError):
            palette(opaque)

    def test_palette_limit_counts_transparency(self):
        src = QImage(256, 256, QImage.Format.Format_ARGB32)
        src.fill(Qt.GlobalColor.transparent)
        for red in range(16):
            src.setPixelColor(red, 10, QColor(red, 0, 0, 255))
        with self.assertRaises(ValueError):
            palette(src)
