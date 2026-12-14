"""Opt-in, self-contained sandbox. The OS sees one ordinary, fixed-size window."""
from PySide6.QtCore import QEvent, QElapsedTimer, QRect, QSignalBlocker, Signal, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .animation import FRAME_SIDE, NOTE_DIPS, TOY_OFFER_DIPS, TOY_PICKUP_DIPS, SpriteBank
from .atlas import Atlas, load_draft_atlas
from .core import CLIPS
from .game import Game, PICKUP_CONTACT, PICKUP_LENGTH
from .hunt import Hunt
from .motion import Phase
from .preview_art import PreviewArt
from .workspace_art import WORKSPACE_FRAMES, WORKSPACE_MS
from .jump import JumpPhase
from .gestures import Carry, Gesture, Press
from .prop_art import ground_box, paint_covering_paw, paint_prop, prop_box, retrieve_note_box
from .props import Kind, Prop, Status
from .workspaces import Decision, Follow, Workspaces
from .workspace_feed import Snapshot


class Stage(QWidget):
    FLOOR = 162
    TRAIL_STATUS = "Пампи делает вид, что след не её."
    MISS_COMFORT_STATUS = "Пампи: «Это была разминка»."
    SIDE = 128
    # Pixel shifts on the virtual canvas, not the top-level window. The
    # foreground edge hides the body until it clears the floor line.
    PEEK_STEPS = ((20, 98), (14, 58), (8, 14), (3, 4), (0, 0))
    WORKSPACE_CAPTION = {"workspace_ear": "Пампи заметила новый стол.",
                         "workspace_peek": "Пампи появляется у края сцены.",
                         "workspace_sleep_return": "Пампи всё ещё спит."}

    def __init__(self, bank: SpriteBank, *, atlas: Atlas | None = None,
                 simulate_workspaces: bool = False, native_workspaces: bool = False):
        super().__init__()
        self.setFixedSize(510, 190)
        self.art = PreviewArt(bank, atlas)
        self._pet_started: int | None = None
        self.game = Game(64, 446, 130, desk="fallback" if native_workspaces else "preview", fast_walk=True)
        self.game.set_enabled(True, 0)
        self.hunt = Hunt()
        self._miss_until = 0
        self._comfort_started: int | None = None
        self.now = QElapsedTimer()
        self.now.start()
        self.pose = self.game.advance(0)
        self.status = ""
        self.press: Press | None = None
        self.walk_press: Press | None = None
        self.walk_pointer = None
        self.walk_can_tap = False
        self.background_press = False
        self.item_press = None
        self.note_press = None
        self.note_cue: tuple[str, int, int] | None = None
        self.toy_cue: tuple[int, str, int] | None = None
        self.closing_note: tuple[Prop, int] | None = None
        self.trail_cue: tuple[int, str, int] | None = None
        self.carry: Carry | None = None
        self._carry_entry = None
        self.workspaces = Workspaces() if simulate_workspaces or native_workspaces else None
        self.workspace_view = Decision(True, True, None)
        self.workspace_sleeping = False
        self._sleep_started = 0
        self.simulated_workspaces = simulate_workspaces
        self.prefer_peek = False
        self._peek_side = 0
        self.workspace_reaction: str | None = None
        self._reaction_until = 0
        self._reaction_start = 0
        self.native_workspace = None
        if simulate_workspaces:
            self.workspaces.attach("A", 0)
            self.pose = self.game.move_workspace("A", 0)

    def fresh(self):
        now = self.now.elapsed()
        if self.press and self.press.kind is Gesture.PENDING:
            self.press.track(self.press.x, self.press.y, now)
        if self.carry:
            x, _, motion = self.carry.pose(now)
            if motion is None:
                self.game.motion.place_at_rest(x, now)
                self.carry = None
                self._carry_entry = None
        if self._comfort_started is not None and now - self._comfort_started >= CLIPS["miss_comfort"].length:
            self._clear_miss()
        eligible = (self._comfort_started is None and self.workspace_view.interactive and not self.workspace_sleeping
                    and self.carry is None and self.press is None
                    and self.walk_press is None and self.item_press is None
                    and self.note_press is None and not self.background_press)
        self.pose, outcome = self.hunt.advance(self.game, now, eligible=eligible, floor=self.FLOOR)
        if self._lift_walking_pet(now):
            self.pose = self.game.advance(now)
        if outcome in ("landed", "miss") and eligible and self.hunt.enabled and self.game.ready:
            self.status = "Пампи промахнулась." if outcome == "miss" else "Пампи допрыгнула."
            self._miss_until = now + 1400 if outcome == "miss" else 0
            if outcome == "landed" and self.game.celebrate(now):
                self.pose = self.game.advance(now)
        if self.closing_note is not None and self._note_retrieval(now) is None:
            self.closing_note = None
            if self.note_cue is not None and self.note_cue[0] == "delivery_dismiss":
                self.note_cue = None
        if self.note_cue is not None:
            tag, started, duration = self.note_cue
            if now - started >= duration:
                self.note_cue = None
                if tag == "delivery_click" and self.status == "Пампи кладёт записку.":
                    placed = any(p.kind is Kind.NOTE and p.status is Status.ON_GROUND for p in self.pose.items)
                    self.status = "Записка у лапок." if placed else ""
        if self.status == "Пампи остановится и положит записку." and not any(
                p.kind is Kind.NOTE and p.status is Status.CARRIED for p in self.pose.items):
            self.status = ("Записка у лапок." if any(
                p.kind is Kind.NOTE and p.status is Status.ON_GROUND for p in self.pose.items) else "")
        if self.toy_cue is not None and self._toy_visual(now) is None:
            pid, desk, _ = self.toy_cue
            toy = self.game.props.current(pid, desk)
            self.toy_cue = None
            if self.status == "Пампи отдаёт игрушку.":
                self.status = ("Игрушка у лапок." if toy and toy.status is Status.ON_GROUND
                               and desk == self.game.desk and self.workspace_view.interactive else "")
        if self.trail_cue is not None and self._trail_visual(now) is None:
            self.trail_cue = None
            if self.status == self.TRAIL_STATUS:
                self.status = ""
        if self.workspaces:
            settled = self.carry is None and self.pose.action in ("sitting", "carrying")
            edge = self._safe_peek_side()
            self.workspace_view = result = self.workspaces.tick(
                now, sleeping=self.workspace_sleeping, settled_body=settled,
                quiet=self.game.jump.quiet, prefer_peek=self.prefer_peek, safe_edge=bool(edge),
            )
            if result.desk is not None and result.desk != self.game.desk:
                self.pose = self.game.move_workspace(result.desk, now)
            if result.reaction is not None:
                self.workspace_reaction = result.reaction
                self._reaction_start = now
                self._reaction_until = now + WORKSPACE_MS[result.reaction]
                self._peek_side = edge if result.reaction == "workspace_peek" else 0
            elif now >= self._reaction_until:
                self.workspace_reaction = None
                self._peek_side = 0
        self.update()

    def _safe_peek_side(self) -> int:
        if not (self.simulated_workspaces and self.prefer_peek and self.workspaces
                and self.pose.action == "sitting" and self.carry is None):
            return 0
        x = self.pose.motion.ground_x
        incoming = self.workspaces.candidate or self.game.desk
        if any(p.kind is not Kind.FOOTPRINT and abs(p.x - x) <= self.SIDE / 2
               for p in self.game.props.visible_on(incoming)):
            return 0
        return -1 if x <= self.game.motion.lo + 24 else 1 if x >= self.game.motion.hi - 24 else 0

    def set_workspace_sleep(self, sleeping: bool):
        if sleeping == self.workspace_sleeping:
            return
        now = self.now.elapsed()
        self.workspace_sleeping = sleeping
        if sleeping:
            self._sleep_started = now
            self._cancel_press()
        self.workspace_reaction = None
        self._peek_side = 0
        self.game.set_enabled(not sleeping, now)
        self.fresh()

    def simulate_desk(self, desk: str):
        if not self.workspaces:
            return
        now = self.now.elapsed()
        decision = self.workspaces.confirmed(desk, now, sleeping=self.workspace_sleeping)
        self._apply_workspace_signal(decision, now, candidate=desk)
        self.fresh()

    def simulate_overview(self, active: bool):
        if not self.workspaces:
            return
        now = self.now.elapsed()
        self._apply_workspace_signal(self.workspaces.overview_changed(active, now), now)
        self.fresh()

    def _apply_workspace_signal(self, decision: Decision, now: int, *, candidate=None):
        if decision.cancel_capture:
            self.workspace_view = decision
            self._cancel_press()
            self.status = ""
            self.workspace_reaction = None
            self._peek_side = 0
            self.note_cue = self.toy_cue = self.trail_cue = self.closing_note = None
            self._pet_started = None
            self._clear_miss()
            if candidate is not None and candidate != self.game.desk:
                self.game.workspace_candidate(now)
            # Game.move_workspace applies departure only after the stable
            # desk changes. Opening/cancelling overview isn't a departure.

    def receive_workspace(self, snapshot: Snapshot | None):
        if not self.workspaces:
            return
        now = self.now.elapsed()
        previous = self.native_workspace
        if snapshot is None:
            if self.workspaces.available:
                self._apply_workspace_signal(self.workspaces.detach(now), now)
                # A fallback desk is not one of the source-owned desks.
                self.game.move_workspace("fallback", now)
            self.native_workspace = None
        else:
            if previous is None or previous.epoch != snapshot.epoch:
                self._apply_workspace_signal(self.workspaces.detach(now), now)
                self.workspaces.attach(snapshot.active, now)
            else:
                for removed in previous.workspaces - snapshot.workspaces:
                    self.workspaces.remove(removed, now)
                if snapshot.active != previous.active:
                    decision = self.workspaces.confirmed(snapshot.active, now, sleeping=self.workspace_sleeping)
                    self._apply_workspace_signal(decision, now, candidate=snapshot.active)
            if previous is None or previous.epoch != snapshot.epoch or previous.overview != snapshot.overview:
                self._apply_workspace_signal(self.workspaces.overview_changed(snapshot.overview, now), now)
            self.native_workspace = snapshot
        self.fresh()

    def simulate_pin(self, pinned: bool) -> bool:
        if not self.workspaces:
            return False
        now = self.now.elapsed()
        if pinned and not self.workspaces.pin(now):
            return False
        if not pinned:
            self.workspaces.follow(now)
        self.fresh()
        return True


    def hit_box(self, x, kind):
        return ground_box(kind, x, self.FLOOR)

    def _item_box(self, item, pet_box=None, now=None, *, pet_frame=None):
        now = self.now.elapsed() if now is None else now
        if pet_box is None:
            pet_frame, pet_box = self._placed_frame(now)
        mouth = (83, 132)
        if item.kind is Kind.NOTE and item.status is Status.CARRIED and pet_frame is not None:
            if pet_frame.support in ("left_paw", "right_paw"):
                mouth = (198, 143) if self.pose.motion.facing == 1 else (61, 150)
            elif self.pose.note_place is not None and self.pose.note_place[0] == item.id:
                dip = NOTE_DIPS[CLIPS["note_place"].frame(self.pose.note_place[1])]
                mouth = (83, 132 + dip)
        pickup = self.pose.toy_pickup
        if item.kind is Kind.TOY and item.status is Status.CARRIED:
            if pickup is not None and pickup[0] == item.id:
                mouth = (83, 132 + TOY_PICKUP_DIPS[CLIPS["toy_pickup"].frame(pickup[1])])
            elif self.toy_cue is not None and self.toy_cue[0] == item.id:
                age = self._toy_visual(now)
                if age is not None:
                    mouth = (83, 132 + TOY_OFFER_DIPS[CLIPS["toy_offer"].frame(age)])
        box = prop_box(item, pet_box, self.FLOOR, now, mouth=mouth)
        if pickup is not None and pickup[0] == item.id and item.status is Status.CARRIED:
            ground = self.hit_box(item.x, item.kind)
            p = min(1.0, max(0.0, (pickup[1] - PICKUP_CONTACT) / (PICKUP_LENGTH - PICKUP_CONTACT)))
            box.moveTo(round(ground.x() + (box.x() - ground.x()) * p),
                       round(ground.y() + (box.y() - ground.y()) * p))
        return box

    def _item_at(self, pos):
        now = self.now.elapsed()
        frame, pet_box = self._placed_frame(now)
        for item in reversed(self._paint_order()):
            # A carried letter cannot be opened, including on the way down.
            if item.kind is Kind.NOTE and item.status is Status.CARRIED:
                continue
            if self._item_box(item, pet_box, now, pet_frame=frame).contains(pos):
                return item
        return None

    def _paint_order(self):
        return sorted(self.pose.items, key=lambda prop: prop.kind is not Kind.FOOTPRINT)

    def _note_retrieval(self, now):
        if (self.closing_note is None or not self.workspace_view.interactive
                or not self.game.ready or self.carry is not None or self.pose.action != "sitting"):
            return None
        item, started = self.closing_note
        age = now - started
        if item.desk == self.game.desk and 0 <= age < CLIPS["delivery_dismiss"].length:
            return item, age
        return None

    def _toy_visual(self, now):
        if (self.toy_cue is None or not self.workspace_view.interactive or self.workspace_sleeping
                or not self.game.ready or self.carry is not None
                or self.pose.motion.phase is not Phase.SITTING or self.pose.jump.phase is not JumpPhase.SITTING):
            return None
        pid, desk, started = self.toy_cue
        age = now - started
        if desk == self.game.desk and 0 <= age < CLIPS["toy_offer"].length:
            if self.game.props.current(pid, desk) is not None:
                return age
        return None

    def _trail_visual(self, now):
        if (self.trail_cue is None or not self.workspace_view.interactive
                or self.workspace_sleeping or not self.game.ready or self.carry is not None
                or self.pose.action != "sitting" or self.workspace_reaction is not None
                or self.note_cue is not None):
            return None
        pid, desk, started = self.trail_cue
        elapsed = now - started
        if desk != self.game.desk or not 0 <= elapsed < CLIPS["trail_click"].length:
            return None
        item = self.game.props.current(pid, desk)
        if item is None or item.expires <= now or item.status is not Status.OPEN:
            return None
        return item, elapsed

    def _anchor(self):
        if self.carry:
            return self.carry.pose(self.now.elapsed())
        y = self.FLOOR - self.pose.jump.cheer_lift()
        if self.pose.jump.phase is JumpPhase.AIRBORNE:
            p = self.pose.jump.progress
            y -= round(4 * p * (1 - p) * 35)
        return self.hunt.x_for(self.pose), y, None

    def _placed_frame(self, now=None):
        x, y, motion = self._anchor()
        now = self.now.elapsed() if now is None else now
        reaction = ((self.workspace_reaction, now - self._reaction_start)
                    if self.workspace_reaction is not None else None)
        if reaction is None and self._comfort_started is not None:
            elapsed = now - self._comfort_started
            if 0 <= elapsed < CLIPS["miss_comfort"].length:
                reaction = ("miss_comfort", elapsed)
        if reaction is None and self.note_cue is not None and self.game.ready:
            tag, started, duration = self.note_cue
            if now - started < duration:
                reaction = (tag, now - started)
        if reaction is None and self.pose.toy_pickup is not None:
            reaction = ("toy_pickup", self.pose.toy_pickup[1])
        if reaction is None and (offer := self._toy_visual(now)) is not None:
            reaction = ("toy_offer", offer)
        if reaction is None and (trail := self._trail_visual(now)) is not None:
            reaction = ("trail_click", trail[1])
        pet_frame = None
        if self._pet_started is not None:
            elapsed = now - self._pet_started
            clip = CLIPS["idle_pet_head"]
            if elapsed < clip.length:
                pet_frame = clip.frame(elapsed)
        carry_phase = self.carry.art_phase(now) if self.carry is not None else None
        frame = self.art.choose(self.pose, carrying=motion == "перенос", dropping=motion == "посадка",
                                sleeping=self.workspace_sleeping, reaction=reaction,
                                pet_frame=pet_frame, carry_phase=carry_phase,
                                carry_entry=self._carry_entry)
        ox, oy = frame.origin_for(x, y, self.SIDE)
        if (peek := self._peek_step(now)) is not None:
            dx, dy = self.PEEK_STEPS[peek]
            ox += self._peek_side * dx
            oy += dy
        inset = 0
        if self.workspace_sleeping:
            phase = CLIPS["sleep"].frame(max(0, now - self._sleep_started))
            inset = (0, 1, 2, 1)[phase]
        elif self.pose.jump.phase is JumpPhase.CHEER:
            # Squash on preparation/landing only; keep the exact ground point.
            inset = (0, 5, 0, 0, 0, 5, 2, 0)[self.pose.jump.frame]
        oy += frame.anchor[1] * inset / FRAME_SIDE
        return frame, QRect(round(ox), round(oy), self.SIDE, self.SIDE - inset)

    def _peek_step(self, now):
        age = now - self._reaction_start
        if self._peek_side and 0 <= age < WORKSPACE_MS["workspace_peek"]:
            return age // WORKSPACE_FRAMES["workspace_peek"][1]
        return None

    def _paint_pet(self, painter, frame, box, now):
        peek = self._peek_step(now)
        if peek is None or peek == len(self.PEEK_STEPS) - 1:
            painter.drawImage(box, frame.image)
            return
        painter.save()
        painter.setClipRect(QRect(0, 0, self.width(), self.FLOOR + 1),
                            Qt.ClipOperation.IntersectClip)
        painter.drawImage(box, frame.image)
        painter.restore()

    def _on_pet(self, pos):
        if self._peek_step(self.now.elapsed()) is not None:
            return False
        frame, box = self._placed_frame()
        if not box.contains(pos):
            return False
        sx = (pos.x() - box.x()) * FRAME_SIDE // self.SIDE
        sy = (pos.y() - box.y()) * FRAME_SIDE // box.height()
        return frame.image.pixelColor(sx, sy).alpha() >= 24

    def _on_head(self, pos):
        _, box = self._placed_frame()
        return (pos.y() - box.y()) * 100 < box.height() * 62 and self._on_pet(pos)

    def set_hunt(self, enabled: bool):
        self.hunt.enabled = enabled
        self.setMouseTracking(enabled)
        self.hunt.clear(self.game, self.now.elapsed())
        self.fresh()

    def leaveEvent(self, event):
        self.hunt.clear(self.game, self.now.elapsed())
        self.fresh()
        super().leaveEvent(event)

    def set_quiet(self, quiet: bool):
        if quiet:
            self._clear_miss()
            self.hunt.clear(self.game, self.now.elapsed())
            self.walk_press = self.walk_pointer = None
            self.note_cue = self.note_press = self.trail_cue = self.closing_note = None
        self.game.set_quiet(quiet, self.now.elapsed())
        self.fresh()

    def _clear_miss(self):
        self._miss_until = 0
        self._comfort_started = None
        if self.status == self.MISS_COMFORT_STATUS:
            self.status = ""

    def _cancel_press(self):
        self._clear_miss()
        self.hunt.clear(self.game, self.now.elapsed())
        self.press = None
        self.walk_press = self.walk_pointer = None
        self.game.abandon_lift(self.now.elapsed())
        self.background_press = False
        self.item_press = None
        self.note_press = None
        if self.carry is not None:
            self.carry.drop(self.now.elapsed())

    def event(self, event):
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate, QEvent.Type.Hide):
            self._cancel_press()
        return super().event(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        colors = self.palette()
        painter.fillRect(self.rect(), colors.base())
        painter.setPen(colors.mid().color())
        painter.drawLine(18, self.FLOOR, self.width() - 18, self.FLOOR)
        pose = self.pose
        if not self.workspace_view.visible:
            painter.setPen(colors.text().color())
            painter.drawText(16, 20, "Пампи вне видимого стола или идёт переход.")
            return
        _, _, motion = self._anchor()
        now = self.now.elapsed()
        frame, pet_box = self._placed_frame(now)
        self._paint_pet(painter, frame, pet_box, now)
        painter.setPen(colors.text().color())
        for item in self._paint_order():
            paint_prop(painter, item, self._item_box(item, pet_box, now, pet_frame=frame), now)
        trail = self._trail_visual(now)
        if trail is not None and CLIPS["trail_click"].frame(trail[1]) == 2:
            paw_x = pet_box.x() + round(104 * pet_box.width() / FRAME_SIDE)
            paint_covering_paw(painter, self._item_box(trail[0], pet_box, now), paw_x, self.FLOOR)
        if (closing := self._note_retrieval(now)) is not None:
            item, age = closing
            where, opacity = retrieve_note_box(item, pet_box, self.FLOOR, age)
            painter.save()
            painter.setOpacity(opacity)
            paint_prop(painter, item, where, now)
            painter.restore()
        holding = self.press is not None and self.press.kind is Gesture.HOLD
        action = "быстрый шаг" if pose.motion.fast else pose.action
        painter.drawText(16, 20, motion or self.WORKSPACE_CAPTION.get(self.workspace_reaction)
                         or ("Сон (состояние в симуляторе)" if self.workspace_sleeping else "")
                         or ("поглаживание" if holding else "")
                         or ("Пампи остановилась и ждёт." if pose.motion.phase is Phase.STANDING_PAUSE else "")
                         or self.status or
                         f"{action} · кадр {1 + (pose.jump.frame if pose.jump.phase is not JumpPhase.SITTING else pose.motion.frame)}"
                         + (f" · опора {pose.motion.support}" if pose.motion.support else ""))

    def mousePressEvent(self, event):
        button = event.button()
        if button not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            return super().mousePressEvent(event)
        self.hunt.clear(self.game, self.now.elapsed())
        self.fresh()
        if (self.carry or self.hunt.leap is not None or self._comfort_started is not None
                or not self.workspace_view.interactive):
            event.accept()
            return
        pos = event.position().toPoint()
        item = self._item_at(pos)
        if item is not None:
            self.item_press = (button, item.id)
        elif button is Qt.MouseButton.LeftButton:
            if self._on_pet(pos):
                carried_note = next((p for p in self.pose.items
                                     if p.kind is Kind.NOTE and p.status is Status.CARRIED), None)
                if carried_note is not None:
                    self.note_press = (Press(pos.x(), pos.y(), self.now.elapsed()), carried_note.id)
                elif self.pose.action == "sitting":
                    self.press = Press(pos.x(), pos.y(), self.now.elapsed())
                    self.status = ""
                elif self.pose.motion.phase in (Phase.WALKING, Phase.STANDING_PAUSE):
                    self.walk_can_tap = self._on_head(pos)
                    self.walk_press = Press(pos.x(), pos.y(), self.now.elapsed())
            else:
                self.background_press = True
        event.accept()

    def _follow(self, pos, now):
        if self.press and self.press.track(pos.x(), pos.y(), now) is Gesture.DRAG:
            if self.carry is None:
                x = self.pose.motion.ground_x
                self.carry = Carry.from_press(self.press, x, self.FLOOR, 64, 446, 125, lifted_at=now)
            self.carry.follow(pos.x(), pos.y())

    def _follow_walk(self, point, now):
        if self.walk_press.track(point.x(), point.y(), now) is not Gesture.DRAG:
            return
        if self.walk_pointer is None and not self.game.prepare_lift(now):
            return
        self.walk_pointer = point
        if self.carry is not None:
            self.carry.follow(point.x(), point.y())
        else:
            self._lift_walking_pet(now)

    def _lift_walking_pet(self, now):
        if self.walk_press is None or self.walk_pointer is None or self.carry is not None:
            return False
        supported = self.game.advance(now)
        x = self.game.lift_if_supported(now)
        if x is None:
            return False
        self._carry_entry = self.art.choose(supported)
        self.carry = Carry.from_press(self.walk_press, x, self.FLOOR, self.game.motion.lo,
                                     self.game.motion.hi, 125, lifted_at=now)
        self.carry.follow(self.walk_pointer.x(), self.walk_pointer.y())
        return True

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        now = self.now.elapsed()
        self._follow(point, now)
        if self.note_press is not None:
            self.note_press[0].track(point.x(), point.y(), now)
        if self.walk_press is not None:
            self._follow_walk(point, now)
        if self.hunt.enabled:
            allowed = (event.buttons() == Qt.MouseButton.NoButton and self.rect().contains(point)
                       and self.FLOOR - 44 <= point.y() <= self.FLOOR + 18
                       and not self._on_pet(point) and self._item_at(point) is None)
            self.hunt.observe((point.x(), point.y()) if allowed else None, self.game, now)
        self.fresh()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        button = event.button()
        if button not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            return super().mouseReleaseEvent(event)
        self.fresh()
        if not self.workspace_view.interactive:
            self._cancel_press()
            event.accept()
            return
        now = self.now.elapsed()
        pos = event.position().toPoint()
        if self.item_press is not None and self.item_press[0] == button:
            _, pid = self.item_press
            self.item_press = None
            item = self._item_at(pos)
            if item is not None and item.id == pid:
                if button is Qt.MouseButton.RightButton:
                    if self.game.dismiss_note(pid, now):
                        near = (item.status is Status.ON_GROUND and self.game.ready
                                and self.pose.action == "sitting"
                                and abs(item.x - self.pose.motion.ground_x) <= 55)
                        self.status = "Пампи забрала записку." if near else "Записка закрыта."
                        if near:
                            self.closing_note = (item, now)
                            self.note_cue = ("delivery_dismiss", now, CLIPS["delivery_dismiss"].length)
                elif self.game.click_item(pid, now):
                    self.status = {Kind.NOTE: "Записка: ты сегодня молодец.",
                                   Kind.TOY: "Пампи отдаёт игрушку.",
                                   Kind.FOOTPRINT: self.TRAIL_STATUS}[item.kind]
                    if item.kind is Kind.TOY:
                        self.toy_cue = (item.id, self.game.desk, now)
                        self._pet_started = None
                    elif item.kind is Kind.FOOTPRINT and self.pose.action == "sitting":
                        self.trail_cue = (item.id, self.game.desk, now)
            event.accept()
            self.fresh()
            return
        if button is Qt.MouseButton.RightButton:
            event.accept()
            return
        if self.note_press is not None:
            (press, pid), self.note_press = self.note_press, None
            if (press.release(pos.x(), pos.y(), now) is Gesture.CLICK
                    and self._on_pet(pos) and self._item_at(pos) is None
                    and self.game.place_carried_note(pid, now)):
                if self.pose.motion.phase is Phase.SITTING:
                    self.status = "Пампи кладёт записку."
                    self.note_cue = ("delivery_click", now, 360)
                else:
                    self.status = "Пампи остановится и положит записку."
            event.accept()
            self.fresh()
            return
        if self.walk_press is not None:
            self._follow_walk(pos, now)
            press, self.walk_press = self.walk_press, None
            self.walk_pointer = None
            gesture = press.release(pos.x(), pos.y(), now)
            if gesture is Gesture.DRAG:
                if self.carry is not None:
                    self.carry.drop(now)
                else:
                    self.game.abandon_lift(now)
            elif (gesture is Gesture.CLICK and self.walk_can_tap
                    and self._item_at(pos) is None and self._on_head(pos)
                    and self.game.attention_on_walk(now)):
                self.status = ""
            event.accept()
            self.fresh()
            return
        if self.press:
            self._follow(pos, now)
            gesture = self.press.release(pos.x(), pos.y(), now)
            self.press = None
            if gesture is Gesture.DRAG and self.carry:
                self._clear_miss()
                self.carry.drop(now)
            elif gesture is Gesture.HOLD:
                self._clear_miss()
                self.status = "Пампи довольно щурится."
                self._pet_started = now
            elif self._on_pet(pos):
                if (now < self._miss_until and self._on_head(pos) and self.pose.action == "sitting"
                        and self.pose.jump.phase is JumpPhase.SITTING and not self.game.jump.quiet):
                    self.status = self.MISS_COMFORT_STATUS
                    self._comfort_started = now
                    self._pet_started = None
                else:
                    self.status = "Пампи заметила прикосновение."
                    self._pet_started = now
                self._miss_until = 0
            event.accept()
            self.fresh()
            return
        if not self.background_press:
            event.accept()
            return
        self.background_press = False
        if self._item_at(pos) is not None or self._on_pet(pos):
            event.accept()
            return
        self.status = ""
        self._clear_miss()
        self.note_cue = self.trail_cue = self.closing_note = None
        self.game.walk_to(pos.x(), now)
        self.fresh()
        event.accept()


class Preview(QWidget):
    closed = Signal()

    def __init__(self, bank: SpriteBank, *, atlas: Atlas | None = None,
                 simulate_workspaces: bool = False, gnome_workspaces: bool = False,
                 return_to_pet: bool = False, bundled_art: bool = False):
        super().__init__()
        self.setWindowTitle("Пампи · пробная сцена")
        self.bundled_art_unavailable = False
        if bundled_art and atlas is None:
            try:
                atlas = load_draft_atlas(bank.reference)
            except (OSError, ValueError):
                self.bundled_art_unavailable = True
        self.stage = Stage(bank, atlas=atlas, simulate_workspaces=simulate_workspaces,
                           native_workspaces=gnome_workspaces)
        self.workspace_source = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("ЛКМ: идти или выбрать предмет. ПКМ по записке: убрать."))
        if self.bundled_art_unavailable:
            layout.addWidget(QLabel("Кадры движения недоступны. Пробная сцена работает с базовой позой."))
        layout.addWidget(self.stage)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        for caption, action in (
            ("Прыжок", lambda now: self.stage.game.request_jump(now)),
            ("Отменить прыжок", lambda now: self.stage.game.cancel_jump(now)),
            ("Записка", self.stage.game.deliver_note),
            ("Игрушка", self._throw),
        ):
            button = QPushButton(caption)
            button.clicked.connect(lambda checked=False, a=action: self._action(a))
            buttons.addWidget(button)
        quiet = QCheckBox("Тихо")
        quiet.toggled.connect(self.stage.set_quiet)
        buttons.addWidget(quiet)
        hunt = QCheckBox("Охота в сцене")
        hunt.toggled.connect(self.stage.set_hunt)
        buttons.addWidget(hunt)
        if simulate_workspaces:
            desks = QHBoxLayout()
            layout.addLayout(desks)
            desks.addWidget(QLabel("Симулятор:"))
            for name in "ABC":
                button = QPushButton(name)
                button.clicked.connect(lambda checked=False, desk=name: self.stage.simulate_desk(desk))
                desks.addWidget(button)
            for title, setter in (("Обзор", self.stage.simulate_overview), ("Закрепить", self._pin),
                                  ("Сон", self._sleep), ("Появляться у края", self._peek)):
                toggle = QCheckBox(title)
                toggle.toggled.connect(setter)
                if title == "Закрепить":
                    self.pin_button = toggle
                desks.addWidget(toggle)
        if gnome_workspaces:
            self.workspace_status = QLabel()
            layout.addWidget(self.workspace_status)
            desks = QHBoxLayout()
            layout.addLayout(desks)
            self.pin_button = QCheckBox("Закрепить (проба)")
            self.pin_button.toggled.connect(self._pin)
            asleep = QCheckBox("Сон (проба)")
            asleep.toggled.connect(self._sleep)
            desks.addWidget(self.pin_button)
            desks.addWidget(asleep)
            self._workspace_snapshot(None)
            try:
                from .workspace_dbus import WorkspaceSource
            except ImportError:
                self.workspace_status.setText("GNOME: QtDBus недоступен. Обычная сцена.")
            else:
                self.workspace_source = WorkspaceSource(self._workspace_snapshot, parent=self)
                self.workspace_source.query()
        if return_to_pet:
            back = QPushButton("Вернуться к Пампи")
            back.clicked.connect(self.close)
            layout.addWidget(back)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.stage.fresh)
        self.timer.start()

    def closeEvent(self, event):
        super().closeEvent(event)
        if event.isAccepted():
            self.timer.stop()
            if self.workspace_source is not None:
                self.workspace_source.close()
            self.closed.emit()

    def _workspace_snapshot(self, snapshot: Snapshot | None):
        self.stage.receive_workspace(snapshot)
        self.workspace_status.setText("GNOME: подтверждены рабочие столы."
                                      if snapshot else "GNOME: нет источника. Обычная сцена.")
        self.pin_button.setEnabled(snapshot is not None)
        with QSignalBlocker(self.pin_button):
            self.pin_button.setChecked(self.stage.workspaces.mode is Follow.PINNED)

    def _pin(self, enabled):
        if not self.stage.simulate_pin(enabled):
            self.pin_button.setChecked(False)

    def _sleep(self, enabled):
        self.stage.set_workspace_sleep(enabled)

    def _peek(self, enabled):
        self.stage.prefer_peek = self.stage.simulated_workspaces and enabled
        self.stage.fresh()

    def _action(self, action):
        self.stage.fresh()
        if (self.stage.carry or self.stage.press or self.stage.walk_press
                or not self.stage.workspace_view.interactive):
            return
        now = self.stage.now.elapsed()
        self.stage.hunt.clear(self.stage.game, now)
        if self.stage.hunt.leap is not None:
            self.stage.fresh()
            return
        self.stage.status = ""
        self.stage.note_cue = self.stage.closing_note = None
        action(now)
        self.stage.fresh()

    def _throw(self, now):
        pose = self.stage.game.advance(now)
        self.stage.game.toy(410 if pose.motion.ground_x < 255 else 100, now)
