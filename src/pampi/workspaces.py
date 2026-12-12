"""Conservative workspace policy. Only an adapter can confirm a stable desk ID."""
from dataclasses import dataclass
from enum import Enum, auto


class Follow(Enum):
    ACTIVE = auto()
    PINNED = auto()


@dataclass(frozen=True)
class Decision:
    visible: bool
    interactive: bool
    desk: str | None
    reaction: str | None = None
    cancel_capture: bool = False


class Workspaces:
    STABILITY_MS = 250
    PEEK_MS = 450

    def __init__(self) -> None:
        self.available = False
        self.mode = Follow.ACTIVE
        self.home: str | None = None
        self.active: str | None = None
        self.candidate: str | None = None
        self.changed_at = 0
        self.overview = False
        self.transition = False
        self.now = 0
        self._slept_at_departure = False
        self._peek_until = 0

    def _time(self, now: int) -> None:
        if now < self.now:
            raise ValueError("monotonic clock moved backwards")
        self.now = now

    def attach(self, desk: str, now: int) -> None:
        """Current confirmed desk at startup is not an animated workspace switch."""
        self._time(now)
        if not desk:
            raise ValueError("empty workspace ID")
        self.available = True
        self._peek_until = 0
        self.active = desk
        self.candidate = None
        self.overview = self.transition = False
        self._slept_at_departure = False

    def detach(self, now: int) -> Decision:
        self._time(now)
        self.available = False
        self._peek_until = 0
        self.active = self.candidate = self.home = None
        self.mode = Follow.ACTIVE
        self.overview = self.transition = False
        self._slept_at_departure = False
        # The window's ordinary visibility setting still applies.
        return Decision(True, True, None, cancel_capture=True)

    def pin(self, now: int) -> bool:
        self._time(now)
        if not self.available or self.active is None or self._blocked:
            return False
        self.mode, self.home = Follow.PINNED, self.active
        self._slept_at_departure = False
        return True

    def follow(self, now: int) -> None:
        self._time(now)
        self.mode, self.home = Follow.ACTIVE, None
        self._slept_at_departure = False

    def remove(self, desk: str, now: int) -> None:
        self._time(now)
        if desk == self.home:
            self.follow(now)
        if desk == self.candidate:
            self.candidate = None
        if desk == self.active:
            self.active = None

    @property
    def _blocked(self) -> bool:
        return self.overview or self.transition or self.candidate is not None

    def begin_transition(self, now: int) -> Decision:
        self._time(now)
        if not self.available:
            return Decision(True, True, None)
        self.transition = True
        self._peek_until = 0
        self.candidate = None
        return Decision(False, False, self.active, cancel_capture=True)

    def overview_changed(self, shown: bool, now: int) -> Decision:
        self._time(now)
        if not self.available:
            return Decision(True, True, None)
        self.overview = shown
        if shown:
            self._peek_until = 0
            return Decision(False, False, self.active, cancel_capture=True)
        return self._snapshot()

    def confirmed(self, desk: str, now: int, *, sleeping: bool) -> Decision:
        self._time(now)
        if not self.available:
            return Decision(True, True, None)
        if not desk:
            raise ValueError("empty workspace ID")
        if not self._blocked and desk == self.active:
            return self._snapshot()
        if self.candidate != desk:
            self._peek_until = 0
            self.candidate = desk
            self.changed_at = now
            if (self.mode is Follow.PINNED and self.active == self.home
                    and desk != self.home):
                self._slept_at_departure = sleeping
        return Decision(False, False, self.active, cancel_capture=True)

    def end_transition(self, now: int) -> None:
        self._time(now)
        self.transition = False

    def _snapshot(self) -> Decision:
        visible = not self.available or (
            not self._blocked and self.active is not None
            and (self.mode is Follow.ACTIVE or self.active == self.home)
        )
        return Decision(visible, visible and self.now >= self._peek_until, self.active)

    def tick(self, now: int, *, sleeping: bool, settled_body: bool, quiet: bool = False,
             prefer_peek: bool = False, safe_edge: bool = False) -> Decision:
        self._time(now)
        if not self.available or self.candidate is None or self.overview or self.transition:
            return self._snapshot()
        if now - self.changed_at < self.STABILITY_MS or not settled_body:
            return self._snapshot()
        previous = self.active
        self.active, self.candidate = self.candidate, None
        pose = self._snapshot()
        if previous is None or previous == self.active or not pose.visible or quiet:
            return pose
        if self.mode is Follow.PINNED:
            reaction = "workspace_sleep_return" if sleeping and self._slept_at_departure else None
            self._slept_at_departure = False
        elif sleeping:
            reaction = None
        else:
            reaction = "workspace_peek" if prefer_peek and safe_edge else "workspace_ear"
        if reaction == "workspace_peek":
            self._peek_until = now + self.PEEK_MS
        return Decision(pose.visible, pose.interactive and now >= self._peek_until,
                        pose.desk, reaction)
