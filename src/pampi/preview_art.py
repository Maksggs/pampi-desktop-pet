"""Bind preview states to approved artwork without mirroring an ear."""
from PySide6.QtGui import QImage

from .animation import FRAME_SIDE, SpriteBank
from .atlas import Atlas, Frame
from .game import GamePose
from .jump import JumpPhase
from .motion import Phase

MOTION = {
    Phase.RISING: ("stand_up", 4),
    Phase.WALKING: ("walk", 8),
    Phase.STANDING_PAUSE: ("walk", 8),
    Phase.TURNING: ("turn", 5),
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


class PreviewArt:
    def __init__(self, bank: SpriteBank, atlas: Atlas | None = None):
        self.bank = bank
        self.atlas = atlas
        self._anchors: dict[int, tuple[int, int]] = {}
        self._ear_images: dict[bool, QImage] = {}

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
               pet_frame: int | None = None) -> Frame:
        facing = "right" if pose.motion.facing == 1 else "left"
        if carrying or dropping:
            return self.seated(self.bank.reference)
        phase, index = pose.jump.phase, pose.jump.frame
        if phase in POUNCE:
            return self._indexed("pounce", facing, POUNCE[phase] + index, 6)
        if phase is JumpPhase.WITHDRAW:
            return self._indexed("cancel_pounce", facing, index, 3)
        if phase is JumpPhase.QUIET_SETTLE:
            return self._indexed("celebrate_quiet", facing, index, 3)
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

    def _indexed(self, tag: str, facing: str, index: int, count: int) -> Frame:
        if self.atlas is not None:
            clip = self.atlas.animation(tag, facing)
            if clip is not None and len(clip.frames) == count and 0 <= index < count:
                return clip.frames[index]
        return self.seated(self.bank.reference)
