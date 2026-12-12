"use strict";

const HOST = "io.github.maksggs.pampi";
let native = null;
let owner = null;
let idle = null;

function clear() {
    clearTimeout(idle);
    const old = native;
    native = null;
    owner = null;
    if (old) old.disconnect();
}

chrome.action.onClicked.addListener(tab => {
    if (!Number.isInteger(tab.id)) return;
    chrome.scripting.executeScript({target: {tabId: tab.id}, files: ["search.js"]})
        .catch(() => {}); // Restricted pages stay off; no fallback permission.
});

chrome.runtime.onMessage.addListener((message, sender) => {
    if (sender.id !== chrome.runtime.id || sender.frameId !== 0 || !Number.isInteger(sender.tab?.id)
        || !message || Object.keys(message).length !== 1
        || !["activity", "blur"].includes(message.event)) return;
    if (message.event === "blur" && (!native || owner !== sender.tab.id)) return;
    if (message.event === "activity") owner = sender.tab.id;
    if (!native) {
        const port = chrome.runtime.connectNative(HOST);
        native = port;
        port.onDisconnect.addListener(() => {
            void chrome.runtime.lastError;
            if (native === port) native = null;
        });
    }
    try {
        native.postMessage({event: message.event});
        clearTimeout(idle);
        idle = setTimeout(clear, 2000);
    } catch {
        clear();
    }
});
