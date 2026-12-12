"""Strict, small read-only snapshots from an optional workspace source."""
from dataclasses import dataclass
import json
import re

SERVICE = "io.github.maksggs.Pampi.Workspaces1"
OBJECT_PATH = "/io/github/maksggs/Pampi/Workspaces1"
_ID = re.compile(r"[a-z0-9-]{1,48}\Z")


@dataclass(frozen=True)
class Snapshot:
    epoch: str
    active: str
    overview: bool
    workspaces: frozenset[str]


def parse_snapshot(value: str) -> Snapshot:
    if type(value) is not str or len(value) > 4096:
        raise ValueError("invalid workspace snapshot")
    obj = json.loads(value)
    if type(obj) is not dict or set(obj) != {"schema", "epoch", "active", "overview", "workspaces"}:
        raise ValueError("invalid workspace fields")
    if type(obj["schema"]) is not int or obj["schema"] != 1 or type(obj["overview"]) is not bool:
        raise ValueError("invalid workspace metadata")
    ids = obj["workspaces"]
    if type(ids) is not list or not 1 <= len(ids) <= 64:
        raise ValueError("invalid workspace list")
    active, epoch = obj["active"], obj["epoch"]
    if any(type(s) is not str or not _ID.fullmatch(s) for s in (*ids, active, epoch)):
        raise ValueError("invalid workspace ID")
    if len(set(ids)) != len(ids) or active not in ids:
        raise ValueError("invalid active workspace")
    # Namespace IDs by source lifetime so old objects cannot leak into a restarted adapter.
    return Snapshot(epoch, f"{epoch}:{active}", obj["overview"],
                    frozenset(f"{epoch}:{desk}" for desk in ids))
