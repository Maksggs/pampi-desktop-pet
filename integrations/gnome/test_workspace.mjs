import {test} from "node:test";
import assert from "node:assert/strict";
import {WorkspaceState} from "./pampi-workspaces@maksggs.github.io/workspace-state.mjs";

test("workspace identity survives reordering and replacement gets another ID", () => {
    const a = {}, b = {};
    let spaces = [a, b], active = a;
    const manager = {get_n_workspaces: () => spaces.length, get_workspace_by_index: index => spaces[index], get_active_workspace: () => active};
    const state = new WorkspaceState("session-1");
    const get = () => JSON.parse(state.snapshot(manager, false));
    const first = get();
    spaces = [b, a];
    assert.equal(get().active, first.active);
    active = {};
    spaces = [b, active];
    assert.ok(!first.workspaces.includes(get().active));
    spaces = [b];
    assert.equal(state.snapshot(manager, true), "");
});

test("Mutter count and index API refuses incomplete or overlarge snapshots", () => {
    const active = {};
    let count = 65;
    let lookups = 0;
    const manager = {
        get_n_workspaces: () => count,
        get_workspace_by_index: index => { lookups++; return index === 0 ? active : null; },
        get_active_workspace: () => active,
    };
    const source = new WorkspaceState("fixture");
    assert.equal(source.snapshot(manager, false), "");
    assert.equal(lookups, 0);
    count = 2;
    assert.equal(source.snapshot(manager, true), "");
    count = 1;
    assert.equal(JSON.parse(source.snapshot(manager, true)).overview, true);
});
