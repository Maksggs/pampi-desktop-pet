#!/usr/bin/env bash
# Builds one local offline preview; does not install or publish it.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
tag=$(git rev-parse --short HEAD)
out="dist/ubuntu-preview-$tag"
arch=$(uname -m)
if [ "$arch" != x86_64 ]; then
    printf '%s\n' 'This Ubuntu preview recipe has only been checked on x86_64.' >&2
    exit 2
fi
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/src" \
    .venv/bin/python -m unittest discover -s tests
PYTHONPATH="$root/src" .venv/bin/python packaging/build_candidate.py --out "$out"
archive="Pampi-ubuntu-x86_64-preview-$tag.tar.gz"
tar -czf "$out/$archive" -C "$out/bundle" Pampi
(cd "$out"; sha256sum "$archive" >"$archive.sha256")
clean=$(mktemp -d)
trap 'rm -rf -- "$clean"' EXIT
tar -xzf "$out/$archive" -C "$clean"
# No source checkout or Python on PATH for the frozen executable.
(cd "$clean"; env -u PYTHONPATH PATH=/nonexistent QT_QPA_PLATFORM=offscreen ./Pampi/Pampi --workspace-preview --smoke)
printf '\nLocal preview: %s\n' "$out/$archive"
