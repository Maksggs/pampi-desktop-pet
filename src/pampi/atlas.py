"""Contract for authored animation art; never infer or mirror missing poses."""
from __future__ import annotations

import argparse
from importlib.resources import files
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from PySide6.QtGui import QImage

from .animation import FRAME_SIDE, SpriteBank, palette
from .core import CLIPS

TAGS = frozenset(CLIPS) | frozenset("""
    tail_flick walk celebrate browser_input coding trail delivery pounce
    stand_up stop_and_sit turn walk_to_trot cancel_pounce coding_stop beg_hover
    pet_release walk_head_click picked_up drop_near_edge trail_click stalk_abort
    miss_comfort delivery_click delivery_dismiss coding_pet browser_blur
    doze_ignores_typing celebrate_quiet toy_launch toy_retarget toy_offer
    workspace_ear workspace_peek workspace_sleep_return
""".split())
FACINGS = frozenset(("front", "left", "right"))
SUPPORTS = frozenset(("sit", "left_paw", "right_paw", "lie", "landing", "carry", "air"))
EVENTS = frozenset(("place_note", "release_toy", "pick_up_toy"))


@dataclass(frozen=True)
class Frame:
    image: QImage
    duration_ms: int
    anchor: tuple[int, int]
    support: str
    event: str | None

    def origin_for(self, x: float, y: float, size: int) -> tuple[float, float]:
        """Draw origin in logical pixels; anchor is in original source pixels."""
        if size <= 0:
            raise ValueError("rendered size must be positive")
        scale = size / FRAME_SIDE
        return x - self.anchor[0] * scale, y - self.anchor[1] * scale


@dataclass(frozen=True)
class Animation:
    frames: tuple[Frame, ...]
    loop: bool

    def frame_at(self, elapsed_ms: int) -> Frame:
        if elapsed_ms < 0:
            raise ValueError("negative elapsed time")
        if self.loop:
            elapsed_ms %= sum(frame.duration_ms for frame in self.frames)
        for frame in self.frames:
            if elapsed_ms < frame.duration_ms:
                return frame
            elapsed_ms -= frame.duration_ms
        return self.frames[-1]


@dataclass(frozen=True)
class Atlas:
    clips: dict[tuple[str, str], Animation]

    def animation(self, tag: str, facing: str) -> Animation | None:
        return self.clips.get((tag, facing))


def load_draft_atlas(reference: QImage) -> Atlas:
    """Preview-only sprite study; never auto-load for an ordinary app launch."""
    root = files("pampi").joinpath("assets")
    clips = {}
    for stem in ("walk_right_draft", "walk_left_draft", "stand_sit_right_draft",
                 "stand_sit_left_draft", "pounce_right_draft", "pounce_left_draft"):
        sheet = QImage.fromData(root.joinpath(f"{stem}.png").read_bytes(), "PNG")
        document = json.loads(root.joinpath(f"{stem}.json").read_text(encoding="utf-8"))
        atlas = validate_atlas(sheet, document, reference)
        if clips.keys() & atlas.clips.keys():
            raise ValueError(f"{stem}: duplicate bundled draft clip")
        clips.update(atlas.clips)
    return Atlas(clips)


def _ints(value: Any, n: int, field: str) -> tuple[int, ...]:
    if not isinstance(value, list) or len(value) != n or any(type(v) is not int for v in value):
        raise ValueError(f"{field} must have {n} integers")
    return tuple(value)


def validate_atlas(sheet: QImage, document: Any, reference: QImage) -> Atlas:
    if sheet.isNull():
        raise ValueError("cannot decode atlas PNG")
    if not isinstance(document, dict) or type(document.get("schema")) is not int or document["schema"] != 1:
        raise ValueError("unsupported atlas schema")
    entries = document.get("clips")
    if not isinstance(entries, list) or not entries:
        raise ValueError("atlas needs at least one clip")
    allowed = palette(reference)
    result: dict[tuple[str, str], Animation] = {}
    crops: dict[tuple[int, int, int, int], QImage] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("invalid clip")
        tag, facing, loop = entry.get("tag"), entry.get("facing"), entry.get("loop")
        if not isinstance(tag, str) or tag not in TAGS:
            raise ValueError(f"unknown clip tag: {tag!r}")
        if not isinstance(facing, str) or facing not in FACINGS or type(loop) is not bool:
            raise ValueError(f"{tag}: invalid direction or loop flag")
        if (tag, facing) in result:
            raise ValueError(f"{tag}/{facing}: duplicate clip")
        frames = entry.get("frames")
        if not isinstance(frames, list) or not frames:
            raise ValueError(f"{tag}: missing frames")
        authored = []
        seen_events = set()
        for index, frame in enumerate(frames):
            label = f"{tag}/{facing} frame {index + 1}"
            if not isinstance(frame, dict):
                raise ValueError(f"{label}: invalid frame")
            x, y, w, h = rect = _ints(frame.get("rect"), 4, f"{label} rect")
            if (w, h) != (FRAME_SIDE, FRAME_SIDE):
                raise ValueError(f"{label}: source rectangle must be 256×256")
            if x < 0 or y < 0 or x + w > sheet.width() or y + h > sheet.height():
                raise ValueError(f"{label}: frame lies outside the atlas")
            ax, ay = _ints(frame.get("anchor"), 2, f"{label} anchor")
            if not (0 <= ax < w and 0 <= ay < h):
                raise ValueError(f"{label}: anchor lies outside the frame")
            duration = frame.get("duration_ms")
            if type(duration) is not int or duration <= 0:
                raise ValueError(f"{label}: duration_ms must be positive")
            support = frame.get("support")
            if not isinstance(support, str) or support not in SUPPORTS:
                raise ValueError(f"{label}: unknown support")
            event = frame.get("event")
            if event is not None:
                if not isinstance(event, str) or event not in EVENTS:
                    raise ValueError(f"{label}: unknown event")
                if loop or event in seen_events:
                    raise ValueError(f"{label}: repeatable item event")
                seen_events.add(event)
            if rect not in crops:
                crop = sheet.copy(*rect)
                try:
                    colors = palette(crop)
                except ValueError as exc:
                    raise ValueError(f"{label}: {exc}") from exc
                if not any(color >> 24 for color in colors):
                    raise ValueError(f"{label}: empty frame")
                if not colors <= allowed:
                    raise ValueError(f"{label}: color outside the approved palette")
                crops[rect] = crop
            authored.append(Frame(crops[rect], duration, (ax, ay), support, event))
        result[tag, facing] = Animation(tuple(authored), loop)
    return Atlas(result)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a Pampi animation atlas")
    parser.add_argument("png", type=Path)
    parser.add_argument("json", type=Path)
    args = parser.parse_args(argv)
    try:
        # Keep the canonical palette in the project; never select it from the candidate.
        atlas = validate_atlas(QImage(str(args.png), "PNG"), json.loads(args.json.read_text(encoding="utf-8")),
                               SpriteBank.load().reference)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    print(f"OK: {len(atlas.clips)} clips, {sum(len(c.frames) for c in atlas.clips.values())} frame entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
