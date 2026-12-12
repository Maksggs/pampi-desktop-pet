"""One body clip at a time; a quiet-mode change never interrupts airtime."""
from dataclasses import dataclass
from enum import Enum, auto


class JumpPhase(Enum):
    SITTING = auto()
    CROUCH = auto()
    AIRBORNE = auto()
    LANDING = auto()
    WITHDRAW = auto()
    QUIET_SETTLE = auto()
    CHEER = auto()


@dataclass(frozen=True)
class JumpPose:
    phase: JumpPhase
    frame: int
    progress: float = 0.0
    from_crouch: int | None = None

    def cheer_lift(self) -> int:
        if self.phase is not JumpPhase.CHEER:
            return 0
        flight = (self.progress * 8 - 2) / 3
        return round(max(0.0, 4 * flight * (1 - flight)) * 18)


class Jump:
    _fps = {
        JumpPhase.CROUCH: (2, 100),
        JumpPhase.AIRBORNE: (2, 100),
        JumpPhase.LANDING: (2, 100),
        JumpPhase.WITHDRAW: (3, 100),
        JumpPhase.QUIET_SETTLE: (3, 90),
        JumpPhase.CHEER: (8, 90),
    }

    def __init__(self) -> None:
        self.phase = JumpPhase.SITTING
        self.quiet = False
        self.now = self.started = 0
        self._withdraw_from: int | None = None

    def _enter(self, phase: JumpPhase, at: int) -> None:
        self.phase, self.started = phase, at

    @property
    def phase_ends_at(self) -> int:
        count, frame_ms = self._fps[self.phase]
        return self.started + count * frame_ms

    def advance(self, now: int) -> JumpPose:
        if now < self.now:
            raise ValueError("monotonic clock moved backwards")
        self.now = now
        while self.phase is not JumpPhase.SITTING:
            _, frame_ms = self._fps[self.phase]
            duration = self.phase_ends_at - self.started
            t = now - self.started
            if t < duration:
                return JumpPose(self.phase, t // frame_ms, t / duration,
                                self._withdraw_from if self.phase is JumpPhase.WITHDRAW else None)
            next_phase = {
                JumpPhase.CROUCH: JumpPhase.AIRBORNE,
                JumpPhase.AIRBORNE: JumpPhase.LANDING,
                JumpPhase.LANDING: JumpPhase.QUIET_SETTLE if self.quiet else JumpPhase.SITTING,
                JumpPhase.WITHDRAW: JumpPhase.SITTING,
                JumpPhase.QUIET_SETTLE: JumpPhase.SITTING,
                JumpPhase.CHEER: JumpPhase.SITTING,
            }[self.phase]
            self._enter(next_phase, self.started + duration)
        return JumpPose(self.phase, 0)

    def start(self, now: int, *, play_enabled: bool, typing: bool = False) -> bool:
        self.advance(now)
        if self.phase is not JumpPhase.SITTING or self.quiet or typing or not play_enabled:
            return False
        self._enter(JumpPhase.CROUCH, now)
        return True

    def cheer(self, now: int, *, play_enabled: bool) -> bool:
        self.advance(now)
        if self.phase is not JumpPhase.SITTING or self.quiet or not play_enabled:
            return False
        self._enter(JumpPhase.CHEER, now)
        return True

    def cancel(self, now: int) -> JumpPose:
        pose = self.advance(now)
        if self.phase is JumpPhase.CROUCH:
            self._withdraw_from = pose.frame
            self._enter(JumpPhase.WITHDRAW, now)
        elif self.phase is JumpPhase.CHEER and pose.frame < 2:
            # Skip takeoff when interrupted before the paws leave the floor.
            self.started = now - 6 * self._fps[JumpPhase.CHEER][1]
        return self.advance(now)

    def set_quiet(self, quiet: bool, now: int) -> JumpPose:
        self.advance(now)
        self.quiet = quiet
        return self.cancel(now) if quiet else self.advance(now)
