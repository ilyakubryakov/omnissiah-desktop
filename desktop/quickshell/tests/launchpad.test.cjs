const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const load = name => {
    const context = vm.createContext({});
    vm.runInContext(fs.readFileSync(__dirname + '/../bar/' + name, 'utf8').replace('.pragma library', ''), context);
    return context;
};
const plain = value => JSON.parse(JSON.stringify(value));

const pad = load('LaunchpadLogic.js');
assert.deepEqual(plain(pad.clampSize(null)), {width: 600, height: 600});
assert.deepEqual(plain(pad.clampSize({width: 10, height: 5000})), {width: 300, height: 950});
assert.deepEqual(plain(pad.clampSize({width: 'wide', height: NaN})), {width: 600, height: 600});
assert.deepEqual(plain(pad.clampSize({width: 612.4, height: 480})), {width: 612, height: 480});
assert.deepEqual(plain(pad.cardSize(2560, 1440, null, 520, 420)), {width: 1536, height: 864});
assert.deepEqual(plain(pad.cardSize(2560, 1440, {width: 800, height: 500}, 520, 420)), {width: 2048, height: 720});
assert.deepEqual(plain(pad.cardSize(1280, 720, {width: 300, height: 300}, 520, 420)), {width: 520, height: 420});
assert.deepEqual(plain(pad.cardSize(400, 300, null, 520, 420)), {width: 400, height: 300});
assert.deepEqual(plain(pad.cardSize(0, 0, null, 520, 420)), {width: 0, height: 0});

const stored = {width: 600, height: 600};
assert.deepEqual(plain(pad.resized(1536, 864, 128, 0, 1, 0, 2560, 1440, stored)), {width: 700, height: 600});
assert.deepEqual(plain(pad.resized(1536, 864, 128, 0, -1, 0, 2560, 1440, stored)), {width: 500, height: 600});
assert.deepEqual(plain(pad.resized(1536, 864, -128, -72, -1, -1, 2560, 1440, stored)), {width: 700, height: 700});
assert.deepEqual(plain(pad.resized(1536, 864, 500, 72, 0, 1, 2560, 1440, stored)), {width: 600, height: 700});
assert.deepEqual(plain(pad.resized(1536, 864, 9000, -9000, 1, 1, 2560, 1440, stored)), {width: 950, height: 300});
assert.deepEqual(plain(pad.resized(1536, 864, 10, 10, 1, 1, 0, 0, stored)), {width: 600, height: 600});
const small = {width: 600, height: 350}, shown = pad.cardSize(1280, 720, small, 520, 420);
assert.deepEqual(plain(shown), {width: 768, height: 420});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 64, 30, 1, 0, 1280, 720, small)), {width: 700, height: 350});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 64, 36, 0, 1, 1280, 720, small)), {width: 600, height: 683});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 64, 0, 1, 0, 1280, 720, null)), {width: 700, height: 600});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 64, 0, 1, 1, 1280, 720, small)), {width: 700, height: 350});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, -64, 0, -1, -1, 1280, 720, small)), {width: 700, height: 350});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 0, 36, 1, 1, 1280, 720, {width: 333, height: 350})), {width: 333, height: 683});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 64, 36, 1, 1, 1280, 720, small)), {width: 700, height: 683});

assert.deepEqual(plain(pad.resized(shown.width, shown.height, 0, -1, 1, 1, 1280, 720, small, 520, 420)), {width: 600, height: 350});
assert.deepEqual(plain(pad.resized(shown.width, shown.height, 0, 36, 1, 1, 1280, 720, small, 520, 420)), {width: 600, height: 683});

assert.ok(pad.inside(0, 0, 900, 500) && pad.inside(899.5, 499.5, 900, 500) && pad.inside(450, 250, 900, 500));
for (const [x, y] of [[450, 520], [450, -1], [-1, 250], [901, 250], [900, 250], [450, 500], [900, 500]])
    assert.ok(!pad.inside(x, y, 900, 500), `${x},${y}`);
assert.ok(!pad.inside(0, 0, 0, 0));

assert.equal(pad.columns(1480, 180, 12), 8);
assert.equal(pad.columns(1300, 180, 12), 7);
assert.equal(pad.columns(100, 180, 12), 1);
assert.equal(pad.columns(9000, 180, 12), 12);
assert.equal(pad.cellWidth(1300, 7), 185);
assert.ok(pad.cellWidth(1300, 7) * 7 <= 1300);
assert.equal(pad.cellWidth(0, 0), 1);

const tint = load('IconTintLogic.js');
assert.equal(tint.mode({}), 'off');
assert.equal(tint.mode(null), 'off');
assert.equal(tint.mode({iconTint: 'duotone'}), 'duotone');
assert.equal(tint.mode({iconTint: 'sepia'}), 'off');
assert.deepEqual(plain(tint.roles({})), {mono: 'accent', shadow: 'accent', highlight: 'foreground'});
assert.deepEqual(plain(tint.roles({iconTintRole: 'cyan', iconTintShadow: 'pink', iconTintHighlight: 'bright'})),
    {mono: 'cyan', shadow: 'accent', highlight: 'bright'});
assert.equal(tint.scope({}, 'launchpad'), true);
assert.equal(tint.scope({}, 'dock'), true);
assert.equal(tint.scope({}, 'panel'), false);
assert.equal(tint.scope({iconTintPanel: true, iconTintDock: false}, 'panel'), true);
assert.equal(tint.scope({iconTintPanel: true, iconTintDock: false}, 'dock'), false);
assert.equal(tint.scope({iconTintDock: 'no'}, 'dock'), true);
assert.equal(tint.active({iconTintPanel: true}, 'panel'), false);
assert.equal(tint.active({iconTint: 'mono'}, 'launchpad'), true);
assert.equal(tint.active({iconTint: 'mono', iconTintLaunchpad: false}, 'launchpad'), false);

const dark = {r: 0.1, g: 0.1, b: 0.2}, light = {r: 0.9, g: 0.85, b: 0.8};
assert.ok(tint.luminance(dark) < tint.luminance(light));
assert.equal(tint.luminance({r: 0, g: 0, b: 0}), 0);
assert.ok(Math.abs(tint.luminance({r: 1, g: 1, b: 1}) - 1) < 1e-9);
assert.deepEqual(plain(tint.duotone(dark, light)), {low: dark, high: light});
assert.deepEqual(plain(tint.duotone(light, dark)), {low: dark, high: light});
const accent = {r: 0.4, g: 0.6, b: 0.9}, ramp = tint.mono(accent);
assert.ok(tint.luminance(ramp.low) < tint.luminance(accent) && tint.luminance(accent) < tint.luminance(ramp.high));
for (const channel of ['r', 'g', 'b']) assert.ok(ramp.low[channel] >= 0 && ramp.high[channel] <= 1);
assert.ok(ramp.low.b > ramp.low.g && ramp.low.g > ramp.low.r, 'shadows keep the hue order');

const hex = h => ({r: parseInt(h.slice(1, 3), 16) / 255, g: parseInt(h.slice(3, 5), 16) / 255, b: parseInt(h.slice(5, 7), 16) / 255});
const pairs = [[hex('#d20f39'), hex('#1e66f5')], [dark, light], [hex('#40a02b'), hex('#8839ef')], [hex('#000000'), hex('#ffffff')]];
for (const [a, b] of pairs) {
    const ends = tint.duotone(a, b);
    let last = -1;
    for (let step = 0; step <= 100; step++) {
        const level = tint.luminance(tint.rampColor(ends.low, ends.high, step / 100));
        assert.ok(level >= last - 1e-12, `luminance falls at ${step}%`);
        assert.ok(level >= tint.luminance(ends.low) - 1e-9 && level <= tint.luminance(ends.high) + 1e-9);
        last = level;
    }
    for (const [end, amount] of [[ends.low, 0], [ends.high, 1]])
        for (const channel of ['r', 'g', 'b'])
            assert.ok(Math.abs(tint.rampColor(ends.low, ends.high, amount)[channel] - end[channel]) < 1e-9);
}
const latte = tint.duotone(hex('#d20f39'), hex('#1e66f5'));
assert.ok(tint.luminance(tint.mix(latte.low, latte.high, 0.45)) < tint.luminance(latte.low), 'the sRGB mix is the broken one');
const frag = fs.readFileSync(__dirname + '/../bar/shaders/icon_tint.frag', 'utf8');
assert.match(frag, /toSrgb\(mix\(toLinear\(low\.rgb\), toLinear\(high\.rgb\), luma\)\)/);

const white = hex('#ffffff');
assert.equal(tint.legible(white, white), false);
assert.equal(tint.legible(hex('#fafafa'), white), false);
assert.equal(tint.legible(hex('#1e66f5'), white), true);
assert.equal(tint.legible(white, hex('#1e1e2e')), true);
assert.ok(Math.abs(tint.contrast(white, hex('#000000')) - 21) < 1e-9);
const nordBase = hex('#2e3440'), nordRed = hex('#bf616a'), nordText = hex('#d8dee9');
const segment = tint.mix(nordBase, nordText, 0.12);
assert.ok(tint.legible(nordRed, nordBase) && !tint.legible(nordRed, segment));
assert.deepEqual(plain(tint.readable([nordRed, nordText], nordBase)), nordRed);
assert.deepEqual(plain(tint.readable([nordRed, nordText], segment)), nordText);
const dimAccent = hex('#4c566a');
assert.deepEqual(plain(tint.readable([nordRed, dimAccent, nordText], segment)), nordText);
assert.deepEqual(plain(tint.readable([dimAccent, nordRed], segment)), nordRed);
assert.deepEqual(plain(tint.readable([white, hex('#fafafa')], white)), hex('#fafafa'));

const singleton = fs.readFileSync(__dirname + '/../bar/IconTint.qml', 'utf8');
const colors = fs.readFileSync(__dirname + '/../bar/Colors.qml', 'utf8');
for (const role of tint.ROLES) {
    assert.ok(singleton.includes(`{id: "${role}", name: "`), role + ' has a name');
    assert.ok(singleton.includes(`${role}: Colors.${role}`), role + ' maps to its palette role');
    assert.match(colors, new RegExp(`readonly property color ${role}:`));
}
const shaders = __dirname + '/../bar/shaders/';
assert.ok(fs.statSync(shaders + 'icon_tint.frag').size > 0);
assert.match(fs.readFileSync(__dirname + '/../bar/TintedIcon.qml', 'utf8'), /shaders\/icon_tint\.frag\.qsb/);

const launchpad = fs.readFileSync(__dirname + '/../bar/Launchpad.qml', 'utf8');
assert.match(launchpad, /id: card\s+anchors\.centerIn: parent\s+width: root\.cardSize\.width\s+height: root\.cardSize\.height/);
assert.match(launchpad, /ShellPrefs\.send\("launchpad-size", size\)/);
assert.match(launchpad, /onClicked: root\.close\(\)/);
const launchpadIcon = fs.readFileSync(__dirname + '/../bar/LaunchpadIcon.qml', 'utf8');
assert.equal(fs.readFileSync(__dirname + '/../bar/LaunchpadTile.qml', 'utf8').match(/LaunchpadIcon \{/g).length, 2);
assert.match(launchpad, /LaunchpadIcon \{/);
assert.match(launchpadIcon, /IconTint\.launchpad && IconTint\.mode === "mono"/);
assert.match(launchpadIcon, /automaticOnly: true/);
assert.match(launchpadIcon, /visible: !symbol\.item \|\| !symbol\.item\.drawn/);
assert.match(launchpadIcon, /tinted: IconTint\.launchpad/);
assert.equal(fs.readFileSync(__dirname + '/../bar/StationDock.qml', 'utf8').match(/tinted: IconTint\.dock/g).length, 3);
assert.match(fs.readFileSync(__dirname + '/../bar/AppButton.qml', 'utf8'), /glyphColor: IconTint\.panelColor\(host\?\.group, button\.tone\)/);
assert.match(singleton, /Logic\.readable\(\[flat, fallback, Colors\.foreground\], ShellLayout\.groupSurface\(group\)\)/);
const layout = fs.readFileSync(__dirname + '/../bar/ShellLayout.qml', 'utf8');
assert.match(layout, /return blend\(panelSurface, toneColor\(name\), name === "none" \? 0 : groupStrength\)/);
assert.match(fs.readFileSync(__dirname + '/../bar/PanelBackdrop.qml', 'utf8'),
    /property color desktopBase: ShellLayout\.panelSurface[\s\S]*ShellLayout\.blend\(root\.desktopBase, modelData\.tone,\s+modelData\.strength \+ modelData\.hoverTint\)/);
const tintedIcon = fs.readFileSync(__dirname + '/../bar/TintedIcon.qml', 'utf8');
assert.match(tintedIcon, /^\s*layer\.enabled:\s*root\.tintable\s*$/m,
    'layer.enabled must depend only on root.tintable (gating on Image.status crashes Qt 6.12 updatePixelRatioHelper on scaled outputs)');
assert.doesNotMatch(tintedIcon, /layer\.enabled:[\s\S]*?(?:\bready\b|image\.status|Image\.Ready)[\s\S]*?layer\.smooth/,
    'gating layer.enabled on Image.status crashes Qt 6.12 updatePixelRatioHelper on scaled outputs');
assert.match(tintedIcon, /layer\.effect: ShaderEffect/);
assert.match(launchpad, /if \(!Logic\.inside\(v\.x, v\.y, grid\.width, grid\.height\)\) return \{ where: "cancel", target: null \}\s+const c = grid\.contentItem/);
assert.match(launchpad, /if \(!Logic\.inside\(p\.x, p\.y, folderGrid\.width, folderGrid\.height\)\)\s+return \{ where: "out" \}/);
assert.match(launchpad, /if \(!key \|\| t\.where === "cancel"/);
const dim = Number(launchpad.match(/color: Colors\.shadow\s+opacity: ([\d.]+)/)[1]);
assert.ok(dim > 0 && dim < 0.6);
console.log('Launchpad: card size, centred resize, columns, icon tint ramps and shared constants passed');

{
    const index = pad.applicationIndex({
        one: { id: 'dev.code', name: 'Visual Studio Code', categories: ['Development'], keywords: ['Редактор'] },
        two: { id: 'code', name: 'Editor' },
        three: { id: 'code-insiders', name: 'Code Preview' },
        four: { id: 'kit', name: 'Kit' },
        five: { id: 'km', name: 'Kit Maker' },
        six: { id: 'duplicate', name: 'Editor' }
    });
    for (const q of ['vsc', 'Редактор studio', 'development VISUAL', 'visual development', 'dev.code'])
        assert.deepEqual(plain(pad.search(index, q)), ['app:dev.code'], q);
    assert.deepEqual(plain(pad.search(index, 'kit')), ['app:kit', 'app:km']);
    assert.deepEqual(plain(pad.search(index, 'editor')), ['app:code', 'app:duplicate']);
    assert.deepEqual(plain(pad.search(index, 'code')), ['app:code', 'app:code-insiders', 'app:dev.code']);
    assert.deepEqual(plain(pad.search(index, '  ')), []);
    assert.deepEqual(plain(pad.search(index, 'studio nonexistent')), []);
    const input = load('PanelInput.js');
    assert.deepEqual(plain(input.wheel(80, 40)), { step: 1, remainder: 0 });
    assert.deepEqual(plain(input.wheel(80, -40)), { step: 0, remainder: -40 });
    assert.deepEqual(plain(input.wheel(0, -480)), { step: -1, remainder: 0 });
    let r = 0;
    assert.deepEqual([40, 40, 40].map(v => { const m = input.wheel(r, v); r = m.remainder; return m.step }), [0, 0, 1]);
    const desks = [-3, 1, 4, 10, 11, 12].map(id => ({id}));
    assert.equal(input.adjacent(desks, 1, -1), null);
    assert.equal(input.adjacent(desks, 4, 1), 10);
    assert.equal(input.adjacent(desks, 10, 1), null);
    assert.equal(input.adjacent(desks, 11, -1), null);
    assert.equal(input.adjacent(desks, 1, 0), null);
    assert.equal(input.nextEnabled([], -1, 1), -1);
    assert.equal(input.nextEnabled([{enabled:false}, null], 0, -1), -1);
    assert.equal(input.nextEnabled([{enabled:false}, {}, null, {}], 1, -1), 3);
    assert.equal(input.nextEnabled([{enabled:false}, {}, null, {}], 3, 1), 1);
    assert.deepEqual(plain(input.currentFirst(desks, 4, 'test')).map(row => row.id), [4, -3, 1, 10, 11, 12]);
    assert.equal(input.typingKeyboard('bluetooth-headset-consumer-control'), false);
    assert.equal(input.typingKeyboard('at-translated-set-2-keyboard'), true);
    const calls = [];
    const player = { canGoPrevious: true, canGoNext: false, previous() {calls.push('prev')}, next() {calls.push('next')} };
    input.track(null, 1); input.track(player, 1); input.track(player, -1);
    player.canGoNext = true; input.track(player, -1);
    assert.deepEqual(calls, ['prev', 'next']);
}

{
    const input = load('PanelInput.js');
    assert.deepEqual(plain(input.panelStrip(400, 300, 1600, 900, 40, false)), {x: 0, y: 37, width: 400, height: 10});
    assert.deepEqual(plain(input.panelStrip(400, 300, 1600, 900, 40, true)), {x: 0, y: 253, width: 400, height: 10});
    assert.deepEqual(plain(input.panelStrip(400, 300, 1200, 1200, 40, true)), {x: 50, y: 290, width: 300, height: 10});
    assert.equal(input.panelStrip(0, 0, 100, 100, 10, true), null);
}
