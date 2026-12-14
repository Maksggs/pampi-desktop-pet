#!/usr/bin/env bash
# Nested Weston and XTEST on a new Xvfb only. No desktop input, no install.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
if [[ ${1:-} != --private ]]; then
    exec env -u DISPLAY -u WAYLAND_DISPLAY -u XAUTHORITY -u DBUS_SESSION_BUS_ADDRESS \
        xvfb-run -a -s '-screen 0 960x720x24 -nolisten tcp' \
        timeout 22s bash "$0" --private
fi
[[ ${DISPLAY:-} =~ ^:[0-9]+(\.0)?$ && ${XAUTHORITY:-} == */xvfb-run.*/Xauthority && -f $XAUTHORITY ]]
tmp=$(mktemp -d)
pid=
cleanup() {
    if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'test ! -f "$tmp/weston.log" || tail -30 "$tmp/weston.log" >&2; exit 124' TERM
mkdir -m 700 "$tmp/runtime" "$tmp/config" "$tmp/home"
export XDG_RUNTIME_DIR="$tmp/runtime" XDG_CONFIG_HOME="$tmp/config" HOME="$tmp/home"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$tmp/no-bus" NO_AT_BRIDGE=1 GTK_USE_PORTAL=0
export WAYLAND_DISPLAY=pampi-private-wayland XDG_SESSION_TYPE=wayland PAMPI_XVFB_PROBE=1
export PYTHONPATH="$root/src" PYTHONDONTWRITEBYTECODE=1 QT_SCALE_FACTOR=1
unset QT_PLUGIN_PATH QT_QPA_PLATFORMTHEME
weston=${PAMPI_WESTON_EXECUTABLE:-weston}
conf=()
if [[ -n ${PAMPI_WESTON_SHELL_CLIENT:-} ]]; then
    printf '[shell]\nclient=%s\n' "$PAMPI_WESTON_SHELL_CLIENT" > "$tmp/weston.ini"
    conf=(--config="$tmp/weston.ini")
else
    conf=(--no-config)
fi
"$weston" --backend=x11 --renderer=pixman --width=900 --height=650 \
    --socket="$WAYLAND_DISPLAY" --idle-time=0 "${conf[@]}" --log="$tmp/weston.log" &
pid=$!
for _ in {1..80}; do
    [[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]] && break
    kill -0 "$pid" || { cat "$tmp/weston.log" >&2; exit 1; }
    sleep .05
done
[[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]]
QT_QPA_PLATFORM=wayland "${PAMPI_PYTHON:-$root/.venv/bin/python}" "$root/packaging/probes/wayland_input.py" "$tmp" || {
    tail -25 "$tmp/weston.log" >&2
    exit 1
}
