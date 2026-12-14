#!/usr/bin/env bash
# Needs local Linux VS Code, Xvfb and the existing Python venv.
# Optional VSIX is installed into the discarded profile only.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
if [ "$#" -gt 1 ]; then echo "usage: $0 [package.vsix]" >&2; exit 2; fi
vsix=""
if [ "$#" -eq 1 ]; then vsix=$(realpath -- "$1"); test -f "$vsix"; fi
code="${PAMPI_CODE_EXECUTABLE:-$(command -v code)}"
test -x "$code"
runner="${PAMPI_XVFB_RUN:-$(command -v xvfb-run)}"
test -x "$runner"
tmp=$(mktemp -d)
receiver=''
cleanup() {
    if [ -n "$receiver" ]; then kill "$receiver" 2>/dev/null || true; wait "$receiver" || true; fi
    rm -rf -- "$tmp" 2>/dev/null || true
}
trap cleanup EXIT
mkdir -m 700 "$tmp/runtime" "$tmp/home" "$tmp/config" "$tmp/data" "$tmp/cache" "$tmp/profile" "$tmp/extensions"
mkdir "$tmp/profile/User"
cat > "$tmp/profile/User/settings.json" <<'JSON'
{"telemetry.telemetryLevel":"off","update.mode":"none","extensions.autoCheckUpdates":false,
"extensions.autoUpdate":false,"workbench.startupEditor":"none","workbench.enableExperiments":false,
"chat.disableAIFeatures":true,"security.workspace.trust.enabled":false}
JSON
printf 'local test only\n' > "$tmp/fixture-a.txt"
printf 'local test only\n' > "$tmp/fixture-b.txt"
export XDG_RUNTIME_DIR="$tmp/runtime" PAMPI_PROBE_ROOT="$tmp" PAMPI_PROBE_RECEIPTS="$tmp/receipts"
env -u DISPLAY -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/src" \
    .venv/bin/python -u "$root/packaging/probes/vscode_receiver.py" > "$PAMPI_PROBE_RECEIPTS" &
receiver=$!
for _ in {1..80}; do
    if grep -qx ready "$PAMPI_PROBE_RECEIPTS"; then break; fi
    kill -0 "$receiver"
    sleep .05
done
grep -qx ready "$PAMPI_PROBE_RECEIPTS"
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/config" XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache"
unset WAYLAND_DISPLAY VSCODE_IPC_HOOK_CLI VSCODE_IPC_HOOK ELECTRON_RUN_AS_NODE PAMPI_PROBE_INSTALLED
export XDG_SESSION_TYPE=x11 GTK_USE_PORTAL=0 NO_AT_BRIDGE=1
development="$root/integrations/vscode"
isolated_flags=(--disable-extensions)
if [ -n "$vsix" ]; then
    # The disposable driver owns the test runner, not the extension under test.
    # This leaves the installed VSIX as the only third-party extension.
    cli="$(dirname -- "$code")/resources/app/out/cli.js"
    test -f "$cli"
    ELECTRON_RUN_AS_NODE=1 timeout 20s "$code" "$cli" \
        --user-data-dir "$tmp/profile" --extensions-dir "$tmp/extensions" \
        --install-extension "$vsix"
    development="$tmp/driver"
    mkdir "$development"
    printf '%s\n' '{"name":"pampi-fixture-driver","publisher":"pampi-local","version":"0.0.0","engines":{"vscode":"^1.85.0"}}' \
        > "$development/package.json"
    isolated_flags=()
    export PAMPI_PROBE_INSTALLED=1
fi

timeout 35s dbus-run-session -- "$runner" -a -s '-screen 0 1280x720x24 -nolisten tcp' \
    "$code" --user-data-dir "$tmp/profile" --extensions-dir "$tmp/extensions" \
    "${isolated_flags[@]}" --disable-gpu --disable-telemetry --disable-updates --skip-welcome \
    --password-store=basic --proxy-server=http://127.0.0.1:9 \
    --extensionDevelopmentPath="$development" \
    --extensionTestsPath="$root/packaging/probes/vscode_host_test.js" >"$tmp/editor.log" 2>&1 || {
        tail -n 25 "$tmp/editor.log" >&2
        exit 1
    }
test -f "$tmp/passed"
cat "$tmp/passed"
tail -n +2 "$PAMPI_PROBE_RECEIPTS"
