"""Validate original sprites before any device-scale rendering."""
from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
import json
import re
from typing import Any

from PySide6.QtGui import QImage

from .core import CLIPS
from .workspace_art import _ear_tilt

FRAME_SIDE = 256
MAX_COLORS = 16
_STEM = re.compile(r"[a-z0-9_]+[.]png\Z")


def palette(image: QImage) -> frozenset[int]:
    if image.isNull() or (image.width(), image.height()) != (FRAME_SIDE, FRAME_SIDE):
        raise ValueError("source sprite must be a non-empty 256×256 PNG")
    argb = image.convertToFormat(QImage.Format.Format_ARGB32)
    raw = argb.bits()
    pixels = frozenset(raw.cast("I"))
    if not any((c >> 24) == 0 for c in pixels):
        raise ValueError("source sprite must include transparent pixels")
    if len(pixels) > MAX_COLORS:
        raise ValueError("source sprite exceeds 16 RGBA values")
    return pixels


CHEST_AREA = (36, 142, 125, 196)
NOTE_DIPS = (0, 4, 8, 3)
TOY_PICKUP_DIPS = (3, 10, 5)
TOY_OFFER_DIPS = (0, -3, 8, 3)


def _lower_muzzle(base: QImage, dip: int) -> QImage:
    """Nod from the seated pose without resampling the palette or moving paws."""
    source = base.convertToFormat(QImage.Format.Format_ARGB32)
    image = source.copy()
    source_pixels, image_pixels = source.constBits(), image.bits()
    source_stride, image_stride = source.bytesPerLine(), image.bytesPerLine()
    start, stop = 10 * 4, 192 * 4  # ARGB32: four bytes per pixel
    clear = bytes(source_pixels[:4]) * (192 - 10)
    for y in range(162):
        taper = min(1.0, (162 - y) / 30)
        displacement = round(taper * dip)
        if displacement:
            src_y = y - displacement
            src = src_y * source_stride
            dst = y * image_stride
            image_pixels[dst + start:dst + stop] = (
                source_pixels[src + start:src + stop] if src_y >= 0 else clear)
    return image


def _chest_breath(base: QImage, amplitude: int) -> QImage:
    """Small nearest-pixel motion of the chest tuft, not the whole sprite."""
    source = base.convertToFormat(QImage.Format.Format_ARGB32)
    image = source.copy()
    left, top, right, bottom = CHEST_AREA
    for y in range(top, bottom):
        slope_y = min(1.0, (y - top) / 15, (bottom - y) / 20)
        for x in range(left, right):
            slope_x = min(1.0, (x - left) / 15, (right - x) / 28)
            displacement = amplitude * slope_x * slope_y
            dx, dy = round(displacement), round(displacement * 0.55)
            if dx or dy:
                image.setPixel(x, y, source.pixel(x + dx, y + dy))
    return image


def _tail_lift(base: QImage, amplitude: int) -> QImage:
    """Deform only the outer fringe, with no interpolation or new colors."""
    source = base.convertToFormat(QImage.Format.Format_ARGB32)
    image = source.copy()
    for x in range(165, 211):
        weight = min(1.0, (x - 164) / 30)
        for y in range(148, 239):
            # Leave contact pixels intact: the tail stays tucked at her feet.
            grounded = min(1.0, (239 - y) / 14)
            lift = round(amplitude * weight * grounded)
            if lift:
                image.setPixel(x, y, source.pixel(x, y + lift))
    return image


@dataclass
class SpriteBank:
    reference: QImage
    clips: dict[str, tuple[QImage, ...]]

    @classmethod
    def load(cls, *, drafts: bool = False) -> SpriteBank:
        root = files("pampi").joinpath("assets")

        def read(name: str) -> QImage:
            if not isinstance(name, str) or not _STEM.fullmatch(name):
                raise ValueError("invalid sprite filename")
            return QImage.fromData(root.joinpath(name).read_bytes(), "PNG")

        doc: Any = json.loads(root.joinpath("manifest.json").read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or doc.get("schema") != 1 or not isinstance(doc.get("clips"), dict):
            raise ValueError("unsupported source sprite manifest")
        reference = read(doc["reference"])
        reference_palette = palette(reference)
        preview = doc.get("draft_clips", {})
        if not isinstance(preview, dict):
            raise ValueError("invalid draft clip list")
        cache = {doc["reference"]: reference}

        def load_clips(entries):
            result = {}
            for tag, names in entries.items():
                if tag not in CLIPS or not isinstance(names, list) or len(names) != len(CLIPS[tag].frames):
                    raise ValueError(f"{tag}: missing or mismatched authored frames")
                frames = []
                for name in names:
                    if not isinstance(name, str):
                        raise ValueError(f"{tag}: invalid frame name")
                    if name not in cache:
                        im = read(name)
                        if not palette(im) <= reference_palette:
                            raise ValueError(f"{name}: color outside the approved palette")
                        cache[name] = im
                    frames.append(cache[name])
                result[tag] = tuple(frames)
            return result

        stable, studies = load_clips(doc["clips"]), load_clips(preview)
        inhale = tuple(_chest_breath(reference, amount) for amount in (1, 2, 3))
        stable["idle"] = (reference, *inhale, inhale[1], inhale[0])
        half = stable["blink"][0]
        happy = stable["idle_pet_head"][1]
        stable["celebrate"] = (reference, half, happy, happy, happy, half, happy, reference)
        stable["trail_click"] = (half, stable["blink"][1], happy, reference)
        seated_dips = {0: reference}
        def seated_dip(dip: int) -> QImage:
            if dip not in seated_dips:
                seated_dips[dip] = _lower_muzzle(reference, dip)
            return seated_dips[dip]
        stable["note_place"] = tuple(seated_dip(dip) for dip in NOTE_DIPS)
        stable["toy_pickup"] = tuple(seated_dip(dip) for dip in TOY_PICKUP_DIPS)
        stable["toy_offer"] = tuple(seated_dip(dip) for dip in TOY_OFFER_DIPS)
        stable["delivery_dismiss"] = (half, reference, stable["blink"][1], half)
        shy = _ear_tilt(half.convertToFormat(QImage.Format.Format_ARGB32),
                        left=108, right=183, top=10, base_y=58, shift=-5)
        stable["miss_comfort"] = (shy, half, happy, reference)
        tail = {amount: _tail_lift(reference, amount) for amount in (2, 4, 6, 9)}
        glance = _tail_lift(stable["blink"][0], 4)
        stable["tail_flick"] = (reference, tail[2], tail[4], tail[6], tail[2], reference)
        stable["idle_touch_tail"] = (tail[9], glance, tail[2], reference)
        # Small folded-ear motion while lying down; the tail and paws
        # stay untouched, even when the nose was already hidden.
        def folded_twitch(base: QImage) -> QImage:
            return _ear_tilt(base.convertToFormat(QImage.Format.Format_ARGB32),
                             left=16, right=98, top=92, base_y=121, shift=-5)

        rest = stable["rest_no_petting"]
        tucked = stable["sleep_tucked"][0]
        stable["rest_no_petting"] = (rest[0], folded_twitch(rest[0]), *rest[2:])
        stable["rest_already_tucked"] = (tucked, folded_twitch(tucked), tucked)
        return cls(reference, stable | studies if drafts else stable)

    def image_for(self, clip: str, frame: int) -> QImage:
        # Missing artwork is a source-preview fallback, not an implemented visual clip.
        pictures = self.clips.get(clip)
        return pictures[frame] if pictures else self.reference
