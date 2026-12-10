const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = name => fs.readFileSync(path.join(__dirname, '../bar', name), 'utf8');
function load(source, names, context) {
    for (const name of names) {
        const code = source.match(new RegExp(`^    function ${name}\\([^\\n]*\\) \\{[\\s\\S]*?^    \\}`, 'm'));
        assert.ok(code, `missing QML function ${name}`);
        vm.runInContext(code[0], context);
    }
}

{
    const source = read('DesktopMenu.qml');
    const screen = {name: 'DP-3', width: 800, height: 600};
    const reserved = [12, 30, 8, 40];
    const desktop = {screen, width: 780, height: 530};
    const ui = vm.createContext({
        Hyprland: {monitorFor: () => ({lastIpcObject: {reserved}})},
        Qt: {point: (x, y) => ({x, y}), rect: (x, y, width, height) => ({x, y, width, height})}
    });
    load(source, ['show', 'place'], ui);
    const menu = source.slice(source.indexOf('id: menu'));
    assert.match(menu, /anchors \{ top: true; bottom: true; left: true; right: true \}/);
    assert.match(menu, /exclusionMode: ExclusionMode\.Ignore/);
    const outside = menu.match(/MouseArea \{\s+anchors\.fill: parent\s+acceptedButtons: Qt\.AllButtons\s+onPressed: ([^\n]+)/)[1];
    ui.root = {close: () => { ui.menuScreen = null; }};
    const width = 260, height = 300, gap = 8;
    for (const [pointer, clickY] of [[{x: 0, y: 0}, 15], [{x: 779, y: 529}, 580]]) {
        ui.show(desktop, pointer);
        assert.equal(ui.menuScreen, screen);
        assert.equal(ui.at.x, pointer.x + reserved[0]);
        assert.equal(ui.at.y, pointer.y + reserved[1]);
        const {x, y, width: w, height: h} = ui.workArea;
        const left = ui.place(ui.at.x, width, x, w, gap);
        const top = ui.place(ui.at.y, height, y, h, gap);
        assert.ok(left >= x && left + width <= x + w);
        assert.ok(top >= y && top + height <= y + h);
        assert.ok(clickY < top || clickY >= top + height, 'bar lies outside the menu card');
        vm.runInContext(outside, ui);
        assert.equal(ui.menuScreen, null, 'the full-screen outside area closes the menu');
    }
}

{
    const layout = read('ShellLayout.qml');
    const ids = Array.from(layout.matchAll(/\{ id: "(\w+)", name: "([^"]+)", tone:/g), m => m[1]);
    assert.deepEqual(ids, ['launchers', 'workspaces', 'status', 'media', 'window', 'metrics']);
    assert.match(layout, /id: "media", name: "Now: media, agenda, weather"/);
    assert.match(layout, /id: "window", name: "Desk"/);
    assert.match(layout, /id: "metrics", name: "Station"/);
    const order = (source, names) => {
        const at = names.map(name => source.indexOf(name));
        assert.ok(at.every(index => index >= 0), 'missing one of ' + names.join(', '));
        assert.deepEqual(at, [...at].sort((a, b) => a - b), names.join(' < '));
    };
    const strip = source => source.replace(/^\s*\/\/.*$/gm, '');
    const now = strip(read('BarMedia.qml'));
    order(now, ['id: track', 'SpectrumBars {', 'toolTip: "Music visualizer"', 'id: meetingSegment', 'WeatherChips {']);
    assert.doesNotMatch(now, /BarSystem|IdleBriefing|TapHandler|preferBriefing/);
    assert.equal((now.match(/BarCluster \{/g) || []).length, 3);
    const desk = strip(read('BarWindow.qml'));
    order(desk, ['ShelfChip {', 'id: toolsChip', "Accessible.name: WindowMode.floating ? 'Desktop mode: Floating'", 'Group active window']);
    assert.equal((desk.match(/BarCluster \{/g) || []).length, 2);
    const station = strip(read('BarMetrics.qml'));
    order(station, ['BarSystem {', 'id: cpuSeg', 'id: memSeg', 'id: diskSeg', 'IdleBriefing {', 'id: powerSeg']);
    assert.doesNotMatch(station, /id: tempSeg/, 'CPU temperature and load share one chip');
    assert.match(station, /readonly property int diskAlert: 85\n/);
    assert.match(station, /id: diskSeg\n\s+visible: Sys\.disk >= bar\.diskAlert/, 'the disk chip only at 85% and above');
    const care = read('BarSystem.qml');
    assert.doesNotMatch(care, /managementSeg/);
    assert.match(read('StatusChip.qml'), /^Seg \{$/m);
    for (const file of fs.readdirSync(__dirname + '/../bar').filter(name => name.endsWith('.qml')))
        assert.doesNotMatch(read(file), /^\s*sep: /m, file + ' draws its own separator');
    assert.doesNotMatch(read('Seg.qml'), /property bool sep/);

    const applet = read('BarApplet.qml');
    const component = id => applet.slice(applet.indexOf(`        id: ${id}\n`), applet.indexOf('    Component {', applet.indexOf(`        id: ${id}\n`)));
    for (const id of ['microphone', 'volume']) {
        const chip = component(id);
        assert.doesNotMatch(chip, /BarPopup|AudioCard|UiSlider/, id + ' chip has no card');
        assert.match(chip, /wheelEnabled: /);
        assert.match(chip, /onClicked: if \((input|audio)\) (input|audio)\.muted = !(input|audio)\.muted/);
        assert.doesNotMatch(chip.match(/onWheel: [^\n]+/)[0], /muted/);
    }
    assert.equal(fs.existsSync(__dirname + '/../bar/AudioCard.qml'), false);
    assert.doesNotMatch(read('ControlCenterCard.qml'), /SystemSoundsButton/);
    assert.match(read('SoundPage.qml'), /SystemSoundsButton \{\}/, 'System sounds only on the Sound page');
    const wheel = component('volume').match(/onWheel: steps => \{ (.+) \}/)[1];
    for (const [start, steps, expected] of [[0.5, 1, 0.55], [0.5, -2, 0.4], [0.98, 1, 1], [0.03, -1, 0]]) {
        const audio = {volume: start, muted: true};
        vm.runInNewContext(wheel, {audio, steps, Math});
        assert.ok(Math.abs(audio.volume - expected) < 1e-9, `${start} ${steps}`);
        assert.equal(audio.muted, true);
    }

    const defaults = vm.runInNewContext(read('BarItemsLogic.js').replace('.pragma library', '') + '; DEFAULTS.status');
    assert.deepEqual(Array.from(defaults), ['tray', 'recording', 'awake', 'capture', 'network', 'battery',
        'microphone', 'volume', 'notifications', 'clock', 'controls']);

    const menu = read('DesktopMenu.qml');
    for (const gone of ['label: "Launch"', 'label: "Terminal"', 'label: "Capture"', 'label: "Station Doctor"', 'label: "Lock"', 'Win+'])
        assert.ok(!menu.includes(gone), gone);
    const network = read('NetworkCard.qml');
    assert.doesNotMatch(network, /network-dns|text: "Wi-Fi"/);
    assert.match(network, /text: "Connection settings"/);
}

{
    const shell = fs.readFileSync(__dirname + '/../shell.qml', 'utf8');
    assert.equal((shell.match(/Hyprland\.refreshMonitors\(/g) || []).length, 1);
    assert.match(shell, /shell\.workMonitors\.some\(shell\.dpmsOn\) \? 5000 : 10000/);
}

console.log('OniNix panel: reserved-strip dismissal, bottom groups, audio chips and DPMS polling passed');
