"""Optional scene coordinator. All coordinates and desks are supplied by its host."""
from dataclasses import dataclass

from .jump import Jump, JumpPhase, JumpPose
from .motion import MotionPose, Phase, Walk
from .props import Kind, Prop, Props, Status


@dataclass(frozen=True)
class GamePose:
    motion: MotionPose
    jump: JumpPose
    items: tuple[Prop, ...]
    visible: bool

    @property
    def action(self) -> str:
        if self.jump.phase is not JumpPhase.SITTING:
            return self.jump.phase.name.lower()
        if self.motion.phase is not Phase.SITTING:
            return self.motion.phase.name.lower()
        if any(item.status is Status.CARRIED for item in self.items):
            return "carrying"
        return "sitting"


@dataclass(frozen=True)
class Intent:
    target: float
    desk: str
    valid_until: int


class Game:
    def __init__(self, lo: float, hi: float, x: float, *, desk: str = "preview"):
        self.motion = Walk(lo, hi, x)
        self.jump = Jump()
        self.props = Props()
        self.desk = desk
        self.visible = True
        self.enabled = False
        self.typing = False
        self.queued: Intent | None = None

    @property
    def ready(self) -> bool:
        return self.enabled and self.visible and not self.jump.quiet and not self.typing

    def _render(self, now: int) -> GamePose:
        return GamePose(self.motion.advance(now), self.jump.advance(now),
                        self.props.visible_on(self.desk) if self.visible else (), self.visible)

    def advance(self, now: int) -> GamePose:
        self.props.advance(now)
        pose = self._render(now)
        intent = self.queued
        if intent is not None:
            if intent.desk != self.desk or intent.valid_until <= now or not self.ready:
                self.queued = None
            elif pose.action == "sitting":
                self.queued = None
                self.motion.walk_to(intent.target, now)
                pose = self._render(now)
        return pose

    def _stop_games(self, now: int, *, keep_carried: bool = False) -> None:
        self.props.advance(now)
        self.queued = None
        self.motion.stop(now)
        self.jump.cancel(now)
        if not keep_carried:
            self.props.cancel_carried(self.desk)

    def set_enabled(self, enabled: bool, now: int) -> GamePose:
        self.enabled = enabled
        if not enabled:
            self._stop_games(now)
        return self.advance(now)

    def set_typing(self, typing: bool, now: int) -> GamePose:
        self.typing = typing
        if typing:
            self._stop_games(now)
        return self.advance(now)

    def set_quiet(self, quiet: bool, now: int) -> GamePose:
        self.jump.set_quiet(quiet, now)
        if quiet:
            self._stop_games(now)
        return self.advance(now)

    def set_visible(self, visible: bool, now: int) -> GamePose:
        self.visible = visible
        if not visible:
            self._stop_games(now)
        return self.advance(now)

    def workspace_departure(self, now: int) -> None:
        self._stop_games(now, keep_carried=True)

    def move_workspace(self, desk: str, now: int) -> GamePose:
        if desk != self.desk:
            self.workspace_departure(now)
            self.desk = desk
        return self.advance(now)

    def walk_to(self, x: float, now: int) -> GamePose:
        pose = self.advance(now)
        if not self.ready:
            return pose
        if pose.jump.phase is not JumpPhase.SITTING:
            self.jump.cancel(now)
            self.queued = Intent(x, self.desk, now + 1500)
        else:
            self.props.cancel_carried(self.desk)
            self.motion.walk_to(x, now)
        return self._render(now)

    def request_jump(self, now: int) -> bool:
        pose = self.advance(now)
        return pose.action == "sitting" and self.jump.start(
            now, play_enabled=self.ready, typing=self.typing
        )

    def cancel_jump(self, now: int) -> None:
        self.jump.cancel(now)
        self.advance(now)

    def note(self, now: int) -> int | None:
        pose = self.advance(now)
        if not self.ready or pose.action != "sitting":
            return None
        x = min(self.motion.hi, pose.motion.ground_x + 45)
        return self.props.add(Kind.NOTE, self.desk, x, ttl=20_000, carry_for=440)

    def toy(self, x: float, now: int) -> int | None:
        self.advance(now)
        if not self.ready:
            return None
        x = min(self.motion.hi, max(self.motion.lo, x))
        pid = self.props.add(Kind.TOY, self.desk, x, ttl=30_000)
        self.walk_to(x, now)
        return pid

    def click_item(self, pid: int, now: int) -> bool:
        self.advance(now)
        return self.visible and self.props.open_note(pid, self.desk)
