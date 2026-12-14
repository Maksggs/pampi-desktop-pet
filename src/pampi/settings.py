"""Local, versioned user preferences. Session state is deliberately not saved."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile


@dataclass(frozen=True)
class Preferences:
    size: int = 192
    quiet: bool = True

    @classmethod
    def load(cls, path: Path) -> "Preferences":
        try:
            with path.open("rb") as f:
                raw = f.read(4097)
            if len(raw) > 4096:
                return cls()
            doc = json.loads(raw)
            if not isinstance(doc, dict) or doc.get("schema") != 1:
                return cls()
            size = doc.get("size")
            quiet = doc.get("quiet")
            return cls(size if type(size) is int and size in (128, 192, 256) else 192,
                       quiet if isinstance(quiet, bool) else True)
        except (OSError, ValueError):
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"schema": 1, "size": self.size, "quiet": self.quiet}, f)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)
