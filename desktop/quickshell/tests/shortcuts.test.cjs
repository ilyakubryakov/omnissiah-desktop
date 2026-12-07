const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(__dirname + '/../ShortcutLogic.js', 'utf8').replace('.pragma library', ''), context);
const live = {name:'Windows', label:'Windows', rows:[{keys:'Meta+F', desc:'Maximize window', keywords:'развернуть окно'}]};
const home = {name:'Home', rows:live.rows};
for (const query of ['окно','Win+F','Super+F','maximize']) assert.equal(context.blocks([home,live],'Home',query).length,1,query);
assert.equal(context.blocks([home,live],'Home','missing').length,0);
assert.deepEqual(Array.from(context.keycaps('Meta+Ctrl++')), ['Super','Ctrl','+']);
assert.deepEqual(Array.from(context.keycaps('Meta+1…0')), ['Super','1…0']);
const blocks = context.blocks([{name:'Utilities',rows:Array.from({length:25},(_,i)=>({keys:'cmd'+i,desc:'Command'}))}],'Utilities','');
assert.equal(blocks.length,4);
const lanes = context.columns(blocks,2);
assert.equal(lanes.flat().reduce((rows, block) => rows.concat(block.rows), []).length,25);
const binds = fs.readFileSync(__dirname + '/../../hypr/binds.lua', 'utf8');
const quickKeys = fs.readFileSync(__dirname + '/../bar/QuickKeys.qml', 'utf8');
const launcher = binds.match(/"([^"]*launcher: [^"]+)"/)[1];
assert.ok(quickKeys.includes('"launcher:"'));
assert.equal(context.bindHint([{description: launcher, key: 'space', modmask: 64}], 'launcher:'), 'Super+Space');
const launchpad = fs.readFileSync(__dirname + '/../bar/Launchpad.qml', 'utf8');
const press = launchpad.match(/^    function handleKey\(e\) \{[\s\S]*?^    \}/m)[0];
const activated = [];
const qt = {Key_Escape: 0, Key_Return: 1, Key_Enter: 2, Key_Left: 3, Key_Right: 4, Key_Up: 5, Key_Down: 6};
const view = {width: 200, cellWidth: 100, positionViewAtIndex() {}};
const pad = vm.createContext({
    Qt: qt, GridView: {Contain: 0}, openFolder: '', query: '', rootItems: ['app:a', 'folder:b'],
    selected: 0, folderSelected: 0, grid: view, folderGrid: {...view, model: ['app:c', 'app:d']},
    activate: key => activated.push(key)
});
vm.runInContext(press, pad);
pad.handleKey({key: qt.Key_Right});
pad.handleKey({key: qt.Key_Enter});
pad.openFolder = 'b';
pad.handleKey({key: qt.Key_Right});
pad.handleKey({key: qt.Key_Enter});
pad.handleKey({key: qt.Key_Escape});
assert.deepEqual(activated, ['folder:b', 'app:d']);
assert.equal(pad.openFolder, '');
console.log('Shortcuts: bilingual search, modifier aliases, no duplicate Home results and responsive columns passed');
