import unittest

from pampi.core import Event, Pet


class PetTests(unittest.TestCase):
    def sleep(self):
        pet = Pet()
        pet.handle(Event.SLEEP, 0)
        self.assertEqual(pet.pose(900).clip, "sleep")
        return pet

    def test_idle_slot_and_blink(self):
        pet = Pet()
        self.assertEqual(pet.pose(4299).clip, "idle")
        self.assertEqual(pet.pose(4300).clip, "blink")
        self.assertEqual(pet.pose(4370).frame, 1)
        self.assertEqual(pet.pose(4510).clip, "idle")

    def test_typing_does_not_wake(self):
        pet = self.sleep()
        pet.handle(Event.TYPING_START, 1000)
        self.assertEqual(pet.pose(4000).clip, "sleep")

    def test_short_and_long_wake_boundary(self):
        for time, expected in ((30_899, "wake_short"), (30_900, "stretch")):
            pet = self.sleep()
            self.assertEqual(pet.handle(Event.WAKE, time).clip, expected)

    def test_rest_is_contextual_and_locked(self):
        pet = self.sleep()
        self.assertEqual(pet.handle(Event.PET_HEAD, 950).clip, "rest_no_petting")
        self.assertEqual(pet.handle(Event.PET_HEAD, 1000).clip, "rest_no_petting")
        self.assertEqual(pet.handle(Event.PET_HEAD, 2000).clip, "sleep_tucked")
        self.assertEqual(pet.handle(Event.PET_HEAD, 10950).clip, "rest_already_tucked")
        self.assertEqual(pet.handle(Event.PET_HOLD_START, 11080).frame, 1)
        self.assertEqual(pet.handle(Event.TYPING_START, 11100).frame, 1)
        self.assertEqual(pet.handle(Event.PET_HOLD_END, 11120).frame, 1)
        self.assertEqual(pet.pose(11310).clip, "sleep_tucked")

    def test_explicit_wake_finishes_the_tucked_twitch(self):
        pet = self.sleep()
        pet.handle(Event.PET_HEAD, 950)
        pet.handle(Event.PET_HEAD, 10950)
        self.assertEqual(pet.handle(Event.WAKE, 11080).clip, "rest_already_tucked")
        self.assertEqual(pet.pose(11310).clip, "wake_short_tucked")

    def test_wake_before_body_lowers_uses_current_eyelid_phase(self):
        for at, first, duration in ((149, 1, 200), (150, 0, 300), (299, 0, 300)):
            pet = Pet()
            pet.handle(Event.SLEEP, 0)
            pose = pet.handle(Event.WAKE, at)
            self.assertEqual((pose.clip, pose.frame), ("wake_before_lie", first))
            self.assertEqual(pet.handle(Event.WAKE, at + 100).frame, first + 1)
            self.assertEqual(pet.pose(at + duration - 1).frame, 2)
            self.assertEqual(pet.pose(at + duration).clip, "idle")

    def test_touch_during_settling_does_not_restart_or_wake(self):
        for at, expected in ((149, "settling_pet_half"), (150, "settling_pet_closed"),
                             (300, "settling_pet"), (749, "settling_pet_curled")):
            with self.subTest(at=at):
                pet = Pet()
                pet.handle(Event.SLEEP, 0)
                self.assertEqual(pet.handle(Event.PET_HEAD, at).clip, expected)
                self.assertEqual(pet.handle(Event.PET_HEAD, at + 130).frame, 1)
                self.assertEqual(pet.handle(Event.TYPING_START, at + 200).clip, expected)
                self.assertEqual(pet.pose(at + 480).clip,
                                 "sleep_tucked" if expected.endswith("_curled") else "sleep")

    def test_wake_from_tucked_tail_uses_tucked_entry_for_short_and_long_sleep(self):
        for at, expected in ((30_899, "wake_short_tucked"), (30_900, "stretch_tucked")):
            pet = self.sleep()
            pet.handle(Event.PET_HEAD, 950)
            self.assertEqual(pet.pose(at).clip, "sleep_tucked")
            self.assertEqual(pet.handle(Event.WAKE, at).clip, expected)
        pet = Pet()
        pet.handle(Event.SLEEP, 0)
        pet.handle(Event.PET_HEAD, 650)
        self.assertEqual(pet.handle(Event.WAKE, 700).clip, "settling_pet_curled")
        self.assertEqual(pet.pose(1130).clip, "wake_short_tucked")

    def test_pending_explicit_wake_takes_precedence_over_touch(self):
        pet = Pet()
        pet.handle(Event.SLEEP, 0)
        pet.handle(Event.WAKE, 470)
        self.assertEqual(pet.handle(Event.PET_HEAD, 500).clip, "fall_asleep")
        self.assertEqual(pet.pose(900).clip, "wake_short")

    def test_touch_during_stretch_preserves_exact_frame_and_resumes_once(self):
        for tucked in (False, True):
            with self.subTest(tucked=tucked):
                pet = self.sleep()
                if tucked:
                    pet.handle(Event.PET_HEAD, 950)
                name = "stretch_tucked" if tucked else "stretch"
                self.assertEqual(pet.handle(Event.WAKE, 30900).clip, name)
                before = pet.pose(31250)
                self.assertEqual((before.clip, before.frame), (name, 2))
                self.assertEqual(pet.handle(Event.PET_HEAD, 31250), before)
                self.assertEqual(pet.handle(Event.PET_HOLD_START, 31300), before)
                self.assertEqual(pet.handle(Event.PET_HOLD_END, 31400), before)
                self.assertEqual(pet.handle(Event.TYPING_START, 31579), before)
                self.assertEqual(pet.pose(31580), before)
                self.assertEqual(pet.pose(31590).frame, 3)
                pet.handle(Event.PET_HEAD, 31600)
                self.assertEqual(pet.pose(31710).frame, 4)
                self.assertEqual(pet.pose(32220).clip, "idle")

    def test_wake_waits_for_ground_pose(self):
        pet = Pet()
        pet.handle(Event.SLEEP, 0)
        self.assertEqual(pet.handle(Event.WAKE, 470).clip, "fall_asleep")
        self.assertEqual(pet.pose(900).clip, "wake_short")

    def test_automatic_sleep_and_explicit_show(self):
        pet = Pet(auto_sleep_ms=1500)
        self.assertEqual(pet.pose(1500).clip, "doze_sitting")
        self.assertEqual(pet.pose(3150).clip, "sleep")
        self.assertFalse(pet.handle(Event.HIDE, 4000).visible)
        self.assertEqual(pet.handle(Event.SHOW, 4500).clip, "sleep")

    def test_lost_clock_is_rejected(self):
        pet = Pet(now=20)
        with self.assertRaises(ValueError):
            pet.pose(19)

    def test_hover_only_once_and_does_not_extend_beg_deadline(self):
        pet = Pet()
        self.assertEqual(pet.handle(Event.HOVER_HEAD, 0).clip, "idle")
        pet.handle(Event.ASK_FOR_PETS, 100)
        self.assertEqual(pet.handle(Event.HOVER_HEAD, 799).clip, "pet_me")
        self.assertEqual(pet.handle(Event.HOVER_HEAD, 800).clip, "beg_hover")
        self.assertEqual(pet.handle(Event.HOVER_HEAD, 900).frame, 1)
        self.assertEqual(pet.handle(Event.HOVER_HEAD, 1100).clip, "pet_me")
        self.assertEqual(pet.handle(Event.HOVER_HEAD, 4799).clip, "pet_me")
        self.assertEqual(pet.pose(4800).clip, "beg_yields_to_typing")

    def test_hold_ends_once_in_release_and_typing_releases_without_restart(self):
        pet = Pet()
        self.assertEqual(pet.handle(Event.PET_HOLD_START, 50).clip, "pet_hold")
        self.assertEqual(pet.pose(3000).clip, "pet_hold")
        self.assertEqual(pet.handle(Event.PET_HOLD_END, 3010).clip, "pet_release")
        self.assertEqual(pet.handle(Event.PET_HOLD_END, 3150).frame, 1)
        self.assertEqual(pet.pose(3450).clip, "idle")
        pet.handle(Event.PET_HOLD_START, 3600)
        self.assertEqual(pet.handle(Event.TYPING_START, 4000).clip, "pet_release")

    def test_hold_does_not_restart_the_rest_lock_or_replace_sleep(self):
        pet = self.sleep()
        self.assertEqual(pet.handle(Event.PET_HOLD_START, 950).clip, "rest_no_petting")
        self.assertEqual(pet.handle(Event.PET_HOLD_END, 960).clip, "rest_no_petting")
        self.assertEqual(pet.handle(Event.PET_HOLD_START, 2000).clip, "sleep_tucked")
        self.assertEqual(pet.rest_lock_until, 10950)

    def test_request_cannot_repeat_immediately_and_early_typing_does_not_flash_big_eyes(self):
        pet = Pet()
        pet.handle(Event.ASK_FOR_PETS, 10)
        pose = pet.handle(Event.TYPING_START, 100)
        self.assertEqual((pose.clip, pose.frame), ("idle", 0))
        pet.handle(Event.TYPING_STOP, 250)
        self.assertEqual(pet.handle(Event.ASK_FOR_PETS, 500).clip, "idle")
        self.assertEqual(pet.handle(Event.ASK_FOR_PETS, 8010).clip, "pet_me")
        pose = pet.handle(Event.PET_HEAD, 8400)
        self.assertEqual((pose.clip, pose.frame), ("pet_me_happy", 0))
        self.assertEqual(pet.pose(8950).clip, "idle")

    def test_idle_tail_is_a_one_shot_that_yields_to_people_and_work(self):
        for event, result in ((Event.PET_HEAD, "idle_pet_head"),
                              (Event.PET_TAIL, "idle_touch_tail"),
                              (Event.SLEEP, "fall_asleep"),
                              (Event.TYPING_START, "idle")):
            with self.subTest(event=event):
                pet = Pet()
                self.assertEqual(pet.pose(4300).clip, "blink")
                self.assertEqual(pet.pose(7200).clip, "tail_flick")
                self.assertEqual(pet.pose(7650).frame, 3)
                self.assertEqual(pet.handle(event, 7700).clip, result)
                if event == Event.TYPING_START:
                    self.assertEqual(pet.handle(Event.PET_TAIL, 7750).clip, "idle")
        pet = Pet()
        pet.pose(4300)
        self.assertEqual(pet.pose(7200).clip, "tail_flick")
        self.assertEqual(pet.pose(8100).clip, "idle")

    def test_tail_tap_does_not_restart_or_wake(self):
        pet = Pet()
        self.assertEqual(pet.handle(Event.PET_TAIL, 0).clip, "idle_touch_tail")
        self.assertEqual(pet.handle(Event.PET_TAIL, 250).frame, 2)
        self.assertEqual(pet.pose(400).clip, "idle")
        pet = self.sleep()
        self.assertEqual(pet.handle(Event.PET_TAIL, 1000).clip, "sleep")
