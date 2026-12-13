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


class WorkSceneTests(unittest.TestCase):
    def setUp(self):
        from pampi.work_signals import WorkScene
        self.s = WorkScene()
        self.s.configure(Source.BROWSER, True, 0)
        self.s.configure(Source.EDITOR, True, 0)

    def test_browser_is_one_shot_and_holds_last_frame(self):
        s = self.s
        self.assertEqual(s.signal(Source.BROWSER, ACTIVE, 10).frame, 0)
        self.assertEqual(s.signal(Source.BROWSER, ACTIVE, 410).frame, 3)
        self.assertEqual(s.advance(700).frame, 3)
        self.assertEqual(s.signal(Source.BROWSER, BLUR, 720).clip, "browser_blur")
        self.assertEqual(s.advance(1050).clip, "idle")

    def test_editor_switch_waits_for_nearest_contact(self):
        s = self.s
        self.assertEqual(s.signal(Source.EDITOR, ACTIVE, 10).clip, "coding")
        self.assertEqual(s.signal(Source.BROWSER, ACTIVE, 170).frame, 1)
        self.assertEqual(s.advance(289).frame, 1)
        self.assertEqual(s.advance(290).clip, "coding_stop")
        self.assertEqual(s.advance(649).frame, 2)
        self.assertEqual(s.advance(650).clip, "browser_input")

    def test_no_stale_browser_reaction_after_sleep_and_blur(self):
        s = self.s
        s.command(Event.SLEEP, 0)
        self.assertEqual(s.signal(Source.BROWSER, ACTIVE, 500).clip, "fall_asleep")
        self.assertEqual(s.advance(1000).clip, "sleep")
        s.signal(Source.BROWSER, BLUR, 1100)
        self.assertEqual(s.command(Event.WAKE, 1150).clip, "wake_short")
        self.assertEqual(s.advance(1750).clip, "idle")

    def test_request_yields_from_current_expression_and_checks_latest_source(self):
        for source in (Source.BROWSER, Source.EDITOR):
            with self.subTest(source=source):
                from pampi.work_signals import WorkScene

                work = WorkScene()
                work.configure(source, True, 0)
                work.command(Event.ASK_FOR_PETS, 0)
                work.command(Event.HOVER_HEAD, 700)
                hover = work.advance(820)
                self.assertEqual((hover.clip, hover.frame), ("beg_hover", 1))
                pose = work.signal(source, ACTIVE, 820)
                self.assertEqual((pose.clip, pose.frame), ("beg_yields_to_typing", 1))
                self.assertEqual(work.advance(1179).clip, "beg_yields_to_typing")
                expected = "coding" if source is Source.EDITOR else "browser_input"
                self.assertEqual(work.advance(1180).clip, expected)

                work = WorkScene()
                work.configure(source, True, 0)
                work.command(Event.ASK_FOR_PETS, 0)
                self.assertEqual(work.signal(source, ACTIVE, 500).frame, 0)
                work.signal(source, BLUR, 600)
                self.assertEqual(work.advance(980).clip, "idle")

    def test_request_timeout_respects_hover_without_extending_deadline(self):
        self.s.command(Event.ASK_FOR_PETS, 0)
        self.s.command(Event.HOVER_HEAD, 4550)
        self.assertEqual(self.s.advance(4699).frame, 1)
        pose = self.s.advance(4700)
        self.assertEqual((pose.clip, pose.frame), ("beg_yields_to_typing", 1))
        self.assertEqual(self.s.advance(5060).clip, "idle")

    def test_pet_reaction_does_not_resume_coding_without_activity(self):
        s = self.s
        s.signal(Source.EDITOR, ACTIVE, 10)
        self.assertEqual(s.command(Event.PET_HEAD, 30).clip, "coding_pet")
        s.signal(Source.EDITOR, BLUR, 100)
        self.assertEqual(s.advance(600).clip, "idle")

    def test_petting_waits_for_each_raised_stage_and_does_not_repeat(self):
        from pampi.work_signals import WorkScene

        for raised in (1, 3, 5):
            with self.subTest(raised=raised):
                work = WorkScene()
                work.configure(Source.EDITOR, True, 0)
                work.signal(Source.EDITOR, ACTIVE, 10)
                touch = 10 + raised * 140 + 15
                contact = 10 + (raised + 1) * 140
                first = work.command(Event.PET_HEAD, touch)
                self.assertEqual((first.clip, first.frame), ("coding", raised))
                self.assertEqual(work.command(Event.PET_HOLD_START, contact - 1), first)
                frame = work.advance(contact)
                self.assertEqual((frame.clip, frame.frame), ("coding_pet", 0))
                self.assertEqual(work.command(Event.PET_HOLD_END, contact + 115).frame, 1)
                self.assertEqual(work.command(Event.PET_HEAD, contact + 335).frame, 3)
                after = work.advance(contact + 440)
                self.assertEqual((after.clip, after.frame), ("coding", 0))

    def test_blur_and_source_switch_are_checked_after_pet_interlude(self):
        s = self.s
        s.signal(Source.EDITOR, ACTIVE, 10)
        s.command(Event.PET_HEAD, 170)
        self.assertEqual(s.signal(Source.EDITOR, BLUR, 200).frame, 1)
        self.assertEqual(s.advance(290).clip, "coding_pet")
        self.assertEqual(s.signal(Source.BROWSER, ACTIVE, 500).clip, "coding_pet")
        self.assertEqual(s.signal(Source.BROWSER, BLUR, 600).clip, "coding_pet")
        self.assertEqual(s.advance(730).clip, "idle")
        s.signal(Source.EDITOR, ACTIVE, 800)
        s.command(Event.PET_HEAD, 810)
        self.assertEqual(s.signal(Source.BROWSER, ACTIVE, 900).clip, "coding_pet")
        browser = s.advance(1250)
        self.assertEqual((browser.clip, browser.frame), ("browser_input", 0))

    def test_hiding_discards_waiting_pet_reaction(self):
        s = self.s
        s.signal(Source.EDITOR, ACTIVE, 10)
        s.command(Event.PET_HEAD, 170)
        self.assertFalse(s.command(Event.HIDE, 220).visible)
        self.assertNotEqual(s.command(Event.SHOW, 400).clip, "coding_pet")


class WorkDraftArtTests(unittest.TestCase):
    def test_coding_lifts_paw_only_on_two_distinct_frames_and_stops_on_support(self):
        from pampi.animation import SpriteBank, palette
        from pampi.work_signals import WorkScene

        bank = SpriteBank.load()
        self.assertIn("coding", SpriteBank.load(drafts=True).clips)
        ref_colors = palette(bank.reference)
        clip = bank.clips["coding"]
        self.assertEqual(len(clip), 6)
        for frame in clip + bank.clips["coding_stop"]:
            self.assertLessEqual(palette(frame), ref_colors)
        for i in (0, 2, 4):
            self.assertIs(clip[i], bank.reference)
        self.assertNotEqual(clip[1], clip[3])
        self.assertIs(bank.clips["coding_stop"][-1], bank.reference)
        pet = bank.clips["coding_pet"]
        self.assertIs(pet[0], bank.reference)
        self.assertIs(pet[-1], bank.reference)
        self.assertNotEqual(pet[1], pet[2])
        for frame in pet:
            self.assertLessEqual(palette(frame), ref_colors)
        work = WorkScene()
        work.configure(Source.EDITOR, True, 0)
        work.signal(Source.EDITOR, b'{"event":"activity"}', 0)
        lifting = work.advance(150)
        self.assertEqual((lifting.clip, lifting.frame), ("coding", 1))
        departing = work.signal(Source.EDITOR, b'{"event":"blur"}', 160)
        self.assertEqual((departing.clip, departing.frame), ("coding", 1))
        self.assertEqual(work.advance(280).clip, "coding_stop")
        self.assertEqual(work.advance(640).clip, "idle")

    def test_browser_ear_does_not_repeat_or_pop_to_an_unseen_pose_on_blur(self):
        from pampi.animation import SpriteBank, palette
        from pampi.work_signals import WorkScene

        bank = SpriteBank.load()
        enter, leave = bank.clips["browser_input"], bank.clips["browser_blur"]
        self.assertIs(enter[0], bank.reference)
        self.assertNotEqual(enter[2], enter[0])
        self.assertNotEqual(enter[2], bank.clips["coding"][1])
        self.assertLessEqual(palette(enter[2]), palette(bank.reference))
        self.assertIs(leave[0], enter[-1])
        self.assertIs(leave[-1], bank.reference)
        for t, expected in ((50, ("idle", 0)), (150, ("browser_blur", 1)), (250, ("browser_blur", 0))):
            work = WorkScene()
            work.configure(Source.BROWSER, True, 0)
            work.signal(Source.BROWSER, ACTIVE, 0)
            pose = work.signal(Source.BROWSER, BLUR, t)
            if t < 100:
                self.assertEqual(pose.clip, expected[0])
            else:
                self.assertEqual((pose.clip, pose.frame), expected)
                entry = 1 if t < 200 else 2
                self.assertIs(leave[pose.frame], enter[entry])
