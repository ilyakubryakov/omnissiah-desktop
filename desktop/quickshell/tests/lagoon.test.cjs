const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const dir = path.join(__dirname, '../bar');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(dir, 'LagoonLogic.js'), 'utf8').replace(/^\.pragma library\s*/m, ''), ctx);
const plain = v => JSON.parse(JSON.stringify(v));

// 1. Public catalog integrity (no private station widgets)
assert.equal(ctx.catalog.length, 36);
const ids = ctx.catalog.map(item => item.id);
assert.equal(new Set(ids).size, ids.length, 'unique catalog IDs');
for (const forbidden of ['stationphotos', 'stationvika', 'stationhealth', 'stationguitar', 'stationcontinue']) {
    assert.ok(!ids.includes(forbidden), 'private widget excluded: ' + forbidden);
}
for (const pub of ['controls', 'calendar', 'weather', 'oninixtoday', 'oninixoffice', 'oninixvisualizer']) {
    assert.ok(ids.includes(pub), 'public widget present: ' + pub);
}
assert.equal(ctx.toolId('oninixtoday'), 'today');
assert.equal(ctx.toolId('oninixoffice'), 'office');
assert.equal(ctx.toolId('oninixvisualizer'), 'visualizer');
assert.equal(ctx.toolId('weather'), '');

// 2. Output filtering keeps desktop tools on main output only
assert.deepEqual(
    plain(ctx.outputWidgets(['controls', 'oninixtoday', 'weather', 'oninixoffice'], true)),
    ['controls', 'oninixtoday', 'weather', 'oninixoffice']
);
assert.deepEqual(
    plain(ctx.outputWidgets(['controls', 'oninixtoday', 'weather', 'oninixoffice'], false)),
    ['controls', 'weather']
);

// 3. Settings defaults, clamping, and choice validation
const normalized = plain(ctx.settings({
    widgets: ['controls', 'weather', 'bogus', 'weather'],
    opacity: 999,
    radius: -5,
    width: 500,
    island: 'invalid',
    dockPosition: 'top',
    dockGrouping: 'window',
    dockRadius: 99,
    cards: { weather: { size: 'small', anchor: 2, opacity: 80, radius: 18, surface: 'tinted' }, clock: { opacity: 10, radius: 99 } },
}, ['clock'], 'lagoon'));
assert.deepEqual(normalized.widgets, ['controls', 'weather']);
assert.equal(normalized.opacity, 100);
assert.equal(normalized.radius, 8);
assert.equal(normalized.width, 360);
assert.equal(normalized.island, 'notch');
assert.equal(normalized.dockPosition, 'bottom');
assert.equal(normalized.dockGrouping, 'window');
assert.equal(normalized.dockRadius, 24);
assert.deepEqual(normalized.cards.weather, { size: 'small', anchor: 2, opacity: 80, radius: 18, surface: 'tinted' });
assert.equal(normalized.cards.clock, undefined, 'out-of-range card fields are omitted');

// 4. Layout pages: non-overlapping tiles, mirror placement, overflow reporting
const draft = plain(ctx.settings({ widgets: ['controls', 'calendar', 'weather', 'clock', 'vitals'] }, null, 'lagoon'));
const pages = plain(ctx.pages(draft, 1600, 900, 1, [], {}, 24, 24));
assert.ok(pages.length >= 1);
for (const page of pages) {
    for (let i = 0; i < page.length; i++) {
        const a = page[i];
        assert.ok(a.x >= 0 && a.y >= 0 && a.x + a.width <= 1600 && a.y + a.height <= 900);
        for (let j = i + 1; j < page.length; j++) {
            const b = page[j];
            const overlap = a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y;
            assert.equal(overlap, false, 'tiles never overlap');
        }
    }
}
assert.deepEqual(plain(ctx.overflow(draft.widgets, pages)), []);

// Tiny screen reports overflow cleanly
const tinyPages = plain(ctx.pages(draft, 120, 120, 1, [], {}, 0, 0));
assert.deepEqual(tinyPages, []);
assert.deepEqual(plain(ctx.overflow(draft.widgets, tinyPages)), draft.widgets);

// Mirror placement flips horizontal anchor
const normalOne = plain(ctx.pages(ctx.settings({ widgets: ['controls'], placement: 'corners' }, null, 'lagoon'), 1200, 800, 1, [], {}, 0, 0))[0][0];
const mirrorOne = plain(ctx.pages(ctx.settings({ widgets: ['controls'], placement: 'mirror' }, null, 'lagoon'), 1200, 800, 1, [], {}, 0, 0))[0][0];
assert.notEqual(normalOne.x, mirrorOne.x, 'mirror flips horizontal placement');

// 5. Dock patch translation for independent Lagoon dock settings
assert.deepEqual(plain(ctx.dockPatch('dock-position', 'left')), { dockPosition: 'left' });
assert.deepEqual(plain(ctx.dockPatch('dock-visibility', 'always')), { dockVisibility: 'always' });
assert.deepEqual(plain(ctx.dockPatch('dock-icon-size', '48')), { dockIconSize: 48 });
assert.deepEqual(plain(ctx.dockPatch('dock-magnify', 'strong')), { dockMagnify: 'strong' });
assert.deepEqual(plain(ctx.dockPatch('dock-grouping', 'terminals')), { dockGrouping: 'terminals' });
assert.deepEqual(plain(ctx.dockPatch('dock-radius', '18')), { dockRadius: 18 });
assert.deepEqual(plain(ctx.dockPatch('dock-radius', 'default')), { dockRadius: null });
assert.equal(ctx.dockPatch('unknown-cmd', 'x'), null);

console.log('Lagoon logic: catalog, clamping, layout pages, overflow and dockPatch passed');

// Mode-specific content survives legacy visibility expansion, even without card overrides.
const legacyModes = ctx.selection({widgets: ["controls"], extras: true, sets: {work: ["clock", "tasks"], call: []}},
    {today: true}, {work: {today: false, office: true}})
assert.deepEqual(Array.from(legacyModes.sets.work), ["clock", "tasks", "oninixoffice"])
assert.deepEqual(Array.from(legacyModes.sets.call), ["oninixtoday"])

// A membership edit may freeze inherited tools only after both preference sources are ready.
const shell = fs.readFileSync(path.join(dir, 'ShellLayout.qml'), 'utf8');
const writes = [];
const editor = vm.createContext({Lagoon: ctx, ShellPrefs: {loaded: true}, DesktopCardPrefs: {loaded: false},
    loaded: true, changingStyle: false, ownWidgets: false, selection: legacyModes,
    state: {lagoon:{sets:{work:['clock','tasks'], call:[]}}}, layout:'lagoon', change: args => writes.push(args)});
for (const name of ['desktopPayload', 'patchDesktop']) {
    vm.runInContext(shell.match(new RegExp('^    function ' + name + '\\([^\\n]*\\) \\{[\\s\\S]*?^    \\}', 'm'))[0], editor);
}
assert.equal(editor.patchDesktop({widgets:['clock']}), false);
assert.equal(writes.length, 0);
editor.DesktopCardPrefs.loaded = true;
assert.equal(editor.patchDesktop({widgets:['clock']}), true);
assert.deepEqual(JSON.parse(writes[0][4]).sets, editor.state.lagoon.sets);
assert.deepEqual(JSON.parse(writes[0][3]).sets, plain(legacyModes.sets));
