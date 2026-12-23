const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const read = name => fs.readFileSync(__dirname + '/../' + name, 'utf8');
const logic = vm.createContext({});
vm.runInContext(read('bar/WallpaperLogic.js').replace('.pragma library', ''), logic);
const plain = value => JSON.parse(JSON.stringify(value));

const state = logic.parse(JSON.stringify({
    default: '/walls/a.png', outputs: { 'DP-3': '/cache/still.png' },
    stamps: { '/walls/a.png': 11, '/cache/still.png': 22 }
}));
assert.equal(logic.imageKey(state, 'DP-3'), '22 /cache/still.png', "an output's own entry outranks the default");
assert.equal(logic.imageKey(state, 'HDMI-A-1'), '11 /walls/a.png');
for (const text of ['', '{', 'null', '[]', '"x"', '{"default": 5, "outputs": [], "stamps": 3}',
    '{"default": "relative.png", "outputs": {"DP-3": null}}'])
    assert.equal(logic.imageKey(logic.parse(text), 'DP-3'), '', 'unreadable state shows nothing: ' + text);
assert.deepEqual(plain(logic.parse('{"default": "/a.png"}')), { fallback: '/a.png', outputs: {}, stamps: {} });
assert.equal(logic.imageKey(logic.parse('{"default": "/a.png"}'), 'DP-3'), '0 /a.png', 'a missing stamp is 0');
const rewritten = logic.parse('{"default": "/a.png", "stamps": {"/a.png": 12}}');
assert.notEqual(logic.imageKey(rewritten, 'DP-3'), logic.imageKey(logic.parse('{"default": "/a.png", "stamps": {"/a.png": 11}}'), 'DP-3'),
    'the same name with new content is a new image');

assert.equal(logic.url(''), '');
assert.equal(logic.url('5 /walls/夜 #1%.png'), 'file:///walls/' + encodeURIComponent('夜 #1%.png') + '?v=5');
assert.equal(logic.url('0 /a b/c.png'), 'file:///a%20b/c.png?v=0');
assert.notEqual(logic.url('1 /a b/c.png'), logic.url('2 /a b/c.png'), 'rewriting the file invalidates an in-flight decode');

const qml = read('bar/Wallpaper.qml');
assert.match(qml, /WlrLayershell\.layer: WlrLayer\.Background/, 'under the desktop cards (Bottom) and the live renderers');
assert.match(qml, /WlrLayershell\.namespace: "oninix-wallpaper"/);
assert.match(qml, /WlrLayershell\.keyboardFocus: WlrKeyboardFocus\.None/);
assert.match(qml, /exclusionMode: ExclusionMode\.Ignore/);
assert.match(qml, /color: Colors\.background/, 'the palette while no image is known, not black');
assert.equal(qml.match(/cache: false/g).length, qml.match(/^\s+Image \{/gm).length, 'no decoded copy stays in the pixmap cache');
assert.equal(qml.match(/sourceSize: surface\.pixels/g).length, 2, 'decoded at the screen size, not the file size');
assert.match(qml, /touch "\$d\/wallpaper-surface\.\$1"', "mark", output\]/, 'one marker per output, the name as an argument');
assert.doesNotMatch(qml.split('id: stateFile')[1].split('}')[0], /preload: false/, 'reload() must read the file');
assert.match(qml, /if \(back\.key === wanted\) \{\n\s+if \(back\.status === Image\.Ready\)\n\s+present\(backIndex, fade\.running && shown >= 0 \? 1 - layers\[shown\]\.opacity : 0\)/, 'A -> B -> A reverses from the current blend');
assert.match(qml, /path: root\.directory \+ "\/wallpaper\.json"/);
const wallPy = __dirname + '/../../lib/oninix_wallpaper.py';
const python = fs.readFileSync(wallPy, 'utf8');
assert.match(python, /'oninix-desktop'/);
assert.match(python, /'wallpaper\.json'/);
assert.match(python, /f'wallpaper-surface\.\{output\}'/);

const shell = read('shell.qml');
assert.match(shell, /Wallpaper \{\s+id: wallpaperHost\s+screens: shell\.integrated \? shell\.workScreens : \[\]\s+\}/);
assert.match(shell, /Binding \{\s+target: ShellLayout\s+property: "wallpapers"\s+value: wallpaperHost\.wallpapers\s+\}/);
assert.match(read('bar/ShellLayout.qml'), /wallpaperKey: Walls\.imageKey\(wallpapers, wallpaperOutput\)/,
    'desktop widgets follow the active output image');
const screens = read('shared/Screens.qml');
assert.match(screens, /root\.roles = next\s+root\.rolesState = "loaded"/);
console.log('wallpaper: ok');
