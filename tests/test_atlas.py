import re
import unittest
from pathlib import Path

from PySide6.QtGui import QImage

from pampi.animation import SpriteBank, palette
from pampi.atlas import TAGS, validate_atlas


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.ref = SpriteBank.load().reference.convertToFormat(QImage.Format.Format_ARGB32)
        self.frame = {"rect": [0, 0, 256, 256], "duration_ms": 100,
                      "anchor": [112, 221], "support": "left_paw"}
        self.clip = {"tag": "walk", "loop": True, "facing": "left", "frames": [self.frame]}
        self.doc = {"schema": 1, "clips": [self.clip]}

    def test_reads_authored_direction_and_scales_anchor(self):
        atlas = validate_atlas(self.ref, self.doc, self.ref)
        self.assertIsNone(atlas.animation("walk", "right"))
        frame = atlas.animation("walk", "left").frame_at(450)
        self.assertEqual(frame.origin_for(100, 150, 128), (44, 39.5))
        self.assertEqual(palette(frame.image), palette(self.ref))

    def test_all_planned_tags_can_be_imported(self):
        plan = (Path(__file__).resolve().parents[1] / "docs" / "ANIMATION_PLAN.txt").read_text(encoding="utf-8")
        tags = re.findall(r"^\d+\. .*?\[([a-z0-9_]+)\]", plan, re.M)
        self.assertEqual(len(tags), 47)
        self.assertLessEqual(set(tags), TAGS)

    def test_invalid_frame_metadata(self):
        for key, value, msg in (
            ("rect", [0, 0, 0, 256], "256×256"),
            ("rect", [1, 0, 256, 256], "outside the atlas"),
            ("anchor", [256, 10], "anchor"),
            ("duration_ms", 0, "positive"),
            ("duration_ms", True, "positive"),
            ("support", "floating_paw", "support"),
            ("event", "run_command", "unknown event"),
            ("event", "place_note", "repeatable"),
        ):
            with self.subTest(key=key, value=value):
                original = self.frame.get(key)
                self.frame[key] = value
                with self.assertRaisesRegex(ValueError, msg):
                    validate_atlas(self.ref, self.doc, self.ref)
                self.frame[key] = original

    def test_unknown_tag_and_duplicate_direction(self):
        self.clip["tag"]="not_pampi"
        with self.assertRaisesRegex(ValueError, "unknown clip tag"):
            validate_atlas(self.ref, self.doc, self.ref)
        self.clip["tag"]="walk"
        self.doc["clips"].append(self.clip)
        with self.assertRaisesRegex(ValueError, "duplicate clip"):
            validate_atlas(self.ref, self.doc, self.ref)

    def test_blank_opaque_excess_and_foreign_palette(self):
        white = next(value for value in palette(self.ref) if value >> 24)
        transparent = next(value for value in palette(self.ref) if not value >> 24)
        image = QImage(self.ref.size(), QImage.Format.Format_ARGB32)
        for fill, message in ((transparent, "empty"), (white, "transparent")):
            image.fill(fill)
            with self.assertRaisesRegex(ValueError, message):
                validate_atlas(image, self.doc, self.ref)
        image.fill(transparent)
        image.setPixel(1, 1, 0xFF020306)
        with self.assertRaisesRegex(ValueError, "approved palette"):
            validate_atlas(image, self.doc, self.ref)
        for i in range(16):
            image.setPixel(i, 0, 0xFF020300 + i)
        with self.assertRaisesRegex(ValueError, "16 RGBA"):
            validate_atlas(image, self.doc, self.ref)

    def test_once_only_event_and_holds_last_frame(self):
        self.clip["loop"] = False
        self.clip["tag"] = "delivery"
        self.clip["frames"].append(dict(self.frame, event="place_note", duration_ms=150))
        clip = validate_atlas(self.ref, self.doc, self.ref).animation("delivery", "left")
        self.assertIsNone(clip.frame_at(99).event)
        self.assertEqual(clip.frame_at(100).event, "place_note")
        self.assertIs(clip.frame_at(1000), clip.frames[-1])
        self.clip["frames"].append(self.clip["frames"][-1])
        with self.assertRaisesRegex(ValueError, "repeatable"):
            validate_atlas(self.ref, self.doc, self.ref)
