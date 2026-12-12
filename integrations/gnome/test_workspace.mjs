import {test} from "node:test";
import assert from "node:assert/strict";
import {WorkspaceState} from "./pampi-workspaces@maksggs.github.io/workspace-state.mjs";

test("workspace identity survives reordering and replacement gets another ID", () => {
    const a = {}, b = {};
    let spaces = [a, b], active = a;
    const manager = {get_workspaces: () => spaces, get_active_workspace: () => active};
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
