#!/usr/bin/env bash
# Package the opt-in source without installing or enabling anything.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
uuid='pampi-workspaces@maksggs.github.io'
source_dir="$root/integrations/gnome/$uuid"
out=${1:-"$root/dist/gnome-workspaces"}
python=${PAMPI_PYTHON:-python3}
mkdir -p -- "$out"
out=$(cd -- "$out" && pwd)
filename="$uuid.shell-extension.zip"
if [[ -e "$out/$filename" || -e "$out/$filename.sha256" ]]; then
    printf '%s\n' 'GNOME addon already present; choose a fresh output directory.' >&2
    exit 2
fi
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
gnome-extensions pack --out-dir="$temp" --extra-source=workspace-state.mjs "$source_dir"
"$python" - "$temp/$filename" "$source_dir" "$uuid" <<'PY'
import json
from pathlib import Path
import sys
import zipfile

archive, source, uuid = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
expected = {"extension.js", "metadata.json", "workspace-state.mjs"}
with zipfile.ZipFile(archive) as bundle:
    if bundle.testzip() is not None or len(bundle.namelist()) != len(expected) or set(bundle.namelist()) != expected:
        raise SystemExit("Unexpected GNOME addon archive contents")
    for name in expected:
        if bundle.read(name) != (source / name).read_bytes():
            raise SystemExit(f"GNOME addon content mismatch: {name}")
    metadata = json.loads(bundle.read("metadata.json"))
    if metadata.get("uuid") != uuid or metadata.get("shell-version") != ["46"]:
        raise SystemExit("Unexpected GNOME addon identity or compatibility")
PY
mv -T --no-clobber -- "$temp/$filename" "$out/$filename"
test ! -e "$temp/$filename"
(cd "$out"; sha256sum -- "$filename" >"$filename.sha256")
printf '%s\n' "Verified GNOME addon: $out/$filename"
