#!/usr/bin/env bash
# Exercises the real Qt receiver without starting, enabling, or contacting GNOME.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -m 700 "$tmp/runtime" "$tmp/home" "$tmp/config" "$tmp/cache" "$tmp/data"
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
export HOME="$tmp/home" XDG_RUNTIME_DIR="$tmp/runtime" XDG_CONFIG_HOME="$tmp/config"
export XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache" GIO_USE_VFS=local
export DBUS_SYSTEM_BUS_ADDRESS="unix:path=$tmp/no-system-bus"
export QT_QPA_PLATFORM=offscreen PAMPI_BUS_PROBE=1
export PYTHONPATH="$root/src" PYTHONDONTWRITEBYTECODE=1
timeout 15s dbus-run-session -- "${PAMPI_PYTHON:-$root/.venv/bin/python}" "$root/packaging/probes/gnome_bus.py"
