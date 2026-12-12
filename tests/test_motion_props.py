import unittest

from pampi.motion import Phase, Walk
from pampi.props import Kind, Props, Status


class WalkTests(unittest.TestCase):
    def test_two_contacts_and_stop_preserve_anchor(self):
        walk = Walk(0, 100, 10)
        self.assertEqual(walk.walk_to(90, 0).phase, Phase.RISING)
        for t, frame, x, support in ((400, 0, 10, "left"), (800, 4, 26, "right"), (1200, 0, 42, "left")):
            pose = walk.advance(t)
            self.assertEqual((pose.frame, pose.ground_x, pose.support), (frame, x, support))
        self.assertEqual(walk.stop(1300).phase, Phase.WALKING)
        self.assertEqual(walk.advance(1599).phase, Phase.WALKING)
        self.assertEqual(walk.advance(1600).phase, Phase.SITTING_DOWN)
        self.assertEqual(walk.advance(2040).ground_x, 58)

    def test_turn_waits_for_contact_and_does_not_move_the_anchor(self):
        walk = Walk(-50, 100, 0)
        walk.walk_to(80, 0)
        self.assertEqual(walk.walk_to(-40, 650).facing, 1)
        pose = walk.advance(800)
        self.assertEqual((pose.phase, pose.ground_x, pose.facing), (Phase.TURNING, 16, 1))
        self.assertEqual(walk.advance(1249).ground_x, 16)
        self.assertEqual(walk.advance(1250).facing, -1)

    def test_retarget_during_turn_finishes_pose_without_duplicate_contact(self):
        walk = Walk(-50, 100, 0)
        contacts = []
        walk.on_contact = lambda now, x: contacts.append((now, x))
        walk.walk_to(80, 0)
        walk.walk_to(-40, 650)
        turn = walk.advance(800)
        self.assertEqual((turn.turn_to, turn.turn_support_frame), (-1, 4))
        self.assertEqual(walk.walk_to(75, 920).turn_to, -1)
        back = walk.advance(1250)
        self.assertEqual((back.phase, back.facing, back.turn_to, back.ground_x),
                         (Phase.TURNING, -1, 1, 16))
        moving = walk.advance(1700)
        self.assertEqual((moving.phase, moving.frame, moving.facing, moving.ground_x),
                         (Phase.WALKING, 0, 1, 16))
        self.assertEqual(contacts, [(400, 0), (800, 16)])
        walk.advance(2100)
        self.assertEqual(contacts[-1], (2100, 32))

    def test_short_final_step_and_bounds_when_frames_are_skipped(self):
        walk = Walk(-30, 30, 0)
        walk.walk_to(250, 0)
        pose = walk.advance(12_000)
        self.assertEqual((pose.phase, pose.ground_x), (Phase.SITTING, 30))

    def test_new_target_waits_for_sitting_transition(self):
        walk = Walk(0, 100, 10)
        walk.walk_to(12, 0)
        pose = walk.walk_to(80, 900)
        self.assertEqual((pose.phase, pose.ground_x), (Phase.SITTING_DOWN, 12))
        self.assertEqual(walk.advance(1240).phase, Phase.RISING)


class PropTests(unittest.TestCase):
    def test_note_release_survives_skipped_frames_but_is_not_replayed(self):
        props = Props()
        note = props.add(Kind.NOTE, "A", 10, ttl=2000, carry_for=300)
        self.assertFalse(props.open_note(note, "A"))
        placed, = props.advance(420)
        self.assertEqual((placed.id, placed.status), (note, Status.ON_GROUND))
        self.assertEqual(props.advance(420), ())
        self.assertFalse(props.open_note(note, "B"))
        self.assertTrue(props.open_note(note, "A"))
        self.assertFalse(props.open_note(note, "A"))

    def test_cancel_before_release_never_spawns_late(self):
        props = Props()
        props.add(Kind.NOTE, "A", 10, ttl=2000, carry_for=300)
        props.advance(299)
        props.cancel_carried("A")
        self.assertEqual(props.advance(800), ())
        self.assertEqual(props.visible_on("A"), ())

    def test_cleanup_after_release_and_toy_replacement_on_one_desk(self):
        props = Props()
        note = props.add(Kind.NOTE, "A", 10, ttl=1000, carry_for=100)
        props.advance(100)
        props.cancel_carried("A")
        self.assertEqual(props.visible_on("A")[0].id, note)
        old = props.add(Kind.TOY, "A", 9, ttl=100)
        other = props.add(Kind.TOY, "B", 8, ttl=300)
        new = props.add(Kind.TOY, "A", 7, ttl=400)
        self.assertFalse(props.remove(old, "A"))
        self.assertEqual([p.id for p in props.visible_on("B")], [other])
        props.advance(400)
        self.assertEqual([p.id for p in props.visible_on("A")], [note, new])
        self.assertEqual(props.visible_on("B"), ())

    def test_expired_item_does_not_spawn_when_clock_skips_both_events(self):
        props = Props()
        props.add(Kind.NOTE, "A", 0, ttl=300, carry_for=150)
        props.add(Kind.FOOTPRINT, "A", 1, ttl=250)
        self.assertEqual(props.advance(300), ())
        self.assertEqual(props.visible_on("A"), ())


class WalkPaceTests(unittest.TestCase):
    def test_long_target_runs_fast_but_brakes_only_at_a_contact(self):
        walk = Walk(0, 400, 0, allow_fast=True)
        walk.walk_to(200, 0)
        first = walk.advance(400)
        self.assertEqual((first.fast, first.frame, first.ground_x), (True, 0, 0))
        self.assertEqual((walk.advance(479).frame, walk.advance(480).frame), (0, 1))
        self.assertTrue(walk.advance(3279).fast)
        slower = walk.advance(3280)
        self.assertEqual((slower.fast, slower.frame, slower.ground_x), (False, 4, 144))
        self.assertEqual(walk.advance(3379).frame, 4)
        self.assertEqual(walk.advance(3380).frame, 5)
        self.assertEqual(walk.advance(6500).ground_x, 200)

    def test_retarget_changes_cadence_on_next_contact_without_ground_jump(self):
        walk = Walk(0, 400, 0, allow_fast=True)
        walk.walk_to(250, 0)
        before = walk.advance(600)
        self.assertEqual(walk.walk_to(29, 600), before)
        self.assertTrue(walk.advance(719).fast)
        contact = walk.advance(720)
        self.assertEqual((contact.fast, contact.ground_x, contact.support), (False, 16, "right"))
        self.assertEqual(walk.advance(1120).ground_x, 29)

    def test_pause_between_fast_steps_resumes_same_support_once(self):
        walk = Walk(0, 400, 0, allow_fast=True)
        contacts = []
        walk.on_contact = lambda now, x: contacts.append((now, x))
        walk.walk_to(250, 0)
        self.assertTrue(walk.pause_at_contact(480))
        paused = walk.advance(720)
        resumed = walk.walk_to(250, 2720)
        self.assertEqual((paused.frame, paused.ground_x, paused.support),
                         (resumed.frame, resumed.ground_x, resumed.support))
        self.assertTrue(resumed.fast)
        self.assertEqual(contacts, [(400, 0), (720, 16)])
