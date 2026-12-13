#!/usr/bin/env bash
# Build the VS Code addon without publishing or installing it.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source_dir="$root/integrations/vscode"
out=${1:-"$root/dist/vscode-addon"}
python=${PAMPI_PYTHON:-python3}
vsce=${PAMPI_VSCE:-vsce}
command -v "$vsce" >/dev/null
mkdir -p -- "$out"
out=$(cd -- "$out" && pwd)
version=$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["version"])' "$source_dir/package.json")
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
filename="pampi-work-signals-$version.vsix"
[[ ! -e "$out/$filename" && ! -e "$out/$filename.sha256" ]] || {
    printf '%s\n' 'VS Code addon already present; choose a fresh output directory.' >&2
    exit 2
}
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
(cd "$source_dir"; "$vsce" package --no-dependencies --skip-license --out "$temp/$filename")
"$python" - "$temp/$filename" "$source_dir" <<'PY'
import json
from pathlib import Path
import sys
import zipfile

archive, source = map(Path, sys.argv[1:])
manifest = {"extension.vsixmanifest", "[Content_Types].xml"}
files = {"extension/extension.js", "extension/package.json", "extension/readme.md"}
with zipfile.ZipFile(archive) as bundle:
    members = [name for name in bundle.namelist() if not name.endswith("/")]
    if bundle.testzip() is not None or len(members) != len(manifest | files) or set(members) != manifest | files:
        raise SystemExit(f"Unexpected VSIX contents: {members}")
    for packed, name in (("extension.js", "extension.js"), ("readme.md", "README.md")):
        if bundle.read("extension/" + packed) != (source / name).read_bytes():
            raise SystemExit(f"VSIX content mismatch: {name}")
    metadata = json.loads(bundle.read("extension/package.json"))
    setting = metadata["contributes"]["configuration"]["properties"]["pampi.workSignals"]
    if (metadata.get("publisher"), metadata.get("name"), setting.get("default")) != ("Maksggs", "pampi-work-signals", False):
        raise SystemExit("Unexpected VSIX identity or default settings")
PY
mv -T --no-clobber -- "$temp/$filename" "$out/$filename"
test ! -e "$temp/$filename"
(cd "$out"; sha256sum -- "$filename" >"$filename.sha256")
printf '%s\n' "Verified VS Code addon: $out/$filename"
