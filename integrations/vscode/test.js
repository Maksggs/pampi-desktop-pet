"use strict";

const {test} = require("node:test");
const assert = require("node:assert/strict");
const {endpoint, wire} = require("./extension");

test("Linux adapter needs an absolute private runtime root", () => {
    assert.equal(endpoint({XDG_RUNTIME_DIR: "relative"}, "linux"), null);
    assert.equal(endpoint({XDG_RUNTIME_DIR: "/tmp/example"}, "win32"), null);
    assert.equal(endpoint({XDG_RUNTIME_DIR: "/tmp/example"}, "linux"), "/tmp/example/pampi-work-vscode.sock");
});

test("opt-in is separate, active document identity only, and focus loss clears", () => {
    const callbacks = {};
    const events = [];
    let enabled = false;
    let t = 0;
    const register = key => fn => {
        callbacks[key] = fn;
        return {dispose() {}};
    };
    const document = new Proxy({}, {get() { throw new Error("document metadata read"); }});
    const editor = {
        workspace: {
            getConfiguration: () => ({get: () => enabled}),
            onDidChangeTextDocument: register("edit"),
            onDidChangeConfiguration: register("config"),
        },
        window: {
            state: {focused: true},
            activeTextEditor: {document},
            onDidChangeWindowState: register("focus"),
            onDidChangeActiveTextEditor: register("active"),
        },
    };
    const event = new Proxy({document}, {get(obj, key) {
        if (key !== "document") throw new Error("change payload read");
        return obj[key];
    }});
    wire(editor, {XDG_RUNTIME_DIR: "/example"}, (_, signal) => events.push(signal), () => t);
    callbacks.edit(event);
    assert.deepEqual(events, []);
    enabled = true;
    callbacks.edit({document: {}});
    callbacks.edit(event);
    t = 239; callbacks.edit(event);
    t = 240; callbacks.edit(event);
    callbacks.focus({focused: false});
    editor.window.state.focused = false;
    t = 800; callbacks.edit(event);
    assert.deepEqual(events, ["activity", "activity", "blur"]);
    editor.window.state.focused = true;
    callbacks.edit(event);
    enabled = false;
    callbacks.config({affectsConfiguration: () => true});
    assert.deepEqual(events, ["activity", "activity", "blur", "activity", "blur"]);
});
