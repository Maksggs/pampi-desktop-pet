import Gio from "gi://Gio";
import GLib from "gi://GLib";
import {WorkspaceState} from "../../integrations/gnome/pampi-workspaces@maksggs.github.io/workspace-state.mjs";

const service = "io.github.maksggs.Pampi.Workspaces1";
const object = "/io/github/maksggs/Pampi/Workspaces1";
const xml = `<node><interface name="${service}">
  <method name="GetSnapshot"><arg type="s" direction="out"/></method>
  <method name="SetDesk"><arg type="i" direction="in"/></method>
</interface></node>`;

const epoch = ARGV[0];
if (!/^fixture-[a-z]+$/.test(epoch))
    throw new Error("expected fixture lifetime ID");
const spaces = [{}, {}, {}];
const state = new WorkspaceState(epoch);
let active = 0;
const fixture = {
    GetSnapshot() {
        return state.snapshot({get_n_workspaces: () => spaces.length, get_workspace_by_index: index => spaces[index], get_active_workspace: () => spaces[active]}, false);
    },
    SetDesk(index) {
        if (index >= 0 && index < spaces.length) active = index;
    },
};
const conn = Gio.DBus.session;
const impl = Gio.DBusExportedObject.wrapJSObject(xml, fixture);
impl.export(conn, object);
const owner = Gio.bus_own_name_on_connection(conn, service, Gio.BusNameOwnerFlags.NONE, null, null);
new GLib.MainLoop(null, false).run();
Gio.bus_unown_name(owner);
