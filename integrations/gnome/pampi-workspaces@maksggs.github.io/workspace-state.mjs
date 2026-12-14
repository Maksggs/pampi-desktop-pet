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
        // get_workspaces() is not exported to GJS by Mutter. Use the
        // introspected count/index API present in the supported GNOME 46.
        const count = manager.get_n_workspaces();
        if (!Number.isInteger(count) || count < 1 || count > 64)
            return "";
        const spaces = Array.from({length: count}, (_, i) => manager.get_workspace_by_index(i));
        const active = manager.get_active_workspace();
        if (!active || spaces.some(space => !space) || !spaces.includes(active))
            return "";
        return JSON.stringify({schema: 1, epoch: this.epoch, active: this.id(active),
            overview: Boolean(overview), workspaces: spaces.map(space => this.id(space))});
    }
}
