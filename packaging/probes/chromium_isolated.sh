#!/usr/bin/env bash
# Real Chrome for Testing, local-only HTML, fake input on private Xvfb only.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
cd "$root"
python=${PAMPI_PYTHON:-"$root/.venv/bin/python"}
chrome=$(realpath -- "${PAMPI_CFT_EXECUTABLE:?provide the official Chrome for Testing executable}")
if [[ ${1:-} != --private ]]; then
    runner=$(command -v xvfb-run)
    exec env -u DISPLAY -u WAYLAND_DISPLAY -u XAUTHORITY -u DBUS_SESSION_BUS_ADDRESS \
        "$runner" -a -s '-screen 0 1280x720x24 -nolisten tcp' bash "$0" --private
fi
[[ ${DISPLAY:-} =~ ^:[0-9]+(\.0)?$ && ${XAUTHORITY:-} == */xvfb-run.*/Xauthority && -f $XAUTHORITY ]]
tmp=$(mktemp -d)
pids=()
cleanup() {
    if (( ${#pids[@]} )); then kill "${pids[@]}" 2>/dev/null || true; wait "${pids[@]}" 2>/dev/null || true; fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
mkdir -m 700 "$tmp/runtime" "$tmp/home" "$tmp/config" "$tmp/cache" "$tmp/data" "$tmp/profile" "$tmp/extension"
export HOME="$tmp/home" XDG_RUNTIME_DIR="$tmp/runtime" XDG_CONFIG_HOME="$tmp/config"
export XDG_CACHE_HOME="$tmp/cache" XDG_DATA_HOME="$tmp/data"
export XDG_SESSION_TYPE=x11 GIO_USE_VFS=local GTK_USE_PORTAL=0 NO_AT_BRIDGE=1
# No portal/keyring access; this fixture handles only loopback and local files.
export DBUS_SESSION_BUS_ADDRESS="unix:path=$tmp/no-session"
export DBUS_SYSTEM_BUS_ADDRESS="unix:path=$tmp/no-system"
export PAMPI_CHROMIUM_PROBE=1
addon="$root/integrations/chromium"
cp -- "$addon/"{manifest.json,worker.js,search.js} "$tmp/extension/"
id=$("$python" - "$tmp/extension" <<'PY'
import hashlib, json, pathlib, sys
path = pathlib.Path(sys.argv[1]).resolve()
manifest = path / "manifest.json"
data = json.loads(manifest.read_bytes())
# Test-only keyboard equivalent of pressing the extension action.
data["commands"] = {"_execute_action": {"suggested_key": {"default": "Ctrl+Shift+Y"}}}
manifest.write_text(json.dumps(data), encoding="utf-8")
print(hashlib.sha256(str(path).encode()).hexdigest()[:32].translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop")))
PY
)
# Chromium resolves user native hosts inside DIR_USER_DATA, including overrides.
mkdir -p "$tmp/profile/NativeMessagingHosts" "$tmp/www"
"$python" "$addon/host_manifest.py" "$id" >"$tmp/profile/NativeMessagingHosts/io.github.maksggs.pampi.json"
cp -- "$addon/search_fixture.html" "$tmp/www/index.html"
"$python" -u - "$tmp/www" >"$tmp/port" <<'PY' &
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os, sys
os.chdir(sys.argv[1])
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass
with ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server:
    print(server.server_port, flush=True)
    server.serve_forever()
PY
pids+=($!)
env -u DISPLAY -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/src" \
    "$python" -u "$here/chromium_receiver.py" >"$tmp/received" &
pids+=($!)
for _ in {1..100}; do if [[ -s "$tmp/port" ]] && grep -qx ready "$tmp/received"; then break; fi; sleep .05; done
grep -qx ready "$tmp/received"
read -r port <"$tmp/port"
[[ "$port" =~ ^[0-9]+$ ]]
"$chrome" --no-first-run --no-default-browser-check --disable-background-networking \
    --proxy-server=http://127.0.0.1:9 --ozone-platform=x11 \
    --remote-debugging-address=127.0.0.1 --remote-debugging-port=0 \
    --user-data-dir="$tmp/profile" --load-extension="$tmp/extension" \
    "http://127.0.0.1:$port/" >"$tmp/browser.log" 2>&1 &
browser_pid=$!
pids+=("$browser_pid")
window=
for _ in {1..80}; do
    window=$(xdotool search --onlyvisible --pid "$browser_pid" | tail -1 || true)
    if [[ -n "$window" ]]; then break; fi
    sleep .1
done
if [[ -z "$window" ]]; then tail -15 "$tmp/browser.log"; exit 1; fi
read -r debug_port _ <"$tmp/profile/DevToolsActivePort"
[[ "$debug_port" =~ ^[0-9]+$ ]]
node --input-type=module - "$debug_port" "$port" "$id" <<'JS'
const [debug, fixture, id] = process.argv.slice(2);
const url = "http://127.0.0.1:"+fixture+"/";
const query = "http://127.0.0.1:"+debug+"/json/list";
const expected = "chrome-extension://"+id+"/worker.js";
let targets, worker, page;
for (let tries = 0; tries < 40 && (!worker || !page); tries++) {
    targets = await (await fetch(query)).json();
    worker = targets.find(t => t.type === "service_worker" && t.url === expected);
    page = targets.find(t => t.type === "page" && t.url === url);
    if (!worker || !page) await new Promise(resolve => setTimeout(resolve, 75));
}
if (!worker || !page) throw new Error(JSON.stringify(targets.map(({type,url})=>({type,url}))));
console.log("extension worker ID matches registered native host origin");
async function evalOn(target, expression) {
    const ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((resolve,reject) => {
        ws.addEventListener("open",resolve,{once:true});
        ws.addEventListener("error",reject,{once:true});
    });
    let result;
    try {
        result = await Promise.race([new Promise(resolve => {
            ws.addEventListener("message",e=>{ const data=JSON.parse(e.data); if(data.id===1) resolve(data); });
            ws.send(JSON.stringify({id:1,method:"Runtime.evaluate",params:{expression,awaitPromise:true,returnByValue:true}}));
        }),new Promise((_,reject)=>setTimeout(()=>reject(new Error("worker no response")),3500).unref())]);
    } finally { ws.close(); }
    return result;
}
const outcome=await evalOn(worker,`new Promise(resolve=>{
    const port=chrome.runtime.connectNative("io.github.maksggs.pampi");
    port.onMessage.addListener(reply=>{resolve(reply); port.disconnect();});
    port.onDisconnect.addListener(()=>resolve({error:chrome.runtime.lastError?.message}));
    port.postMessage({event:"blur"});
})`);
console.log("Native host reply:", JSON.stringify(outcome.result?.result?.value ?? outcome));
if (!outcome.result?.result?.value?.ok) throw new Error("native host failed");
const focused=await evalOn(page,'document.querySelector("input[type=search]")?.focus(); document.activeElement?.type === "search"');
if (!focused.result?.result?.value) throw new Error("local search not focused");
JS
grep -qx 'blur idle' "$tmp/received"
printf '%s\n' 'Native chrome worker to temporary Qt socket verified.'

xdotool windowfocus "$window"
xdotool type fixture-before
sleep .3
test "$(wc -l < "$tmp/received")" -eq 2
xdotool key ctrl+shift+y
sleep .4
xdotool type dummy-query
for _ in {1..30}; do if grep -q '^activity browser_input' "$tmp/received"; then break; fi; sleep .05; done
if ! grep -q '^activity browser_input' "$tmp/received"; then
    printf '%s\n' 'No activity from the isolated browser action.'
    tail -10 "$tmp/browser.log"
    exit 1
fi
xdotool key Tab
xdotool type dummy-plain
xdotool key Tab
xdotool type dummy-password
for _ in {1..30}; do if grep -q '^blur browser_blur\|^blur idle' "$tmp/received"; then break; fi; sleep .05; done
test "$(tail -n +3 "$tmp/received" | cut -d' ' -f1 | paste -sd,)" = activity,blur
printf '%s\n' 'Isolated Chrome search received exactly activity and blur; untreated fields sent nothing.'
