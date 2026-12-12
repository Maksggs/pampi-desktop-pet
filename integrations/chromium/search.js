(() => {
    "use strict";
    const key = Symbol.for("io.github.maksggs.pampi.search");
    if (globalThis[key]) {
        globalThis[key]();
        delete globalThis[key];
        return;
    }
    let previous = -Infinity;
    let active = null;
    const unsub = new AbortController();
    const opts = {capture: true, signal: unsub.signal};
    const send = event => chrome.runtime.sendMessage({event}).catch(() => {});
    const blur = () => {
        if (active) send("blur");
        active = null;
        previous = -Infinity;
    };
    document.addEventListener("input", event => {
        const field = event.target;
        if (!event.isTrusted || !document.hasFocus()
            || !(field instanceof HTMLInputElement) || field.type !== "search"
            || field !== document.activeElement) return;
        const now = performance.now();
        if (active === field && now - previous < 650) return;
        active = field;
        previous = now;
        send("activity");
    }, opts);
    document.addEventListener("focusout", event => { if (event.target === active) blur(); }, opts);
    document.addEventListener("visibilitychange", () => { if (document.hidden) blur(); }, opts);
    window.addEventListener("blur", blur, opts);
    window.addEventListener("pagehide", blur, opts);
    globalThis[key] = () => { blur(); unsub.abort(); };
})();
