"""Bind preview states to approved artwork without mirroring an ear."""
from PySide6.QtGui import QImage

from .animation import FRAME_SIDE, SpriteBank
from .atlas import Atlas, Frame
from .core import CLIPS
from .game import GamePose
from .jump import JumpPhase, JumpPose
from .motion import MotionPose, Phase

MOTION = {
    Phase.RISING: ("stand_up", 4),
    Phase.WALKING: ("walk", 8),
    Phase.STANDING_PAUSE: ("walk", 8),
    Phase.SITTING_DOWN: ("stop_and_sit", 4),
}
POUNCE = {JumpPhase.CROUCH: 0, JumpPhase.AIRBORNE: 2, JumpPhase.LANDING: 4}
WORKSPACE_FRAMES = {"workspace_ear": (3, 100), "workspace_peek": (5, 90),
                    "workspace_sleep_return": (3, 140)}
WORKSPACE_MS = {tag: count * duration for tag, (count, duration) in WORKSPACE_FRAMES.items()}


def _ear_tilt(base: QImage, *, left: int, right: int, top: int, base_y: int,
              shift: int) -> QImage:
    """A nearest-pixel shear of the tall ear only; zero motion at its root."""
    image = base.copy()
    for y in range(top, base_y):
        offset = round(shift * (base_y - y) / (base_y - top))
        if not offset:
            continue
        for x in range(left, right):
            source_x = x - offset
            pixel = base.pixel(source_x, y) if left <= source_x < right else base.pixel(left, y)
            image.setPixel(x, y, pixel)
    return image


def _tuck_paws(base: QImage, strength: int) -> QImage:
    """Preview-only bend: shorten the legs gradually below the chest."""
    source = base.convertToFormat(QImage.Format.Format_ARGB32)
    image = source.copy()
    top = 159
    for x in range(32, 141):
        width = max(0.0, min(1.0, (x - 32) / 12, (141 - x) / 27))
        scale = 1 - strength * 0.057 * width
        for y in range(top, FRAME_SIDE):
            from_y = min(FRAME_SIDE - 1, top + round((y - top) / scale))
            image.setPixel(x, y, source.pixel(x, from_y))
    return image


class PreviewArt:
    def __init__(self, bank: SpriteBank, atlas: Atlas | None = None):
        self.bank = bank
        self.atlas = atlas
        self._anchors: dict[int, tuple[int, int]] = {}
        self._ear_images: dict[bool, QImage] = {}
        self._tucked_frames: dict[int, Frame] = {}

    def seated(self, image: QImage) -> Frame:
        key = image.cacheKey()
        if key not in self._anchors:
            feet = next((y for y in range(FRAME_SIDE - 1, -1, -1) if any(
                image.pixelColor(x, y).alpha() >= 24 for x in range(FRAME_SIDE)
            )), FRAME_SIDE - 1)
            self._anchors[key] = (FRAME_SIDE // 2, feet)
        return Frame(image, 1, self._anchors[key], "sit", None)

    def choose(self, pose: GamePose, *, carrying: bool = False, dropping: bool = False,
               sleeping: bool = False, reaction: tuple[str, int] | None = None,
               pet_frame: int | None = None, carry_phase: tuple[int, int | None] | None = None,
               carry_entry: Frame | None = None) -> Frame:
        facing = "right" if pose.motion.facing == 1 else "left"
        if carrying or dropping:
            if carry_phase is not None:
                picked, drop_age = carry_phase
                if picked == 0 and carry_entry is not None and (drop_age is None or drop_age < 90):
                    return carry_entry
                return self._carry_frame(picked, drop_age)
            return self.seated(self.bank.reference)
        phase, index = pose.jump.phase, pose.jump.frame
        if phase is JumpPhase.CHEER:
            clip = self.atlas.animation("celebrate", "front") if self.atlas is not None else None
            if clip is not None and len(clip.frames) == 8:
                return clip.frames[index]
            return self.seated(self.bank.image_for("celebrate", index))
        if phase in POUNCE:
            return self._indexed("pounce", facing, POUNCE[phase] + index, 6)
        if phase in (JumpPhase.WITHDRAW, JumpPhase.QUIET_SETTLE):
            return self._jump_exit(pose.jump, facing)
        if pose.motion.phase is Phase.TURNING:
            return self._turn_frame(pose.motion, facing)
        if pose.motion.phase in MOTION:
            tag, count = MOTION[pose.motion.phase]
            return self._indexed(tag, facing, pose.motion.frame, count)
        if reaction:
            tag, elapsed = reaction
            if tag in WORKSPACE_FRAMES:
                frame = self._workspace_frame(tag, elapsed, sleeping)
                if frame is not None:
                    return frame
            elif not sleeping and self.atlas is not None:
                clip = self.atlas.animation(tag, "front")
                if clip is not None:
                    return clip.frame_at(elapsed)
            if tag in ("trail_click", "delivery_dismiss", "toy_offer", "toy_pickup") and not sleeping:
                index = CLIPS[tag].frame(elapsed)
                return self.seated(self.bank.image_for(tag, index))
        if sleeping:
            return self.seated(self.bank.image_for("sleep", 0))
        if pet_frame is not None:
            return self.seated(self.bank.image_for("idle_pet_head", pet_frame))
        return self.seated(self.bank.reference)

    def _workspace_frame(self, tag: str, elapsed: int, sleeping: bool) -> Frame | None:
        count, duration = WORKSPACE_FRAMES[tag]
        if sleeping != (tag == "workspace_sleep_return") or not 0 <= elapsed < count * duration:
            return None
        if self.atlas is not None:
            clip = self.atlas.animation(tag, "front")
            if clip is not None and len(clip.frames) == count:
                return clip.frame_at(elapsed)
        index = elapsed // duration
        base = self.bank.image_for("sleep", 0) if sleeping else self.bank.reference
        if index not in ((1, 2) if tag == "workspace_peek" else (1,)):
            return self.seated(base)
        if sleeping not in self._ear_images:
            area = (104, 173, 64, 96, -4) if sleeping else (108, 183, 10, 58, 6)
            left, right, top, base_y, shift = area
            self._ear_images[sleeping] = _ear_tilt(
                base.convertToFormat(QImage.Format.Format_ARGB32),
                left=left, right=right, top=top, base_y=base_y, shift=shift,
            )
        return self.seated(self._ear_images[sleeping])

    def _carry_frame(self, picked: int, drop_age: int | None) -> Frame:
        base = self.seated(self.bank.reference)
        clip = self.atlas.animation("picked_up", "front") if self.atlas is not None else None
        drop = self.atlas.animation("drop_near_edge", "front") if self.atlas is not None else None
        if drop_age is None or drop_age < 90:
            if clip is not None and len(clip.frames) == 4:
                return clip.frames[picked]
            strength = picked
        else:
            if drop is not None and len(drop.frames) == 5:
                return drop.frames[min(4, drop_age // 90)]
            strength = round(picked * max(0.0, (180 - drop_age) / 90))
        if not strength:
            return base
        if strength not in self._tucked_frames:
            self._tucked_frames[strength] = Frame(
                _tuck_paws(base.image, strength), 100, base.anchor, "carry", None)
        return self._tucked_frames[strength]

    def _jump_exit(self, pose: JumpPose, facing: str) -> Frame:
        if self.atlas is None:
            return self.seated(self.bank.reference)
        withdrawing = pose.phase is JumpPhase.WITHDRAW
        custom = self.atlas.animation("cancel_pounce" if withdrawing else "celebrate_quiet", facing)
        pounce = self.atlas.animation("pounce", facing)
        source = pose.from_crouch if withdrawing else 5
        if pose.frame == 0 and pounce is not None and len(pounce.frames) == 6 and source is not None:
            return pounce.frames[source]
        if custom is not None and len(custom.frames) == 3:
            return custom.frames[pose.frame]
        if pose.frame == 1 and pounce is not None and len(pounce.frames) == 6:
            # Release the loaded crouch or residual landing compression using
            # the already drawn raised pose, with the same ground anchor.
            return pounce.frames[0]
        return self.seated(self.bank.reference)

    def _turn_frame(self, motion: MotionPose, facing: str) -> Frame:
        if self.atlas is None or motion.turn_to is None:
            return self.seated(self.bank.reference)
        clip = self.atlas.animation("turn", facing)
        if clip is not None and len(clip.frames) == 5:
            return clip.frames[motion.frame]
        target = "right" if motion.turn_to == 1 else "left"
        old_walk = self.atlas.animation("walk", facing)
        old_rise = self.atlas.animation("stand_up", facing)
        old_sit = self.atlas.animation("stop_and_sit", facing)
        new_rise = self.atlas.animation("stand_up", target)
        new_walk = self.atlas.animation("walk", target)
        old_pose = old_rise if motion.turn_support_frame is None else old_walk
        from_rise = motion.turn_support_frame is None
        first = 3 if from_rise else motion.turn_support_frame
        selected = ((old_pose, first, 4 if from_rise else 8),
                    (old_sit, 1, 4), (new_rise, 1, 4),
                    (new_rise, 2, 4), (new_walk, 0, 8))
        # An incomplete custom atlas stays honest. Never flip a directional
        # frame just to fill the missing side.
        if any(clip is None or len(clip.frames) != count for clip, _, count in selected):
            return self.seated(self.bank.reference)
        clip, index, _ = selected[motion.frame]
        return clip.frames[index]

    def _indexed(self, tag: str, facing: str, index: int, count: int) -> Frame:
        if self.atlas is not None:
            clip = self.atlas.animation(tag, facing)
            if clip is not None and len(clip.frames) == count and 0 <= index < count:
                return clip.frames[index]
        return self.seated(self.bank.reference)
