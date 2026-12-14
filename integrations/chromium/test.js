"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function load(name, env) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, name), "utf8"), env, {filename: name});
}

test("search activity is opt-in and does not read field content", () => {
    class Input {
        constructor(type) { this.type = type; }
        get value() { throw new Error("never inspect input contents"); }
    }
    const fields = [];
    const listeners = new Map();
    const addEventListener = (name, fn, opts) => listeners.set(name, {fn, signal: opts.signal});
    const reported = [];
    let clock = 0;
    const doc = {addEventListener, activeElement: null, hasFocus: () => true};
    const env = vm.createContext({AbortController, HTMLInputElement: Input, document: doc,
        window: {addEventListener}, performance: {now: () => clock},
        chrome: {runtime: {sendMessage: async message => {
            assert.deepEqual(Object.keys(message), ["event"]);
            reported.push(message.event);
        }}}});
    const emit = (name, event) => {
        const hook = listeners.get(name);
        if (hook && !hook.signal.aborted) hook.fn(event);
    };
    const input = (field, trusted) => emit("input", {target: field, isTrusted: trusted});
    fields.push(new Input("search"), new Input("password"), new Input("text"));
    doc.activeElement = fields[0];
    input(fields[0], true);
    assert.deepEqual(reported, []);
    load("search.js", env);
    input(fields[0], false);
    for (const field of fields.slice(1)) {
        doc.activeElement = field;
        input(field, true);
    }
    assert.deepEqual(reported, []);
    doc.activeElement = fields[0];
    input(fields[0], true);
    clock = 649;
    input(fields[0], true);
    clock = 650;
    input(fields[0], true);
    emit("focusout", {target: fields[0]});
    input(fields[0], true);
    load("search.js", env);
    input(fields[0], true);
    assert.deepEqual(reported, ["activity", "activity", "blur", "activity", "blur"]);
});

test("worker relays only event constants from its top-level document", () => {
    let dispatch;
    let click;
    const injected = [];
    const events = [];
    const env = vm.createContext({setTimeout: () => 1, clearTimeout: () => {},
        chrome: {
            action: {onClicked: {addListener: fn => { click = fn; }}},
            scripting: {executeScript: async params => { injected.push(params.target.tabId); }},
            runtime: {
                id: "pampi",
                onMessage: {addListener: fn => { dispatch = fn; }},
                connectNative(name) {
                    assert.equal(name, "io.github.maksggs.pampi");
                    return {postMessage: m => {
                        assert.deepEqual(Object.keys(m), ["event"]);
                        events.push(m.event);
                    }, onDisconnect: {addListener() {}}, disconnect() {}};
                }
            },
        }});
    load("worker.js", env);
    click({id: 7});
    click({id: "not-an-id"});
    assert.deepEqual(injected, [7]);
    const sender = {id: "pampi", frameId: 0, tab: {id: 7}};
    dispatch({event: "activity"}, {...sender, frameId: 1});
    dispatch({event: "activity"}, {...sender, id: "unrelated"});
    dispatch({event: "activity", url: "not allowed"}, sender);
    dispatch({event: "activity"}, sender);
    dispatch({event: "blur"}, {...sender, tab: {id: 8}});
    dispatch({event: "blur"}, sender);
    assert.deepEqual(events, ["activity", "blur"]);
});
