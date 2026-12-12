"""Deterministic, Qt-free behavior for the first playable Pampi baseline."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Final


class Event(Enum):
    PET_HEAD = auto()
    PET_TAIL = auto()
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


CLIPS: Final = {
    "idle": Clip((200,) * 6, True, None),
    "blink": Clip((70,) * 3),
    "doze_sitting": Clip((150,) * 5, next_clip="fall_asleep"),
    "fall_asleep": Clip((150,) * 6, next_clip="sleep"),
    "sleep": Clip((350,) * 4, True, None),
    "sleep_tucked": Clip((350,) * 4, True, None),
    "stretch": Clip((120, 120, 120, 120, 150, 120, 120, 120)),
    "wake_short": Clip((110,) * 4),
    "wake_early": Clip((100,) * 3),
    "pet_me": Clip((100,) * 7 + (4000,), next_clip="beg_yields_to_typing"),
    "pet_me_happy": Clip((110,) * 5),
    "beg_yields_to_typing": Clip((120,) * 4),
    "rest_no_petting": Clip((120, 120, 250, 120, 120, 120, 120), next_clip="sleep_tucked"),
    "settling_pet": Clip((120,) * 4, next_clip="sleep"),
    "idle_pet_head": Clip((110,) * 5),
    "idle_touch_tail": Clip((100,) * 4),
}


@dataclass(frozen=True)
class Pose:
    clip: str
    frame: int
    visible: bool


class Pet:
    def __init__(self, now: int = 0, *, auto_sleep_ms: int = 60_000):
        self.now = now
        self.clip = "idle"
        self.started = now
        self.last_contact = now
        self.next_blink = now + 4_300
        self.auto_sleep_ms = auto_sleep_ms
        self.sleep_started: int | None = None
        self.rest_lock_until = -1
        self.visible = True
        self.typing = False
        self.pending_wake = False

    def _play(self, clip: str, now: int) -> None:
        self.clip, self.started = clip, now
        if clip in ("sleep", "sleep_tucked"):
            if self.sleep_started is None:
                self.sleep_started = now
        elif clip in ("idle", "stretch", "wake_short", "wake_early"):
            self.sleep_started = None
        if clip == "idle":
            self.next_blink = max(self.next_blink, now + 1_000)

    def _advance(self, now: int) -> None:
        if now < self.now:
            raise ValueError("monotonic clock moved backwards")
        self.now = now
        while not CLIPS[self.clip].loop:
            stop = self.started + CLIPS[self.clip].length
            if stop > now:
                break
            nxt = CLIPS[self.clip].next_clip
            if nxt is None:
                break
            if nxt in ("sleep", "sleep_tucked") and self.pending_wake:
                self.pending_wake = False
                nxt = "wake_short"
            self._play(nxt, stop)
        if self.clip == "idle" and self.visible and not self.typing:
            if now - self.last_contact >= self.auto_sleep_ms:
                self._play("doze_sitting", now)
            elif now >= self.next_blink:
                self.next_blink = now + 4_300
                self._play("blink", now)

    def pose(self, now: int) -> Pose:
        self._advance(now)
        return Pose(self.clip, CLIPS[self.clip].frame(now - self.started), self.visible)

    def handle(self, event: Event, now: int) -> Pose:
        self._advance(now)
        if event is Event.HIDE:
            self.visible = False
        elif event is Event.SHOW:
            self.visible = True
            self.last_contact = now
        elif event is Event.TYPING_START:
            self.typing = True
            self.last_contact = now
            if self.clip == "pet_me":
                self._play("beg_yields_to_typing", now)
            elif self.clip == "doze_sitting":
                self._play("wake_early", now)
        elif event is Event.TYPING_STOP:
            self.typing = False
            self.last_contact = now
        elif not self.visible:
            return self.pose(now)
        elif event is Event.SLEEP:
            self.last_contact = now
            if self.clip in ("idle", "blink", "doze_sitting", "pet_me"):
                self._play("fall_asleep", now)
        elif event is Event.WAKE:
            self.last_contact = now
            if self.clip == "doze_sitting":
                self._play("wake_early", now)
            elif self.clip == "fall_asleep" and CLIPS[self.clip].frame(now - self.started) < 2:
                self._play("wake_early", now)
            elif self.clip in ("fall_asleep", "rest_no_petting", "settling_pet"):
                self.pending_wake = True
            elif self.clip in ("sleep", "sleep_tucked"):
                elapsed = now - self.sleep_started if self.sleep_started is not None else 0
                self._play("wake_short" if elapsed < 30_000 else "stretch", now)
        elif event is Event.ASK_FOR_PETS:
            self.last_contact = now
            if self.clip in ("idle", "blink") and not self.typing:
                self._play("pet_me", now)
        elif event in (Event.PET_HEAD, Event.PET_TAIL):
            self.last_contact = now
            if event is Event.PET_HEAD and self.clip == "pet_me":
                self._play("pet_me_happy", now)
            elif event is Event.PET_HEAD and self.clip == "fall_asleep":
                self._play("settling_pet", now)
            elif event is Event.PET_HEAD and self.clip in ("sleep", "sleep_tucked"):
                if now >= self.rest_lock_until:
                    self.rest_lock_until = now + 10_000
                    self._play("rest_no_petting", now)
            elif self.clip in ("idle", "blink"):
                self._play("idle_pet_head" if event is Event.PET_HEAD else "idle_touch_tail", now)
        return self.pose(now)
