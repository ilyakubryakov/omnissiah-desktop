const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const viz = vm.createContext({});
const read = name => fs.readFileSync(__dirname + '/../' + name, 'utf8');
vm.runInContext(read('bar/MusicVizLogic.js').replace('.pragma library', ''), viz);
const plain = value => JSON.parse(JSON.stringify(value));

assert.deepEqual(plain(viz.parse('0;50;100;', 3)), [0, 0.5, 1]);
assert.deepEqual(plain(viz.parse('0;250;-4;x', 4)), [0, 1, 0, 0], 'values are clamped, junk reads as silence');
assert.equal(viz.parse('', 3), null);
assert.equal(viz.parse('10;20', 3), null, 'a short frame is dropped, not stretched');
assert.deepEqual(plain(viz.parse('10;20;30;40', 3)), [0.1, 0.2, 0.3], 'extra bars are ignored');
const bars = Number(read('cava-viz.conf').match(/^bars = (\d+)$/m)[1]);
assert.equal(bars, Number(read('bar/MusicViz.qml').match(/readonly property int bars: (\d+)/)[1]),
    'the window expects as many bars as cava-viz.conf emits');

assert.deepEqual(plain(viz.resample([0.1, 0.9, 0.3, 0.2], 2)), [0.9, 0.3]);
assert.deepEqual(plain(viz.resample([0.1, 0.9, 0.3], 3)), [0.1, 0.9, 0.3]);
assert.deepEqual(plain(viz.resample([], 2)), [0, 0]);

const rise = viz.smooth([0], [1], 1 / 60, 0.03, 0.2)[0], fall = viz.smooth([1], [0], 1 / 60, 0.03, 0.2)[0];
assert.ok(rise > 0.3 && rise < 1, 'one frame moves towards the peak without jumping to it');
assert.ok(1 - fall < rise, 'release is slower than attack');
let once = viz.smooth([0], [1], 1 / 30, 0.05, 0.2)[0];
let twice = viz.smooth(viz.smooth([0], [1], 1 / 60, 0.05, 0.2), [1], 1 / 60, 0.05, 0.2)[0];
assert.ok(Math.abs(once - twice) < 1e-9, 'two 60 Hz steps equal one 30 Hz step');
assert.deepEqual(plain(viz.smooth([], [0.5, 0.5], 0, 0.05, 0.2)), [0, 0], 'a zero step changes nothing');
let level = [1];
for (let i = 0; i < 240; i++) level = viz.smooth(level, [0], 1 / 60, 0.03, 0.2);
assert.ok(viz.settled(level, [0], 0.002), 'columns come to rest after the music stops');
assert.equal(viz.settled([0.5], [0], 0.002), false);
assert.equal(viz.settled([], [0], 0.002), false);

let grid = viz.layout(960, 300, 96, 7, 22);
assert.deepEqual(plain(grid), {columns: 96, group: 1, pitch: 10, rows: 15, dot: 6, width: 960, height: 300});
grid = viz.layout(4000, 900, 96, 7, 22);
assert.equal(grid.pitch, 22, 'cells stop growing on a huge window');
assert.ok(grid.width <= 4000 && grid.height <= 900);
grid = viz.layout(330, 120, 96, 7, 22);
assert.deepEqual([grid.columns, grid.group], [32, 3], 'a narrow window merges bars in whole groups');
assert.ok(grid.width <= 330 && grid.height <= 120);
for (const width of [0, 5, 120, 333, 671, 1280, 2560])
    for (const height of [0, 40, 333, 1400]) {
        const g = viz.layout(width, height, 96, 7, 22);
        assert.ok(g.columns >= 1 && g.rows >= 1 && g.pitch >= 7 && g.dot >= 1 && g.dot < g.pitch);
        assert.equal(g.columns * g.group <= 96, true);
        if (width >= 7 * g.columns) assert.ok(g.width <= width);
    }
assert.equal(viz.litRows(0, 12), 1, 'silence keeps the center line');
assert.equal(viz.litRows(1, 12), 12);
assert.equal(viz.litRows(0.5, 12), 6);
assert.equal(viz.litRows(7, 12), 12);
assert.equal(viz.litRows(undefined, 12), 1);

assert.equal(viz.playedColumns(30, 120, 96), 24);
assert.equal(viz.playedColumns(500, 120, 96), 96);
assert.equal(viz.playedColumns(10, 0, 96), -1, 'no length: no playhead');
assert.equal(viz.playedColumns(undefined, 120, 96), -1);

assert.equal(viz.formatTime(0), '0:00');
assert.equal(viz.formatTime(65.9), '1:05');
assert.equal(viz.formatTime(3725), '1:02:05');
assert.equal(viz.formatTime(-3), '0:00');
assert.equal(viz.formatTime(undefined), '0:00');
assert.equal(viz.subtitle('Artist', 'Album'), 'Artist · Album');
assert.equal(viz.subtitle('', ' Album '), 'Album');
assert.equal(viz.subtitle(undefined, null), '');

assert.equal(viz.tier(400, 240, 15), 'compact');
assert.equal(viz.tier(960, 250, 15), 'compact');
assert.equal(viz.tier(600, 400, 15), 'regular');
assert.equal(viz.tier(960, 600, 15), 'full');

const fallback = {width: 960, height: 600}, minimum = {width: 360, height: 200}, maximum = {width: 4096, height: 1728};
assert.deepEqual(plain(viz.restoredSize({width: 1200, height: 700}, fallback, minimum, maximum)), {width: 1200, height: 700});
assert.deepEqual(plain(viz.restoredSize(null, fallback, minimum, maximum)), fallback);
assert.deepEqual(plain(viz.restoredSize({width: 'x', height: 5}, fallback, minimum, maximum)), fallback);
assert.deepEqual(plain(viz.restoredSize({width: 9000, height: 10}, fallback, minimum, maximum)), {width: 4096, height: 200});

const binding = name => read('bar/MusicViz.qml').match(new RegExp('^    readonly property bool ' + name + ': ([^\\n]+(?:\\n {8}[^\\n]+)*)', 'm'))[1];
const wanted = fixture => {
    const context = {...fixture, Viz: viz};
    context.playing = vm.runInNewContext(binding('playing'), context);
    context.pinned = vm.runInNewContext(binding('pinned'), context);
    return vm.runInNewContext(binding('wanted'), context);
};
const state = {available: true, open: true, shown: true, cardSeen: false, MprisPlaybackState: {Playing: 1}, ShellLayout: {lagoonWidgets: []},
    PanelBriefing: {player: {playbackState: 1}}, Shared: {PowerState: {screenOn: true}}};
assert.equal(wanted(state), true);
assert.equal(wanted({...state, open: false}), false, 'closed window: no cava');
assert.equal(wanted({...state, shown: false}), false, 'window not on screen yet: no cava');
assert.equal(wanted({...state, PanelBriefing: {player: {playbackState: 2}}}), false, 'paused: no cava');
assert.equal(wanted({...state, PanelBriefing: {player: null}}), false, 'no player: no cava');
assert.equal(wanted({...state, Shared: {PowerState: {screenOn: false}}}), false, 'screen off: no cava');
const pinnedState = {...state, open: false, shown: false, cardSeen: true, ShellLayout: {lagoonWidgets: ["oninixvisualizer"]}};
assert.equal(wanted(pinnedState), true, 'the pinned card is seen');
assert.equal(wanted({...pinnedState, available: false}), false, 'a saved visualizer cannot start without the audio backend');
assert.equal(wanted({...pinnedState, cardSeen: false}), false, 'the card is covered, locked away or in Game mode');
assert.equal(wanted({...pinnedState, ShellLayout: {lagoonWidgets: ["oninixtoday"]}}), false, 'a stale cardSeen of an unpinned card');
assert.equal(wanted({...pinnedState, PanelBriefing: {player: {playbackState: 2}}}), false, 'paused: no cava for the card either');
assert.equal(viz.cavaWanted(true, true, true, true), true, 'window and card side by side share one cava');

const chip = read('bar/BarMedia.qml');
assert.match(chip, /onClicked: playerPopup\.togglePinned\(\)/);
assert.match(chip, /onMiddleClicked: if \(bar\.player && bar\.player\.canTogglePlaying\) bar\.player\.togglePlaying\(\)/);
assert.match(chip, /toolTip: "Music visualizer"[^\n]*onClicked: MusicViz\.toggle\(\)/);
assert.equal(viz.seen(true, false, false, 3, 3), true);
assert.equal(viz.seen(true, false, false, 3, 4), false, 'another workspace is active on its monitor');
assert.equal(viz.seen(true, false, false, -98, 3), false, 'minimized to a special workspace');
assert.equal(viz.seen(true, true, false, 3, 3), false, 'minimized');
assert.equal(viz.seen(true, false, true, 3, 3), false, 'locked session');
assert.equal(viz.seen(false, false, false, 3, 3), false, 'not mapped');
assert.equal(viz.seen(true, false, false, undefined, undefined), true, 'not reported by the compositor yet');
assert.equal(viz.seen(true, false, false, 3, undefined), true);
assert.equal(viz.seen(true, false, false, 3, 3, false), false, 'its own monitor is blanked');
assert.equal(viz.seen(true, false, false, 3, 3, 0), false);
assert.equal(viz.seen(true, false, false, 3, 3, true), true);
const windowSource = read('bar/MusicVisualizer.qml'), stateSource = read('bar/MusicViz.qml'), viewSource = read('bar/MusicVizView.qml');
assert.match(windowSource, /property: "shown"; value: root\.seen/);
assert.match(windowSource, /client\?\.monitor\?\.lastIpcObject\?\.dpmsStatus\)/);
assert.doesNotMatch(windowSource, /running: root\.visible/, 'timers and animation follow seen, not mapped');
assert.match(windowSource, /SessionLock\.locked/, 'reuses the lock marker the shell already watches');
assert.equal(Number(read('cava-viz.conf').match(/^framerate = (\d+)$/m)[1]),
    Number(stateSource.match(/readonly property int frameRate: (\d+)/)[1]));
assert.doesNotMatch(viewSource, /blurMax: \d/, 'blur sizes scale with the text size');
assert.match(stateSource, /onWantedChanged: cava\.running = wanted/);
assert.match(stateSource, /Timer \{ interval: \d+; repeat: true; running: root\.wanted && !cava\.running; onTriggered: cava\.running = true \}/);
const A = {width: 800, height: 500}, B = {width: 900, height: 560}, M = {width: 4096, height: 1698};
assert.deepEqual(plain(viz.windowedSize([A, B], null)), B, 'still windowed: the latest size');
assert.deepEqual(plain(viz.windowedSize([A, B], M)), B, 'maximized right after a resize, state first');
assert.deepEqual(plain(viz.windowedSize([B, M], M)), B, 'maximized right after a resize, size first');
assert.equal(viz.windowedSize([M], M), null, 'only the maximized size was noted');
assert.equal(viz.windowedSize([], null), null);
assert.deepEqual(plain(viz.windowedSize([B, {width: M.width, height: B.height}, M], M)), B, 'width first, then height');
assert.deepEqual(plain(viz.windowedSize([B, {width: B.width, height: M.height}, M], M)), B, 'height first, then width');
assert.match(stateSource, /savedSize = size\n\s+write\.restart\(\)/);
assert.match(windowSource, /sizeNotes = sizeNotes\.slice\(-3\)\.concat/);
assert.match(windowSource, /onFullscreenChanged: sizeSettle\.restart\(\)\n\s+onMaximizedChanged: sizeSettle\.restart\(\)/);
assert.match(windowSource, /else \{ commitSize\(\);/);
assert.match(windowSource, /function toggleFullscreen\(\) \{ commitSize\(\); fullscreen = !fullscreen \}/);
assert.match(windowSource, /if \(!windowed \|\| !visible\) MusicViz\.flushSize\(\)/);
assert.match(viewSource, /readonly property bool shown: pin\.activeFocus \|\| close\.activeFocus \|\| view\.pointerActive\n\s+enabled: shown/);
assert.equal(viz.trackChipShown(true, true, false), true, 'playing');
assert.equal(viz.trackChipShown(true, false, false), false, 'paused or stopped: hidden');
assert.equal(viz.trackChipShown(false, false, false), false, 'no player');
assert.equal(viz.trackChipShown(true, false, true), true, 'paused from the open player card: stays until it closes');
assert.equal(viz.trackChipShown(false, false, true), false, 'the player is gone');
assert.match(chip, /readonly property bool playing: Viz\.trackChipShown\(player !== null,\s+player !== null && player\.playbackState === MprisPlaybackState\.Playing, playerPopup\.opened\)/);
for (const part of [/id: track\s+visible: bar\.playing/, /SpectrumBars \{\s+visible: bar\.playing/, /Seg \{ visible: bar\.playing && MusicViz\.available; glyph: "\\u\{F147D\}"; toolTip: "Music visualizer"/])
    assert.match(chip, part);
assert.doesNotMatch(stateSource, /trackChipShown|BarMedia/);

const noise = read('cava-viz.conf').match(/^noise_reduction = (\S+)$/m)[1];
assert.match(noise, /^\d+$/, 'an integer, as cava 1.0 expects');
assert.ok(Number(noise) <= 30, 'cava adds almost no smoothing of its own: the view does it');
assert.ok(viz.attack >= 0.015 && viz.attack <= 0.02 && viz.release > viz.attack * 5);
for (const hz of [60, 120, 144, 240]) {
    let level = [0], frames = 0;
    while (level[0] < 0.9) { level = viz.smooth(level, [1], 1 / hz, viz.attack, viz.release); frames++; }
    assert.ok(frames / hz <= 0.05, hz + ' Hz: 90% of a beat within 50 ms, took ' + Math.round(frames / hz * 1000));
}
assert.ok(viz.smooth([0], [1], 1 / 60, viz.attack, viz.release)[0] > 0.6, 'most of the step in the first 60 Hz frame');
let fallen = [1], fallFrames = 0;
while (fallen[0] > 0.1) { fallen = viz.smooth(fallen, [0], 1 / 60, viz.attack, viz.release); fallFrames++; }
assert.ok(fallFrames / 60 > 0.25 && fallFrames / 60 < 0.5, 'the fall stays calm: ' + fallFrames + ' frames');
assert.equal(viz.animating(true, true, [0.5], [0.5]), true, 'playing: not toggled when a frame happens to be settled');
assert.equal(viz.animating(true, false, [0.5], [0]), true, 'paused: until the columns have fallen');
assert.equal(viz.animating(true, false, [0], [0]), false, 'paused and at rest: nothing runs');
assert.equal(viz.animating(false, true, [0.5], [1]), false, 'not seen: nothing runs');
assert.match(viewSource, /running: Viz\.animating\(view\.seen, view\.playing, view\.levels, view\.target\)/);
assert.match(viewSource, /Viz\.smooth\(view\.levels, view\.target, Math\.min\(frameTime, 0\.1\), Viz\.attack, Viz\.release\)/);
const matrixPart = viewSource.slice(viewSource.indexOf('id: wave'));
assert.doesNotMatch(matrixPart, /layer\.enabled|MultiEffect|Repeater|Canvas/, 'the matrix is one ShaderEffect');
assert.match(matrixPart, /fragmentShader: Qt\.resolvedUrl\("shaders\/music_viz\.frag\.qsb"\)/);
assert.deepEqual(plain(viz.litPacked([0, 0.5, 1], 3, 4, 6)), [1, 2, 4, 0, 0, 0]);
assert.equal(viz.litPacked([], 96, 8, 96).length, 96);
assert.deepEqual(plain(viz.litPacked([1, 1, 1], 2, 4, 4)), [4, 4, 0, 0], 'columns beyond the grid stay dark');
for (let slot = 0; slot < 6; slot++) {
    assert.match(viewSource, new RegExp('property matrix4x4 l' + slot + ':'));
    assert.match(viewSource, new RegExp('l' + slot + ' = Qt\\.matrix4x4\\(\\.\\.\\.lit\\.slice\\(' + slot * 16 + ', ' + (slot + 1) * 16 + '\\)\\)'));
}
const shader = read('bar/shaders/music_viz.frag');
const uniforms = shader.slice(shader.indexOf('uniform buf {'), shader.indexOf('};')).split('\n')
    .map(line => line.match(/^\s+(?:mat4|vec4|float) (\w+);/)).filter(Boolean).map(match => match[1]).filter(name => !name.startsWith('qt_'));
assert.deepEqual(uniforms, ['l0', 'l1', 'l2', 'l3', 'l4', 'l5', 'cell', 'area', 'playedColor', 'restColor', 'glowColor', 'played', 'glow']);
for (const name of uniforms) assert.match(matrixPart, new RegExp('property (?:matrix4x4|vector4d|color|real) ' + name + ':'), name);
assert.match(shader, /int slot = column \/ 16, at = column - slot \* 16;/);
assert.equal(bars, 96, 'six mat4 hold exactly the bars cava emits');
assert.equal(viz.playhead(30, 120, 96), 24);
assert.equal(viz.playhead(45, 120, 96), 36);
assert.ok(Math.abs(viz.playhead(31, 120, 96) - 24.8) < 1e-9, 'not rounded to whole columns');
assert.equal(viz.playhead(-1, 120, 96), -1);
assert.equal(viz.playhead(10, 0, 96), -1);
assert.equal(viz.playhead(500, 120, 96), 96);

const cards = read('bar/DesktopCards.qml');
assert.match(stateSource, /readonly property bool pinned: available && ShellLayout\.lagoonWidgets\.includes\("oninixvisualizer"\)/);
{
    const calls = [];
    let accept = false;
    const context = vm.createContext({
        ShellLayout: {
            toggleWidget(id, enabled) { calls.push([id, enabled]); return accept; },
            revealWidget(id) { calls.push(['reveal', id]); },
        },
        hide() { calls.push(['hide']); },
    });
    for (const name of ['pin', 'unpin']) {
        const method = stateSource.match(new RegExp('function ' + name + '\\(\\) \\{[\\s\\S]*?\\n    \\}'))[0];
        vm.runInContext(method, context);
    }
    context.pin();
    assert.deepEqual(calls.splice(0), [['oninixvisualizer', true]], 'failed placement keeps the window open');
    accept = true;
    context.pin();
    assert.deepEqual(calls.splice(0), [['oninixvisualizer', true], ['reveal', 'oninixvisualizer'], ['hide']]);
    context.unpin();
    assert.deepEqual(calls, [['oninixvisualizer', false]], 'unpin removes the current layout widget only');
}
assert.match(windowSource, /MusicVizView \{[^}]*onPinRequested: MusicViz\.pin\(\)/s);
assert.match(viewSource, /glyph: "\\u\{F0403\}"; name: "Pin to desktop"/);
assert.match(viewSource, /glyph: "\\u\{F0404\}"; name: "Unpin from desktop"/);
const card = cards.slice(cards.indexOf('id: visualizer'));
assert.match(card, /cardId: "visualizer"/);
assert.match(card, /readonly property bool shown: root\.screenTarget !== null && MusicViz\.pinned/);
assert.match(card, /sourceComponent: MusicVizView \{\s+card: true\s+actionsEnabled: visualizer\.locked\s+seen: root\.visualizerSeen\s+onUnpinRequested: MusicViz\.unpin\(\)/);
assert.match(card, /Binding \{ target: MusicViz; property: "cardSeen"; value: root\.visualizerSeen \}/);
assert.match(cards, /Region \{ item: visualizer\.visible && !root\.editing \? visualizer : null \}/);
assert.match(cards, /WlrLayershell\.layer: WlrLayer\.Bottom/);
assert.match(cards, /WlrLayershell\.keyboardFocus: WlrKeyboardFocus\.None/);
assert.match(viewSource, /readonly property bool controlsShown: !card \|\| \(actionsEnabled && pointer\.hovered\)/);
assert.match(read('bar/AppearancePanel.qml'), /"Show music visualizer": \["panelTab", "cards"\]/);
const searchLabel = read('bar/AppearancePanel.qml').match(/"Show music visualizer": "([^"]+)"/)[1];
const galleryTitle = read('bar/LagoonLogic.js').match(/id:\s*"oninixvisualizer",\s*title:\s*"([^"]+)",\s*group: "Desktop"/)[1];
assert.ok(galleryTitle.toLowerCase().includes("visualizer"));
assert.equal(searchLabel, galleryTitle, 'appearance search opens the matching visualizer gallery item');

const hypr = __dirname + '/../../hypr/';
const cavaConfigs = fs.readdirSync(__dirname + '/..').filter(name => /^cava.*\.conf$/.test(name)).map(name => __dirname + '/../' + name)
    .concat(fs.readdirSync(hypr).filter(name => /^cava.*\.conf$/.test(name)).map(name => hypr + name));
assert.ok(cavaConfigs.length >= 2, 'panel and visualizer configs');
for (const file of cavaConfigs) {
    const settings = fs.readFileSync(file, 'utf8').split('\n').filter(line => /^\s*noise_reduction\s*=/.test(line));
    assert.equal(settings.length, 1, file + ': one noise_reduction');
    const value = settings[0].split('=')[1].trim();
    assert.match(value, /^\d+$/, file + ': noise_reduction must be an integer, got ' + value);
    assert.ok(Number(value) >= 0 && Number(value) <= 100, file + ': 0..100');
}

const coverage = vm.createContext({});
vm.runInContext(read('bar/DesktopCoverage.js').replace('.pragma library', ''), coverage);
const monitor = {id: 0, x: 0, y: 0, activeWorkspace: {id: 1}};
const tiled = {address: 'a', floating: false, monitor: 0, workspace: {id: 1}, at: [0, 0], size: [1920, 1080]};
const floater = {address: 'b', floating: true, monitor: 0, workspace: {id: 1}, at: [100, 100], size: [300, 200]};
const latest = {a: {at: [0, 0], size: [960, 1080], monitor: 0, workspace: {id: 1}}, b: {at: [1200, 100], size: [300, 200], monitor: 0, workspace: {id: 1}}};
const cardRect = {x: 1100, y: 300, width: 480, height: 240}, noOffset = {x: 0, y: 0};
assert.equal(coverage.covered(monitor, [tiled], cardRect, noOffset), true, 'the cached size still covers the card');
const fresh = coverage.freshGeometry([tiled, floater], address => latest[address], true);
assert.deepEqual(plain(fresh.map(client => client.size)), [[960, 1080], [300, 200]]);
assert.equal(coverage.covered(monitor, fresh, cardRect, noOffset), false, 'after the resize the card is free: cava may start');
const floatingOnly = coverage.freshGeometry([tiled, floater], address => latest[address], false);
assert.deepEqual(plain(floatingOnly.map(client => client.at)), [[0, 0], [1200, 100]], 'without the visualizer only floating windows are refreshed');
assert.equal(floatingOnly[0], tiled);
assert.equal(coverage.freshGeometry([tiled], address => latest[address], false)[0], tiled, 'no floating window: nothing to do');
assert.equal(coverage.freshGeometry([tiled], () => ({at: [0, 0], size: [10, 10], monitor: 1, workspace: {id: 1}}), true)[0], tiled, 'an answer for another monitor is ignored');
assert.equal(coverage.freshGeometry([tiled], () => undefined, true)[0], tiled);
const shifted = {id: 0, x: 1920, y: 0}, bar = {x: 0, y: 30};
const officeCard = {x: 1000, y: 200, width: 700, height: 500};
const over = coverage.cardCovers(shifted, [officeCard], bar, 16);
assert.deepEqual(plain(over), [{at: [2920, 230], size: [700, 500], radius: 16}], 'the rounded card in global coordinates');
assert.equal(coverage.covered(shifted, over, cardRect, bar), true, 'the office hides the whole visualizer: cava stops');
assert.equal(coverage.covered(shifted, coverage.cardCovers(shifted, [officeCard], bar, 16), {...cardRect, x: 1000, y: 200}, bar), false, 'the rounded corner lets the visualizer show');
assert.equal(coverage.covered(shifted, coverage.cardCovers(shifted, [{...officeCard, width: 300}], bar, 16), cardRect, bar), false, 'a partial overlap is not covered');
assert.equal(coverage.covered(shifted, coverage.cardCovers(shifted, [{...officeCard, width: 300}], bar, 16)
    .concat([{at: [1920 + 1300, 0], size: [620, 1080]}]), cardRect, bar), true, 'a card and a window together');
assert.deepEqual(plain(coverage.cardCovers(shifted, [{x: 0, y: 0, width: 0, height: 0}, null], bar, 16)), [], 'hidden cards cover nothing');
assert.deepEqual(plain(coverage.cardCovers(null, [officeCard], bar, 16)), []);
assert.deepEqual(plain(coverage.cardCovers(shifted, [officeCard], bar, 0)), [{at: [2920, 230], size: [700, 500], radius: 0}]);
assert.equal(coverage.covered(shifted, coverage.cardCovers(shifted, [officeCard], bar, 0), {...cardRect, x: 1000, y: 200}, bar), true, 'square cards cover their whole rectangle');
const snug = coverage.cardCovers(monitor, [{x: 100, y: 100, width: 416, height: 328}], noOffset, 16);
assert.equal(coverage.covered(monitor, snug, {x: 108, y: 114, width: 400, height: 300}, noOffset), true, 'office 416x328 r16 over a centred 400x300 visualizer');
assert.equal(coverage.covered(monitor, snug, {x: 102, y: 102, width: 400, height: 300}, noOffset), false, 'a corner past the arc shows');
assert.equal(coverage.covered(monitor, snug, {x: 105, y: 105, width: 300, height: 200}, noOffset), true, '(105,105) is inside the r16 arc');
assert.equal(coverage.covered(monitor, snug, {x: 104, y: 104, width: 300, height: 200}, noOffset), false, '(104,104) is outside it');
assert.equal(coverage.covered(monitor, snug, {x: 108, y: 114, width: 420, height: 300}, noOffset), false, 'wider than the card');
const pair = coverage.cardCovers(monitor, [{x: 100, y: 100, width: 250, height: 328}, {x: 300, y: 100, width: 216, height: 328}], noOffset, 16);
assert.equal(coverage.covered(monitor, pair, {x: 108, y: 114, width: 400, height: 300}, noOffset), true, 'two overlapping cards');
assert.equal(coverage.covered(monitor, snug.concat([{at: [90, 90], size: [40, 40]}]), {x: 102, y: 102, width: 412, height: 300}, noOffset), false, 'the window covers one open corner, not the other');
assert.equal(coverage.covered(monitor, snug.concat([{at: [90, 90], size: [40, 40]}]), {x: 102, y: 110, width: 300, height: 200}, noOffset), true, 'a window over the open corner');
assert.equal(coverage.covered(monitor, [{at: [0, 0], size: [50, 50]}], {x: 108, y: 114, width: 400, height: 300}, noOffset), false, 'no rounded coverer: leftovers stay uncovered');
assert.match(read('bar/OmarchyTopBar.qml'), /readonly property bool showMedia: Viz\.trackChipShown\(player !== null,\s+player !== null && player\.playbackState === MprisPlaybackState\.Playing, centerMediaPopup\.opened\)/);

{
    const state = stateSource;
    const unpin = state.match(/function unpin\(\) \{[\s\S]*?\n    \}/)[0];
    assert.doesNotMatch(unpin, /show\(\)/, 'unpin only removes the card');
    assert.match(cards, /cardId: "visualizer"\n        removable: true[\s\S]*?onRemoveRequested: MusicViz\.unpin\(\)/);
    const frame = read('bar/DesktopCardFrame.qml');
    assert.match(frame, /visible: root\.removable && \(hover\.hovered \|\| !root\.locked\)/);
    const shader = read('bar/shaders/music_viz.frag');
    assert.doesNotMatch(shader.replace(/\/\/.*$/gm, ''), /\babs\(\s*i\s*\)/, 'no abs() of an int in the shader');
    console.log('Music visualizer: card removal and NVIDIA-safe shader passed');
}
