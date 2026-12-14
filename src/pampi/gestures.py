"""One local press resolves to exactly one meaning; no system input hooks."""
from dataclasses import dataclass
from enum import Enum, auto


class Gesture(Enum):
    PENDING = auto()
    CLICK = auto()
    HOLD = auto()
    DRAG = auto()


@dataclass
class Press:
    HOLD_MS = 300
    RADIUS = 8

    x: float
    y: float
    started: int
    kind: Gesture = Gesture.PENDING

    def near(self, x: float, y: float) -> bool:
        return (x - self.x) ** 2 + (y - self.y) ** 2 <= self.RADIUS ** 2

    def track(self, x: float, y: float, now: int) -> Gesture:
        if self.kind is Gesture.PENDING:
            # At the timeout the hold has already begun. Motion observed before
            # that timeout wins; exactly 8 px is still within the dead zone.
            if now - self.started >= self.HOLD_MS:
                self.kind = Gesture.HOLD
            elif not self.near(x, y):
                self.kind = Gesture.DRAG
        return self.kind

    def release(self, x: float, y: float, now: int) -> Gesture:
        if self.track(x, y, now) is Gesture.PENDING:
            self.kind = Gesture.CLICK
        return self.kind


@dataclass
class Carry:
    x: float
    y: float
    dx: float
    dy: float
    floor: float
    lo: float
    hi: float
    ceiling: float
    landed_from: float = 0
    released: int | None = None
    lifted_at: int = 0

    @classmethod
    def from_press(cls, press: Press, x: float, floor: float, lo: float,
                   hi: float, ceiling: float, *, lifted_at: int | None = None) -> "Carry":
        return cls(x, floor, x - press.x, floor - press.y, floor, lo, hi, ceiling,
                   lifted_at=press.started if lifted_at is None else lifted_at)

    def follow(self, px: float, py: float) -> None:
        if self.released is None:
            self.x = min(self.hi, max(self.lo, px + self.dx))
            self.y = min(self.floor, max(self.ceiling, py + self.dy))

    def drop(self, now: int) -> None:
        if self.released is None:
            self.released, self.landed_from = now, self.y

    def art_phase(self, now: int) -> tuple[int, int | None]:
        """(Held pose index, drop age); short drags do not fake a full pickup."""
        pickup_time = now if self.released is None else self.released
        picked = min(3, max(0, (pickup_time - self.lifted_at) // 100))
        return picked, None if self.released is None else max(0, now - self.released)

    def pose(self, now: int) -> tuple[float, float, str | None]:
        if self.released is None:
            return self.x, self.y, "перенос"
        age = now - self.released
        safe_margin = min(8.0, (self.hi - self.lo) / 2)
        settled_x = min(self.hi - safe_margin, max(self.lo + safe_margin, self.x))
        if age >= 450:
            return settled_x, self.floor, None
        progress = min(1.0, age / 180)
        settle = max(0.0, (age - 180) / 270)
        return (self.x + (settled_x - self.x) * settle,
                self.landed_from + (self.floor - self.landed_from) * progress ** 2, "посадка")
