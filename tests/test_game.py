import unittest

from pampi.game import Game
from pampi.jump import JumpPhase
from pampi.motion import Phase
from pampi.props import Status


class GameTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(0, 100, 25, desk="A")

    def test_explicit_opt_in_and_no_concurrent_walk_jump(self):
        g = self.game
        self.assertFalse(g.request_jump(0))
        self.assertIs(g.walk_to(80, 0).motion.phase, Phase.SITTING)
        g.set_enabled(True, 1)
        self.assertIs(g.walk_to(80, 1).motion.phase, Phase.RISING)
        self.assertFalse(g.request_jump(700))
        self.assertIsNone(g.note(700))

    def test_latest_intent_waits_for_landing(self):
        g = self.game
        g.set_enabled(True, 0)
        self.assertTrue(g.request_jump(0))
        self.assertIs(g.walk_to(90, 300).jump.phase, JumpPhase.AIRBORNE)
        self.assertIs(g.walk_to(3, 450).motion.phase, Phase.SITTING)
        pose = g.advance(600)
        self.assertEqual(pose.action, "rising")
        self.assertEqual(pose.motion.facing, -1)

    def test_workspace_switch_clears_queued_walk_preserves_landing(self):
        g = self.game
        g.set_enabled(True, 0)
        g.request_jump(0)
        g.walk_to(98, 210)
        self.assertIs(g.move_workspace("B", 300).jump.phase, JumpPhase.AIRBORNE)
        self.assertEqual(g.advance(480).action, "landing")
        self.assertEqual(g.advance(600).action, "sitting")
        self.assertIsNone(g.queued)

    def test_typing_cancels_note_before_but_not_after_release(self):
        g = self.game
        g.set_enabled(True, 0)
        first = g.note(0)
        self.assertEqual(g.advance(100).action, "carrying")
        self.assertFalse(g.click_item(first, 200))
        self.assertEqual(g.set_typing(True, 300).items, ())
        self.assertIsNone(g.toy(5, 800))
        g.set_typing(False, 800)
        new = g.note(800)
        placed, = g.set_typing(True, 1250).items
        self.assertEqual((placed.id, placed.status), (new, Status.ON_GROUND))
        self.assertTrue(g.click_item(new, 1250))

    def test_quiet_or_hide_clears_intent_and_preserves_safe_exit(self):
        g = self.game
        g.set_enabled(True, 0)
        g.request_jump(0)
        g.walk_to(85, 200)
        self.assertEqual(g.set_quiet(True, 300).action, "airborne")
        self.assertFalse(g.set_visible(False, 420).visible)
        self.assertEqual(g.advance(600).action, "quiet_settle")
        self.assertEqual(g.set_visible(True, 870).action, "sitting")
        self.assertIsNone(g.queued)

    def test_expired_deferred_target_does_not_restart_on_late_tick(self):
        g = self.game
        g.set_enabled(True, 0)
        g.request_jump(0)
        g.walk_to(90, 205)
        self.assertEqual(g.advance(2000).action, "sitting")
        self.assertEqual(g.motion.x, 25)

    def test_delayed_tick_catches_each_support_without_duplicates_and_expires(self):
        from pampi.props import Kind

        g = self.game
        g.set_enabled(True, 0)
        g.walk_to(60, 0)
        at_1200 = g.advance(1200)
        self.assertEqual([(i.x, i.expires) for i in at_1200.items],
                         [(25, 2800), (41, 3200), (57, 3600)])
        self.assertEqual(g.advance(1200).items, at_1200.items)
        first = at_1200.items[0].id
        self.assertTrue(g.click_item(first, 1200))
        self.assertFalse(g.click_item(first, 1250))
        self.assertFalse(g.dismiss_note(first, 1250))
        self.assertTrue(all(i.kind is Kind.FOOTPRINT for i in g.advance(2800).items))
        self.assertIsNone(g.props.current(first, "A"))
        self.assertEqual(g.advance(4001).items, ())

    def test_toy_pickup_has_one_contact_and_can_be_replaced_before_it(self):
        g = self.game
        g.set_enabled(True, 0)
        first = g.toy(25, 30)
        initial = g.advance(30)
        self.assertEqual(initial.toy_pickup, (first, 0))
        self.assertIs(g.props.current(first, "A").status, Status.ON_GROUND)
        second = g.toy(25, 130)
        self.assertIsNone(g.props.current(first, "A"))
        self.assertEqual(g.advance(349).toy_pickup, (second, 219))
        self.assertIs(g.props.current(second, "A").status, Status.ON_GROUND)
        self.assertEqual(g.advance(350).toy_pickup, (second, 220))
        self.assertIs(g.props.current(second, "A").status, Status.CARRIED)
        self.assertFalse(g.click_item(second, 400))
        self.assertIsNone(g.advance(460).toy_pickup)
        self.assertTrue(g.click_item(second, 460))

    def test_second_throw_replaces_first_pickup_and_offer_use_same_id(self):
        from pampi.props import Kind

        g = self.game
        g.set_enabled(True, 0)
        first = g.toy(80, 0)
        second = g.toy(40, 100)
        self.assertFalse(g.click_item(first, 100))
        toys = [i for i in g.advance(1570).items if i.kind is Kind.TOY]
        self.assertEqual([(i.id, i.status) for i in toys], [(second, Status.CARRIED)])
        self.assertTrue(g.click_item(second, 1570))
        self.assertFalse(g.click_item(second, 1670))
        self.assertIs(g.props.current(second, "A").status, Status.CARRIED)
        g.advance(1790)
        placed = g.props.current(second, "A")
        self.assertEqual((placed.x, placed.status), (85, Status.ON_GROUND))
        self.assertFalse(g.click_item(second, 1791))

    def test_item_actions_only_affect_their_desk(self):
        g = self.game
        g.set_enabled(True, 0)
        note = g.note(0)
        g.advance(440)
        toy = g.toy(25, 450)
        self.assertTrue(g.click_item(toy, 780))
        self.assertEqual(g.move_workspace("B", 880).items, ())
        self.assertFalse(g.dismiss_note(note, 880))
        self.assertFalse(g.click_item(toy, 880))
        g.move_workspace("A", 930)
        dropped = g.props.current(toy, "A")
        self.assertEqual((dropped.status, dropped.x), (Status.ON_GROUND, 25))
        self.assertTrue(g.dismiss_note(note, 930))
        self.assertFalse(g.dismiss_note(note, 931))
        self.assertFalse(g.click_item(note, 931))

    def test_head_touch_waits_for_support_and_resumes_without_rising_or_duplicate_print(self):
        from pampi.props import Kind

        g = self.game
        g.set_enabled(True, 0)
        g.walk_to(90, 0)
        self.assertTrue(g.attention_on_walk(475))
        self.assertFalse(g.attention_on_walk(500))
        self.assertIs(g.advance(799).motion.phase, Phase.WALKING)
        paused = g.advance(800)
        self.assertEqual((paused.motion.phase, paused.motion.frame, paused.motion.ground_x),
                         (Phase.STANDING_PAUSE, 4, 41))
        self.assertFalse(g.request_jump(900))
        self.assertEqual(g.advance(2799).motion, paused.motion)
        resumed = g.advance(2800)
        self.assertEqual((resumed.motion.phase, resumed.motion.frame, resumed.motion.ground_x),
                         (Phase.WALKING, 4, 41))
        footprints = [i.id for i in paused.items if i.kind is Kind.FOOTPRINT and i.x == 41]
        self.assertEqual(len(footprints), 1)
        self.assertEqual([i.id for i in resumed.items if i.kind is Kind.FOOTPRINT and i.x == 41],
                         footprints)
        self.assertEqual(g.advance(2810).motion.facing, 1)

    def test_attention_does_not_restore_stale_route_after_workspace_or_new_target(self):
        g = self.game
        g.set_enabled(True, 0)
        g.walk_to(90, 0)
        g.attention_on_walk(450)
        self.assertIs(g.advance(800).motion.phase, Phase.STANDING_PAUSE)
        g.walk_to(4, 810)
        self.assertIs(g.advance(810).motion.phase, Phase.TURNING)
        g.move_workspace("B", 850)
        g.advance(4500)
        self.assertIs(g.motion.phase, Phase.SITTING)
        self.assertEqual(g.motion.x, 41)

    def test_attention_preserves_same_target_toy_or_drops_expired_intent(self):
        from pampi.props import Kind

        g = self.game
        g.set_enabled(True, 0)
        pid = g.toy(60, 0)
        g.attention_on_walk(450)
        pause = g.advance(850)
        self.assertEqual([i.id for i in pause.items if i.kind is Kind.TOY], [pid])
        resume = g.advance(2800)
        self.assertEqual([i.id for i in resume.items if i.kind is Kind.TOY], [pid])
        arrived = g.advance(5000)
        toy, = [i for i in arrived.items if i.kind is Kind.TOY]
        self.assertEqual((toy.id, toy.status), (pid, Status.CARRIED))
        other = Game(0, 100, 25)
        other.set_enabled(True, 0)
        other.walk_to(90, 0)
        other.attention_on_walk(450)
        self.assertIs(other.advance(6000).motion.phase, Phase.SITTING_DOWN)
        self.assertEqual(other.advance(6500).motion.ground_x, 41)

    def test_pick_up_from_last_walking_contact_cancels_the_route(self):
        g = self.game
        g.set_enabled(True, 0)
        g.walk_to(41, 0)
        self.assertTrue(g.prepare_lift(450))
        self.assertIsNone(g.lift_if_supported(799))
        self.assertEqual(g.lift_if_supported(800), 41)
        self.assertIsNone(g.lift_if_supported(800))
        g.motion.place_at_rest(75, 1200)
        g.advance(4000)
        self.assertEqual(g.motion.x, 75)
        self.assertIsNone(g.motion.destination)

    def test_double_far_toy_throw_keeps_only_last_target_at_fast_pace(self):
        from pampi.props import Kind

        g = Game(0, 400, 0, fast_walk=True)
        g.set_enabled(True, 0)
        first = g.toy(310, 0)
        self.assertTrue(g.advance(410).motion.fast)
        second = g.toy(250, 510)
        self.assertNotEqual(first, second)
        self.assertTrue(g.advance(720).motion.fast)
        self.assertEqual(g.motion.destination, 250)
        items = [i for i in g.advance(9500).items if i.kind is Kind.TOY]
        self.assertEqual([(i.id, i.status) for i in items], [(second, Status.CARRIED)])

    def test_requesting_a_carried_note_changes_deadline_once_but_does_not_open_it(self):
        g = self.game
        g.set_enabled(True, 0)
        note = g.note(0, carry_for=1000)
        self.assertTrue(g.place_carried_note(note, 150))
        self.assertFalse(g.place_carried_note(note, 200))
        self.assertFalse(g.click_item(note, 259))
        item, = g.advance(260).items
        self.assertEqual((item.id, item.status), (note, Status.ON_GROUND))
        self.assertFalse(g.place_carried_note(note, 261))
        self.assertTrue(g.click_item(note, 261))
        self.assertTrue(g.dismiss_note(note, 262))
        self.assertEqual(g.advance(1200).items, ())

    def test_quiet_after_handoff_cancels_only_an_unreleased_note(self):
        g = self.game
        g.set_enabled(True, 0)
        first = g.note(0, carry_for=1000)
        self.assertTrue(g.place_carried_note(first, 150))
        g.set_quiet(True, 259)
        self.assertEqual(g.advance(500).items, ())
        g.set_quiet(False, 501)
        second = g.note(502)
        g.place_carried_note(second, 600)
        item, = g.set_quiet(True, 710).items
        self.assertEqual((item.id, item.status), (second, Status.ON_GROUND))

    def test_delivery_keeps_one_note_until_a_grounded_handoff(self):
        g = self.game
        g.set_enabled(True, 0)
        pid = g.deliver_note(0)
        self.assertIsNotNone(pid)
        self.assertIs(g.advance(450).motion.phase, Phase.WALKING)
        self.assertFalse(g.click_item(pid, 450))
        self.assertIs(g.advance(1200).motion.phase, Phase.SITTING_DOWN)
        self.assertIs(g.props.current(pid, "A").status, Status.CARRIED)
        self.assertEqual(g.advance(1640).note_place, (pid, 0))
        self.assertEqual(g.props.current(pid, "A").release_at, 1860)
        self.assertEqual(g.advance(1750).note_place, (pid, 110))
        self.assertIs(g.props.current(pid, "A").status, Status.CARRIED)
        placed = g.advance(1860)
        self.assertEqual(placed.note_place, (pid, 220))
        poses = placed.items
        self.assertIn(pid, [p.id for p in poses])
        self.assertIs(g.props.current(pid, "A").status, Status.ON_GROUND)
        self.assertTrue(g.click_item(pid, 1861))
        self.assertIsNone(g.advance(1861).note_place)
        self.assertFalse(g.click_item(pid, 1862))

    def test_delivery_click_waits_for_support_and_desk_departure_cancels(self):
        g = self.game
        g.set_enabled(True, 0)
        pid = g.deliver_note(0)
        self.assertTrue(g.place_carried_note(pid, 550))
        self.assertFalse(g.place_carried_note(pid, 560))
        self.assertIs(g.advance(799).motion.phase, Phase.WALKING)
        contact = g.advance(800)
        self.assertEqual(contact.motion.ground_x, 41)
        self.assertIs(contact.motion.phase, Phase.SITTING_DOWN)
        g.advance(1240)
        self.assertEqual(g.props.current(pid, "A").release_at, 1350)
        self.assertIsNone(g.move_workspace("B", 1300).note_place)
        self.assertIsNone(g.advance(1600).note_place)
        self.assertIsNone(g.props.current(pid, "B"))
        self.assertIsNone(g.props.current(pid, "A"))
