import unittest

from pampi.animation import SpriteBank
from pampi.atlas import validate_atlas
from pampi.game import Game
from pampi.jump import JumpPhase
from pampi.preview_art import PreviewArt


class PreviewArtTests(unittest.TestCase):
    def setUp(self):
        self.bank = SpriteBank.load()
        self.game = Game(64, 446, 130)
        self.game.set_enabled(True, 0)

    def clip(self, tag, facing, count, ax=100):
        return {"tag": tag, "facing": facing, "loop": tag == "walk", "frames": [
            {"rect": [0, 0, 256, 256], "duration_ms": 100, "anchor": [ax + i * 2, 220],
             "support": "air" if tag == "pounce" and i in (2, 3) else "sit"}
            for i in range(count)
        ]}

    def art(self, *clips):
        atlas = validate_atlas(self.bank.reference, {"schema": 1, "clips": list(clips)},
                               self.bank.reference)
        return PreviewArt(self.bank, atlas)

    def test_motion_phase_index_and_anchor_keep_contact_position(self):
        art = self.art(self.clip("stand_up", "right", 4), self.clip("walk", "right", 8, 118))
        self.game.walk_to(300, 0)
        rise = art.choose(self.game.advance(399))
        pose = self.game.advance(400)
        step = art.choose(pose)
        self.assertEqual((rise.anchor, step.anchor), ((106, 220), (118, 220)))
        for frame in (rise, step):
            origin = frame.origin_for(pose.motion.ground_x, 162, 128)
            self.assertEqual((origin[0] + frame.anchor[0] / 2, origin[1] + frame.anchor[1] / 2),
                             (130, 162))

    def test_missing_direction_and_incomplete_clip_use_reference(self):
        art = self.art(self.clip("walk", "right", 8), self.clip("stand_up", "left", 1))
        self.game.walk_to(70, 0)
        self.assertIs(art.choose(self.game.advance(110)).image, self.bank.reference)
        self.assertIs(art.choose(self.game.advance(450)).image, self.bank.reference)

    def test_jump_boundaries_select_exact_next_frame_and_carry_has_priority(self):
        art = self.art(self.clip("pounce", "right", 6))
        self.assertTrue(self.game.request_jump(0))
        self.assertEqual(art.choose(self.game.advance(199)).anchor[0], 102)
        air = self.game.advance(200)
        self.assertIs(air.jump.phase, JumpPhase.AIRBORNE)
        self.assertEqual(art.choose(air).anchor[0], 104)
        self.assertIs(art.choose(air, carrying=True).image, self.bank.reference)
        self.assertEqual(art.choose(self.game.advance(400)).anchor[0], 108)
        self.assertIs(art.choose(self.game.advance(600)).image, self.bank.reference)

    def test_bundled_walk_draft_has_distinct_eight_frame_clips_for_each_view(self):
        from pampi.animation import palette
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        start_x = 230
        ground = 162
        signatures = {}
        for direction, target in (("right", 400), ("left", 64)):
            with self.subTest(direction=direction):
                game = Game(64, 446, start_x)
                game.set_enabled(True, 0)
                game.walk_to(target, 0)
                signatures[direction] = set()
                for i in range(8):
                    pose = game.advance(400 + i * 100)
                    frame = art.choose(pose)
                    self.assertIs(frame, atlas.animation("walk", direction).frames[i])
                    self.assertLessEqual(palette(frame.image), palette(self.bank.reference))
                    # The declared support is within one antialiased pixel of
                    # the lowest visible paw and has the same logical floor.
                    floor = max(y for y in range(229, 256)
                                if any(frame.image.pixelColor(x, y).alpha() >= 128 for x in range(256)))
                    self.assertLessEqual(abs(frame.anchor[1] - floor), 1)
                    self.assertEqual(frame.origin_for(pose.motion.ground_x, ground, 128)[1]
                                     + frame.anchor[1] / 2, ground)
                    signatures[direction].add(bytes(frame.image.constBits()))
                self.assertEqual(len(signatures[direction]), 8)
        self.assertTrue(signatures["right"].isdisjoint(signatures["left"]))

    def test_right_walk_study_connects_to_same_seated_frame_at_both_ends(self):
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        start = art.seated(self.bank.reference)
        self.game.walk_to(146, 10)
        rising_times = (10, 110, 210, 310)
        stop_times = (810, 920, 1030, 1140)
        right_rise = [art.choose(self.game.advance(t)) for t in rising_times]
        self.assertEqual(right_rise, list(atlas.animation("stand_up", "right").frames))
        walk = art.choose(self.game.advance(410))
        self.assertIs(walk, atlas.animation("walk", "right").frames[0])
        self.assertNotEqual(right_rise[-1].image, walk.image)
        right_stop = [art.choose(self.game.advance(t)) for t in stop_times]
        self.assertEqual(right_stop, list(atlas.animation("stop_and_sit", "right").frames))
        from PySide6.QtGui import QImage

        common = QImage.Format.Format_ARGB32
        self.assertEqual(right_rise[0].image.convertToFormat(common), start.image.convertToFormat(common))
        self.assertEqual(right_stop[-1].image.convertToFormat(common), start.image.convertToFormat(common))
        self.assertEqual(right_rise[0].anchor, start.anchor)
        self.assertEqual(right_stop[-1].anchor, start.anchor)
        self.assertIs(art.choose(self.game.advance(1250)).image, self.bank.reference)
        for frame in right_rise + right_stop:
            floor = max(y for y in range(230, 256)
                        if any(frame.image.pixelColor(x, y).alpha() >= 128 for x in range(256)))
            self.assertLessEqual(abs(frame.anchor[1] - floor), 1)

    def test_bundled_right_pounce_has_distinct_phases_and_left_has_no_mirror(self):
        from pampi.animation import palette
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        self.assertTrue(self.game.request_jump(10))
        poses = [art.choose(self.game.advance(t)) for t in range(10, 610, 100)]
        self.assertEqual(poses, list(atlas.animation("pounce", "right").frames))
        self.assertEqual([frame.support for frame in poses],
                         ["sit", "left_paw", "air", "air", "landing", "landing"])
        self.assertEqual(len({bytes(frame.image.constBits()) for frame in poses}), 6)
        for frame in poses:
            self.assertLessEqual(palette(frame.image), palette(self.bank.reference))
            self.assertEqual(frame.origin_for(140, 162, 128)[1], 40)
        self.assertIs(art.choose(self.game.advance(610)).image, self.bank.reference)
        self.game.motion.facing = -1
        self.assertTrue(self.game.request_jump(620))
        self.assertIs(art.choose(self.game.advance(840)).image, self.bank.reference)
