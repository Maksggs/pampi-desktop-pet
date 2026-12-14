import Gio from "gi://Gio";
import GLib from "gi://GLib";
import {Extension} from "resource:///org/gnome/shell/extensions/extension.js";
import * as Main from "resource:///org/gnome/shell/ui/main.js";
import {WorkspaceState} from "./workspace-state.mjs";

const SERVICE = "io.github.maksggs.Pampi.Workspaces1";
const OBJECT = "/io/github/maksggs/Pampi/Workspaces1";
const INTERFACE = `<node><interface name="${SERVICE}">
    <method name="GetSnapshot"><arg name="state" type="s" direction="out"/></method>
</interface></node>`;

export default class PampiWorkspaces extends Extension {
    enable() {
        this._state = new WorkspaceState(GLib.uuid_string_random());
        this._owner = Gio.bus_own_name(Gio.BusType.SESSION, SERVICE, Gio.BusNameOwnerFlags.NONE,
            connection => {
                if (!this._state) return;
                this._impl = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
                this._impl.export(connection, OBJECT);
            }, null, () => {
                this._impl?.unexport();
                this._impl = null;
            });
    }

    disable() {
        this._state = null;
        this._impl?.unexport();
        this._impl = null;
        if (this._owner) Gio.bus_unown_name(this._owner);
        this._owner = 0;
    }

    GetSnapshot() {
        return this._state?.snapshot(global.workspace_manager, Main.overview.visible) ?? "";
    }
}
