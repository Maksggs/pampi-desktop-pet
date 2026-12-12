"use strict";

const net = require("node:net");
const path = require("node:path");

function endpoint(env, platform = process.platform) {
    if (platform !== "linux") return null;
    const runtime = env.XDG_RUNTIME_DIR;
    return runtime && path.isAbsolute(runtime)
        ? path.join(runtime, "pampi-work-vscode.sock")
        : null;
}

function deliver(socketPath, signal) {
    const socket = net.createConnection(socketPath);
    socket.setTimeout(300);
    socket.on("timeout", () => socket.destroy());
    socket.on("error", () => socket.destroy());
    socket.once("connect", () => socket.end(JSON.stringify({event: signal}) + "\n"));
}

function wire(vscode, env, send = deliver, now = Date.now) {
    const target = endpoint(env);
    if (!target) return [];
    let active = false;
    let last = -Infinity;
    const allowed = () => vscode.workspace.getConfiguration("pampi").get("workSignals") === true;
    const clear = () => {
        if (active) send(target, "blur");
        active = false;
        last = -Infinity;
    };
    return [
        vscode.workspace.onDidChangeTextDocument(event => {
            if (!allowed() || !vscode.window.state.focused) return;
            const editor = vscode.window.activeTextEditor;
            // Document identity only. Do not access URI, buffer, or change payloads.
            if (!editor || editor.document !== event.document) return;
            const stamp = now();
            if (stamp - last < 240) return;
            last = stamp;
            active = true;
            send(target, "activity");
        }),
        vscode.window.onDidChangeWindowState(state => { if (!state.focused) clear(); }),
        vscode.window.onDidChangeActiveTextEditor(clear),
        vscode.workspace.onDidChangeConfiguration(event => {
            if (event.affectsConfiguration("pampi.workSignals") && !allowed()) clear();
        }),
        {dispose: clear}
    ];
}

function activate(context) {
    context.subscriptions.push(...wire(require("vscode"), process.env));
}

module.exports = {activate, wire, endpoint};
