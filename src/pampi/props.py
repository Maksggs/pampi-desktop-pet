"""Local item lifecycle. No windows, file access or cursor manipulation."""
from dataclasses import dataclass, replace
from enum import Enum, auto


HANDOFF_MS = 220


class Kind(Enum):
    FOOTPRINT = auto()
    NOTE = auto()
    TOY = auto()


class Status(Enum):
    CARRIED = auto()
    ON_GROUND = auto()
    OPEN = auto()


@dataclass(frozen=True)
class Prop:
    id: int
    kind: Kind
    desk: str
    x: float
    status: Status
    expires: int
    release_at: int | None = None
    requested: bool = False
    handoff_start: int | None = None
    handoff_progress: float = 0.0

    def handoff_fraction(self, now: int) -> float:
        if self.release_at is None:
            return 0.0
        start = (self.handoff_start if self.handoff_start is not None
                 else self.release_at - HANDOFF_MS)
        fraction = min(1.0, max(0.0, (now - start) / max(1, self.release_at - start)))
        return self.handoff_progress + (1.0 - self.handoff_progress) * fraction


class Props:
    def __init__(self):
        self._now = 0
        self._next_id = 1
        self._items: dict[int, Prop] = {}

    def advance(self, now: int) -> tuple[Prop, ...]:
        """Return releases crossed since last tick, at most once per item."""
        if now < self._now:
            raise ValueError("monotonic clock moved backwards")
        self._now = now
        released = []
        for pid, item in tuple(self._items.items()):
            if now >= item.expires:
                del self._items[pid]
            elif item.release_at is not None and now >= item.release_at:
                placed = Prop(pid, item.kind, item.desk, item.x, Status.ON_GROUND, item.expires)
                self._items[pid] = placed
                released.append(placed)
        return tuple(released)

    def add(self, kind: Kind, desk: str, x: float, *, ttl: int, carry_for: int = 0,
            hold_note: bool = False) -> int:
        if hold_note and (kind is not Kind.NOTE or carry_for):
            raise ValueError("only a travelling note can wait for an explicit handoff")
        if not 0 <= carry_for < ttl or (carry_for and kind is Kind.FOOTPRINT):
            raise ValueError("invalid lifetime or release time")
        if kind is not Kind.FOOTPRINT:
            for pid, item in tuple(self._items.items()):
                if item.kind is kind and item.desk == desk:
                    del self._items[pid]
        pid = self._next_id
        self._next_id += 1
        self._items[pid] = Prop(
            pid, kind, desk, x,
            Status.CARRIED if carry_for or hold_note else Status.ON_GROUND,
            self._now + ttl, self._now + carry_for if carry_for else None,
        )
        return pid

    def visible_on(self, desk: str) -> tuple[Prop, ...]:
        return tuple(item for item in self._items.values() if item.desk == desk)

    def current(self, pid: int, desk: str) -> Prop | None:
        item = self._items.get(pid)
        return item if item is not None and item.desk == desk else None

    def pickup_toy(self, pid: int, desk: str) -> bool:
        item = self.current(pid, desk)
        if item is None or item.kind is not Kind.TOY or item.status is not Status.ON_GROUND:
            return False
        self._items[pid] = replace(item, status=Status.CARRIED)
        return True

    def offer_toy(self, pid: int, desk: str, x: float, *, delay: int) -> bool:
        item = self.current(pid, desk)
        if (item is None or item.kind is not Kind.TOY or item.status is not Status.CARRIED
                or item.release_at is not None or not 0 < delay < item.expires - self._now):
            return False
        self._items[pid] = replace(item, x=x, release_at=self._now + delay, handoff_start=self._now)
        return True

    def settle_toy(self, desk: str, x: float) -> None:
        for item in self.visible_on(desk):
            if item.kind is Kind.TOY and item.status is Status.CARRIED:
                self._items[item.id] = replace(item, x=x, status=Status.ON_GROUND, release_at=None)

    def mark_footprint(self, pid: int, desk: str) -> bool:
        item = self.current(pid, desk)
        if item is None or item.kind is not Kind.FOOTPRINT or item.status is not Status.ON_GROUND:
            return False
        self._items[pid] = replace(item, status=Status.OPEN)
        return True

    def deliver_note(self, pid: int, desk: str, x: float, *, delay: int, requested: bool) -> bool:
        item = self.current(pid, desk)
        if (item is None or item.kind is not Kind.NOTE or item.status is not Status.CARRIED
                or item.release_at is not None or not 0 < delay < item.expires - self._now):
            return False
        self._items[pid] = replace(item, x=x, release_at=self._now + delay,
                                   requested=requested, handoff_start=self._now)
        return True

    def request_note_placement(self, pid: int, desk: str, *, delay: int) -> bool:
        item = self.current(pid, desk)
        if (item is None or item.kind is not Kind.NOTE or item.status is not Status.CARRIED
                or item.release_at is None or item.requested or delay <= 0):
            return False
        self._items[pid] = replace(item, release_at=min(item.release_at, self._now + delay),
                                   requested=True, handoff_start=self._now,
                                   handoff_progress=item.handoff_fraction(self._now))
        return True

    def dismiss_note(self, pid: int, desk: str) -> bool:
        item = self.current(pid, desk)
        return (item is not None and item.kind is Kind.NOTE and item.status is not Status.CARRIED
                and self.remove(pid, desk))

    def open_note(self, pid: int, desk: str) -> bool:
        item = self._items.get(pid)
        if item is None or item.desk != desk or item.kind is not Kind.NOTE or item.status is not Status.ON_GROUND:
            return False
        self._items[pid] = Prop(pid, item.kind, desk, item.x, Status.OPEN, item.expires)
        return True

    def remove(self, pid: int, desk: str) -> bool:
        item = self._items.get(pid)
        if item is None or item.desk != desk:
            return False
        del self._items[pid]
        return True

    def cancel_carried(self, desk: str) -> None:
        for item in self.visible_on(desk):
            if item.status is Status.CARRIED:
                self.remove(item.id, desk)
