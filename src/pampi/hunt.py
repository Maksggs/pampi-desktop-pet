"""Opt-in pointer game: continuous state only from events inside its own scene."""
from dataclasses import dataclass

from .game import Game, GamePose
from .jump import JumpPhase
from .motion import Phase


@dataclass(frozen=True)
class Leap:
    desk: str
    x: float
    landing_x: float
    aim: tuple[float, float]
    takes_off: int


class Hunt:
    DWELL = 1000
    COOLDOWN = 1800
    RADIUS = 100
    TOLERANCE = 6
    MAX_LEAP = 72

    def __init__(self) -> None:
        self.enabled = False
        self.sample: tuple[float, float] | None = None
        self.since = 0
        self.cooldown_until = 0
        self.armed = False
        self.leap: Leap | None = None
        self.missed = False
        self.aborted = False

    @staticmethod
    def _distance2(a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2

    def observe(self, point: tuple[float, float] | None, game: Game, now: int) -> None:
        if not self.enabled or point is None:
            self.clear(game, now)
            return
        if self.sample is None or self._distance2(point, self.sample) > self.TOLERANCE ** 2:
            if self.leap is not None:
                self._cancel_leap(game, now)
            self.sample, self.since, self.armed = point, now, True

    def clear(self, game: Game, now: int) -> None:
        self.sample, self.armed = None, False
        if self.leap is not None:
            self._cancel_leap(game, now)

    def _cancel_leap(self, game: Game, now: int) -> None:
        self.missed = True
        self.aborted |= now < self.leap.takes_off
        game.cancel_jump(now)

    def advance(self, game: Game, now: int, *, eligible: bool, floor: float) -> tuple[GamePose, str | None]:
        if not (eligible and self.enabled and game.ready):
            if self.sample is not None or (self.leap is not None and not self.missed):
                self.clear(game, now)
        pose = game.advance(now)
        if self.leap is not None:
            phase = pose.jump.phase
            if phase is JumpPhase.SITTING:
                leap, self.leap = self.leap, None
                self.cooldown_until = now + self.COOLDOWN
                if not self.aborted and game.desk == leap.desk and pose.motion.phase is Phase.SITTING:
                    game.motion.place_at_rest(leap.landing_x, now)
                    missed = self.missed or abs(leap.aim[0] - leap.landing_x) > 16
                    return game.advance(now), "miss" if missed else "landed"
                return pose, "withdrawn" if self.missed else None
            return pose, None
        if (eligible and self.enabled and game.ready and pose.action == "sitting" and self.armed
                and pose.note_place is None and self.sample is not None and now - self.since >= self.DWELL
                and now >= self.cooldown_until):
            x = pose.motion.ground_x
            if self._distance2(self.sample, (x, floor)) <= self.RADIUS ** 2 and game.request_jump(now):
                tx, ty = self.sample
                dx = max(-self.MAX_LEAP, min(self.MAX_LEAP, tx - x))
                landing = max(game.motion.lo, min(game.motion.hi, x + dx))
                if dx:
                    game.motion.facing = 1 if dx > 0 else -1
                self.leap = Leap(game.desk, x, landing, (tx, ty), game.jump.phase_ends_at)
                self.missed = self.aborted = self.armed = False
                return game.advance(now), None
        return pose, None

    def x_for(self, pose: GamePose) -> float:
        if self.leap is None:
            return pose.motion.ground_x
        phase = pose.jump.phase
        if phase in (JumpPhase.LANDING, JumpPhase.QUIET_SETTLE):
            return self.leap.landing_x
        if phase is JumpPhase.AIRBORNE:
            return self.leap.x + (self.leap.landing_x - self.leap.x) * pose.jump.progress
        return self.leap.x
