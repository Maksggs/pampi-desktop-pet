"""Validate original sprites before any device-scale rendering."""
from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
import json
import re
from typing import Any

from PySide6.QtGui import QImage

from .core import CLIPS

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
        return cls(reference, stable | studies if drafts else stable)

    def image_for(self, clip: str, frame: int) -> QImage:
        # Missing artwork is a source-preview fallback, not an implemented visual clip.
        pictures = self.clips.get(clip)
        return pictures[frame] if pictures else self.reference
