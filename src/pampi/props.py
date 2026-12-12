"""Local item lifecycle. No windows, file access or cursor manipulation."""
from dataclasses import dataclass
from enum import Enum, auto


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

    def add(self, kind: Kind, desk: str, x: float, *, ttl: int, carry_for: int = 0) -> int:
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
            Status.CARRIED if carry_for else Status.ON_GROUND,
            self._now + ttl, self._now + carry_for if carry_for else None,
        )
        return pid

    def visible_on(self, desk: str) -> tuple[Prop, ...]:
        return tuple(item for item in self._items.values() if item.desk == desk)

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
