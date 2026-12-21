const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
function load(name) {
    const ctx = vm.createContext({});
    vm.runInContext(fs.readFileSync(__dirname + '/../bar/' + name, 'utf8').replace('.pragma library',''), ctx);
    return ctx;
}
const logic = load('CommandLogic.js'), catalog = load('SettingsCatalog.js');
const input = load('PanelInput.js');
let visits = 0;
const windows = Array.from({length: 1000}, (_, i) => ({
    get address() { ++visits; return (i % 2 ? '0x' : '') + i.toString(16); }, title: String(i)
}));
const index = input.windowsByAddress([...windows, null, {address:'0x1', title:'duplicate'}]);
for (let i=0; i<windows.length; i++) assert.equal(index.get('0x'+i.toString(16)), windows[i]);
assert.equal(visits, windows.length);
windows[0].title = 'changed';
assert.equal(index.get('0x0').title, 'changed');
for (const [needle, page, target] of [
    ['palette studio','themes','Palette Studio'], ['импортировать VPN','network','VPN'],
    ['файлы телефона','devices','Phone & tablet'], ['удалить тему','themes','Palette'],
    ['полка','session','Shelf'], ['голос','audio','Microphone'],
    ['voice input','audio','Microphone'], ['popup position','notification-settings','Popup position'],
    ['open wallpaper gallery','themes','Open wallpaper gallery']
]) {
    const hits = logic.settings(needle, catalog);
    assert.ok(hits.some(hit => hit.page === page && hit.target === target), needle);
}
assert.equal(logic.step(0,-1,4), 3);
assert.equal(logic.step(3,1,4), 0);
assert.equal(logic.step(2,7,5), 4);
assert.equal(logic.step(2,7,0), -1);
assert.ok(logic.score('git','Git','') < logic.score('git','GitHub',''));
assert.equal(logic.score('lake docs', 'Lake', 'music'), -1);
const many = Array.from({length:50}, (_,i) => ({kind:'apps', title:String(i), score:15}));
const first = logic.combine(many, [{kind:'files',index:0,serial:4,score:0}], 'all');
assert.equal(first[0].key,'local/4/0');
assert.equal(first.length,10);
assert.equal(logic.combine(many, [], 'apps').length,50);
const agentRow = {kind:'agents',index:2,serial:3};
assert.equal(logic.openRequest(agentRow,4,0,false), null);
assert.equal(logic.openRequest(agentRow,3,7,false), null);
for (const [i,name] of [undefined,'codex','agy','claude','opencode'].entries()) {
    const req = logic.openRequest(agentRow,3,i,true);
    assert.equal(req.engine,name);
    assert.equal(req.fresh,true);
    assert.equal(req.index,2);
    assert.equal(logic.openRequest({...agentRow,kind:'notes'},3,i,true).engine,undefined);
}
assert.equal(logic.tools.some(row => row.includes('--classic')), false);
const packet = {serial:3, rows:[{kind:'files', serial:3, title:'Title', detail:'Detail', index:0, score:1}]};
assert.equal(logic.validPacket(packet,3,0), true);
assert.equal(logic.validPacket(packet,4,0), false);
assert.equal(logic.validPacket(packet,3,1), false);
assert.equal(logic.validPacket({...packet,more:true},3,0), false);
assert.equal(logic.validPacket({...packet,rows:[null]},3,0), false);
assert.equal(logic.validPacket({...packet,rows:[{...packet.rows[0],kind:'apps'}]},3,0), false);
console.log('Command palette: bilingual destinations, ranking, source balance and navigation passed');

const ids = [...logic.orderedIds('')];
assert.equal(new Set(logic.scopes.map(item => item[2])).size, ids.length);
assert.ok(logic.scopes.every(item => item[2]));
const custom = logic.orderedIds('notes,apps,unknown,apps');
assert.deepEqual([...custom.slice(0,3)], ['notes','apps','all']);
assert.equal(custom.length, ids.length);
assert.deepEqual([...logic.moveId(custom,0,2).slice(0,3)], ['apps','all','notes']);
assert.equal(logic.moveId(custom,2,-1), custom);
assert.equal(logic.moveId(custom,3,3), custom);
assert.equal(custom[0], 'notes');
const sizes = [45,68,61,97,88,84,76,96,66,61];
for (const width of [320,480,620,740,928,1056]) {
    const boxes = logic.tabRects(sizes,width,40,2);
    assert.equal(boxes.length, ids.length);
    boxes.forEach(({x,y,width:w},i) => {
        assert.ok(x >= 0 && x+w <= width && w >= sizes[i]);
        if (i && boxes[i-1].y === y) assert.ok(x >= boxes[i-1].x + boxes[i-1].width + 2);
    });
    if (width >= 928) assert.equal(boxes.at(-1).y, 0);
}
