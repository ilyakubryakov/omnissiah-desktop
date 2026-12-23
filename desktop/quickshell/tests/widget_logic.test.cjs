const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const dir = path.join(__dirname, '../bar');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(dir, 'WidgetLogic.js'), 'utf8').replace(/^\.pragma library\s*/m, ''), ctx);
const plain = v => JSON.parse(JSON.stringify(v));

// 1. Defaults and protected items across all styles
for (const style of ['classic', 'omarchy', 'plasma', 'lagoon']) {
    const defs = plain(ctx.defaults(style));
    assert.ok(defs.length >= 6, style + ' has default widgets');
    assert.ok(defs.includes('controls'), style + ' includes controls');
    assert.equal(new Set(defs).size, defs.length, style + ' defaults unique');
}
for (const id of ['recording', 'microphone', 'controls']) {
    assert.equal(ctx.protectedItem(id), true, id + ' is protected');
}
assert.equal(ctx.protectedItem('weather'), false);
assert.equal(ctx.protectedItem('w_0123456789ab'), false);

// No private sources in public WidgetLogic
assert.equal(ctx.sources.clusters, undefined);
assert.equal(ctx.sources.backups, undefined);
for (const src of ['temperature', 'gpuTemp', 'cpu', 'memory', 'disk', 'gpu', 'battery', 'draw', 'health', 'updates']) {
    assert.ok(Array.isArray(ctx.sources[src]), 'public source ' + src);
}

// 2. Plan, custom widgets, named groups, pins and modes
const widPanel = 'w_0123456789ab';
const widDesk = 'w_abcdef012345';
const widBoth = 'w_112233445566';
const library = {
    [widPanel]: { name: 'CPU Temp', icon: 'thermometer', source: 'temperature', view: 'value', target: 'panel', threshold: 90 },
    [widDesk]: { name: 'Desk GPU', icon: 'gpu', source: 'gpu', view: 'meter', target: 'desktop', threshold: 95 },
    [widBoth]: { name: 'RAM Watch', icon: 'memory', source: 'memory', view: 'trend', target: 'both', threshold: 92 },
    weather: { name: 'Forecast', icon: 'cloud', source: 'native', view: 'value', target: 'panel', threshold: null },
};
assert.deepEqual(plain(ctx.customIds(library, 'panel')), [widPanel, widBoth]);
assert.deepEqual(plain(ctx.customIds(library, 'desktop')), [widDesk, widBoth]);

const saved = {
    order: [widPanel, 'weather', 'network', 'controls', 'bogus_id'],
    modes: { weather: 'compact', recording: 'hidden', controls: 'hidden', [widPanel]: 'expanded' },
    pins: [widPanel, 'controls'],
    groups: { weather: 'g1', network: 'g1', recording: 'g1' },
    names: { g1: 'Environment' },
    icons: { g1: 'cloud' },
};
const planned = plain(ctx.plan('omarchy', saved, null, [], library));
assert.ok(planned.order.includes(widPanel));
assert.ok(planned.order.includes(widBoth));
assert.ok(!planned.order.includes(widDesk), 'desktop-only widget excluded from panel plan');
assert.ok(!planned.order.includes('bogus_id'));
assert.equal(planned.modes.weather, 'compact');
assert.equal(planned.modes.recording, undefined, 'protected item cannot be hidden');
assert.equal(planned.modes.controls, undefined, 'protected item cannot be hidden');
assert.equal(planned.groups.recording, undefined, 'protected item cannot be grouped');
assert.equal(planned.groups.weather, 'g1');
assert.equal(planned.names.g1, 'Environment');
assert.equal(ctx.groupTitle(planned, 'g1'), 'Environment');
assert.equal(ctx.meta('weather', library).title, 'Forecast');

// 3. Adaptive fit: reduces labels before moving to More, keeps protected & urgent visible
const fitSpec = {
    order: ['care', 'updates', 'weather', widPanel, 'microphone', 'controls'],
    modes: {},
    pins: ['weather'],
    groups: {},
};
const sizes = {
    controls: { large: 40, small: 32 },
    microphone: { large: 36, small: 32 },
    [widPanel]: { large: 110, small: 54 },
    weather: { large: 96, small: 44 },
    updates: { large: 88, small: 36 },
    care: { large: 84, small: 36 },
};
const tight = plain(ctx.fit(fitSpec, sizes, 210, 4, 34, false, [], [], [widPanel]));
const tightIds = tight.cells.map(c => c.id);
assert.ok(tightIds.includes('controls'), 'protected controls stay visible');
assert.ok(tightIds.includes('microphone'), 'protected microphone stays visible');
assert.ok(tightIds.includes(widPanel), 'urgent/critical widget stays visible even in tight budget');
assert.ok(tight.more.length > 0, 'lower-priority widgets overflow into More');

const medium = plain(ctx.fit(fitSpec, sizes, 340, 4, 34, false, [], [], [widPanel]));
assert.ok(medium.cells.some(c => c.compact) || medium.more.length < tight.more.length,
    'tighter budget compacts labels before overflowing everything');

// 4. Row and group block reordering
const moveSpec = {
    order: ['weather', 'network', 'care', 'updates', 'controls'],
    modes: {},
    pins: [],
    groups: { weather: 'g1', network: 'g1' },
    names: { g1: 'Env' },
    icons: { g1: 'cloud' },
};
assert.deepEqual(plain(ctx.moveRow(moveSpec, 'updates', 'care').order), ['weather', 'network', 'updates', 'care', 'controls']);
assert.deepEqual(plain(ctx.moveBlock(moveSpec, ['weather', 'network'], 'controls').order), ['care', 'updates', 'weather', 'network', 'controls']);

// 5. Critical alert evaluation & hysteresis
const tempSpec = { source: 'temperature', threshold: 90 };
assert.equal(ctx.critical(tempSpec, 91, false, false), true);
assert.equal(ctx.critical(tempSpec, 88, false, true), true, 'hysteresis holds above threshold - 3');
assert.equal(ctx.critical(tempSpec, 86, false, true), false, 'hysteresis clears below threshold - 3');
assert.equal(ctx.critical(tempSpec, -1, false, false), false, 'unknown/negative reading never alerts');

const battSpec = { source: 'battery', threshold: 15 };
assert.equal(ctx.critical(battSpec, 10, true, false), true);
assert.equal(ctx.critical(battSpec, 10, false, false), false, 'charging battery does not alert');
assert.equal(ctx.critical(battSpec, 17, true, true), true, 'battery hysteresis holds until threshold + 3');
assert.equal(ctx.critical(battSpec, 19, true, true), false);

const healthSpec = { source: 'health', threshold: 1 };
assert.equal(ctx.critical(healthSpec, 1, false, false), true);
assert.equal(ctx.critical(healthSpec, 0, false, true), false);

console.log('Widget logic: defaults, plans, groups, fit, reordering and alert hysteresis passed');
