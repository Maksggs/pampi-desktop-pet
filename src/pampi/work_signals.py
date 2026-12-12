"""Private, transport-independent input cues, with no keyboard or document access."""
from dataclasses import dataclass
from enum import Enum
import json

from .core import Event, Pet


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
