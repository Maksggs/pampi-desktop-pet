"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vscode = require("vscode");

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
async function waitFor(check, label) {
    for (let i = 0; i < 80; i++) {
        if (check()) return;
        await sleep(50);
    }
    throw new Error("Missing isolated test signal: " + label);
}

async function run() {
    const receiptsPath = process.env.PAMPI_PROBE_RECEIPTS;
    const fixture = process.env.PAMPI_PROBE_ROOT;
    assert.ok(fixture && receiptsPath && receiptsPath.startsWith(fixture + "/"));
    const config = vscode.workspace.getConfiguration("pampi");
    const global = vscode.ConfigurationTarget.Global;
    const editorExtension = vscode.extensions.getExtension("Maksggs.pampi-work-signals");
    assert.ok(editorExtension, "Pampi extension was loaded");
    if (process.env.PAMPI_PROBE_INSTALLED === "1") {
        assert.ok(editorExtension.extensionPath.startsWith(fixture + "/extensions/"));
        assert.equal(editorExtension.packageJSON.version, "0.1.0");
        await waitFor(() => editorExtension.isActive, "installed extension startup");
    } else {
        await editorExtension.activate();
    }
    const receipts = () => fs.readFileSync(receiptsPath, "utf8").trim().split("\n").slice(1);
    const open = async (name) => {
        const document = await vscode.workspace.openTextDocument(vscode.Uri.file(fixture + "/" + name));
        const editor = await vscode.window.showTextDocument(document, {preview: false});
        await waitFor(() => vscode.window.state.focused && vscode.window.activeTextEditor === editor,
            "focused fixture editor");
        return editor;
    };
    const edit = async editor => {
        assert.ok(await editor.edit(builder => builder.insert(new vscode.Position(0, 0), "fixture ")));
        await sleep(350);
    };

    let editor = await open("fixture-a.txt");
    assert.equal(config.get("workSignals"), false);
    await edit(editor);
    assert.deepEqual(receipts(), []);
    await config.update("workSignals", true, global);
    await edit(editor);
    await waitFor(() => receipts().length === 1, "activity");
    assert.equal(receipts()[0], "activity True coding");
    await waitFor(() => fs.existsSync(fixture + "/paw-raised"), "raised paw in compact window");
    await open("fixture-b.txt");
    await waitFor(() => receipts().length === 2, "editor switch blur");
    editor = vscode.window.activeTextEditor;
    await edit(editor);
    await waitFor(() => receipts().length === 3, "activity after switching");
    await config.update("workSignals", false, global);
    await waitFor(() => receipts().length === 4, "disable blur");
    await waitFor(() => fs.existsSync(fixture + "/paw-rested"), "idle frame after blur");
    await edit(editor);
    assert.deepEqual(receipts().map(line => line.split(" ").slice(0, 2).join(" ")),
        ["activity True", "blur False", "activity True", "blur False"]);
    await vscode.commands.executeCommand("workbench.action.files.revert");
    await open("fixture-a.txt");
    await vscode.commands.executeCommand("workbench.action.files.revert");
    fs.writeFileSync(fixture + "/passed", "extension host, exact IPC events and compact Qt paw raised/rested passed\n", {flag: "wx"});
}

module.exports = {run};
