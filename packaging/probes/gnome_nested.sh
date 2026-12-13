#!/usr/bin/env bash
# Real GNOME Shell, private virtual display and bus. No session or system install.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
if [[ ${1:-} != --private ]]; then
    [[ $# == 1 ]] || { echo "usage: $0 GNOME_ADDON.zip" >&2; exit 2; }
    archive=$(realpath -- "$1")
    test -f "$archive"
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    mkdir -m 700 "$tmp"/{home,run,config,data,cache}
    export HOME="$tmp/home" XDG_RUNTIME_DIR="$tmp/run" XDG_CONFIG_HOME="$tmp/config"
    export XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache"
    export GSETTINGS_BACKEND=keyfile XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=wayland
    export NO_AT_BRIDGE=1 GTK_USE_PORTAL=0 LIBGL_ALWAYS_SOFTWARE=1 GIO_USE_VFS=local
    unset WAYLAND_DISPLAY DISPLAY XAUTHORITY DBUS_SESSION_BUS_ADDRESS DBUS_SYSTEM_BUS_ADDRESS SESSION_MANAGER
    # Deliberately omit service directories: no desktop daemons are activated.
    cat > "$tmp/bus.conf" <<'XML'
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type><listen>unix:tmpdir=/tmp</listen><auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/><allow receive_sender="*" eavesdrop="true"/><allow own="*"/>
  </policy>
</busconfig>
XML
    ulimit -c 0
    xvfb-run -a -s '-screen 0 1280x800x24 +extension GLX -nolisten tcp' \
        dbus-run-session --config-file="$tmp/bus.conf" -- \
        timeout 22s bash "$0" --private "$archive" "$tmp"
    exit
fi
archive=$2
tmp=$3
[[ ${DISPLAY:-} =~ ^:[0-9]+(\.0)?$ && ${XAUTHORITY:-} == */xvfb-run.*/Xauthority && -f $XAUTHORITY ]]
[[ "$XDG_RUNTIME_DIR" == "$tmp/run" && "$XDG_DATA_HOME" == "$tmp/data" && "$HOME" == "$tmp/home" ]]
[[ ${DBUS_SESSION_BUS_ADDRESS:-} == unix:* ]]
export DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"
uuid=pampi-workspaces@maksggs.github.io
gnome-shell --version | grep -Eq '^GNOME Shell 46([.]|$)'
test "$(unzip -Z -1 "$archive" | sort | paste -sd,)" = 'extension.js,metadata.json,workspace-state.mjs'
dest="$XDG_DATA_HOME/gnome-shell/extensions/$uuid"
mkdir -p "$dest"
unzip -q "$archive" -d "$dest"
gsettings set org.gnome.shell disable-user-extensions false
gsettings set org.gnome.shell enabled-extensions "['$uuid']"
gsettings set org.gnome.mutter dynamic-workspaces false
gsettings set org.gnome.desktop.wm.preferences num-workspaces 3
gsettings set org.gnome.desktop.wm.keybindings switch-to-workspace-2 "['<Control><Alt>2']"
gsettings set org.gnome.shell.keybindings toggle-overview "['<Control><Alt>o']"
shell=
cleanup() {
    if [[ -n $shell ]]; then kill "$shell" 2>/dev/null || true; wait "$shell" || true; fi
    if [[ ${passed:-0} != 1 ]]; then tail -30 "$tmp/shell.log" 2>/dev/null || true; fi
}
trap cleanup EXIT
gnome-shell --mode=user --nested --wayland --no-x11 --sm-disable --wayland-display pampi-nested-gnome >"$tmp/shell.log" 2>&1 &
shell=$!
export PAMPI_NESTED_SHELL_PID="$shell"
service=io.github.maksggs.Pampi.Workspaces1
for _ in {1..120}; do
    if [[ -S "$XDG_RUNTIME_DIR/pampi-nested-gnome" ]] &&
        gdbus call --session --timeout 1 --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
            --method org.freedesktop.DBus.NameHasOwner "$service" | grep -q true; then break; fi
    kill -0 "$shell"
    sleep .07
done
export WAYLAND_DISPLAY=pampi-nested-gnome QT_QPA_PLATFORM=wayland PYTHONPATH="$root/src"
export PYTHONDONTWRITEBYTECODE=1
"${PAMPI_PYTHON:-$root/.venv/bin/python}" "$root/packaging/probes/gnome_nested.py"
passed=1
