import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from pampi.animation import CHEST_AREA, SpriteBank, palette


class SourceSpriteTests(unittest.TestCase):
    def test_canonical_sprite_dimensions_and_palette(self):
        bank = SpriteBank.load()
        self.assertEqual((bank.reference.width(), bank.reference.height()), (256, 256))
        self.assertLessEqual(len(palette(bank.reference)), 16)
        self.assertIs(bank.reference, bank.image_for("idle", 0))

    def test_idle_only_moves_chest_and_does_not_change_other_clips(self):
        bank = SpriteBank.load()
        source = bank.reference.convertToFormat(QImage.Format.Format_ARGB32)
        frames = bank.clips["idle"]
        self.assertEqual(len(frames), 6)
        self.assertIs(frames[1], frames[-1])
        self.assertIs(frames[2], frames[-2])
        self.assertEqual(len({frame.cacheKey() for frame in frames}), 4)
        left, top, right, bottom = CHEST_AREA
        previous = -1
        for frame in frames[:4]:
            compared = frame.convertToFormat(QImage.Format.Format_ARGB32)
            errors = [(i % 256, i // 256) for i, (a, b) in enumerate(
                zip(source.bits().cast("I"), compared.bits().cast("I"))) if a != b]
            self.assertGreater(len(errors), previous)
            previous = len(errors)
            self.assertTrue(all(left <= x < right and top <= y < bottom for x, y in errors))
            self.assertLessEqual(palette(frame), palette(source))
        self.assertIs(bank.clips["stretch"][-1], bank.reference)

    def test_draft_clips_are_opt_in_and_share_approved_palette(self):
        default = SpriteBank.load()
        drafts = SpriteBank.load(drafts=True)
        self.assertNotEqual(drafts.clips["doze_sitting"], default.clips["doze_sitting"])
        self.assertEqual(drafts.clips["browser_input"], default.clips["browser_input"])
        self.assertIn("blink", drafts.clips)
        self.assertIn("browser_input", drafts.clips)
        self.assertEqual(drafts.clips["pet_me"], default.clips["pet_me"])
        self.assertEqual(drafts.image_for("sleep", 0), default.image_for("sleep", 0))
        self.assertTrue(palette(drafts.image_for("sleep", 0)) <= palette(default.reference))

    def test_default_blink_only_edits_eye_zones_and_keeps_silhouette(self):
        bank = SpriteBank.load()
        half, closed, reopen = bank.clips["blink"]
        self.assertEqual(half, reopen)
        self.assertNotEqual(half, closed)
        for frame in (half, closed):
            self.assertNotEqual(bank.reference, frame)
            self.assertLessEqual(palette(frame), palette(bank.reference))
            for y in range(256):
                for x in range(256):
                    base = bank.reference.pixel(x, y)
                    actual = frame.pixel(x, y)
                    if base != actual:
                        self.assertTrue(94 <= y <= 118 and (49 <= x <= 74 or 91 <= x <= 131))
                        self.assertGreaterEqual(actual >> 24, 240)
                        self.assertGreaterEqual(base >> 24, 240)

    def test_petting_holds_distinct_expression_with_stable_ears_and_paws(self):
        bank = SpriteBank.load()
        frames = bank.clips["idle_pet_head"]
        self.assertEqual(len(frames), 5)
        self.assertEqual(frames[0], bank.image_for("blink", 0))
        self.assertEqual(frames[1], frames[2])
        self.assertEqual(frames[2], frames[3])
        self.assertNotEqual(frames[1], bank.image_for("blink", 1))
        self.assertEqual(frames[-1], bank.reference)
        self.assertLessEqual(palette(frames[1]), palette(bank.reference))
        for y in range(256):
            for x in range(256):
                if bank.reference.pixel(x, y) != frames[1].pixel(x, y):
                    self.assertTrue(49 <= x <= 132 and 94 <= y <= 125)

    def test_compact_sleep_loops_and_wakes_without_pose_jumps(self):
        bank = SpriteBank.load()
        sleep = bank.clips["sleep"]
        closed = bank.image_for("blink", 1)
        self.assertNotEqual(sleep[0], closed)
        self.assertTrue(all(frame == sleep[0] for frame in sleep))
        highest = lambda frame: next(y for y in range(frame.height()) if any(
            frame.pixelColor(x, y).alpha() >= 128 for x in range(frame.width())))
        self.assertGreater(highest(sleep[0]), highest(bank.reference) + 35)
        self.assertEqual(bank.clips["fall_asleep"][-1], sleep[0])
        for wake in ("wake_short", "stretch"):
            self.assertEqual(bank.clips[wake][0], sleep[0])
            self.assertEqual(bank.clips[wake][-1], bank.reference)
        self.assertEqual(bank.clips["settling_pet"][-1], sleep[0])
        self.assertEqual(bank.clips["rest_no_petting"][-1], bank.clips["sleep_tucked"][0])

    def test_rest_twitch_does_not_uncover_the_tucked_nose_or_move_the_paws(self):
        for drafts in (False, True):
            bank = SpriteBank.load(drafts=drafts)
            for tag, from_tag in (("rest_no_petting", "sleep"),
                                  ("rest_already_tucked", "sleep_tucked")):
                frames = bank.clips[tag]
                self.assertIs(frames[0], bank.clips[from_tag][0])
                self.assertIs(frames[-1], bank.clips["sleep_tucked"][0])
                self.assertNotEqual(frames[0], frames[1])
                self.assertLessEqual(palette(frames[1]), palette(bank.reference))
                changed = [(x, y) for y in range(256) for x in range(256)
                           if frames[0].pixel(x, y) != frames[1].pixel(x, y)]
                self.assertTrue(all(16 <= x < 98 and 92 <= y < 121 for x, y in changed))

    def test_long_stretch_uses_distinct_grounded_poses(self):
        bank = SpriteBank.load()
        frames = bank.clips["stretch"]
        from pampi.core import SETTLING_REACTIONS

        for drafts in (False, True):
            current = SpriteBank.load(drafts=drafts)
            for phase, name in enumerate(SETTLING_REACTIONS):
                clip = current.clips[name]
                self.assertIs(clip[0], current.clips["fall_asleep"][phase])
                desired = "sleep_tucked" if name.endswith("_curled") else "sleep"
                self.assertIs(clip[-1], current.clips[desired][0])

        withdrawal = bank.clips["beg_yields_to_typing"]
        hover = bank.clips["beg_hover"]
        self.assertIs(withdrawal[0], hover[0])
        self.assertIs(withdrawal[1], hover[1])
        self.assertIs(withdrawal[-1], bank.reference)

        short_wake = bank.clips["wake_short"]
        for name in ("stretch_tucked", "wake_short_tucked"):
            self.assertIs(bank.clips[name][0], bank.clips["sleep_tucked"][0])
            self.assertIs(bank.clips[name][-1], bank.reference)
        for drafts in (False, True):
            current = SpriteBank.load(drafts=drafts)
            direct, settling = current.clips["wake_before_lie"], current.clips["fall_asleep"]
            self.assertEqual(direct[:2], (settling[1], settling[0]))
            self.assertIs(direct[-1], current.reference)
        self.assertEqual(len(frames), 8)
        self.assertTrue(all(frames[i] != frames[i + 1] for i in range(7)))
        self.assertTrue(all(frame not in short_wake for frame in frames[1:-1]))
        left_feet = []
        for frame in frames:
            self.assertLessEqual(palette(frame), palette(bank.reference))
            footprint = [(x, y) for y in range(216, 256)
                         for x in range(256)
                         if frame.pixelColor(x, y).alpha() >= 217]
            self.assertIn(max(y for _, y in footprint), range(242, 247))
            left_feet.append(min(x for x, _ in footprint))
        self.assertLess(left_feet[4] + 8, min(left_feet[0], left_feet[-1]))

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


class AskingPoseTests(unittest.TestCase):
    def test_normal_asking_has_big_eyes_and_matches_the_first_comfort_frame(self):
        bank = SpriteBank.load()
        request = bank.clips["pet_me"]
        reaction = bank.clips["pet_me_happy"]
        self.assertIs(request[0], bank.reference)
        self.assertNotEqual(request[-1], bank.reference)
        self.assertIs(reaction[0], request[-1])
        self.assertIs(reaction[-1], bank.reference)
        self.assertLessEqual(palette(request[-1]), palette(bank.reference))


class TailPoseTests(unittest.TestCase):
    def test_motion_keeps_body_ground_and_palette(self):
        bank = SpriteBank.load()
        flick = bank.clips["tail_flick"]
        touch = bank.clips["idle_touch_tail"]
        self.assertEqual((len(flick), len(touch)), (6, 4))
        self.assertIs(flick[0], bank.reference)
        self.assertIs(flick[-1], bank.reference)
        self.assertIs(touch[-1], bank.reference)
        source = bank.reference.convertToFormat(QImage.Format.Format_ARGB32)
        snips = ((0, 0, 165, 256), (0, 239, 256, 17), (0, 0, 256, 148))
        for frame in flick[1:-1]:
            self.assertLessEqual(palette(frame), palette(source))
            for x, y, w, h in snips:
                self.assertEqual(frame.copy(x, y, w, h), source.copy(x, y, w, h))
            self.assertNotEqual(frame, source)
        self.assertNotEqual(touch[0], flick[3])
        self.assertTrue(all(palette(frame) <= palette(source) for frame in touch))
