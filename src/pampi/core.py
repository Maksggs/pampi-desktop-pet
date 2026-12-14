"""Deterministic, Qt-free behavior for the first playable Pampi baseline."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Final


class Event(Enum):
    PET_HEAD = auto()
    PET_TAIL = auto()
    PET_HOLD_START = auto()
    PET_HOLD_END = auto()
    HOVER_HEAD = auto()
    SLEEP = auto()
    WAKE = auto()
    ASK_FOR_PETS = auto()
    TYPING_START = auto()
    TYPING_STOP = auto()
    HIDE = auto()
    SHOW = auto()


@dataclass(frozen=True)
class Clip:
    frames: tuple[int, ...]
    loop: bool = False
    next_clip: str | None = "idle"

    @property
    def length(self) -> int:
        return sum(self.frames)

    def frame(self, elapsed: int) -> int:
        elapsed = elapsed % self.length if self.loop else min(elapsed, self.length - 1)
        for i, duration in enumerate(self.frames):
            if elapsed < duration:
                return i
            elapsed -= duration
        raise AssertionError("invalid clip timing")


SETTLING_REACTIONS: Final = ("settling_pet_half", "settling_pet_closed", "settling_pet",
                             "settling_pet", "settling_pet_curled", "settling_pet_curled")


CLIPS: Final = {
    "idle": Clip((200,) * 6, True, None),
    "blink": Clip((70,) * 3),
    "celebrate": Clip((90,) * 8),
    "trail_click": Clip((110,) * 4),
    "toy_offer": Clip((110,) * 4),
    "toy_pickup": Clip((110,) * 3),
    "toy_launch": Clip((80,) * 3),
    "note_place": Clip((110,) * 4),
    "delivery_dismiss": Clip((130,) * 4),
    "miss_comfort": Clip((110,) * 4),
    "tail_flick": Clip((150,) * 6),
    "doze_sitting": Clip((150,) * 5, next_clip="fall_asleep"),
    "fall_asleep": Clip((150,) * 6, next_clip="sleep"),
    "sleep": Clip((350,) * 4, True, None),
    "sleep_tucked": Clip((350,) * 4, True, None),
    "stretch": Clip((120, 120, 120, 120, 150, 120, 120, 120)),
    "wake_short": Clip((110,) * 4),
    "wake_short_tucked": Clip((110,) * 4),
    "stretch_tucked": Clip((120, 120, 120, 120, 150, 120, 120, 120)),
    "wake_early": Clip((100,) * 3),
    "wake_before_lie": Clip((100,) * 3),
    "pet_me": Clip((100,) * 7 + (4000,), next_clip="beg_yields_to_typing"),
    "pet_me_happy": Clip((110,) * 5),
    "beg_yields_to_typing": Clip((120,) * 4),
    "rest_no_petting": Clip((120, 120, 250, 120, 120, 120, 120), next_clip="sleep_tucked"),
    "rest_already_tucked": Clip((120, 120, 120), next_clip="sleep_tucked"),
    "settling_pet": Clip((120,) * 4, next_clip="sleep"),
    "settling_pet_half": Clip((120,) * 4, next_clip="sleep"),
    "settling_pet_closed": Clip((120,) * 4, next_clip="sleep"),
    "settling_pet_curled": Clip((120,) * 4, next_clip="sleep_tucked"),
    "idle_pet_head": Clip((110,) * 5),
    "idle_touch_tail": Clip((100,) * 4),
    "beg_hover": Clip((100,) * 3),
    "pet_hold": Clip((180,) * 2, True, None),
    "pet_release": Clip((110,) * 4),
    "browser_input": Clip((100,) * 4),
    "browser_blur": Clip((110,) * 3),
    "coding": Clip((140,) * 6, True, None),
    "coding_stop": Clip((120,) * 3),
    "coding_pet": Clip((110,) * 4),
}


@dataclass(frozen=True)
class Pose:
    clip: str
    frame: int
    visible: bool


class Pet:
    TAIL_INTERVAL_MS = 7_200
    STRETCH_TOUCH_PAUSE_MS = 330

    def __init__(self, now: int = 0, *, auto_sleep_ms: int = 60_000):
        self.now = now
        self.clip = "idle"
        self.started = now
        self.last_contact = now
        self.next_blink = now + 4_300
        self.next_tail = now + self.TAIL_INTERVAL_MS
        self.auto_sleep_ms = auto_sleep_ms
        self.sleep_started: int | None = None
        self.rest_lock_until = -1
        self.visible = True
        self.typing = False
        self.pending_wake = False
        self.hover_started: int | None = None
        self.ask_again_at = now
        self.stretch_pause_at: int | None = None
        self.stretch_touch_used = False

    def _play(self, clip: str, now: int) -> None:
        self.clip, self.started = clip, now
        self.hover_started = None
        self.stretch_pause_at = None
        self.stretch_touch_used = False
        if clip in ("sleep", "sleep_tucked"):
            if self.sleep_started is None:
                self.sleep_started = now
        elif clip in ("idle", "stretch", "stretch_tucked", "wake_short", "wake_short_tucked",
                      "wake_early", "wake_before_lie"):
            self.sleep_started = None
        if clip == "idle":
            self.next_blink = max(self.next_blink, now + 1_000)

    def _leave_beg(self, clip: str, now: int) -> None:
        # Don't flash widened eyes when attention or typing arrived before
        # the request's expressive pose was reached.
        early = CLIPS["pet_me"].frame(now - self.started) < 3
        self._play(clip, now - (CLIPS[clip].frames[0] if early else 0))

    def _beg_hover_frame(self, now: int) -> int | None:
        if self.hover_started is not None:
            elapsed = now - self.hover_started
            if 0 <= elapsed < CLIPS["beg_hover"].length:
                return CLIPS["beg_hover"].frame(elapsed)
        return None

    def _yield_beg(self, now: int) -> None:
        """Relax from the expression already on screen."""
        hover = self._beg_hover_frame(now)
        frame = CLIPS["pet_me"].frame(now - self.started)
        if hover is None and frame < 2:
            self._play("idle", now)  # She hasn't changed expression yet.
            return
        clip = "beg_yields_to_typing"
        half = hover == 1 if hover is not None else frame == 2
        offset = CLIPS[clip].frames[0] if half else 0
        self._play(clip, now - offset)

    def _advance(self, now: int) -> None:
        if now < self.now:
            raise ValueError("monotonic clock moved backwards")
        self.now = now
        if self.stretch_pause_at is not None:
            if now - self.stretch_pause_at < self.STRETCH_TOUCH_PAUSE_MS:
                return
            self.started += self.STRETCH_TOUCH_PAUSE_MS
            self.stretch_pause_at = None
        while not CLIPS[self.clip].loop:
            stop = self.started + CLIPS[self.clip].length
            if stop > now:
                break
            nxt = CLIPS[self.clip].next_clip
            if nxt is None:
                break
            if self.clip == "pet_me":
                self._yield_beg(stop)
                continue
            if nxt in ("sleep", "sleep_tucked") and self.pending_wake:
                self.pending_wake = False
                nxt = "wake_short_tucked" if nxt == "sleep_tucked" else "wake_short"
            self._play(nxt, stop)
        if self.clip == "idle" and self.visible and not self.typing:
            if now - self.last_contact >= self.auto_sleep_ms:
                self._play("doze_sitting", now)
            elif now >= self.next_blink:
                self.next_blink = now + 4_300
                self._play("blink", now)
            elif now >= max(self.next_tail, self.last_contact + 2_200):
                self.next_tail = now + self.TAIL_INTERVAL_MS
                self._play("tail_flick", now)

    def pose(self, now: int) -> Pose:
        self._advance(now)
        if self.clip == "pet_me":
            hover = self._beg_hover_frame(now)
            if hover is not None:
                return Pose("beg_hover", hover, self.visible)
        pose_time = self.stretch_pause_at if self.stretch_pause_at is not None else now
        return Pose(self.clip, CLIPS[self.clip].frame(pose_time - self.started), self.visible)

    def handle(self, event: Event, now: int) -> Pose:
        self._advance(now)
        if event is Event.HIDE:
            if self.clip in ("pet_hold", "tail_flick", "idle_touch_tail"):
                self._play("idle", now)
            self.visible = False
        elif event is Event.SHOW:
            self.visible = True
            self.last_contact = now
            self.next_tail = now + self.TAIL_INTERVAL_MS
        elif event is Event.TYPING_START:
            self.typing = True
            self.last_contact = now
            if self.clip == "pet_me":
                self._yield_beg(now)
            elif self.clip == "doze_sitting":
                self._play("wake_early", now)
            elif self.clip == "pet_hold":
                self._play("pet_release", now)
            elif self.clip in ("tail_flick", "idle_touch_tail"):
                self._play("idle", now)
        elif event is Event.TYPING_STOP:
            self.typing = False
            self.last_contact = now
            self.next_tail = now + self.TAIL_INTERVAL_MS
        elif not self.visible:
            return self.pose(now)
        elif event is Event.SLEEP:
            self.last_contact = now
            if self.clip in ("idle", "blink", "tail_flick", "idle_touch_tail", "doze_sitting", "pet_me"):
                self._play("fall_asleep", now)
        elif event is Event.WAKE:
            self.last_contact = now
            if self.clip == "doze_sitting":
                self._play("wake_early", now)
            elif self.clip == "fall_asleep" and CLIPS[self.clip].frame(now - self.started) < 2:
                # The body hasn't lowered yet. Reopen from the exact visible
                # eyelid pose instead of flashing a frame from another clip.
                eyelids = CLIPS[self.clip].frame(now - self.started)
                offset = 0 if eyelids == 1 else CLIPS["wake_before_lie"].frames[0]
                self._play("wake_before_lie", now - offset)
            elif self.clip in ("fall_asleep", "rest_no_petting", "rest_already_tucked", *SETTLING_REACTIONS):
                self.pending_wake = True
            elif self.clip in ("sleep", "sleep_tucked"):
                elapsed = now - self.sleep_started if self.sleep_started is not None else 0
                name = "wake_short" if elapsed < 30_000 else "stretch"
                self._play(name + ("_tucked" if self.clip == "sleep_tucked" else ""), now)
        elif event is Event.ASK_FOR_PETS:
            self.last_contact = now
            if self.clip in ("idle", "blink", "tail_flick") and not self.typing and now >= self.ask_again_at:
                self.ask_again_at = now + 8000
                self._play("pet_me", now)
        elif event is Event.HOVER_HEAD:
            if (self.clip == "pet_me" and self.hover_started is None
                    and now - self.started >= 700):
                # Overlay the look without changing the request's deadline.
                self.hover_started = now
        elif event is Event.PET_HOLD_END:
            if self.clip == "pet_hold":
                self.last_contact = now
                self._play("pet_release", now)
        elif event in (Event.PET_HEAD, Event.PET_TAIL, Event.PET_HOLD_START):
            self.last_contact = now
            head = event is not Event.PET_TAIL
            hold = event is Event.PET_HOLD_START
            if head and self.clip in ("stretch", "stretch_tucked"):
                # When the paws are planted in the stretch, hold the exact
                # current pose once. Never jump to a seated petting frame.
                if not self.stretch_touch_used and 2 <= CLIPS[self.clip].frame(now - self.started) <= 5:
                    self.stretch_pause_at = now
                    self.stretch_touch_used = True
            elif head and self.clip == "pet_me":
                if hold:
                    self._play("pet_hold", now)
                else:
                    self._leave_beg("pet_me_happy", now)
            elif head and self.clip == "fall_asleep" and not self.pending_wake:
                phase = CLIPS["fall_asleep"].frame(now - self.started)
                self._play(SETTLING_REACTIONS[phase], now)
            elif head and self.clip in ("sleep", "sleep_tucked"):
                if now >= self.rest_lock_until:
                    self.rest_lock_until = now + 10_000
                    self._play("rest_already_tucked" if self.clip == "sleep_tucked"
                               else "rest_no_petting", now)
            elif self.clip in ("idle", "blink", "tail_flick") or (head and self.clip == "idle_touch_tail"):
                if not head and self.typing:
                    return self.pose(now)
                name = ("pet_hold" if hold else "idle_pet_head") if head else "idle_touch_tail"
                if not head:
                    self.next_tail = now + self.TAIL_INTERVAL_MS
                self._play(name, now)
        return self.pose(now)
