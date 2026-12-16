const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = name => fs.readFileSync(path.join(__dirname, '../bar', name), 'utf8');
const logicSource = source('DockLogic.js').replace(/^\.pragma library\s*/m, '');
const ctx = vm.createContext({});
vm.runInContext(logicSource, ctx);

assert.equal(ctx.magnifyScale(0, 46, 'off'), 1.0);
assert.equal(ctx.magnifyScale(0, 46, 'smooth'), 1.46);
assert.equal(ctx.magnifyScale(0, 46, 'subtle'), 1.24);
assert.equal(ctx.magnifyScale(500, 46, 'smooth'), 1.0);
assert.ok(ctx.magnifyScale(46, 46, 'smooth') > 1.0 && ctx.magnifyScale(46, 46, 'smooth') < 1.46);
assert.equal(ctx.dockLift(1.0, 46), 0);
assert.ok(ctx.dockLift(1.46, 46) > 0);

const apps = {
    'google-chrome': { startupClass: 'google-chrome' },
    'kitty': { startupClass: 'kitty' },
    'org.kde.kate': { startupClass: 'org.kde.kate' },
    'vlc': { startupClass: 'vlc' },
    'selfservice': { startupClass: '' },
};
const clients = [
    { address: '0x1', class: 'google-chrome', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 0 },
    { address: '0x2', class: 'org.kde.kate', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 1 },
    { address: '0x3', class: 'org.quickshell', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 2 },
    { address: '0x4', class: 'vlc', mapped: true, workspace: { id: -99, name: 'special:minimized' }, focusHistoryID: 3 },
    { address: '0x5', class: 'custom-tool', mapped: true, workspace: { id: 2, name: '2' }, focusHistoryID: 4 },
    { address: '0x6', class: 'edge-app', mapped: true, workspace: { id: 9, name: 'edge' }, focusHistoryID: 5 },
];

const withRunning = Array.from(ctx.extraDockIds(clients, ['google-chrome', 'kitty'], apps, { '0x4': 1 }, true));
assert.deepEqual(withRunning, ['class:custom-tool', 'org.kde.kate', 'vlc']);
const refocused = clients.map(c => Object.assign({}, c, {
    focusHistoryID: c.address === '0x2' ? 0 : c.focusHistoryID + 1,
}));
assert.deepEqual(Array.from(ctx.extraDockIds(refocused.reverse(), ['google-chrome', 'kitty'], apps, { '0x4': 1 }, true)),
    withRunning, 'rank zero and a reordered IPC snapshot do not move running app icons');
assert.ok(ctx.rankMinimized({ focusHistoryID: 0 }) === 0, 'zero is a real rank, not missing');
assert.ok(ctx.rankMinimized({}) > ctx.rankMinimized({ focusHistoryID: 0 }));
assert.equal(ctx.prettyClassName('custom-tool'), 'Custom-tool');

const withoutRunning = Array.from(ctx.extraDockIds(clients, ['google-chrome', 'kitty'], apps, { '0x4': 1 }, false));
assert.deepEqual(withoutRunning, ['vlc'], 'minimized unpinned windows stay reachable even when running extras are off');

const monitors = [
    { id: 0, name: 'DP-3', x: 0, y: 0, width: 5120, height: 2160, scale: 1.25, transform: 0, activeWorkspace: { id: 1 } },
    { id: 1, name: 'eDP-1', x: 4096, y: 0, width: 1920, height: 1200, scale: 1, transform: 0, activeWorkspace: { id: 2 } },
];
const clearWindow = [{ monitor: 0, workspace: { id: 1 }, mapped: true, at: [100, 100], size: [1200, 900], fullscreen: 0 }];
assert.equal(ctx.isCoveredByWindow(clearWindow, monitors, 'DP-3', 66, 10), false);

const overlappingWindow = [{ monitor: 0, workspace: { id: 1 }, mapped: true, at: [100, 800], size: [1200, 900], fullscreen: 0 }];
assert.equal(ctx.isCoveredByWindow(overlappingWindow, monitors, 'DP-3', 66, 10), true);

const otherDeskWindow = [{ monitor: 0, workspace: { id: 3 }, mapped: true, at: [100, 800], size: [1200, 900], fullscreen: 0 }];
assert.equal(ctx.isCoveredByWindow(otherDeskWindow, monitors, 'DP-3', 66, 10), false);

const maximizedWindow = [{ monitor: 0, workspace: { id: 1 }, mapped: true, at: [0, 34], size: [100, 100], fullscreen: 1 }];
assert.equal(ctx.isCoveredByWindow(maximizedWindow, monitors, 'DP-3', 66, 10), true);

const rotated = [{ id: 2, name: 'portrait', x: -800, y: 100, width: 1800, height: 1200, scale: 1.5,
    transform: 1, activeWorkspace: { id: 1 }, specialWorkspace: { id: -98 } }];
const sideOverlap = (edge, x, y, overrides = {}) => ctx.isCoveredByWindow(
    [{ monitor: 2, workspace: { id: 1 }, at: [x, y], size: [20, 20], ...overrides }],
    rotated, 'portrait', 66, 10, edge, 400);
assert.equal(sideOverlap('left', -780, 500), true);
assert.equal(sideOverlap('left', -780, 480), false, 'just touches top edge of capsule');
assert.equal(sideOverlap('left', -780, 900), false, 'corner window does not hide a side dock');
assert.equal(sideOverlap('left', -724, 550), false, 'just touches inward edge of capsule');
assert.equal(sideOverlap('left', -799, 550, { size: [8, 20] }), false, 'gap outside capsule');
assert.equal(sideOverlap('right', -70, 650), true);
assert.equal(sideOverlap('left', -70, 650), false, 'only test the selected edge');
assert.equal(sideOverlap('right', -70, 650, { workspace: { id: -98 } }), true, 'visible special workspace');
assert.equal(sideOverlap('right', -70, 650, { workspace: { id: 3 } }), false, 'inactive workspace');
assert.equal(sideOverlap('right', -70, 650, { workspace: { id: 3 }, pinned: true }), true, 'pinned across workspaces');
assert.equal(sideOverlap('right', -70, 650, { mapped: false }), false);
assert.equal(sideOverlap('right', -70, 650, { hidden: true }), false);

const geometry = (edge, center, length, depth, gap, crossSize) =>
    ({ ...ctx.edgeRect(edge, center, length, depth, gap, crossSize) });
assert.deepEqual(geometry('bottom', 480, 560, 66, 10, 170), { x: 200, y: 94, width: 560, height: 66 });
assert.deepEqual(geometry('left', 400, 560, 66, 10, 400), { x: 10, y: 120, width: 66, height: 560 });
assert.deepEqual(geometry('right', 400, 560, 66, 10, 400), { x: 324, y: 120, width: 66, height: 560 });
assert.deepEqual(geometry('right', 400, 560, 4, 0, 400), { x: 396, y: 120, width: 4, height: 560 }, 'right reveal strip');
const sideLength = ctx.maxSideLength(800, 61, 24);
assert.equal(sideLength, 654);
assert.equal(geometry('left', 400, sideLength, 66, 10, 400).y, 73, 'tall dock clears the enlarged top bar');
assert.equal(ctx.maxSideLength(110, 61, 24), 0);
for (const edge of ['left', 'right']) {
    const normal = geometry(edge, 26, 46, 46, 3, 46);
    const magnified = geometry(edge, 26, 67, 67, 12, 46);
    assert.ok(Math.abs(normal.y + normal.height / 2 - (magnified.y + magnified.height / 2)) <= 0.5);
    assert.ok(Number.isInteger(magnified.y) && Number.isInteger(normal.y));
    assert.ok(edge === 'left' ? magnified.x + magnified.width > normal.x + normal.width : magnified.x < normal.x);
}
assert.equal(ctx.mainAxis(true, 30, 250), 250);
assert.equal(ctx.crossAxis(true, 30, 250), 30);
assert.equal(ctx.mainAxis(false, 30, 250), 30);
assert.equal(ctx.crossAxis(false, 30, 250), 250);
assert.equal(ctx.scrollOffset(800, 1000, 500), 500);
assert.equal(ctx.scrollOffset(-20, 1000, 500), 0);
const drop = y => ({ ...ctx.pinnedDropSlot(ctx.mainAxis(true, 20, y), [
    { start: 0, length: 52, target: 'first' }, { start: 54, length: 52, target: 'second' },
]) });
assert.deepEqual(drop(9), { target: 'first', after: false, main: 0 });
assert.deepEqual(drop(75), { target: 'second', after: false, main: 54 });
assert.deepEqual(drop(94), { target: 'second', after: true, main: 106 });

assert.equal(ctx.telemetryMode(4096, 'auto'), 'quiet');
assert.equal(ctx.telemetryMode(1920, 'quiet'), 'quiet');
assert.equal(ctx.telemetryMode(1920, 'auto'), 'compact');
assert.equal(ctx.telemetryMode(1920, 'full'), 'full');
assert.equal(ctx.telemetryMode(4096, 'compact'), 'compact');

const metrics = ctx.dockSlotMetrics(3, 1, true, 52, 2, 14, 52);
const left0 = ctx.slotCenter('left', 0, metrics);
const left1 = ctx.slotCenter('left', 1, metrics);
const pin0 = ctx.slotCenter('pinned', 0, metrics);
const pin1 = ctx.slotCenter('pinned', 1, metrics);
const pin2 = ctx.slotCenter('pinned', 2, metrics);
const extra0 = ctx.slotCenter('extra', 0, metrics);
const shelf = ctx.slotCenter('shelf', 0, metrics);
const overview = ctx.slotCenter('overview', 0, metrics);
assert.ok(left0 < left1 && left1 < pin0 && pin0 < pin1 && pin1 < pin2 && pin2 < extra0 && extra0 < shelf && shelf < overview);
assert.equal(overview + 26, metrics.totalLength);
const asym = ctx.dockSlotMetrics(1, 0, true, 52, 2, 14, 40);
assert.equal(ctx.slotCenter('shelf', 0, asym), asym.shelfStart + 20, 'shelf center uses shelfLength, not baseCellLength');

const zeroPin = ctx.dockSlotMetrics(0, 1, false, 52, 2, 14, 50);
const zeroLeft1 = ctx.slotCenter('left', 1, zeroPin);
const zeroExtra0 = ctx.slotCenter('extra', 0, zeroPin);
const zeroOverview = ctx.slotCenter('overview', 0, zeroPin);
assert.equal(zeroExtra0 - (zeroLeft1 + 26), 2 + 14 + 2 + 14 + 2 + 26);
assert.equal(zeroOverview + 26, zeroPin.totalLength);

assert.equal(ctx.pointerToBase(1000, 1000, 800, 1800, 0), 400);
assert.equal(ctx.pointerToBase(1000, 1000, 2400, 1800, 300), 1200, 'overflowing dock centers viewport strip, not full contentWidth');
const sideSlot = ctx.settledSlot(400, 300, 60, 'pinned', 1, metrics);
assert.equal(ctx.pointerToBase(sideSlot, 400, metrics.totalLength, 300, 60), pin1,
    'a side slot and the wheel-scrolled pointer use the same vertical coordinate system');

const fsClients = [
    { monitor: 0, workspace: { id: 1 }, mapped: true, fullscreen: 2 },
    { monitor: 1, workspace: { id: 2 }, mapped: true, fullscreen: 1 },
];
assert.equal(ctx.isMonitorFullscreen(fsClients, monitors, 'DP-3'), true);
assert.equal(ctx.isMonitorFullscreen(fsClients, monitors, 'eDP-1'), false, 'maximized on eDP-1 is not fullscreen and DP-3 fullscreen does not hide eDP-1 dock');
const specialMonitors = [
    { id: 0, name: 'DP-3', x: 0, y: 0, width: 5120, height: 2160, scale: 1.25, transform: 0, activeWorkspace: { id: 1 }, specialWorkspace: { id: -98 } },
];
const specialFsClients = [{ monitor: 0, workspace: { id: -98 }, mapped: true, fullscreen: 2 }];
assert.equal(ctx.isMonitorFullscreen(specialFsClients, specialMonitors, 'DP-3'), true, 'fullscreen on open special workspace hides dock');

const float = { monitor: 1, workspace: { id: 2 }, mapped: true, floating: true, at: [4200, 100], size: [400, 400] };
const smartClients = [fsClients[0], float];
assert.equal(ctx.geometryPollScreen(smartClients, monitors, monitors, 'edge'), 'eDP-1');
assert.equal(ctx.isCoveredByWindow(smartClients, monitors, 'eDP-1', 66, 10), false);
assert.equal(ctx.isCoveredByWindow([fsClients[0], { ...float, at: [4200, 800] }], monitors, 'eDP-1', 66, 10), true);
assert.equal(ctx.isCoveredByWindow([fsClients[0], { ...float, at: [4200, 12] }], monitors, 'eDP-1', 66, 10, 'top'), true, 'top-edge dock dodges top-anchored window');
assert.equal(ctx.isCoveredByWindow([fsClients[0], { ...float, at: [4200, 300] }], monitors, 'eDP-1', 66, 10, 'top'), false, 'top-edge dock ignores mid-screen window');
assert.deepEqual({ ...ctx.catcherInputRect('top', 960, 750, 40, 960, { x: 200, width: 560, height: 110 }) },
    { x: 200, y: 0, width: 560, height: 70 }, 'top catcher leaves top dock input untouched');
assert.equal(ctx.geometryPollScreen(smartClients, monitors, monitors, 'eDP-1'), '', 'not on the excluded output');
for (const asleep of [{ disabled: true }, { dpmsStatus: false }, { dpmsStatus: 0 }]) {
    assert.equal(ctx.geometryPollScreen(smartClients, [monitors[0], { ...monitors[1], ...asleep }], monitors, 'edge'), '');
}
assert.equal(ctx.geometryPollScreen([{ ...float, workspace: { id: 3 } }], monitors, monitors, 'edge'), '');
assert.equal(ctx.geometryPollScreen([float, { ...float, monitor: 0, workspace: { id: 1 } }], monitors, monitors, 'edge'), 'DP-3');

const popupSrc = source('BarPopup.qml');
assert.match(popupSrc, /intersection: Intersection\.Subtract\s+Region \{\s+x: catcher\.dockHole\.x; y: catcher\.dockHole\.y\s+width: catcher\.dockHole\.width; height: catcher\.dockHole\.height/);
const dockSrc = source('StationDock.qml');
assert.match(dockSrc, /readonly property Item dockInput: dockShown \? activeInputZone : null/);
assert.match(dockSrc, /mask: Region \{\s+Region \{ item: dockWindow\.dockInput \}/);
const hole = ctx.catcherInputRect('bottom', 960, 750, 40, 960, { x: 200, width: 560, height: 110 });
const dismisses = (x, y) => !(x >= hole.x && x < hole.x + hole.width && y >= hole.y && y < hole.y + hole.height);
assert.equal(dismisses(0, 749), true, 'bottom-left');
assert.equal(dismisses(959, 749), true, 'bottom-right');
assert.equal(dismisses(480, 749), false, 'dock input');
assert.equal(dismisses(480, 639), true, 'above dock input');
assert.equal(ctx.catcherInputRect('right', 960, 750, 40, 400, null).height, 0, 'no hole on a screen without a visible dock');
const input = { y: 100, width: 116, height: 600 };
assert.deepEqual({ ...ctx.catcherInputRect('left', 960, 760, 40, 400, { ...input, x: 0 }) },
    { x: 0, y: 60, width: 116, height: 600 });
assert.deepEqual({ ...ctx.catcherInputRect('right', 960, 760, 40, 400, { ...input, x: 284 }) },
    { x: 844, y: 60, width: 116, height: 600 }, 'right hole is relative to the screen edge, not the dock window');
assert.deepEqual({ ...ctx.catcherInputRect('left', 960, 760, 40, 400, { ...input, x: 0, y: 20 }) },
    { x: 0, y: 0, width: 116, height: 580 }, 'side hole is clipped to the catcher');

assert.equal(ctx.iconRasterSize(64, 1.5), 141);
assert.equal(ctx.iconRasterSize(64, 2), 187);
assert.equal((dockSrc.match(/sourceSize: Qt\.size\(dockWindow\.iconRasterSize, dockWindow\.iconRasterSize\)/g) || []).length, 3);

assert.match(dockSrc, /id: dockStrip[\s\S]*?gap: dockWindow\.edgeGap \+ dockWindow\.capsuleCrossPad - dockWindow\.indicatorOverhang/);
assert.match(dockSrc, /id: dockLine[\s\S]*?dockWindow\.indicatorOverhang, dockStrip\.depth/);
assert.match(dockSrc, /-dockWindow\.indicatorOverhang, dockWindow\.baseIconSize/);
assert.match(dockSrc, /property: dockWindow\.vertical \? "contentY" : "contentX"/);

const actions = [];
const dockFixture = {
    targetTile: tile => { actions.push(['target', tile.appId]); dockFixture.popupApp = tile.appId; },
    windowMenuAnchor: {},
    windowsPopup: {
        pinned: false, opened: true,
        dismiss: () => { actions.push(['dismiss']); dockFixture.windowsPopup.opened = false; },
        reveal: (pin, anchor) => actions.push(['reveal', pin, anchor]),
    },
};
for (const name of ['hoverTile', 'menuTile']) {
    vm.runInNewContext(dockSrc.match(new RegExp(`^    function ${name}\\(tile\\) \\{[\\s\\S]*?^    \\}`, 'm'))[0], dockFixture);
}
dockFixture.hoverTile({ appId: 'vlc', minimized: 1 });
dockFixture.hoverTile({ appId: 'kate', minimized: 0 });
assert.deepEqual(actions, [['target', 'vlc'], ['dismiss']]);
dockFixture.windowsPopup.pinned = true;
dockFixture.hoverTile({ appId: 'kate', minimized: 1 });
assert.equal(actions.length, 2, 'pinned cards ignore neighbor hover');
dockFixture.menuTile({ appId: 'kate', minimized: 0 });
assert.deepEqual(actions.slice(2), [['target', 'kate'], ['reveal', true, dockFixture.windowMenuAnchor]]);
const hoverAnchorBinding = dockSrc.split('id: windowsPopup\n')[1].match(/^\s*anchorItem: (.+)$/m)[1];
const hoverFixture = {
    dockWindow: { popupTile: { width: 68 } },
    windowMenuAnchor: {},
};
assert.equal(vm.runInNewContext(hoverAnchorBinding, hoverFixture), hoverFixture.windowMenuAnchor,
    'timer reveal uses the settled slot while the tile is magnified');
assert.match(dockSrc, /id: windowMenuAnchor[\s\S]*?onXChanged: if \(!dockWindow\.vertical && windowsPopup\.opened\) windowsPopup\.place\(\)/);
assert.equal(ctx.settledSlot(500, 800, 140, 'pinned', 1, metrics), (1000 - metrics.totalLength) / 2 + pin1,
    'temporary magnification overflow cannot shift an otherwise centered menu');
assert.equal(ctx.settledSlot(160, 260, 1000, 'extra', 0, metrics), 30 - (metrics.totalLength - 260) + extra0,
    'overflowing menu uses its settled scroll position');
assert.equal(ctx.sidePopupTop(380, 200, 768, 48, 8), 280);
assert.equal(ctx.sidePopupTop(60, 200, 768, 48, 8), 48, 'side menu clears top bar');
assert.equal(ctx.sidePopupTop(755, 200, 768, 48, 8), 560, 'side menu clears bottom edge');
assert.equal(ctx.cardLeft(900, 260, 960, 8, 110), 590, 'top bar card clears a shown right dock');
assert.equal(ctx.cardLeft(30, 260, 960, 110, 8), 110, 'top bar card clears a shown left dock');
assert.equal(ctx.cardLeft(240, 360, 480, 108, 8), 108, 'centered stack on a narrow screen clears the left dock');
assert.equal(ctx.cardLeft(240, 360, 480, 8, 108), 12, 'centered stack on a narrow screen clears the right dock');
assert.equal(ctx.cardLeft(480, 360, 960, 108, 8), 300, 'centered stack stays centered with room on both sides');

const barSrc = source('OmarchyTopBar.qml');
const px = n => Math.max(1, Math.round(n * 27 / 15));
const normalBar = ctx.topBarGeometry(34, 'floating', n => n);
assert.equal(normalBar.height, 34);
assert.equal(normalBar.clearance, 40);
const largeBar = ctx.topBarGeometry(28, 'floating', px);
assert.equal(largeBar.height, 50, 'the 28 px setting has room for 20 pt glyphs');
assert.equal(largeBar.clearance, 61);
assert.equal(ctx.topBarGeometry(28, 'full', px).clearance, 50);
assert.match(barSrc, /readonly property int popupClearance: barGeometry\.clearance/);
assert.match(barSrc, /implicitHeight: popupClearance\s+exclusiveZone: popupClearance/);
assert.match(barSrc, /id: barLayer\s+anchors\.fill: parent\s+layer\.enabled: (true|GraphicsInfo\.api !== GraphicsInfo\.Software)/);
assert.match(barSrc, /id: barFrame\s+parent: barLayer/);
assert.match(barSrc, /mask: Region \{ item: barFrame \}/);
assert.match(popupSrc, /\? root\.barWindow\.popupClearance/);
const frameHeight = barSrc.match(/id: barFrame[\s\S]*?^        height: (.+)/m)[1];
for (const y of [largeBar.gap, largeBar.gap / 2, 0]) {
    const height = vm.runInNewContext(frameHeight, { topBar: { popupClearance: largeBar.clearance }, y });
    assert.equal(y + height, largeBar.clearance, 'adaptive animation never opens a gap below the frame');
}

const leftBudget = barSrc.match(/readonly property real maxLeftWidth: (.+)/)[1];
const wsWidth = barSrc.match(/id: wsHost[\s\S]*?implicitWidth: (.+)/)[1];
const workspaceStripWidth = centerX => {
    const env = { Shared: { DesktopStyle: { px: n => n } }, centerZone: { x: centerX }, contentWidth: 350 };
    env.leftZone = { maxLeftWidth: vm.runInNewContext(leftBudget, env), width: 120 };
    return vm.runInNewContext(wsWidth, env);
};
assert.equal(workspaceStripWidth(840), 350, 'all workspaces fit when the center leaves enough room');
assert.equal(workspaceStripWidth(260), 144, 'workspace strip scrolls in the compact layout');

const telemetry = barSrc.split('id: telemetryPopup')[1].split('IdleBriefing')[0];
assert.match(telemetry, /Flickable \{[\s\S]+clip: true[\s\S]+ScrollBar\.vertical/);
assert.doesNotMatch(telemetry, /WeatherCard/);
assert.match(barSrc.split('id: compactWeatherPopup')[1], /WeatherCard/);
const scrollHeight = telemetry.match(/implicitHeight: ([\s\S]*?)\n\s+clip:/)[1];
const telemetryHeight = contentHeight => vm.runInNewContext(scrollHeight, {
    contentHeight, Shared: { DesktopStyle: { px } }, topBar: { screen: { height: 800 }, popupClearance: largeBar.clearance },
});
assert.equal(telemetryHeight(320), 320);
assert.ok(largeBar.clearance + px(6) + telemetryHeight(1400) + px(36) <= 800);
assert.ok(telemetryHeight(1400) < 1400, 'long content can be scrolled');

const binding = (name, property, fixture) => vm.runInNewContext(
    source(name).match(new RegExp(`^    readonly property \\w+ ${property}: ([^\\n]+(?:\\n {8}[^\\n]+)*)`, 'm'))[1], fixture);
for (const [value, expected] of [[undefined, 'bottom'], ['side', 'bottom'], ['left', 'left'], ['right', 'right']]) {
    assert.equal(binding('ShellLayout.qml', 'dockPosition', { state: { dockPosition: value } }), expected);
}
const catalog = vm.createContext({});
vm.runInContext(source('SettingsCatalog.js').replace(/^\.pragma library\s*/m, ''), catalog);
assert.deepEqual({ ...catalog.matches('dock position', 'panels')[0] }, { title: 'Dock position', target: 'Position' });
assert.match(source('AppearancePanel.qml'), /"Position": \["panelTab", "layout"\]/);
assert.match(source('DockSettings.qml'), /title: "Position"[\s\S]*?ShellLayout\.change\(\["dock-position", id\]\)/);
const clearances = vm.createContext({ isDock: true, dockPosition: 'bottom', dockClearances: {} });
for (const name of ['setDockClearance', 'dockClearanceFor', 'dockEdgeClearanceFor']) {
    vm.runInContext(source('ShellLayout.qml').match(new RegExp(`^    function ${name}\\([\\s\\S]*?^    \\}`, 'm'))[0], clearances);
}
const oldDock = {}, newDock = {};
clearances.setDockClearance('main', oldDock, 76);
assert.equal(clearances.dockClearanceFor('main'), 76);
clearances.dockPosition = 'left';
assert.equal(clearances.dockClearanceFor('main'), 0, 'position changes invalidate stale bottom clearances');
clearances.setDockClearance('main', newDock, 98, 'left');
clearances.setDockClearance('main', oldDock, 0);
assert.equal(clearances.dockEdgeClearanceFor('main', 'left'), 98, 'old owner cannot remove a new dock');
assert.equal(clearances.dockEdgeClearanceFor('other', 'left'), 0);
assert.equal(clearances.dockEdgeClearanceFor('main', 'right'), 0);
assert.equal(clearances.dockClearanceFor('main'), 0);
clearances.setDockClearance('main', newDock, 0);
assert.equal(clearances.dockEdgeClearanceFor('main', 'left'), 0, 'hidden dock does not inset other surfaces');
const playback = {
    MusicViz: { available: true },
    Dock: ctx, ShellLayout: { isDock: false }, MprisPlaybackState: { Playing: 1 },
    PanelBriefing: { player: { playbackState: 1 }, preferBriefing: true },
    Shared: { PowerState: { screenOn: true }, DesktopStyle: { fullscreen: false }, Screens: { output: () => 'edge' } },
    Quickshell: { screens: monitors }, Hypr: { clients: fsClients, monitors },
};
const wanted = () => binding('Spectrum.qml', 'wanted', playback);
assert.equal(wanted(), true, 'Classic shows the spectrum while a track plays');
playback.Shared.DesktopStyle.fullscreen = true;
assert.equal(wanted(), false, 'Classic still stops the spectrum in fullscreen');
playback.ShellLayout.isDock = true;
assert.equal(binding('PanelBriefing.qml', 'active', { ...playback, player: playback.PanelBriefing.player }), true,
    'AI telemetry can be collected while the panel is visible, so their data is collected while the screen is on');
assert.equal(binding('PanelBriefing.qml', 'active', { ...playback, Shared: { PowerState: { screenOn: false } } }), false);
assert.equal(wanted(), true, 'the second Omarchy monitor still shows the playing track');
playback.Hypr.clients = [fsClients[0], { ...fsClients[1], fullscreen: 2 }];
assert.equal(wanted(), false, 'no visible Omarchy media in fullscreen on both outputs');
playback.Hypr.clients = [];
playback.PanelBriefing.player.playbackState = 2;
assert.equal(wanted(), false, 'paused player never starts cava');
for (const file of ['PanelBriefing.qml', 'BarMedia.qml', 'Spectrum.qml'])
    assert.doesNotMatch(source(file), /preferBriefing|toggleView/, file + ': the pager is gone');
assert.doesNotMatch(source('OmarchyTopBar.qml'), /PanelBriefing\.toggleView/);

{
    const cluster = source('BarCluster.qml');
    assert.match(cluster, /layoutDirection: cluster\.quiet \? Qt\.RightToLeft : Qt\.LeftToRight/);
    assert.match(cluster, /readonly property bool expanded: !quiet \|\| open/);
    assert.match(cluster, /HoverHandler \{ id: groupHover; enabled: cluster\.quiet; blocking: false \}/);
    const metrics = source('BarMetrics.qml');
    const firstChip = (text, clusterId) => text.split('id: ' + clusterId)[1].match(/\n\s+id: (\w+)/)[1];
    assert.equal(firstChip(metrics, 'resourceCluster'), 'loadSeg');
    assert.equal(firstChip(source('WeatherChips.qml'), 'nowCluster'), 'weatherSeg');
    assert.match(metrics, /visible: resourceCluster\.expanded \|\| bar\.cpuHot/);
    assert.match(source('BarSystem.qml'), /visible: root\.showUpdates && \(!root\.quiet \|\| root\.expanded \|\| attention\)/);
    const bar = source('OmarchyTopBar.qml');
    const quiet = bar.split('active: topBar.telemetry === "quiet"')[1].split('active: topBar.telemetry === "full"')[0];
    assert.match(quiet, /BarSystem \{ barWindow: topBar; quiet: true; expanded: careCluster\.expanded \}/);
    assert.match(quiet, /BarMetrics \{[^}]*quiet: true/);
    assert.match(bar, /active: topBar\.telemetry !== "quiet"[\s\S]{0,160}sourceComponent: BarSystem/);
}

const button = { ShellLayout: { isDock: true, buttonColor: () => 'classic-tone' }, accentable: true, accentGroup: 'status', tint: 'palette-tint' };
assert.equal(binding('Seg.qml', 'buttonTint', button), 'palette-tint');
button.ShellLayout.isDock = false;
assert.equal(binding('Seg.qml', 'buttonTint', button), 'classic-tone');
assert.match(source('BarApplet.qml'), /id: trayIcon[\s\S]*?implicitHeight: root\.slotHeight/);

console.log('Dock regressions passed');
