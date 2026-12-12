import unittest

from pampi.core import Event, Pet
from pampi.work_signals import ActivityRouter, Change, Source, apply_to_pet, decode_signal


ACTIVE = b'{"event":"activity"}'
BLUR = b'{"event":"blur"}'
PAUSE = b'{"event":"pause"}'


class WorkSignalTests(unittest.TestCase):
    def test_idle_sources_default_off_and_can_be_enabled_separately(self):
        r = ActivityRouter()
        self.assertIsNone(r.receive(Source.EDITOR, ACTIVE, 1))
        r.configure(Source.BROWSER, True, 2)
        self.assertIsNone(r.receive(Source.EDITOR, ACTIVE, 3))
        self.assertEqual(r.receive(Source.BROWSER, ACTIVE, 4), Change(None, Source.BROWSER))
        self.assertEqual(r.configure(Source.BROWSER, False, 5), Change(Source.BROWSER, None))

    def test_latest_focus_wins_and_old_blur_is_ignored(self):
        r = ActivityRouter()
        r.configure(Source.EDITOR, True, 0)
        r.configure(Source.BROWSER, True, 0)
        r.receive(Source.EDITOR, ACTIVE, 10)
        self.assertEqual(r.receive(Source.BROWSER, ACTIVE, 11), Change(Source.EDITOR, Source.BROWSER))
        self.assertIsNone(r.receive(Source.EDITOR, BLUR, 12))
        self.assertEqual(r.receive(Source.BROWSER, PAUSE, 13), Change(Source.BROWSER, None))

    def test_timeout_updates_once_and_rejects_reversed_clock(self):
        r = ActivityRouter(timeout_ms=100)
        r.configure(Source.EDITOR, True, 0)
        r.receive(Source.EDITOR, ACTIVE, 10)
        self.assertIsNone(r.receive(Source.EDITOR, ACTIVE, 70))
        self.assertIsNone(r.advance(169))
        self.assertEqual(r.advance(170), Change(Source.EDITOR, None))
        self.assertIsNone(r.advance(171))
        with self.assertRaises(ValueError):
            r.advance(170)

    def test_private_contract_rejects_unknown_extra_and_repeated_fields(self):
        for message in (
            b'{"event":"activity","text":"a"}', b'{"event":"activity","url":"x"}',
            b'{"event":"activity","file":"x"}', b'{"event":"activity","event":"blur"}',
            b'{"event":"keypress"}', b'[["event","activity"]]', b'{"event":1}',
            b'{"event":"activity"}' + b' ' * 65, b'',
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, "invalid signal"):
                    decode_signal(message)

    def test_activity_does_not_interrupt_rest(self):
        r, p = ActivityRouter(), Pet()
        p.handle(Event.SLEEP, 0)
        r.configure(Source.EDITOR, True, 0)
        apply_to_pet(p, r.receive(Source.EDITOR, ACTIVE, 500), 500)
        self.assertTrue(p.typing)
        self.assertEqual(p.pose(1100).clip, "sleep")
        apply_to_pet(p, r.receive(Source.EDITOR, BLUR, 1200), 1200)
        self.assertFalse(p.typing)
        self.assertEqual(p.pose(1200).clip, "sleep")
