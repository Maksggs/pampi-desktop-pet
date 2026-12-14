import json
import unittest

from pampi.workspace_feed import parse_snapshot


class WorkspaceFeedTests(unittest.TestCase):
    def setUp(self):
        self.data = {"schema": 1, "epoch": "session-1", "active": "desk-1",
                     "overview": False, "workspaces": ["desk-1", "desk-2"]}

    def test_namespace_survives_reordering_not_restart(self):
        first = parse_snapshot(json.dumps(self.data))
        self.data["workspaces"].reverse()
        self.assertEqual(parse_snapshot(json.dumps(self.data)), first)
        self.data["epoch"] = "session-2"
        self.assertNotEqual(parse_snapshot(json.dumps(self.data)).active, first.active)

    def test_bad_or_private_metadata_rejected(self):
        for changed in (
            {"active": "unknown"}, {"active": "../other"}, {"overview": 1}, {"schema": True},
            {"workspaces": ["desk-1", "desk-1"]}, {"window_title": "private"},
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                parse_snapshot(json.dumps(self.data | changed))
