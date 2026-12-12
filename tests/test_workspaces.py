import unittest

from pampi.workspaces import Follow, Workspaces


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.ws = Workspaces()
        self.ws.attach("desk-A", 0)

    def tick(self, at, **args):
        return self.ws.tick(at, **({"sleeping": False, "settled_body": True} | args))

    def test_quick_switch_reacts_once_at_final_desk_without_focus_cues(self):
        w = self.ws
        self.assertTrue(w.confirmed("desk-B", 100, sleeping=False).cancel_capture)
        w.confirmed("desk-C", 220, sleeping=False)
        self.assertFalse(self.tick(469).visible)
        self.assertEqual(self.tick(470).reaction, "workspace_ear")
        result = self.tick(471)
        self.assertIsNone(result.reaction)
        self.assertEqual(result.desk, "desk-C")

    def test_cancelled_swipe_and_overview_are_silent(self):
        w = self.ws
        w.overview_changed(True, 40)
        w.begin_transition(50)
        w.confirmed("desk-B", 60, sleeping=False)
        w.confirmed("desk-A", 90, sleeping=False)
        self.assertFalse(self.tick(450).interactive)
        w.end_transition(500)
        self.assertFalse(self.tick(505).visible)
        w.overview_changed(False, 520)
        result = self.tick(520)
        self.assertTrue(result.visible)
        self.assertIsNone(result.reaction)

    def test_pinned_sleep_is_preserved(self):
        w = self.ws
        self.assertTrue(w.pin(1))
        w.confirmed("desk-B", 100, sleeping=True)
        self.assertFalse(self.tick(350, sleeping=True).visible)
        w.confirmed("desk-A", 500, sleeping=True)
        self.assertEqual(self.tick(750, sleeping=True).reaction, "workspace_sleep_return")
        self.assertIsNone(self.tick(751, sleeping=True).reaction)

    def test_follow_sleep_quiet_and_unsafe_edge(self):
        w = self.ws
        w.confirmed("desk-B", 1, sleeping=True)
        self.assertIsNone(self.tick(260, sleeping=True).reaction)
        w.confirmed("desk-C", 270, sleeping=False)
        self.assertIsNone(self.tick(520, quiet=True).reaction)
        w.confirmed("desk-D", 530, sleeping=False)
        self.assertEqual(self.tick(780, prefer_peek=True, safe_edge=False).reaction, "workspace_ear")
        w.confirmed("desk-A", 790, sleeping=False)
        pose = self.tick(1040, prefer_peek=True, safe_edge=True)
        self.assertEqual(pose.reaction, "workspace_peek")
        self.assertFalse(pose.interactive)
        self.assertFalse(self.tick(1489).interactive)
        self.assertTrue(self.tick(1490).interactive)

    def test_delay_until_landing_and_skip_effect_on_adapter_loss(self):
        w = self.ws
        w.confirmed("desk-B", 1, sleeping=False)
        self.assertFalse(self.tick(800, settled_body=False).visible)
        self.assertTrue(self.tick(900).visible)
        w.confirmed("desk-C", 1000, sleeping=False)
        self.assertTrue(w.detach(1010).visible)
        self.assertIsNone(self.tick(1500).reaction)
        self.assertFalse(w.pin(1500))

    def test_deleted_home_does_not_create_new_workspace_or_replay_arrival(self):
        w = self.ws
        w.pin(0)
        w.confirmed("desk-B", 1, sleeping=False)
        self.assertFalse(self.tick(251).visible)
        w.remove("desk-A", 252)
        self.assertIs(w.mode, Follow.ACTIVE)
        self.assertTrue(self.tick(253).visible)
        self.assertIsNone(self.tick(253).reaction)
