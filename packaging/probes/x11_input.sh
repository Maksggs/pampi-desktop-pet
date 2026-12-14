#!/usr/bin/env bash
# Opens only a temporary X server; never injects input on the current desktop.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
runner=$(command -v xvfb-run)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -m 700 "$tmp/runtime"
unset DISPLAY WAYLAND_DISPLAY XAUTHORITY QT_PLUGIN_PATH QT_QPA_PLATFORMTHEME
export XDG_RUNTIME_DIR="$tmp/runtime" XDG_CONFIG_HOME="$tmp/config" XDG_SESSION_TYPE=x11
export QT_QPA_PLATFORM=xcb PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/src"
export PAMPI_XVFB_PROBE=1
for scale in 1 1.5; do
    QT_SCALE_FACTOR="$scale" timeout 15s "$runner" -a -s '-screen 0 640x480x24 -nolisten tcp' \
        "${PAMPI_PYTHON:-$root/.venv/bin/python}" "$root/packaging/probes/x11_input.py"
done
