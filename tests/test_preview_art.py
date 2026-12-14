import unittest

from pampi.animation import SpriteBank, palette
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

    def test_toy_launch_glance_and_lean_use_same_ground_point_without_restart(self):
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        directions = {}
        for direction, target, second in (("right", 360, 390), ("left", 64, 70)):
            game = Game(64, 446, 220)
            game.set_enabled(True, 0)
            game.toy(target, 10)
            pose = game.advance(10)
            directions[direction] = frame = art.choose(pose).image
            self.assertNotEqual(frame, self.bank.reference)
            self.assertLessEqual(palette(frame), palette(self.bank.reference))
            self.assertEqual(pose.toy_launch, 0)
            game.toy(second, 110)
            lean = game.advance(110)
            self.assertEqual(lean.toy_launch, 100)
            self.assertIs(art.choose(lean), atlas.animation("stand_up", direction).frames[1])
            self.assertIs(art.choose(game.advance(170)), atlas.animation("stand_up", direction).frames[2])
            landed = game.advance(250)
            self.assertIsNone(landed.toy_launch)
            self.assertIs(art.choose(landed), atlas.animation("stand_up", direction).frames[2])
            for t in (310, 409):
                moving = game.advance(t)
                shown = art.choose(moving)
                self.assertEqual(moving.motion.ground_x, 220)
                self.assertEqual(shown.origin_for(220, 162, 128)[1] + shown.anchor[1] / 2, 162)
            self.assertIs(art.choose(game.advance(410)), atlas.animation("walk", direction).frames[0])
        self.assertNotEqual(directions["left"], directions["right"])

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

    def test_bundled_pounce_has_distinct_phases_and_directional_drawing(self):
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
        left = [art.choose(self.game.advance(t)) for t in range(620, 1220, 100)]
        self.assertEqual(left, list(atlas.animation("pounce", "left").frames))
        self.assertEqual(len({bytes(frame.image.constBits()) for frame in left}), 6)
        for right_frame, left_frame in zip(poses, left):
            self.assertNotEqual(right_frame.image, left_frame.image)
            self.assertEqual(right_frame.anchor, left_frame.anchor)
            self.assertEqual(right_frame.support, left_frame.support)
            self.assertLessEqual(palette(left_frame.image), palette(self.bank.reference))


    def test_workspace_ear_has_a_single_local_palette_preserving_change(self):
        art = PreviewArt(self.bank)
        pose = self.game.advance(0)
        for tag, sleeping, duration, root_y in (
            ("workspace_ear", False, 100, 58),
            ("workspace_sleep_return", True, 140, 96),
        ):
            with self.subTest(tag=tag):
                base = art.choose(pose, sleeping=sleeping)
                def choose(elapsed, asleep=sleeping):
                    return art.choose(pose, sleeping=asleep, reaction=(tag, elapsed))
                self.assertEqual(choose(0), base)
                peak = choose(duration)
                self.assertNotEqual(peak.image, base.image)
                self.assertEqual(peak.anchor, base.anchor)
                self.assertLessEqual(palette(peak.image), palette(self.bank.reference))
                self.assertEqual(peak.image.copy(0, root_y, 256, 256 - root_y),
                                 base.image.convertToFormat(peak.image.format()).copy(0, root_y, 256, 256 - root_y))
                self.assertEqual(choose(2 * duration), base)
                self.assertEqual(choose(3 * duration), base)
                self.assertIs(choose(duration, not sleeping).image,
                              art.choose(pose, sleeping=not sleeping).image)

    def test_left_rise_and_sit_link_to_seated_pose_and_left_stride(self):
        from PySide6.QtGui import QImage
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        game = Game(64, 446, 146)
        game.set_enabled(True, 0)
        game.walk_to(130, 10)
        rising = [art.choose(game.advance(t)) for t in (10, 110, 210, 310)]
        self.assertEqual(rising, list(atlas.animation("stand_up", "left").frames))
        walk = art.choose(game.advance(410))
        self.assertIs(walk, atlas.animation("walk", "left").frames[0])
        stopping = [art.choose(game.advance(t)) for t in (810, 920, 1030, 1140)]
        self.assertEqual(stopping, list(atlas.animation("stop_and_sit", "left").frames))
        normal = art.seated(self.bank.reference)
        rgba = QImage.Format.Format_ARGB32
        for endpoint in (rising[0], stopping[-1]):
            self.assertEqual(endpoint.anchor, normal.anchor)
            self.assertEqual(endpoint.image.convertToFormat(rgba), normal.image.convertToFormat(rgba))
        self.assertIs(art.choose(game.advance(1250)).image, self.bank.reference)
        for tag, frames in (("stand_up", rising), ("stop_and_sit", stopping)):
            self.assertEqual(len({bytes(f.image.constBits()) for f in frames}), 4)
            self.assertNotEqual(frames[1].image, atlas.animation(tag, "right").frames[1].image)
            for frame in frames:
                floor = max(y for y in range(230, 256)
                            if any(frame.image.pixelColor(x, y).alpha() >= 128 for x in range(256)))
                self.assertLessEqual(abs(frame.anchor[1] - floor), 1)

    def test_turn_connects_the_old_and_new_support_without_changing_world_anchor(self):
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        for old, new, first, target in (("right", "left", 250, 80),
                                        ("left", "right", 80, 250)):
            game = Game(64, 446, 130)
            game.set_enabled(True, 0)
            game.walk_to(first, 0)
            game.walk_to(target, 650)
            poses = [game.advance(t) for t in (800, 890, 980, 1070, 1160)]
            frames = [art.choose(p) for p in poses]
            self.assertIs(frames[0], atlas.animation("walk", old).frames[4])
            self.assertIs(frames[-1], atlas.animation("walk", new).frames[0])
            self.assertIs(art.choose(game.advance(1250)), frames[-1])
            self.assertEqual(len({f.image.cacheKey() for f in frames}), 5)
            self.assertEqual(len({p.motion.ground_x for p in poses}), 1)
            for pose, frame in zip(poses, frames):
                y = frame.origin_for(pose.motion.ground_x, 162, 128)[1]
                self.assertEqual(y + frame.anchor[1] / 2, 162)

    def test_toy_retarget_starts_on_real_support_and_does_not_restart_the_glance(self):
        from pampi.animation import palette
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        for old, new, first, target, last in (("right", "left", 250, 80, 68),
                                              ("left", "right", 80, 250, 280)):
            game = Game(64, 446, 130)
            game.set_enabled(True, 0)
            game.toy(first, 0)
            game.toy(target, 650)
            support = game.advance(800)
            self.assertTrue(support.toy_retarget)
            self.assertIs(art.choose(support), atlas.animation("walk", old).frames[4])
            glance = game.advance(890)
            old_glance = art.choose(glance)
            self.assertNotEqual(old_glance.image, self.bank.reference)
            self.assertLessEqual(palette(old_glance.image), palette(self.bank.reference))
            newest = game.toy(last, 940)
            self.assertEqual(art.choose(game.advance(940)).image, old_glance.image)
            step = atlas.animation("walk", new).frames[0]
            for t in (1070, 1160, 1250):
                shown = game.advance(t)
                self.assertIs(art.choose(shown), step)
                self.assertEqual(shown.motion.ground_x, support.motion.ground_x)
            self.assertEqual(game.motion.destination, last)
            toys = [i.id for i in game.advance(1250).items if i.kind.name == "TOY"]
            self.assertEqual(toys, [newest])

    def test_pounce_withdraw_and_quiet_landing_reuse_grounded_right_poses(self):
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        pounce = atlas.animation("pounce", "right").frames
        for at, index in ((50, 0), (150, 1)):
            with self.subTest(at=at):
                g = Game(64, 446, 130)
                g.set_enabled(True, 0)
                g.request_jump(0)
                self.assertIs(art.choose(g.advance(at)), pounce[index])
                g.cancel_jump(at)
                self.assertIs(art.choose(g.advance(at)), pounce[index])
                self.assertIs(art.choose(g.advance(at + 100)), pounce[0])
                self.assertIs(art.choose(g.advance(at + 200)).image, self.bank.reference)
        g = Game(64, 446, 130)
        g.set_enabled(True, 0)
        g.request_jump(0)
        self.assertIs(art.choose(g.set_quiet(True, 270)), pounce[2])
        self.assertIs(art.choose(g.advance(599)), pounce[5])
        self.assertIs(art.choose(g.advance(600)), pounce[5])
        self.assertIs(art.choose(g.advance(690)), pounce[0])
        self.assertIs(art.choose(g.advance(780)).image, self.bank.reference)

    def test_pounce_withdraw_never_uses_right_art_on_left(self):
        from pampi.atlas import Atlas, load_draft_atlas

        bundled = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, Atlas({("pounce", "right"): bundled.animation("pounce", "right")}))
        self.game.motion.facing = -1
        self.game.request_jump(0)
        self.game.cancel_jump(150)
        for t in (150, 250, 350):
            self.assertIs(art.choose(self.game.advance(t)).image, self.bank.reference)

    def test_left_exit_reuses_left_crouch_and_landing(self):
        from pampi.atlas import load_draft_atlas

        atlas = load_draft_atlas(self.bank.reference)
        art = PreviewArt(self.bank, atlas)
        left = atlas.animation("pounce", "left").frames
        game = self.game
        game.motion.facing = -1
        game.request_jump(0)
        game.cancel_jump(150)
        self.assertIs(art.choose(game.advance(150)), left[1])
        self.assertIs(art.choose(game.advance(250)), left[0])
        self.assertIs(art.choose(game.advance(350)).image, self.bank.reference)
        game.request_jump(450)
        game.set_quiet(True, 680)
        self.assertIs(art.choose(game.advance(1050)), left[5])
        self.assertIs(art.choose(game.advance(1140)), left[0])

    def test_carry_paws_tuck_without_moving_ears_tail_or_world_anchor(self):
        from PySide6.QtGui import QImage

        art = PreviewArt(self.bank)
        pose = self.game.advance(0)
        base = art.choose(pose)
        frames = [art.choose(pose, carrying=True, carry_phase=(i, None)) for i in range(4)]
        self.assertEqual(frames[0], base)
        self.assertEqual(len({f.image.cacheKey() for f in frames}), 4)
        src = base.image.convertToFormat(QImage.Format.Format_ARGB32)
        for frame in frames[1:]:
            self.assertEqual(frame.image.copy(0, 0, 256, 150), src.copy(0, 0, 256, 150))
            self.assertEqual(frame.image.copy(141, 0, 115, 256), src.copy(141, 0, 115, 256))
            self.assertLessEqual(palette(frame.image), palette(base.image))
            self.assertEqual(frame.anchor, base.anchor)
        self.assertIs(art.choose(pose, dropping=True, carry_phase=(1, 0)), frames[1])
        self.assertIs(art.choose(pose, dropping=True, carry_phase=(3, 0)), frames[3])
        self.assertIs(art.choose(pose, dropping=True, carry_phase=(3, 145)), frames[1])
        self.assertEqual(art.choose(pose, dropping=True, carry_phase=(3, 180)), base)
