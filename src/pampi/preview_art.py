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


class PreviewArt:
    def __init__(self, bank: SpriteBank, atlas: Atlas | None = None):
        self.bank = bank
        self.atlas = atlas
        self._anchors: dict[int, tuple[int, int]] = {}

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
        if reaction and self.atlas is not None:
            tag, elapsed = reaction
            clip = self.atlas.animation(tag, "front")
            if clip is not None:
                return clip.frame_at(elapsed)
        if sleeping:
            return self.seated(self.bank.image_for("sleep", 0))
        if pet_frame is not None:
            return self.seated(self.bank.image_for("idle_pet_head", pet_frame))
        return self.seated(self.bank.reference)

    def _indexed(self, tag: str, facing: str, index: int, count: int) -> Frame:
        if self.atlas is not None:
            clip = self.atlas.animation(tag, facing)
            if clip is not None and len(clip.frames) == count and 0 <= index < count:
                return clip.frames[index]
        return self.seated(self.bank.reference)
