"""Desktop-independent horizontal motion, measured at the paw ground anchor.

The renderer must align each artwork frame to this anchor. Facing describes
direction of travel, not a request to mirror an asymmetric sprite.
"""
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto


class Phase(Enum):
    SITTING = auto()
    RISING = auto()
    WALKING = auto()
    STANDING_PAUSE = auto()
    TURNING = auto()
    SITTING_DOWN = auto()


@dataclass(frozen=True)
class MotionPose:
    phase: Phase
    frame: int
    ground_x: float
    facing: int
    support: str | None = None
    fast: bool = False
    turn_to: int | None = None
    turn_support_frame: int | None = None


class Walk:
    CONTACTS = {0: "left", 4: "right"}
    STEP_MS = 100
    FAST_STEP_MS = 80
    FAST_START = 180.0
    FAST_STOP = 64.0
    STRIDE = 16.0
    DURATIONS = {
        Phase.RISING: (4, 100),
        Phase.TURNING: (5, 90),
        Phase.SITTING_DOWN: (4, 110),
    }

    def __init__(self, lo: float, hi: float, start: float, *, now: int = 0,
                 allow_fast: bool = False):
        if not lo <= start <= hi:
            raise ValueError("the ground anchor must be within its bounds")
        self.lo, self.hi, self.x = lo, hi, start
        self.facing = 1
        self.allow_fast = allow_fast
        self._step_ms = self.STEP_MS
        self.phase = Phase.SITTING
        self.frame = 0
        self.now = now
        self.changed = now
        self.destination: float | None = None
        self._contact_x = start
        self._next_x = start
        self._pause_requested = False
        self._pause_at_destination = False
        self._turn_to: int | None = None
        self._turn_support_frame: int | None = None
        self.on_contact: Callable[[int, float], None] | None = None

    def _enter(self, phase: Phase, at: int) -> None:
        self.phase, self.changed, self.frame = phase, at, 0

    def _direction(self) -> int:
        return 0 if self.destination is None else (
            (self.destination > self.x) - (self.destination < self.x)
        )

    def _at_contact(self, at: int, *, report: bool = True) -> None:
        if report and self.on_contact is not None:
            self.on_contact(at, self.x)
        direction = self._direction()
        if self._pause_requested:
            self._pause_requested = False
            if direction or self._pause_at_destination:
                # The support frame and world point are still the same.
                self.phase, self.changed = Phase.STANDING_PAUSE, at
                return
        if not direction:
            self._step_ms = self.STEP_MS
            self._enter(Phase.SITTING_DOWN, at)
        elif direction != self.facing:
            self._step_ms = self.STEP_MS
            self._begin_turn(at, direction, self.frame)
        else:
            assert self.destination is not None
            distance = abs(self.destination - self.x)
            # Do not change cadence between contacts. Separate thresholds
            # avoid flicker when a target is moved around the fast boundary.
            threshold = self.FAST_STOP if self._step_ms == self.FAST_STEP_MS else self.FAST_START
            self._step_ms = self.FAST_STEP_MS if self.allow_fast and distance > threshold else self.STEP_MS
            self._contact_x = self.x
            delta = min(self.STRIDE, distance)
            self._next_x = self.x + direction * delta

    def _begin_turn(self, at: int, facing: int, support_frame: int | None) -> None:
        self._turn_to = facing
        self._turn_support_frame = support_frame
        self._enter(Phase.TURNING, at)

    def _begin_walk(self, at: int, *, report: bool = True) -> None:
        self._enter(Phase.WALKING, at)
        self._at_contact(at, report=report)

    def advance(self, now: int) -> MotionPose:
        if now < self.now:
            raise ValueError("monotonic clock moved backwards")
        self.now = now
        while self.phase is not Phase.SITTING:
            if self.phase is Phase.STANDING_PAUSE:
                return MotionPose(self.phase, self.frame, self.x, self.facing, self.CONTACTS[self.frame])
            if self.phase is Phase.WALKING:
                stride_time = 4 * self._step_ms
                contact = self.changed + stride_time
                if now < contact:
                    step = (now - self.changed) // self._step_ms
                    fraction = (now - self.changed) / stride_time
                    self.x = self._contact_x + (self._next_x - self._contact_x) * fraction
                    # Preserve the left/right contact across frame updates.
                    frame = self.frame + step
                    return MotionPose(self.phase, frame, self.x, self.facing,
                                      self.CONTACTS.get(frame), self._step_ms == self.FAST_STEP_MS)
                self.x = self._next_x
                self.frame = (self.frame + 4) % 8
                self.changed = contact
                self._at_contact(contact)
                continue
            frames, ms = self.DURATIONS[self.phase]
            end = self.changed + frames * ms
            if now < end:
                frame = (now - self.changed) // ms
                if self.phase is Phase.TURNING:
                    return MotionPose(self.phase, frame, self.x, self.facing,
                                      turn_to=self._turn_to, turn_support_frame=self._turn_support_frame)
                return MotionPose(self.phase, frame, self.x, self.facing)
            if self.phase is Phase.SITTING_DOWN:
                self._enter(Phase.SITTING, end)
                self._start_if_waiting(end)
            elif self.phase is Phase.TURNING:
                assert self._turn_to is not None
                self.facing = self._turn_to
                self._turn_to = self._turn_support_frame = None
                # Retarget at the completed pose, not halfway through. Starting
                # from this already reported position must not add another print.
                self._begin_walk(end, report=False)
            elif self._direction() not in (0, self.facing) and self.phase is Phase.RISING:
                self._begin_turn(end, self._direction(), None)
            else:
                self.facing = self._direction() or self.facing
                self._begin_walk(end)
        return MotionPose(self.phase, 0, self.x, self.facing)

    def _start_if_waiting(self, at: int) -> None:
        if self._direction():
            self.facing = self._direction()
            self._enter(Phase.RISING, at)

    def walk_to(self, x: float, now: int) -> MotionPose:
        self.advance(now)
        self.destination = min(self.hi, max(self.lo, x))
        self._pause_requested = False
        if self.phase is Phase.STANDING_PAUSE:
            self.phase, self.changed = Phase.WALKING, now
            self._at_contact(now, report=False)
        elif self.phase is Phase.SITTING:
            self._start_if_waiting(now)
        return self.advance(now)

    def place_at_rest(self, x: float, now: int) -> MotionPose:
        if self.advance(now).phase is not Phase.SITTING:
            raise ValueError("can only place a settled pet")
        self.x = min(self.hi, max(self.lo, x))
        self.destination = None
        return self.advance(now)

    def pause_at_contact(self, now: int, *, include_destination: bool = False) -> bool:
        self.advance(now)
        if self.phase is not Phase.WALKING or self.destination is None:
            return False
        if self._pause_requested and not include_destination:
            return False
        self._pause_requested = True
        self._pause_at_destination = include_destination
        return True

    def lift(self, now: int) -> float | None:
        self.advance(now)
        if self.phase not in (Phase.SITTING, Phase.STANDING_PAUSE):
            return None
        self._pause_requested = False
        self.destination = None
        self._step_ms = self.STEP_MS
        self._enter(Phase.SITTING, now)
        return self.x

    def stop(self, now: int) -> MotionPose:
        self.advance(now)
        self.destination = None
        self._pause_requested = False
        if self.phase is Phase.STANDING_PAUSE:
            self._step_ms = self.STEP_MS
            self._enter(Phase.SITTING_DOWN, now)
        return self.advance(now)
