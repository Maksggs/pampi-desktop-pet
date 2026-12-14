"""Private, transport-independent input cues, with no keyboard or document access."""
from dataclasses import dataclass
from enum import Enum
import json

from .core import SETTLING_REACTIONS, CLIPS, Event, Pet


class Source(str, Enum):
    BROWSER = "browser"
    EDITOR = "vscode"


class Signal(str, Enum):
    ACTIVITY = "activity"
    PAUSE = "pause"
    BLUR = "blur"


def decode_signal(message: bytes) -> Signal:
    """One bounded JSON message; source identity must come from the adapter."""
    if type(message) is not bytes or not 1 <= len(message) <= 64:
        raise ValueError("invalid signal")
    try:
        pairs = json.loads(message.decode("ascii"), object_pairs_hook=list)
        if type(pairs) is not list or len(pairs) != 1 or type(pairs[0]) is not tuple:
            raise ValueError
        name, value = pairs[0]
        if name != "event" or type(value) is not str:
            raise ValueError
        return Signal(value)
    except (ValueError, RecursionError):
        raise ValueError("invalid signal") from None


@dataclass(frozen=True)
class Change:
    previous: Source | None
    current: Source | None


class ActivityRouter:
    def __init__(self, *, timeout_ms: int = 1700):
        if timeout_ms <= 0:
            raise ValueError("timeout must be positive")
        self.enabled: set[Source] = set()
        self.current: Source | None = None
        self.expires = 0
        self.now = 0
        self.timeout_ms = timeout_ms

    def _step(self, now: int) -> Source | None:
        if now < self.now:
            raise ValueError("monotonic clock moved backwards")
        previous = self.current
        self.now = now
        if self.current is not None and now >= self.expires:
            self.current = None
        return previous

    def _change(self, previous: Source | None) -> Change | None:
        return Change(previous, self.current) if previous is not self.current else None

    def configure(self, source: Source, enabled: bool, now: int) -> Change | None:
        previous = self._step(now)
        if enabled:
            self.enabled.add(source)
        else:
            self.enabled.discard(source)
            if self.current is source:
                self.current = None
        return self._change(previous)

    def clear(self, now: int) -> Change | None:
        previous = self._step(now)
        self.current = None
        return self._change(previous)

    def advance(self, now: int) -> Change | None:
        return self._change(self._step(now))

    def receive(self, source: Source, message: bytes, now: int) -> Change | None:
        if source not in self.enabled:
            return self.advance(now)
        signal = decode_signal(message)
        previous = self._step(now)
        if signal is Signal.ACTIVITY:
            self.current = source
            self.expires = now + self.timeout_ms
        elif self.current is source:
            self.current = None
        return self._change(previous)


def apply_to_pet(pet: Pet, change: Change | None, now: int) -> None:
    if change is not None and (change.previous is None or change.current is None):
        pet.handle(Event.TYPING_START if change.current is not None else Event.TYPING_STOP, now)


@dataclass(frozen=True)
class WorkPose:
    clip: str
    frame: int
    visible: bool


class WorkScene:
    """Arbitrate one work reaction with the existing sleep/petting state."""

    def __init__(self) -> None:
        self.pet = Pet()
        self.router = ActivityRouter()
        self.clip: str | None = None
        self.started = 0
        self.exit_at: int | None = None
        self.coding_pet_pending = False
        self.browser_pending = False
        self.suspended = False

    def suspend(self, suspended: bool, now: int) -> WorkPose:
        if suspended != self.suspended:
            self.suspended = suspended
            self._apply(self.router.clear(now), now)
            self._play(None, now)
            self.browser_pending = False
        return self.advance(now)

    def _play(self, clip: str | None, now: int) -> None:
        self.clip, self.started, self.exit_at = clip, now, None
        self.coding_pet_pending = False

    def _apply(self, change: Change | None, now: int) -> None:
        apply_to_pet(self.pet, change, now)
        if change is not None:
            self.browser_pending = (change.current is Source.BROWSER and self.pet.visible
                                    and self.pet.clip not in ("sleep", "sleep_tucked", "fall_asleep",
                                                              "rest_no_petting", "rest_already_tucked",
                                                              *SETTLING_REACTIONS))

    def configure(self, source: Source, enabled: bool, now: int) -> WorkPose:
        self._apply(self.router.configure(source, enabled, now), now)
        return self.advance(now)

    def signal(self, source: Source, message: bytes, now: int) -> WorkPose:
        if not self.suspended:
            self._apply(self.router.receive(source, message, now), now)
        return self.advance(now)

    def _coding_contact_at(self, now: int) -> int:
        cadence = CLIPS["coding"].frames[0]
        interval = (now - self.started) // cadence
        # Every odd frame has a lifted paw, including the last in the loop.
        return self.started + (interval + 1) * cadence if interval % 2 else now

    def command(self, event: Event, now: int) -> WorkPose:
        if event in (Event.PET_HEAD, Event.PET_HOLD_START, Event.PET_HOLD_END):
            pose = self.advance(now)
            if self.coding_pet_pending or self.clip == "coding_pet":
                return pose
            if pose.clip == "coding" and event is not Event.PET_HOLD_END:
                self.pet.last_contact = now
                self.coding_pet_pending = True
                self.exit_at = self._coding_contact_at(now)
                return self.advance(now)
        self.pet.handle(event, now)
        if event is Event.HIDE:
            self._play(None, now)
            self.browser_pending = False
        return self.advance(now)

    def advance(self, now: int) -> WorkPose:
        self._apply(self.router.advance(now), now)
        main = self.pet.pose(now)
        if not main.visible or main.clip not in ("idle", "blink"):
            self._play(None, now)
            return WorkPose(main.clip, main.frame, main.visible)
        source = self.router.current
        if self.clip == "coding":
            if self.coding_pet_pending or source is not Source.EDITOR:
                if self.exit_at is None:
                    self.exit_at = self._coding_contact_at(now)
                if now >= self.exit_at:
                    self._play("coding_pet" if self.coding_pet_pending else "coding_stop",
                               self.exit_at)
            else:
                self.exit_at = None
        elif self.clip == "browser_input" and source is not Source.BROWSER:
            frame = CLIPS["browser_input"].frame(now - self.started)
            if frame == 0:
                self._play(None, now)
            else:
                # A focus loss while leaning should restore from that pose,
                # not briefly show an ear that never finished perking.
                offset = CLIPS["browser_blur"].frames[0] if frame == 1 else 0
                self._play("browser_blur", now - offset)
        if self.clip in ("coding_stop", "browser_blur", "coding_pet"):
            if now - self.started >= CLIPS[self.clip].length:
                self._play(None, now)
        if self.clip is None:
            if source is Source.EDITOR:
                self._play("coding", now)
            elif source is Source.BROWSER and self.browser_pending:
                self._play("browser_input", now)
                self.browser_pending = False
        if self.clip is None:
            return WorkPose(main.clip, main.frame, main.visible)
        return WorkPose(self.clip, CLIPS[self.clip].frame(now - self.started), True)
