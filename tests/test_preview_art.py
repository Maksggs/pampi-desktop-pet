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

    def test_bundled_walk_draft_plays_all_eight_poses_without_mirroring(self):
        from pampi.animation import palette
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        self.game.walk_to(300, 0)
        files = []
        for i in range(8):
            pose = self.game.advance(400 + i * 100)
            frame = art.choose(pose)
            self.assertIs(frame, atlas.animation("walk", "right").frames[i])
            self.assertLessEqual(palette(frame.image), palette(self.bank.reference))
            files.append(bytes(frame.image.constBits()))
        self.assertEqual(len(set(files)), 8)
        self.game.advance(1200)
        self.game.walk_to(70, 1200)
        self.assertIs(art.choose(self.game.advance(2050)).image, self.bank.reference)
