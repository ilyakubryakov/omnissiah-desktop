const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync(__dirname + '/../bar/' + name, 'utf8');
const panel = read('ToolsPanel.qml');
const groups = vm.runInNewContext(panel.match(/readonly property var groups: (\[[\s\S]*?^    \])/m)[1]);
assert.deepEqual(Array.from(groups, g => g.title), ['Desktop', 'System']);
const tiles = Array.from(groups, g => Array.from(g.tiles)).reduce((left, right) => left.concat(right), []);
assert.ok(tiles.every(tile => tile.label && tile.command.length >= 2));
const shell = fs.readFileSync(__dirname + '/../shell.qml', 'utf8');
for (const kind of ['overview', 'clipboard']) {
    assert.ok(tiles.some(tile => tile.command.join(' ') === 'oninix-shell ipc call tools toggle ' + kind));
    assert.ok(shell.includes('tool === "' + kind + '"'));
}
assert.match(shell, /target: "tools"/);
for (const name of ['BarWindow.qml', 'OmarchyTopBar.qml']) {
    assert.match(read(name), /id: toolsPopup[\s\S]+?catchBarClicks: true[\s\S]+?ToolsPanel \{/);
}
