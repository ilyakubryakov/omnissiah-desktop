const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function load(file) {
    const context = vm.createContext({});
    vm.runInContext(fs.readFileSync(__dirname + '/../bar/' + file, 'utf8').replace('.pragma library', ''), context);
    return context;
}
const logic = load('PaletteStudioLogic.js');
const catalog = load('SettingsCatalog.js');
for (const query of ['aether', 'palette studio', 'wallpaper colors', 'цвета обоев', 'export toml']) {
    assert.ok(catalog.matches(query, 'themes').some(m => m.target === 'Palette Studio'), query);
}
assert.equal(catalog.target('wallpaper colors'), 'Palette Studio');
assert.equal(catalog.target('wallpaper'), 'Wallpaper');

const data = value => JSON.parse(JSON.stringify(value));
const colors = Object.fromEntries(Array.from(logic.roles, role => [role, role === 'background' ? '#000000' : '#ffffff']));
const req = logic.request('preview', '/fixture image.png', 'vivid', 'dark', 28.5, null);
assert.deepEqual(data(req), {op:'preview', path:'/fixture image.png', mood:'vivid', mode:'dark', blur:20, locked:{}});
assert.equal(logic.request('preview', '', 'vivid', 'dark', 9, null), null);
assert.equal(logic.request('preview', '/x', 'strange', 'dark', 9, null), null);
assert.equal(logic.request('apply', '/x', 'soft', 'dark', 1, null), null);
const reply = {ok:true, colors, mode:'dark', nearest:'graphite', preview:'file:///tmp/candidate.png'};
const first = logic.candidate(reply, req);
assert.equal(first.preview, reply.preview);
assert.equal(logic.candidate({...reply, preview:'https://example.invalid/x'}, req).preview, '');
assert.equal(logic.candidate({...reply, colors:{...colors, blue:'broken'}}, req), null);
assert.equal(logic.candidate({...reply, mode:'light'}, req), null);
assert.equal(logic.candidate({...reply, colors:{...colors, green:undefined}}, req), null);
assert.equal(logic.candidate({...reply, ok:false}, req), null);
let history = logic.append([], -1, first);
for (const role of logic.roles) {
    const locked = logic.toggle(history, 0, role);
    assert.deepEqual(data(history[0].locked), {});
    assert.deepEqual(data(locked[0].locked), {[role]: colors[role]});
    const next = logic.request('preview', '/x', 'muted', 'dark', -4, locked[0]);
    assert.deepEqual(data(next.locked), {[role]:colors[role]});
    assert.equal(next.blur, 0);
    assert.equal(logic.candidate({...reply, colors:{...colors, [role]:'#121212'}}, next), null);
    assert.deepEqual(data(logic.toggle(locked, 0, role)[0].locked), {});
}
const save = logic.request('save', '/private', 'vivid', 'light', 4, {...first, title:'  Lake  '});
assert.deepEqual(data(save), {op:'save', title:'Lake', mode:'dark', colors});
const id = 'studio-dark-0123456789abcdef';
assert.equal(logic.savedId({ok:true,id}, save), id);
for (const bad of [id + '/a', id.replace('dark', 'light'), id.slice(1), 'graphite', '']) {
    assert.equal(logic.savedId({ok:true,id:bad}, save), '');
}
assert.equal(logic.savedId({ok:false,id}, save), '');
assert.equal(logic.savedId({ok:true,id}, {...save, op:'preview'}), '');
for (const op of ['favorite', 'export']) {
    const entry = {...first, colors:{...colors, secretExtra:'ignored'}, locked:{green:colors.green}};
    assert.deepEqual(data(logic.request(op, '/private', 'soft', 'light', 10, entry)), {op, colors, mode:'dark'});
}
for (let i = 1; i <= 16; i++) history = logic.append(history, history.length - 1, {...first, blur:i});
assert.equal(history.length, 12);
assert.equal(history[0].blur, 5);
assert.equal(history[11].blur, 16);
const fork = logic.append(history, 4, {...first, blur:19});
assert.equal(fork.length, 6);
assert.equal(fork[4].blur, 9);
assert.equal(fork[5].blur, 19);
assert.equal(logic.contrast('#000000', '#ffffff'), 21);
assert.equal(logic.contrast('#ff0000', '#ff0000'), 1);
assert.deepEqual(data(logic.hsl('#00ff00')), [120,100,50]);
assert.deepEqual(data(logic.hsl('#808080')), [0,0,50]);
const red = logic.oklch('#ff0000');
assert.ok(Math.abs(red[0] - 0.62796) < 0.0001);
assert.ok(Math.abs(red[1] - 0.25768) < 0.0001);
assert.ok(Math.abs(red[2] - 29.23) < 0.01);
assert.equal(logic.oklch('#808080')[2], null);
assert.match(logic.inspect('#ff0000'), /RGB 255 0 0.*HSL 0° 100% 50%.*OKLCH 62.8%/);
console.log('Palette Studio: search, helper protocol, all locks, bounded history, export and color spaces passed');
