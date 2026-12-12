#!/usr/bin/python3
"""Linux stdio adapter; accepts only the three Pampi signal constants."""
import json
import os
from pathlib import Path
import socket
import stat
import struct
import sys

HEADER = struct.Struct("=I")
MAX = 64
ALLOWED = frozenset(("activity", "pause", "blur"))


def event_from(payload):
    if not 0 < len(payload) <= MAX:
        raise ValueError("invalid signal")
    entries = json.loads(payload.decode("ascii"), object_pairs_hook=list)
    if type(entries) is not list or len(entries) != 1 or type(entries[0]) is not tuple:
        raise ValueError("invalid signal")
    name, value = entries[0]
    if name != "event" or type(value) is not str or value not in ALLOWED:
        raise ValueError("invalid signal")
    return value


def endpoint(env):
    runtime = Path(env.get("XDG_RUNTIME_DIR", ""))
    if not runtime.is_absolute():
        raise ValueError("missing private runtime")
    info = runtime.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("invalid private runtime")
    return runtime / "pampi-work-browser.sock"


def forward(target, event):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as local:
        local.settimeout(0.25)
        local.connect(str(target))
        local.sendall(('{"event":"%s"}\n' % event).encode("ascii"))


def run(reader, writer, deliver):
    while True:
        head = reader.read(HEADER.size)
        if not head:
            return 0
        if len(head) != HEADER.size:
            return 2
        n, = HEADER.unpack(head)
        if not 0 < n <= MAX:
            return 2
        payload = reader.read(n)
        if len(payload) != n:
            return 2
        try:
            deliver(event_from(payload))
            ok = True
        except (OSError, ValueError):
            ok = False
        reply = b'{"ok":true}' if ok else b'{"ok":false}'
        writer.write(HEADER.pack(len(reply)) + reply)
        writer.flush()


if __name__ == "__main__":
    try:
        target = endpoint(os.environ)
    except (OSError, ValueError):
        sys.exit(2)
    sys.exit(run(sys.stdin.buffer, sys.stdout.buffer, lambda e: forward(target, e)))
