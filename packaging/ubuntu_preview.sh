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
if command -v gnome-extensions >/dev/null 2>&1; then
    bash packaging/pack_gnome_workspace.sh "$out/gnome-addon"
fi
archive="Pampi-ubuntu-x86_64-preview-$tag.tar.gz"
tar -czf "$out/$archive" -C "$out/bundle" Pampi -C "$root/packaging" install_ubuntu.sh
(cd "$out"; sha256sum "$archive" >"$archive.sha256")
clean=$(mktemp -d)
trap 'rm -rf -- "$clean"' EXIT
tar -xzf "$out/$archive" -C "$clean"
diff -r "$out/bundle/Pampi/_internal/pampi-build" "$clean/Pampi/_internal/pampi-build"
# No source checkout or Python on PATH for the frozen executable.
(cd "$clean"; env -u PYTHONPATH PATH=/nonexistent QT_QPA_PLATFORM=offscreen ./Pampi/Pampi --workspace-preview --smoke)
export XDG_DATA_HOME="$clean/Данные Пампи" XDG_CONFIG_HOME="$clean/config"
mkdir -p "$XDG_CONFIG_HOME/Pampi"
printf 'keep\n' > "$XDG_CONFIG_HOME/Pampi/sentinel"
bash "$clean/install_ubuntu.sh"
test -f "$XDG_DATA_HOME/applications/io.github.maksggs.Pampi.desktop"
env -u PYTHONPATH PATH=/nonexistent QT_QPA_PLATFORM=offscreen "$XDG_DATA_HOME/pampi-desktop-pet/Pampi/Pampi" --smoke
bash "$XDG_DATA_HOME/pampi-desktop-pet/install_ubuntu.sh" uninstall
test ! -e "$XDG_DATA_HOME/pampi-desktop-pet"
test ! -e "$XDG_DATA_HOME/applications/io.github.maksggs.Pampi.desktop"
test "$(cat "$XDG_CONFIG_HOME/Pampi/sentinel")" = keep
printf '\nLocal preview: %s\n' "$out/$archive"
