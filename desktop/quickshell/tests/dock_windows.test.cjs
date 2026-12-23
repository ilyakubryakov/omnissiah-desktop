const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = file => fs.readFileSync(path.join(__dirname, "../bar", file), "utf8");
const Dock = vm.createContext({});
vm.runInContext(read("DockLogic.js").replace(/^\.pragma library\s*/m, ""), Dock);

const kitty = (address, title, id=1) => ({
    address, class:"kitty", title, workspace: { id, name: id > 0 ? String(id) : "special:stash" }, mapped:true
});
const apps = { kitty: { startupClass: "kitty" } };
for (const title of ["~/projects/claude", "ssh codex", "ssh agy", "agent: tools/claude", "agent: codex-helper"]) {
    assert.equal(Dock.agentInfo(kitty("0x1", title), "kitty", apps), null, title);
}
const first = kitty("0x1", "agent: claude · one");
const second = kitty("0x2", "agent: claude · two");
const third = kitty("0x3", "agent: claude · three");
assert.equal(Dock.agentInfo({...second, initialTitle: second.title}, "kitty", apps, "shell").key, "claude");

const state = {
    Dock, ranks: { order:{}, sequence:0 }, model:{ tags:{} },
    inputs: { clients:[], pinned:["kitty"], apps, minimized:{}, running:true, grouping:"terminals", titles:{} }
};
vm.runInNewContext(read("DockWindows.qml").match(/^    function refresh\(\) \{[\s\S]*?^    \}/m)[0], state);
function sync(clients) {
    state.inputs.clients = clients;
    state.refresh();
    return Array.from(state.model.pinned, s => s.address + "/" + s.tag);
}
assert.deepEqual(sync([second, first]), ["0x1/CL1","0x2/CL2"]);
assert.deepEqual(sync([second, {...first,workspace:{id:-40,name:"special:stash"}}, third]), ["0x2/CL2","0x3/CL3"]);
assert.deepEqual(sync([third, second, first]), ["0x1/CL1","0x2/CL2","0x3/CL3"]);
assert.deepEqual(sync([second]), ["0x2/CL2"]);
assert.deepEqual(sync([third, second]), ["0x2/CL2","0x3/CL1"]);
assert.deepEqual(sync([kitty("0x4", "zsh"), kitty("0x5", "editor")]), ["0x4/1","0x5/2"]);
assert.deepEqual(sync([kitty("0x5", "editor")]), ["0x5/2"]);

// Exercise the dock's actual update and cleanup handlers with a ListModel stand-in.
function rows() {
    return {
        all: [], get count() { return this.all.length; }, get(i) { return this.all[i]; },
        insert(i, row) { this.all.splice(i, 0, row); },
        remove(i, n) { this.all.splice(i, n); },
        move(i, dest, n) { this.all.splice(dest, 0, ...this.all.splice(i, n)); }
    };
}
const deferred = [];
const dock = {
    Dock, pinnedTiles: rows(), extraTiles: rows(), pinnedKeys: [], extraKeys: [], slotMap: {},
    dragSlotKey: "", dragAppId: "", dragPoint: null, popupTile: null, popupAddress: "",
    Qt: { callLater: fn => deferred.push(fn), point: (x,y) => [x,y] },
    Hypr: { active: third }, AppIcons: { apps }, dockViewport: { width:80, contentWidth:600, overflow:true, contentX:0 },
    baseCellLength:48, scrollOffset:0, vertical:false, pointerInside:false, windowsPopup: { opened:false },
    slotMetrics: Dock.dockSlotMetrics(3, 0, false, 48, 2, 14, 48)
};
const source = read("StationDock.qml");
for (const name of ["syncDockModel", "scrollFocusedIntoView", "forgetTile", "cancelDrag"]) {
    vm.runInNewContext(source.match(new RegExp("^    function " + name + "\\([^)]*\\) \\{[\\s\\S]*?^    \\}", "m"))[0], dock);
}
function render(clients) {
    sync(clients);
    dock.dockModel = state.model;
    dock.syncDockModel();
    while (deferred.length) deferred.shift()();
}
render([first, second]);
assert.equal(dock.dockViewport.contentX, 0);
const anchor = dock.pinnedTiles.get(1);
dock.dragSlotKey = anchor.slotKey;
dock.dragAppId = "kitty";
render([first, second, third]);
assert.equal(dock.pinnedTiles.get(1), anchor);
assert.equal(dock.dragSlotKey, "win:0x2");
assert.equal(dock.dockViewport.contentX, 0, "do not move under an active drag");
dock.forgetTile({ pinned:true, slotKey:"win:0x1" });
assert.equal(dock.dragAppId, "kitty", "sibling went away");
dock.forgetTile({ pinned:true, slotKey:"win:0x2" });
assert.equal(dock.dragAppId, "");
assert.equal(dock.dragSlotKey, "");
render([first, second]);
render([first, second, third]);
assert.ok(dock.dockViewport.contentX > 0, "reveal a window that appeared after its focus event");
render([second, third]);
assert.equal(dock.pinnedTiles.get(0), anchor, "moving a retained key preserves its delegate");
dock.dragSlotKey = anchor.slotKey;
dock.dragAppId = "kitty";
render([third]);
assert.equal(dock.dragAppId, "");

// StartupWMClass and Terminal=true must use the same app for splitting and live title changes.
const binding = read("DockWindows.qml").match(/readonly property var inputs: (\{[\s\S]*?^    \})/m)[1];
for (const style of ["omarchy", "lagoon"]) {
    for (const pinned of [[], ["CustomTool"]]) {
        const client = { ...kitty("0x42", "shell"), class: "tool-window" };
        const env = {
            Dock, ShellLayout: { layout: style, isDock: true, dockGrouping: "terminals", dockRunning: true },
            PinnedApps: { visibleIds: pinned }, Minimized: { order: {} },
            AppIcons: { apps: { CustomTool: { startupClass: "tool-window", runInTerminal: true } } },
            Hypr: { clients: [client], title: () => "agent: codex" },
        };
        state.inputs = vm.runInNewContext("(function () " + binding + ")()", env);
        state.refresh();
        const slot = (pinned.length ? state.model.pinned : state.model.extra)[0];
        assert.equal(slot.appId, "CustomTool");
        assert.equal(slot.agentKey, "codex");
    }
}

const customized = read("OmarchyTopBar.qml").match(/property bool customized: ([\s\S]*?)\n    readonly/)[1];
const prefs = { widgetLayouts:{}, widgetLibrary:{resources: {target:"panel", threshold:85}} };
const bar = { Widgets:{hasOverrides:()=>false, omarchyReordered:()=>false, telemetry:["resources"]},
              ShellPrefs:prefs, WidgetData:{alerts:{}} };
assert.equal(vm.runInNewContext(customized, bar), false, "threshold edits preserve rich telemetry");
bar.WidgetData.alerts.resources = true;
assert.equal(vm.runInNewContext(customized, bar), true, "an active critical condition still displaces rich telemetry");
bar.WidgetData.alerts = {};
prefs.widgetLibrary.w_123456789abc = {target:"both"};
assert.equal(vm.runInNewContext(customized, bar), true, "custom panel widget is shown");
console.log("Dock window lifecycle passed");
