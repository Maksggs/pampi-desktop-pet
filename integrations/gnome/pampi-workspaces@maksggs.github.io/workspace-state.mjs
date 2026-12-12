// Keep a stable ID for the lifetime of a Meta.Workspace, not for its index.
export class WorkspaceState {
    constructor(epoch) {
        this.epoch = epoch;
        this.ids = new WeakMap();
        this.sequence = 0;
    }

    id(workspace) {
        if (!this.ids.has(workspace))
            this.ids.set(workspace, "desk-" + (++this.sequence));
        return this.ids.get(workspace);
    }

    snapshot(manager, overview) {
        const spaces = manager.get_workspaces();
        const active = manager.get_active_workspace();
        if (!active || !spaces.includes(active) || spaces.length > 64)
            return "";
        return JSON.stringify({schema: 1, epoch: this.epoch, active: this.id(active),
            overview: Boolean(overview), workspaces: spaces.map(space => this.id(space))});
    }
}
