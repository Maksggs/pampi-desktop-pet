"""Optional scene coordinator. All coordinates and desks are supplied by its host."""
from dataclasses import dataclass

from .core import CLIPS
from .jump import Jump, JumpPhase, JumpPose
from .motion import MotionPose, Phase, Walk
from .props import Kind, Prop, Props, Status


PICKUP_CONTACT = sum(CLIPS["toy_pickup"].frames[:2])
PICKUP_LENGTH = CLIPS["toy_pickup"].length
NOTE_CONTACT = sum(CLIPS["note_place"].frames[:2])


@dataclass(frozen=True)
class GamePose:
    motion: MotionPose
    jump: JumpPose
    items: tuple[Prop, ...]
    visible: bool
    toy_pickup: tuple[int, int] | None = None
    toy_launch: int | None = None
    toy_retarget: bool = False
    note_place: tuple[int, int] | None = None

    @property
    def action(self) -> str:
        if self.jump.phase is not JumpPhase.SITTING:
            return self.jump.phase.name.lower()
        if self.motion.phase is not Phase.SITTING:
            return self.motion.phase.name.lower()
        if self.toy_pickup is not None:
            return "picking_up"
        if any(item.status is Status.CARRIED for item in self.items):
            return "carrying"
        return "sitting"


@dataclass(frozen=True)
class Intent:
    target: float
    desk: str
    valid_until: int


@dataclass
class Delivery:
    pid: int
    desk: str
    requested: bool = False


class Game:
    ATTENTION_MS = 2000
    ATTENTION_STALE_MS = 5000

    def __init__(self, lo: float, hi: float, x: float, *, desk: str = "preview", fast_walk: bool = False):
        self.motion = Walk(lo, hi, x, allow_fast=fast_walk)
        self.jump = Jump()
        self.props = Props()
        self.desk = desk
        self.visible = True
        self.enabled = False
        self.typing = False
        self.queued: Intent | None = None
        self._toy_target: int | None = None
        self._toy_throw_at = 0
        self._toy_retarget = False
        self._toy_pickup: tuple[int, int] | None = None
        self._delivery: Delivery | None = None
        self._note_place: tuple[int, str, int, int] | None = None
        self.waiting_for_lift = False
        self._contacts: list[tuple[int, float]] = []
        self.motion.on_contact = self._record_contact

    def _record_contact(self, at: int, x: float) -> None:
        if self.motion.destination is not None:
            self._contacts.append((at, x))

    def _items_at(self, now: int) -> tuple[Prop, ...]:
        for at, x in self._contacts:
            ttl = at + 2400 - now
            if self.ready and ttl > 0:
                self.props.add(Kind.FOOTPRINT, self.desk, x, ttl=ttl)
        self._contacts.clear()
        if self._toy_target is not None:
            item = self.props.current(self._toy_target, self.desk)
            if item is None:
                self._toy_target = None
                if self.queued is None:
                    self.motion.stop(now)
            elif (self.ready and self.motion.phase is Phase.SITTING
                    and self.jump.phase is JumpPhase.SITTING and self.motion.x == item.x):
                start = max(self._toy_throw_at, self.motion.changed, self.jump.started)
                self._toy_pickup = (item.id, start)
                self._toy_target = None
        if self._toy_pickup is not None:
            pid, start = self._toy_pickup
            item = self.props.current(pid, self.desk)
            if item is not None and now - start >= PICKUP_CONTACT and item.status is Status.ON_GROUND:
                self.props.pickup_toy(pid, self.desk)
            if item is None or now - start >= PICKUP_LENGTH:
                self._toy_pickup = None
        if delivery := self._delivery:
            item = self.props.current(delivery.pid, delivery.desk)
            if item is None or item.status is not Status.CARRIED:
                self._delivery = None
            elif (self.ready and delivery.desk == self.desk and item.release_at is None
                  and self.motion.phase is Phase.SITTING and self.jump.phase is JumpPhase.SITTING):
                distance = self.motion.x + 43
                x = distance if distance <= self.motion.hi else max(self.motion.lo, self.motion.x - 43)
                if not self.props.deliver_note(delivery.pid, delivery.desk, x,
                                               delay=110 if delivery.requested else NOTE_CONTACT,
                                               requested=delivery.requested):
                    self._cancel_delivery()
                else:
                    self._note_place = (delivery.pid, delivery.desk, now,
                                        now + (110 if delivery.requested else NOTE_CONTACT))
        return self.props.visible_on(self.desk) if self.visible else ()

    @property
    def ready(self) -> bool:
        return self.enabled and self.visible and not self.jump.quiet and not self.typing

    def _render(self, now: int) -> GamePose:
        motion, jump = self.motion.advance(now), self.jump.advance(now)
        items = self._items_at(now)
        pickup = ((self._toy_pickup[0], now - self._toy_pickup[1])
                  if self._toy_pickup is not None else None)
        age = now - self.motion.changed
        launch = (age if self._toy_target is not None and motion.phase is Phase.RISING
                  and jump.phase is JumpPhase.SITTING and 0 <= age < CLIPS["toy_launch"].length else None)
        retarget = (self._toy_target is not None and self._toy_retarget
                    and motion.phase is Phase.TURNING and motion.turn_support_frame is not None)
        note_place = None
        if self._note_place is not None:
            pid, desk, started, contact = self._note_place
            item = self.props.current(pid, desk)
            if item is not None and item.release_at is not None:
                contact = item.release_at
                self._note_place = (pid, desk, started, contact)
            # An early handoff speeds up the nod, not the recovery after contact.
            elapsed = (int(NOTE_CONTACT * (now - started) / max(1, contact - started))
                       if now < contact else NOTE_CONTACT + now - contact)
            if (not self.ready or desk != self.desk or item is None
                    or item.status is Status.OPEN or elapsed >= CLIPS["note_place"].length
                    or motion.phase is not Phase.SITTING or jump.phase is not JumpPhase.SITTING):
                self._note_place = None
            else:
                note_place = (pid, elapsed)
        return GamePose(motion, jump, items, self.visible, pickup, launch, retarget, note_place)

    def advance(self, now: int) -> GamePose:
        self.props.advance(now)
        pose = self._render(now)
        if pose.motion.phase is Phase.STANDING_PAUSE and not self.waiting_for_lift:
            paused_for = now - self.motion.changed
            target = self.motion.destination
            if not self.ready or target is None or paused_for >= self.ATTENTION_STALE_MS:
                self.motion.stop(now)
                pose = self._render(now)
            elif paused_for >= self.ATTENTION_MS:
                self.motion.walk_to(target, now)
                pose = self._render(now)
        intent = self.queued
        if intent is not None:
            if intent.desk != self.desk or intent.valid_until <= now or not self.ready:
                self.queued = None
                self._toy_target = None
            elif pose.action == "sitting":
                self.queued = None
                self.motion.walk_to(intent.target, now)
                pose = self._render(now)
        return pose

    def _cancel_delivery(self):
        self._note_place = None
        if delivery := self._delivery:
            item = self.props.current(delivery.pid, delivery.desk)
            if item is not None and item.status is Status.CARRIED:
                self.props.remove(delivery.pid, delivery.desk)
            self._delivery = None

    def _stop_games(self, now: int, *, keep_carried: bool = False) -> None:
        self.props.advance(now)
        self._cancel_delivery()
        self.queued = None
        self._toy_target = None
        self._toy_pickup = None
        self.waiting_for_lift = False
        self.motion.stop(now)
        self._contacts.clear()
        self.props.settle_toy(self.desk, self.motion.x)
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

    def workspace_candidate(self, now: int) -> None:
        # A reported candidate can still turn back into the current desk.
        # Let the body settle but don't remove or drop the current desk's props.
        self.queued = None
        self._toy_target = None
        self.motion.stop(now)
        self.jump.cancel(now)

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
        self._toy_target = None
        self.waiting_for_lift = False
        self.props.settle_toy(self.desk, pose.motion.ground_x)
        self._move_to(x, now, pose)
        return self._render(now)

    def _move_to(self, x: float, now: int, pose: GamePose) -> None:
        self._cancel_delivery()
        self._toy_pickup = None
        if pose.jump.phase is not JumpPhase.SITTING:
            self.jump.cancel(now)
            self.queued = Intent(x, self.desk, now + 1500)
        else:
            self.queued = None
            self.props.cancel_carried(self.desk)
            self.motion.walk_to(x, now)

    def prepare_lift(self, now: int) -> bool:
        pose = self.advance(now)
        if (not self.ready or pose.jump.phase is not JumpPhase.SITTING or self._delivery is not None or
                pose.action in ("carrying", "picking_up") or pose.motion.phase not in
                (Phase.WALKING, Phase.STANDING_PAUSE, Phase.SITTING)):
            return False
        self.waiting_for_lift = True
        self.queued = None
        self._toy_target = None
        if pose.motion.phase is Phase.WALKING:
            self.motion.pause_at_contact(now, include_destination=True)
        return True

    def lift_if_supported(self, now: int) -> float | None:
        if not self.waiting_for_lift:
            return None
        x = self.motion.lift(now)
        if x is not None:
            self.waiting_for_lift = False
        return x

    def abandon_lift(self, now: int) -> None:
        if self.waiting_for_lift:
            self.waiting_for_lift = False
            self.motion.stop(now)

    def attention_on_walk(self, now: int) -> bool:
        pose = self.advance(now)
        if not self.ready or pose.jump.phase is not JumpPhase.SITTING:
            return False
        return self.motion.pause_at_contact(now)

    def request_jump(self, now: int) -> bool:
        pose = self.advance(now)
        return not self.waiting_for_lift and pose.action == "sitting" and self.jump.start(
            now, play_enabled=self.ready, typing=self.typing
        )

    def celebrate(self, now: int) -> bool:
        pose = self.advance(now)
        return self.jump.cheer(now, play_enabled=self.ready and pose.action == "sitting")

    def cancel_jump(self, now: int) -> None:
        self.jump.cancel(now)
        self.advance(now)

    def note(self, now: int, *, carry_for: int = 440) -> int | None:
        pose = self.advance(now)
        if not self.ready or pose.action != "sitting":
            return None
        x = min(self.motion.hi, pose.motion.ground_x + 45)
        return self.props.add(Kind.NOTE, self.desk, x, ttl=20_000, carry_for=carry_for)

    def deliver_note(self, now: int) -> int | None:
        pose = self.advance(now)
        if not self.ready or pose.action != "sitting" or self.waiting_for_lift:
            return None
        x = pose.motion.ground_x
        distance = min(32, max(self.motion.hi - x, x - self.motion.lo))
        target = x + distance if x + distance <= self.motion.hi else x - distance
        pid = self.props.add(Kind.NOTE, self.desk, x, ttl=20_000, hold_note=True)
        self._delivery = Delivery(pid, self.desk)
        self.motion.walk_to(target, now)
        return pid

    def place_carried_note(self, pid: int, now: int) -> bool:
        pose = self.advance(now)
        if not self.ready:
            return False
        delivery = self._delivery
        if delivery is not None and delivery.pid == pid and delivery.desk == self.desk:
            item = self.props.current(pid, self.desk)
            if item is None or delivery.requested:
                return False
            if item.release_at is None:
                delivery.requested = True
                self.motion.stop(now)  # finish the current contact before lowering the letter
                return True
        accepted = (pose.action == "carrying"
                    and self.props.request_note_placement(pid, self.desk, delay=110))
        if accepted:
            item = self.props.current(pid, self.desk)
            started = self._note_place[2] if self._note_place and self._note_place[0] == pid else now
            self._note_place = (pid, self.desk, started, item.release_at)
        return accepted

    def toy(self, x: float, now: int) -> int | None:
        pose = self.advance(now)
        if not self.ready:
            return None
        self.waiting_for_lift = False
        x = min(self.motion.hi, max(self.motion.lo, x))
        self._toy_retarget = (self._toy_target is not None
                              and pose.motion.phase in (Phase.WALKING, Phase.TURNING))
        pid = self.props.add(Kind.TOY, self.desk, x, ttl=30_000)
        self._toy_target = pid
        self._toy_throw_at = now
        self._move_to(x, now, pose)
        return pid

    def click_item(self, pid: int, now: int) -> bool:
        pose = self.advance(now)
        if not self.visible:
            return False
        item = self.props.current(pid, self.desk)
        if item is None:
            return False
        if item.kind is Kind.NOTE:
            return self.props.open_note(pid, self.desk)
        if not self.ready:
            return False
        if item.kind is Kind.FOOTPRINT:
            return self.props.mark_footprint(pid, self.desk)
        if (pose.motion.phase is not Phase.SITTING or pose.jump.phase is not JumpPhase.SITTING
                or self.waiting_for_lift or pose.toy_pickup is not None):
            return False
        x = self.motion.x + 45
        if x > self.motion.hi:
            x = max(self.motion.lo, self.motion.x - 45)
        return self.props.offer_toy(pid, self.desk, x, delay=220)

    def dismiss_note(self, pid: int, now: int) -> bool:
        self.advance(now)
        return self.visible and self.props.dismiss_note(pid, self.desk)
