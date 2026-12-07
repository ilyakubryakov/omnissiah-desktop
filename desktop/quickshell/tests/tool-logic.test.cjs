const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const logic = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname, "../shared/ToolLogic.js"), "utf8"), logic);

{
    const tile = (label, extra) => Object.assign({label}, extra || {});
    const groups = [
        {title: "Work", tiles: [tile("Open windows"), tile("Take screenshot"), tile("Clipboard"), tile("Power", {rows: 1.4})]},
        {title: "System", tiles: [tile("File manager"), tile("Task manager")]},
        {title: "Music", tiles: [tile("Visualizer", {mode: "music"}), tile("Audio settings")]},
        {title: "Hobby", tiles: [tile("Print settings"), tile("System logs")]},
    ];
    const titles = columns => Array.from(columns, column => Array.from(column, group => group.title));
    const labels = list => Array.from(list, group => Array.from(group.tiles, item => item.label));
    const normal = logic.visibleToolGroups(groups, "normal");
    assert.deepEqual(labels(normal)[2], ["Audio settings"], "Visualizer only in Music mode");
    assert.deepEqual(labels(logic.visibleToolGroups(groups, "music"))[2], ["Visualizer", "Audio settings"]);
    assert.equal(groups[2].tiles.length, 2, "the catalog itself is not changed");
    assert.deepEqual(titles(logic.toolColumns(normal, 2)), [["Work"], ["System", "Music", "Hobby"]]);
    assert.deepEqual(titles(logic.toolColumns(logic.visibleToolGroups(groups, "music"), 2)),
        [["Work", "System"], ["Music", "Hobby"]]);
    assert.deepEqual(titles(logic.toolColumns(normal, 1)), [["Work", "System", "Music", "Hobby"]]);
    assert.deepEqual(titles(logic.toolColumns([], 2)), []);
    assert.deepEqual(titles(logic.toolColumns(normal.slice(0, 1), 2)), [["Work"]]);
    const riffOnly = [{title: "Music", tiles: [tile("Visualizer", {mode: "music"})]}, groups[3]];
    assert.deepEqual(titles(logic.toolColumns(logic.visibleToolGroups(riffOnly, "normal"), 2)), [["Hobby"]]);
}
console.log("Tool logic: mode-only tools and balanced columns passed");
