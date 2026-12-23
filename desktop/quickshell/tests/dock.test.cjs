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

const leftBudget = barSrc.match(/readonly property real maxLeftWidth: ([^\n]+(?:\n {16}[^\n]+)*)/)[1];
const wsWidth = barSrc.match(/id: wsHost[\s\S]*?implicitWidth: (.+)/)[1];
const workspaceStripWidth = (centerX, hasCenterContent = true) => {
    const env = {
        Shared: { DesktopStyle: { px: n => n } },
        topBar: { hasCenterContent },
        centerZone: { x: centerX, width: 140 },
        barFrame: { width: 1000 },
        rightZone: { maxRightWidth: 680 },
        contentWidth: 350,
    };
    env.leftZone = { maxLeftWidth: vm.runInNewContext(leftBudget, env), width: 120 };
    return vm.runInNewContext(wsWidth, env);
};
assert.equal(workspaceStripWidth(840), 350, 'all workspaces fit when the center leaves enough room');
assert.equal(workspaceStripWidth(260), 144, 'workspace strip scrolls in the compact layout');
assert.equal(workspaceStripWidth(0, false), 180, 'without a centered item the right zone reserves its width');

assert.match(barSrc, /WidgetStrip \{\s+id: strip\s+bar: topBar\s+style: "omarchy"/);
const budgetExpr = barSrc.match(/id: strip[\s\S]*?budget: (.+)/)[1];
const stripBudget = (fits, usable) => vm.runInNewContext(budgetExpr, {
    rightZone: { fits, usable, gutter: 8 }, telemetryRow: { implicitWidth: 400 },
});
assert.equal(stripBudget(true, 980), 572, 'inline metrics reserve room for their width and gutter');
assert.equal(stripBudget(false, 370), 370, 'fallback widgets recover the full width');
assert.equal(stripBudget(true, 40), 0, 'transient layout changes never produce a negative budget');
const stripSource = source('WidgetStrip.qml');
const drawerList = stripSource.split('id: list')[1].split('id: choices')[0];
assert.match(drawerList, /clip: true\s+ScrollBar\.vertical: ScrollBar/);
const listHeight = drawerList.match(/implicitHeight: ([\s\S]+?)\s+contentWidth:/)[1];
const drawerHeight = contentHeight => vm.runInNewContext(listHeight, {
    contentHeight, Shared: { DesktopStyle: { px, controlHeight: px(32) } },
    drawer: { viewTop: largeBar.clearance, viewBottom: 800 },
});
assert.equal(drawerHeight(210), 210);
assert.ok(drawerHeight(1400) + largeBar.clearance + px(116) <= 800, 'the overflow list can scroll on a compact display');

const binding = (name, property, fixture) => vm.runInNewContext(
    source(name).match(new RegExp(`^    readonly property \\w+ ${property}: ([^\\n]+(?:\\n {8}[^\\n]+)*)`, 'm'))[1], fixture);
for (const [value, expected] of [[undefined, 'bottom'], ['side', 'bottom'], ['left', 'left'], ['right', 'right']]) {
    assert.equal(binding('ShellLayout.qml', 'dockPosition', { isLagoon: false, state: { dockPosition: value } }), expected);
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
    assert.match(source('BarUpdates.qml'), /tint: updates\.effectiveLevel === "due" \? Colors\.statusUrgent : "transparent"/);
    const updatesChip = source('BarUpdates.qml');
    assert.match(updatesChip, /readonly property var updates: Shared\.UpdatesData/);
    assert.match(updatesChip, /badge: warning \? Colors\.statusWarning/);
    const warning = updatesChip.match(/readonly property bool warning: (.+)/)[1];
    const warned = (level, unreachable = []) => vm.runInNewContext(warning, { level, updates: { unreachable } });
    assert.equal(warned("error"), true);
    assert.equal(warned("unverified"), true);
    assert.equal(warned("current", ["offline"]), true);
    assert.equal(warned("current"), false);
    const pinned = source('HubPinnedChips.qml');
    assert.match(pinned, /active: root\.selected\("care"\)[\s\S]*?sourceComponent: BarSystem/);
    assert.match(pinned, /active: root\.selected\("updates"\)[\s\S]*?sourceComponent: BarUpdates/);
    const bar = source('OmarchyTopBar.qml');
    const quiet = bar.split('active: topBar.telemetry === "quiet"')[1].split('active: topBar.telemetry === "full"')[0];
    assert.match(quiet, /BarMetrics \{[^}]*quiet: true/);
    assert.match(bar, /WidgetStrip \{[\s\S]*?preset: topBar\.telemetry/);
}

const button = { ShellLayout: { isDock: true, buttonColor: () => 'classic-tone' }, accentable: true, accentGroup: 'status', tint: 'palette-tint' };
assert.equal(binding('Seg.qml', 'buttonTint', button), 'palette-tint');
button.ShellLayout.isDock = false;
assert.equal(binding('Seg.qml', 'buttonTint', button), 'classic-tone');
assert.match(source('BarApplet.qml'), /id: trayIcon[\s\S]*?implicitHeight: root\.slotHeight/);

// Configurable dock grouping (grouped default, terminals-only split, per-window split),
// multi-agent disambiguation, pin semantics, badge deduplication, reorder spans, overflow & menus.
assert.equal(ctx.normalizeGrouping(undefined), 'grouped');
assert.equal(ctx.normalizeGrouping('invalid'), 'grouped');
assert.equal(ctx.normalizeGrouping('terminals'), 'terminals');
assert.equal(ctx.normalizeGrouping('window'), 'window');

const splitApps = {
    'google-chrome': { name: 'Google Chrome', startupClass: 'google-chrome' },
    'kitty': { name: 'Kitty', startupClass: 'kitty' },
    'org.kde.kate': { name: 'Kate', startupClass: 'org.kde.kate' },
    'slack': { name: 'Slack', startupClass: 'Slack' },
    'cli-tool': { name: 'CLI Tool', startupClass: 'cli-tool', runInTerminal: true },
};
assert.equal(ctx.isTerminalApp('kitty', null, splitApps), true);
assert.equal(ctx.isTerminalApp('class:oninix-spirit', { class: 'oninix-spirit' }, splitApps), true);
assert.equal(ctx.isTerminalApp('cli-tool', null, splitApps), true);
assert.equal(ctx.isTerminalApp('google-chrome', null, splitApps), false);

const splitClients = [
    { address: '0x10', class: 'google-chrome', title: 'Docs - Google Chrome', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 3 },
    { address: '0x11', class: 'google-chrome', title: 'Mail - Google Chrome', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 0 },
    { address: '0x20', class: 'kitty', title: 'zsh', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 4 },
    { address: '0x21', class: 'kitty', title: 'agent: claude · workspace', mapped: true, workspace: { id: 2, name: '2' }, focusHistoryID: 1 },
    { address: '0x22', class: 'kitty', title: 'agent: codex · build', mapped: true, workspace: { id: -99, name: 'special:minimized' }, focusHistoryID: 6 },
    { address: '0x30', class: 'oninix-spirit', title: 'agent: claude · review', mapped: true, workspace: { id: 2, name: '2' }, focusHistoryID: 2 },
    { address: '0x31', class: 'oninix-spirit', title: 'agent: agy · audit', mapped: true, workspace: { id: 2, name: '2' }, focusHistoryID: 5 },
    { address: '0x32', class: 'oninix-spirit', title: 'Machine spirit · Doctor', mapped: true, workspace: { id: 3, name: '3' }, focusHistoryID: 7 },
    { address: '0x40', class: 'org.kde.kate', title: 'notes.md - Kate', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 8 },
    { address: '0x41', class: 'org.kde.kate', title: 'todo.md - Kate', mapped: true, workspace: { id: -99, name: 'special:minimized' }, focusHistoryID: 9 },
];

const ord1 = ctx.updateWindowOrder({}, 0, splitClients);
const refocusedSplit = splitClients.map(c => Object.assign({}, c, { focusHistoryID: c.address === '0x22' ? 0 : c.focusHistoryID + 10 })).reverse();
const ord2 = ctx.updateWindowOrder(ord1.order, ord1.sequence, refocusedSplit);
assert.deepEqual({ ...ord2.order }, { ...ord1.order }, 'refocusing does not change stable window order');
const ord3 = ctx.updateWindowOrder(ord2.order, ord2.sequence, splitClients.concat([
    { address: '0x05', class: 'kitty', title: 'htop', mapped: true, workspace: { id: 1, name: '1' }, focusHistoryID: 0 },
]));
assert.ok(ord3.order['0x05'] > ord2.sequence, 'newly opened window appends after existing windows');

const grouped = ctx.dockSlots(splitClients, ['google-chrome', 'kitty', 'slack'], splitApps, { '0x41': 1 }, true, 'grouped', ord1.order);
assert.deepEqual(Array.from(grouped.pinned, s => s.key), ['pin:google-chrome', 'pin:kitty', 'pin:slack']);
assert.deepEqual(Array.from(grouped.extra, s => s.key), ['app:class:oninix-spirit', 'app:org.kde.kate']);
assert.ok(grouped.pinned.every(s => s.kind === 'app' && s.tag === '' && s.showBadge));

const terms = ctx.dockSlots(splitClients, ['google-chrome', 'kitty', 'slack'], splitApps, { '0x41': 1 }, true, 'terminals', ord1.order);
assert.deepEqual(Array.from(terms.pinned, s => s.key), ['pin:google-chrome', 'win:0x20', 'win:0x21', 'win:0x22', 'pin:slack']);
assert.deepEqual(Array.from(terms.pinned, s => s.tag), ['', '', 'CL1', 'CX', '']);
assert.equal(terms.pinned[1].showBadge, true);
assert.equal(terms.pinned[2].showBadge, false);
assert.equal(terms.pinned[3].minimized, true);
assert.deepEqual(Array.from(terms.extra, s => s.key), ['win:0x30', 'win:0x31', 'win:0x32', 'app:org.kde.kate']);
assert.deepEqual(Array.from(terms.extra, s => s.tag), ['CL2', 'AG', 'MS', '']);
assert.equal(terms.extra[0].agentGlyph, '\u{EC82}');
assert.equal(terms.extra[1].agentGlyph, '\u{F0674}');
assert.equal(terms.extra[2].agentGlyph, '');

const perWin = ctx.dockSlots(splitClients, ['google-chrome', 'kitty', 'slack'], splitApps, { '0x41': 1 }, true, 'window', ord1.order);
assert.deepEqual(Array.from(perWin.pinned, s => s.key), ['win:0x10', 'win:0x11', 'win:0x20', 'win:0x21', 'win:0x22', 'pin:slack']);
assert.deepEqual(Array.from(perWin.pinned, s => s.tag), ['1', '2', '', 'CL1', 'CX', '']);
assert.deepEqual(Array.from(perWin.extra, s => s.key), ['win:0x30', 'win:0x31', 'win:0x32', 'win:0x40', 'win:0x41']);
assert.deepEqual(Array.from(perWin.extra, s => s.tag), ['CL2', 'AG', 'MS', '1', '2']);

const hiddenRun = ctx.dockSlots(splitClients, ['google-chrome', 'kitty', 'slack'], splitApps, { '0x41': 1 }, false, 'window', ord1.order);
assert.deepEqual(Array.from(hiddenRun.pinned, s => s.key), ['win:0x10', 'win:0x11', 'win:0x20', 'win:0x21', 'win:0x22', 'pin:slack']);
assert.deepEqual(Array.from(hiddenRun.extra, s => s.key), ['win:0x41']);
assert.equal(hiddenRun.extra[0].tag, '');

assert.equal(ctx.windowLabel('Agent Terminal', 'agent: claude · workspace', { key: 'claude', name: 'Claude' }, false), 'Claude · workspace');
assert.equal(ctx.windowLabel('Agent Terminal', 'Machine spirit · Doctor', { key: 'spirit', name: 'Machine Spirit' }, false), 'Machine Spirit · Doctor');
assert.equal(ctx.windowLabel('Kitty', 'nvim DockLogic.js - Kitty', null, true), 'Kitty · nvim DockLogic.js · minimized');

const mergedSpans = ctx.groupPinnedSlots([
    { target: 'google-chrome', start: 0, length: 52 },
    { target: 'kitty', start: 54, length: 52 },
    { target: 'kitty', start: 108, length: 52 },
    { target: 'slack', start: 162, length: 52 },
]);
assert.equal(mergedSpans.length, 3);
assert.deepEqual({ ...mergedSpans[1] }, { target: 'kitty', start: 54, length: 106 });
assert.deepEqual({ ...ctx.pinnedDropSlot(80, mergedSpans) }, { target: 'kitty', after: false, main: 54 });
assert.deepEqual({ ...ctx.pinnedDropSlot(130, mergedSpans) }, { target: 'slack', after: false, main: 162 });
assert.deepEqual({ ...ctx.pinnedDropSlot(200, mergedSpans) }, { target: 'slack', after: true, main: 214 });

assert.equal(ctx.scrollIntoView(100, 120, 52, 400, 1000), 100);
assert.equal(ctx.scrollIntoView(100, 600, 52, 400, 1000), 252);
assert.equal(ctx.scrollIntoView(300, 80, 52, 400, 1000), 80);

const winActions = [];
const winDockFixture = {
    popupApp: '',
    popupAddress: '',
    targetTile: tile => {
        winActions.push(['target', tile.appId, tile.address || '']);
        winDockFixture.popupApp = tile.appId;
        winDockFixture.popupAddress = tile.isWindow ? (tile.address || '') : '';
    },
    windowMenuAnchor: {},
    windowsPopup: {
        pinned: false, opened: true,
        dismiss: () => { winActions.push(['dismiss']); winDockFixture.windowsPopup.opened = false; winDockFixture.windowsPopup.pinned = false; },
        reveal: (pin, anchor) => { winActions.push(['reveal', pin, anchor]); winDockFixture.windowsPopup.opened = true; winDockFixture.windowsPopup.pinned = pin; },
    },
};
for (const name of ['hoverTile', 'menuTile']) {
    vm.runInNewContext(dockSrc.match(new RegExp(`^    function ${name}\\(tile\\) \\{[\\s\\S]*?^    \\}`, 'm'))[0], winDockFixture);
}
winDockFixture.hoverTile({ appId: 'kitty', isWindow: true, address: '0x22', minimized: 1 });
assert.deepEqual(winActions, [['dismiss']]);
winDockFixture.menuTile({ appId: 'kitty', isWindow: true, address: '0x21', minimized: 0 });
winDockFixture.menuTile({ appId: 'kitty', isWindow: true, address: '0x22', minimized: 1 });
winDockFixture.menuTile({ appId: 'kitty', isWindow: true, address: '0x22', minimized: 1 });
assert.deepEqual(winActions.slice(1), [
    ['target', 'kitty', '0x21'], ['reveal', true, winDockFixture.windowMenuAnchor],
    ['target', 'kitty', '0x22'], ['reveal', true, winDockFixture.windowMenuAnchor],
    ['dismiss'],
]);

for (const [isLagoon, stateVal, lagoonVal, expected] of [
    [false, undefined, 'window', 'grouped'],
    [false, 'terminals', 'grouped', 'terminals'],
    [false, 'window', 'grouped', 'window'],
    [false, 'bogus', 'grouped', 'grouped'],
    [true, 'grouped', 'terminals', 'terminals'],
    [true, 'grouped', 'window', 'window'],
]) {
    assert.equal(binding('ShellLayout.qml', 'dockGrouping', {
        isLagoon, state: { dockGrouping: stateVal }, lagoon: { dockGrouping: lagoonVal },
    }), expected);
}
assert.match(source('DockSettings.qml'), /title: "Window grouping"[\s\S]*?ShellLayout\.change\(\["dock-grouping", id\]\)/);
assert.equal(catalog.matches('window grouping', 'panels')[0].target, 'Window grouping');
assert.match(source('AppearancePanel.qml'), /"Window grouping": \["panelTab", "layout"\]/);
assert.match(dockSrc, /else if \(tile\.isWindow && tile\.window\) Minimized\.show\(tile\.window\)/);
assert.match(dockSrc, /if \(isWindow\) return a\.address === address/);
assert.match(dockSrc, /Minimized\.urgent\[address\]/);
assert.match(dockSrc, /DockScrollButton \{ forward: false \}/);

console.log('Dock regressions passed');

assert.equal(ctx.dockCapsuleRadius(null, 18, 51), 18, 'unset dock radius follows UI metrics radiusPanelSurface');
assert.equal(ctx.dockCapsuleRadius(undefined, 22, 51), 22);
assert.equal(ctx.dockCapsuleRadius(22, 22, 51), ctx.dockCapsuleRadius(null, 22, 51), 'committing default 22 never jumps');
assert.equal(ctx.dockCapsuleRadius(6, 22, 51), 6);
assert.equal(ctx.dockCapsuleRadius(24, 22, 40), 20, 'clamps to half capsule depth');
assert.equal(ctx.dockCapsuleRadius(0, 22, 51), 0, 'zero yields square dock');
assert.equal(ctx.dockCapsuleRadius(12, 0, 51), 0, 'Panel corners = Square overrides dock radius');
assert.equal(ctx.dockCapsuleRadius(12, 22, 0), 0);
assert.equal(ctx.dockTileRadius(36, 22, 22), 10, 'default dock keeps 0.27 tile proportion');
assert.equal(ctx.dockTileRadius(46, 22, 22), 12);
assert.equal(ctx.dockTileRadius(64, 22, 22), 17, 'large dock icons preserve full 0.27 proportion');
assert.equal(ctx.dockTileRadius(93, 22, 22), 25, 'magnified dock icons are not clipped at default radius');
assert.equal(ctx.dockTileRadius(64, 24, 22), 17, 'above-default radius does not exceed 0.27');
assert.equal(ctx.dockTileRadius(36, 6, 22), 3, 'smaller dock radius tightens inner icon tiles');
assert.equal(ctx.dockTileRadius(36, 4, 22), 2);
assert.equal(ctx.dockTileRadius(36, 0, 22), 0, 'explicit dockRadius=0 under Soft squares inner icon tiles');
assert.equal(ctx.dockTileRadius(36, 0, 0), 10, 'Panel corners = Square preserves app icon tile shapes');
assert.equal(ctx.dockTileRadius(0, 10, 22), 0);
assert.equal(ctx.topBarRadius(null, 30, n => n), 14, 'unset top bar matches previous 14 px default');
assert.equal(ctx.topBarRadius(14, 30, n => n), ctx.topBarRadius(null, 30, n => n), 'committing default 14 never jumps');
assert.equal(ctx.topBarRadius(24, 30, n => n), 15, 'top bar clamps to half bar height');
assert.equal(ctx.topBarRadius(6, 30, n => n), 6);
assert.equal(ctx.topBarRadius(0, 30, n => n), 0);
assert.equal(ctx.topBarItemRadius(null, 16, 36), 16, 'unset top bar preserves custom UI metrics tokens > 10');
assert.equal(ctx.topBarItemRadius(14, 16, 36), 16, 'committing default 14 preserves custom UI metrics tokens without jumping');
assert.equal(ctx.topBarItemRadius(14, 10, 22), 10, 'default top bar keeps workspace pill radius');
assert.equal(ctx.topBarItemRadius(6, 10, 22), 4, 'tighter top bar softens workspace pills');
assert.equal(ctx.topBarItemRadius(4, 6, 22), 2, 'tighter top bar softens Seg chips too');
assert.equal(ctx.topBarItemRadius(0, 10, 22), 0, 'square top bar squares workspace pills');
assert.equal(ctx.topBarItemRadius(10, 0, 22), 0, 'Panel corners = Square zeroes top bar items');
assert.equal(ctx.topBarItemRadius(10, 10, -4), 0, 'negative unlaid-out height never returns negative radius');

// A laptop can drive built-in and external outputs at the same time.
const compact = source('OmarchyTopBar.qml').match(/property bool laptopMode: ([\s\S]*?)\n    readonly/)[1];
for (const [screenName, screenWidth, panelMode, expected] of [
    ['eDP-1', 3200, 'auto', true], ['DP-2', 3440, 'auto', false], ['HDMI-A-1', 2199, 'auto', true],
    ['DP-2', 2200, 'auto', false], ['eDP-1', 1600, 'desktop', false], ['DP-2', 3440, 'laptop', true],
]) {
    assert.equal(vm.runInNewContext(compact, {screenName, screenWidth, ShellLayout:{panelMode}, Sys:{laptop:true}}), expected);
}
