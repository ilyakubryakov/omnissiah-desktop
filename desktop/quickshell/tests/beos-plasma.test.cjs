const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const repoRoot = path.resolve(__dirname, '../..');
const barDir = path.join(__dirname, '../bar');
const readBar = name => fs.readFileSync(path.join(barDir, name), 'utf8');
const loadLib = name => {
    const ctx = vm.createContext({});
    vm.runInContext(readBar(name).replace(/^\.pragma library\s*/m, ''), ctx);
    return ctx;
};
const plain = v => JSON.parse(JSON.stringify(v));

const beos = loadLib('BeosLogic.js');

assert.equal(beos.REPLICANT_CATALOG.length, 8);
assert.deepEqual(
    plain(beos.REPLICANT_CATALOG).map(r => r.id),
    ['workspaces', 'pulse', 'ai', 'media', 'meeting', 'care', 'weather', 'shelf']
);
for (const entry of plain(beos.REPLICANT_CATALOG)) {
    assert.ok(typeof entry.id === 'string' && entry.id.length > 0);
    assert.ok(typeof entry.title === 'string' && entry.title.length > 0);
    assert.ok(typeof entry.subtitle === 'string' && entry.subtitle.length > 0);
}

assert.equal(beos.hasReplicant(['workspaces', 'pulse'], 'pulse'), true);
assert.equal(beos.hasReplicant(['workspaces', 'pulse'], 'weather'), false);
for (const bad of [null, undefined, 'pulse', 42, {}]) {
    assert.equal(beos.hasReplicant(bad, 'pulse'), false);
}

assert.equal(beos.isVertical('left'), true);
assert.equal(beos.isVertical('right'), true);
assert.equal(beos.isVertical('top'), false);
assert.equal(beos.isVertical('bottom'), false);
assert.equal(beos.isVertical(''), false);

const px2 = n => n * 2;
assert.deepEqual(plain(beos.deskbarGeometry('mini', 'right', 212, 'auto', 1440, px2)), {
    vertical: true, mini: true, width: 524, height: 72, clearance: 524,
});
assert.deepEqual(plain(beos.deskbarGeometry('mini', 'top', 212, 'auto', 1440, px2)), {
    vertical: false, mini: true, width: 524, height: 72, clearance: 72,
});
for (const edge of ['left', 'right']) {
    const geom = beos.deskbarGeometry('mini', edge, 212, 'auto', 1440, px2);
    assert.equal(beos.popupEdge('mini', edge), 'top', `mini on ${edge} opens popups below the corner bar`);
    assert.equal(beos.popupClearance('mini', geom), 72, `mini on ${edge} clears only the 36px bar`);
    assert.deepEqual(plain(beos.revealRect('mini', edge, geom, 524, 1440, 8)), { x: 0, y: 0, width: 524, height: 8 },
        `mini on ${edge} reveals from the top corner strip, not the full side`);
    const expanded = beos.deskbarGeometry('expanded', edge, 212, 'full', 1440);
    assert.equal(beos.popupEdge('expanded', edge), edge);
    assert.equal(beos.popupClearance('expanded', expanded), 212);
    assert.deepEqual(plain(beos.revealRect('expanded', edge, expanded, 212, 1440, 4)),
        { x: edge === 'right' ? 208 : 0, y: 0, width: 4, height: 1440 });
}
{
    const geom = beos.deskbarGeometry('mini', 'bottom', 212, 'auto', 1440, px2);
    assert.equal(beos.popupEdge('mini', 'bottom'), 'bottom');
    assert.equal(beos.popupClearance('mini', geom), 72);
    assert.deepEqual(plain(beos.revealRect('mini', 'bottom', geom, 2560, 72, 8)), { x: 0, y: 64, width: 524, height: 8 });
    const top = beos.deskbarGeometry('expanded', 'top', 212, 'auto', 1440);
    assert.deepEqual(plain(beos.revealRect('expanded', 'top', top, 2560, 38, 4)), { x: 0, y: 0, width: 2560, height: 4 });
}
for (const edge of ['top', 'bottom']) {
    assert.deepEqual(plain(beos.deskbarGeometry('expanded', edge, 240, 'full', 1440)), {
        vertical: false, mini: false, width: 0, height: 38, clearance: 38,
    });
}
assert.deepEqual(plain(beos.deskbarGeometry('expanded', 'left', 100, 'auto', 1440)), {
    vertical: true, mini: false, width: 168, height: 0, clearance: 168,
});
assert.deepEqual(plain(beos.deskbarGeometry('expanded', 'right', 400, 'full', 1440)), {
    vertical: true, mini: false, width: 280, height: 1440, clearance: 280,
});
assert.deepEqual(plain(beos.deskbarGeometry('expanded', 'right', undefined, 'full', 1440, px2)), {
    vertical: true, mini: false, width: 424, height: 1440, clearance: 424,
});
assert.equal(beos.deskbarGeometry('expanded', 'right', NaN, 'auto', 1080).width, 212);

assert.deepEqual(plain(beos.buildRunningApps(null, {}, '', 'launch', {}, false)), []);
const appsMap = {
    'google-chrome': { name: 'Google Chrome', startupClass: 'google-chrome', categories: ['Network', 'WebBrowser'] },
    'kitty': { name: 'Kitty', startupClass: 'kitty', categories: ['System', 'TerminalEmulator'] },
    'vlc': { name: 'VLC', startupClass: 'vlc', categories: ['AudioVideo'] },
};
const beosClients = [
    { address: '0x1', class: 'kitty', mapped: true, workspace: { id: 1, name: '1' } },
    { address: '0x2', class: 'google-chrome', mapped: true, workspace: { id: 2, name: '2' } },
    { address: '0x3', class: 'google-chrome', mapped: true, workspace: { id: -99, name: 'special:minimized' } },
    { address: '0x4', class: 'vlc', mapped: true, workspace: { id: -99, name: 'special:minimized' } },
    { address: '0x5', class: 'custom-bin', mapped: true, workspace: { id: 3, name: '3' } },
    { address: '0x6', class: 'custom-bin', mapped: true, workspace: { id: 4, name: '4' } },
    { address: '0x7', class: 'kitty', mapped: false, workspace: { id: 1, name: '1' } },
    { address: '', class: 'kitty', mapped: true, workspace: { id: 1, name: '1' } },
    { address: '0x8', class: 'kitty', mapped: true, workspace: { id: -98, name: 'special:scratch' } },
];

const teamsLaunch = plain(beos.buildRunningApps(beosClients, appsMap, '0x3', 'launch', { 'app:kitty': true, 'class:custom-bin': false }, true));
assert.deepEqual(teamsLaunch.map(t => t.key), ['app:kitty', 'app:google-chrome', 'app:vlc', 'class:custom-bin']);
assert.equal(teamsLaunch[0].count, 1);
assert.equal(teamsLaunch[0].expanded, true, 'explicit expandedMap=true overrides count===1');
assert.equal(teamsLaunch[0].active, false);
assert.equal(teamsLaunch[0].minimizedOnly, false);

assert.equal(teamsLaunch[1].count, 2);
assert.equal(teamsLaunch[1].active, true, 'active window inside team marks team active');
assert.equal(teamsLaunch[1].minimizedOnly, false, 'mixed normal + minimized is not minimizedOnly');
assert.equal(teamsLaunch[1].expanded, true, 'expandNew=true expands count > 1 when not overridden');

assert.equal(teamsLaunch[2].count, 1);
assert.equal(teamsLaunch[2].minimizedOnly, true, 'all windows in special:minimized -> minimizedOnly');
assert.equal(teamsLaunch[2].expanded, false, 'expandNew=true does not expand count === 1');

assert.equal(teamsLaunch[3].count, 2);
assert.equal(teamsLaunch[3].name, 'Custom-bin');
assert.equal(teamsLaunch[3].expanded, false, 'explicit expandedMap=false overrides expandNew=true');

const teamsCollapsed = plain(beos.buildRunningApps(beosClients, appsMap, '', 'launch', {}, false));
assert.equal(teamsCollapsed[1].expanded, false, 'expandNew=false keeps multi-window team collapsed');

const teamsAlpha = plain(beos.buildRunningApps(beosClients, appsMap, '', 'alpha', {}, false));
assert.deepEqual(teamsAlpha.map(t => t.name), ['Custom-bin', 'Google Chrome', 'Kitty', 'VLC']);

assert.equal(beos.categoryOf({ categories: ['Development'] }), 'Coding');
assert.equal(beos.categoryOf({ categories: ['WebBrowser'] }), 'Internet');
assert.equal(beos.categoryOf({ categories: ['AudioVideo'] }), 'Music & Media');
assert.equal(beos.categoryOf({ categories: ['Game'] }), 'Gaming');
assert.equal(beos.categoryOf({ categories: ['Spreadsheet'] }), 'Office');
assert.equal(beos.categoryOf({ categories: ['3DGraphics'] }), 'Design');
assert.equal(beos.categoryOf({ categories: ['Utility'] }), 'System & Utilities');
assert.equal(beos.categoryOf({ categories: [] }), 'System & Utilities');
assert.equal(beos.categoryOf(null), 'System & Utilities');

const plasma = loadLib('PlasmaLogic.js');

const trayItems = plain(plasma.TRAY_ITEMS);
assert.equal(trayItems.length, 17);
assert.equal(new Set(trayItems.map(i => i.id)).size, 17);
for (const item of trayItems) {
    assert.ok(item.id && item.label && item.glyph && item.group);
}

assert.deepEqual(plain(plasma.panelGeometry(20, true, 'bottom')), {
    vertical: false, thickness: 32, floatGap: 8, sideInset: 12, clearance: 40,
});
assert.deepEqual(plain(plasma.panelGeometry(90, false, 'left')), {
    vertical: true, thickness: 60, floatGap: 0, sideInset: 0, clearance: 60,
});
assert.deepEqual(plain(plasma.panelGeometry(undefined, true, 'top', px2)), {
    vertical: false, thickness: 88, floatGap: 16, sideInset: 24, clearance: 104,
});
assert.equal(plasma.panelGeometry(NaN, true, 'bottom').thickness, 44);

assert.equal(plasma.cleanTitle('Issue #1 — Mozilla Firefox', 'Firefox'), 'Issue #1');
assert.equal(plasma.cleanTitle('main.rs - Visual Studio Code', 'VS Code'), 'main.rs');
assert.equal(plasma.cleanTitle('Inbox · Thunderbird', 'Thunderbird'), 'Inbox');
assert.equal(plasma.cleanTitle('Firefox', 'Firefox'), 'Firefox');
assert.equal(plasma.cleanTitle('App', 'App'), 'App');
assert.equal(plasma.cleanTitle('notes - C', 'Code'), 'notes - C');
assert.equal(plasma.cleanTitle('Incident - Visual Studio Code extension test', 'Visual Studio Code'), 'Incident - Visual Studio Code extension test');

const gFloat = plasma.panelGeometry(44, true, 'bottom');
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'bottom', true, 'fill', 0, 0, gFloat, 12, false)), {
    x: 12, y: 1028, width: 1896, height: 44, radius: 12,
});
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'bottom', true, 'fill', 0, 1, gFloat, 12, false)), {
    x: 0, y: 1036, width: 1920, height: 44, radius: 0,
});
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'top', true, 'fill', 0, 0, plasma.panelGeometry(44, true, 'top'), 12, false)), {
    x: 12, y: 8, width: 1896, height: 44, radius: 12,
});
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'top', true, 'fill', 0, 1, plasma.panelGeometry(44, true, 'top'), 12, false)), {
    x: 0, y: 0, width: 1920, height: 44, radius: 0,
});
assert.equal(plasma.frameRect(1920, 1080, 'bottom', true, 'fill', 0, 0, gFloat, 12, true).radius, 0);
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'bottom', false, 'fill', 0, 0, plasma.panelGeometry(44, false, 'bottom'), 12, false)), {
    x: 0, y: 1036, width: 1920, height: 44, radius: 0,
});
const fitHoriz0 = plain(plasma.frameRect(1920, 1080, 'bottom', true, 'fit', 200, 0, gFloat, 12, false));
assert.deepEqual(fitHoriz0, { x: 784, y: 1028, width: 352, height: 44, radius: 12 });
const fitHoriz1 = plain(plasma.frameRect(1920, 1080, 'bottom', true, 'fit', 200, 1, gFloat, 12, false));
assert.deepEqual(fitHoriz1, { x: 0, y: 1036, width: 1920, height: 44, radius: 0 });
const gVert = plasma.panelGeometry(44, true, 'left');
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'left', true, 'fit', 100, 0, gVert, 10, false)), {
    x: 8, y: 452, width: 44, height: 176, radius: 10,
});
assert.deepEqual(plain(plasma.frameRect(1920, 1080, 'left', true, 'fit', 100, 1, gVert, 10, false)), {
    x: 0, y: 0, width: 44, height: 1080, radius: 0,
});
assert.equal(plasma.frameRect(1920, 1080, 'right', true, 'fill', 0, 0, plasma.panelGeometry(44, true, 'right'), 10, false).x, 1868);

const plasmaClients = [
    { address: '0xa', class: 'google-chrome', title: 'Docs', mapped: true, workspace: { id: 1 } },
    { address: '0xb', class: 'google-chrome', title: 'Mail', mapped: true, workspace: { id: 2 } },
    { address: '0xc', class: 'vlc', title: 'Clip', mapped: true, workspace: { id: -99, name: 'special:minimized' } },
    { address: '0xd', class: 'org.kde.kate', title: 'notes.md', mapped: true, workspace: { id: 1 } },
    { address: '0xe', class: 'kitty', title: 'Ghost', mapped: false, workspace: { id: 1 } },
    { address: '0xf', class: 'kitty', title: 'Scratch', mapped: true, workspace: { id: -98, name: 'special:scratch' } },
];
const groupedTasks = plain(plasma.buildTasks(plasmaClients, ['kitty', 'google-chrome'], appsMap, '0xb', true));
assert.deepEqual(groupedTasks.map(t => t.key), ['app:kitty', 'app:google-chrome', 'app:vlc', 'class:org.kde.kate']);
assert.equal(groupedTasks[0].count, 0);
assert.equal(groupedTasks[0].pinned, true);
assert.equal(groupedTasks[1].count, 2);
assert.equal(groupedTasks[1].pinned, true);
assert.equal(groupedTasks[1].active, true);
assert.equal(groupedTasks[1].title, 'Mail', 'active window title wins');
assert.equal(groupedTasks[2].minimizedOnly, true);
assert.equal(groupedTasks[2].title, 'Clip');
assert.equal(groupedTasks[3].pinned, false);
assert.equal(groupedTasks[3].name, 'Kate');

const ungroupedTasks = plain(plasma.buildTasks(plasmaClients, ['kitty', 'google-chrome'], appsMap, '0xb', false));
assert.deepEqual(ungroupedTasks.map(t => t.key), ['app:kitty', 'app:google-chrome', 'win:0xb', 'win:0xc', 'win:0xd']);
assert.equal(ungroupedTasks[1].title, 'Docs');
assert.equal(ungroupedTasks[1].active, false);
assert.equal(ungroupedTasks[2].pinned, true, 'extra window of pinned app stays pinned');
assert.equal(ungroupedTasks[2].active, true);
assert.equal(ungroupedTasks[3].minimizedOnly, true);
assert.equal(ungroupedTasks[4].pinned, false);

{
    const colApps = {
        'vscode-insiders': { name: 'VS Code Insiders', startupClass: 'code-url-handler' },
        'code': { name: 'VS Code', startupClass: 'code' },
    };
    const exactWin = [{ address: '0x99', class: 'code', title: 'proj', mapped: true, workspace: { id: 1 } }];
    const res = plain(plasma.buildTasks(exactWin, ['vscode-insiders', 'code', 'code'], colApps, '0x99', true));
    assert.deepEqual(res.map(t => t.key), ['app:vscode-insiders', 'app:code'], 'duplicate pin deduped and exact class wins');
    assert.equal(res[0].count, 0, 'substring collision vscode-insiders does not steal code window');
    assert.equal(res[1].count, 1, 'exact match code keeps its window');
}

const part = plain(plasma.partitionTray(['notebook', 'notifications', 'bogus'], { notifications: true, updates: true, unknown: true }));
assert.deepEqual(part.inline, ['notebook', 'notifications', 'updates']);
assert.deepEqual(part.promoted, ['updates'], 'already-inline item with attention is NOT duplicated in promoted');
assert.equal(part.hidden.length, 14);
assert.ok(!part.hidden.includes('notebook') && !part.hidden.includes('notifications') && !part.hidden.includes('updates'));
assert.ok(!part.inline.includes('bogus') && !part.inline.includes('unknown'));

const pagerOut = plain(plasma.pagerWindows([
    { address: '0x1', mapped: true, workspace: { id: 2 }, at: [100, 100], size: [960, 540], floating: true, pinned: false },
    { address: '0x2', mapped: true, workspace: { id: 2 }, at: [5000, 5000], size: [1, 1], floating: false, pinned: true },
    { address: '0x3', mapped: true, workspace: { id: 2 } },
    { address: '0x4', mapped: false, workspace: { id: 2 }, at: [0, 0], size: [100, 100] },
    { address: '0x5', mapped: true, workspace: { id: 3 }, at: [0, 0], size: [100, 100] },
], 2, 0, 0, 0, 0, 100, 50));
assert.equal(pagerOut.length, 3);
assert.deepEqual(pagerOut[0], { address: '0x1', x: 5, y: 5, width: 50, height: 25, floating: true, pinned: false });
assert.deepEqual(pagerOut[1], { address: '0x2', x: 92, y: 46, width: 3, height: 3, floating: false, pinned: true });
assert.deepEqual(pagerOut[2], { address: '0x3', x: 0, y: 0, width: 50, height: 25, floating: false, pinned: false });

const shellSrc = readBar('ShellLayout.qml');
const shellPropExpr = name => shellSrc.match(new RegExp(`^    readonly property \\w+ ${name}: ([^\\n]+(?:\\n {8}[^\\n]+)*)`, 'm'))[1];
const evalShell = (name, state, extras = {}) => {
    const ctx = {
        state: state || {},
        requestedLayout: (state || {}).layout || extras.envStyle || 'classic',
        Quickshell: { env: key => key === 'ONINIX_DESKTOP_STYLE' ? extras.envStyle : '' },
        beosAllReplicants: vm.runInNewContext(shellPropExpr('beosAllReplicants'), {}),
        plasmaAllTrayItems: vm.runInNewContext(shellPropExpr('plasmaAllTrayItems'), {}),
        ...extras,
    };
    return vm.runInNewContext(shellPropExpr(name), ctx);
};

for (const [input, expected] of [
    [undefined, 'classic'], ['classic', 'classic'], ['omarchy', 'omarchy'],
    ['beos', 'beos'], ['plasma', 'plasma'], ['dock', 'classic'], ['bogus', 'classic'],
]) {
    const layout = evalShell('layout', input === undefined ? {} : { layout: input });
    assert.equal(layout, expected, `layout=${input}`);
    const flags = {
        layout,
        isDock: vm.runInNewContext(shellPropExpr('isDock'), { layout }),
        isBeos: vm.runInNewContext(shellPropExpr('isBeos'), { layout }),
        isPlasma: vm.runInNewContext(shellPropExpr('isPlasma'), { layout }),
    };
    flags.isSinglePanel = vm.runInNewContext(shellPropExpr('isSinglePanel'), flags);
    assert.equal(flags.isDock, expected === 'omarchy');
    assert.equal(flags.isBeos, expected === 'beos');
    assert.equal(flags.isPlasma, expected === 'plasma');
    assert.equal(flags.isSinglePanel, expected === 'beos' || expected === 'plasma');
}

assert.equal(evalShell('glassPopups', {}, { isDock: false, dockGlassPopups: true, isPlasma: false, plasmaOpacity: 0.9 }), false);
assert.equal(evalShell('glassPopups', {}, { isDock: true, dockGlassPopups: true, isPlasma: false, plasmaOpacity: 1.0 }), true);
assert.equal(evalShell('glassPopups', {}, { isDock: true, dockGlassPopups: false, isPlasma: false, plasmaOpacity: 0.9 }), false);
assert.equal(evalShell('glassPopups', {}, { isDock: false, dockGlassPopups: false, isPlasma: true, plasmaOpacity: 0.9 }), true);
assert.equal(evalShell('glassPopups', {}, { isDock: false, dockGlassPopups: true, isPlasma: true, plasmaOpacity: 1.0 }), false);

assert.equal(evalShell('beosMode', { beosMode: 'mini' }), 'mini');
assert.equal(evalShell('beosMode', { beosMode: 'bad' }), 'expanded');
assert.equal(evalShell('beosEdge', { beosEdge: 'left' }), 'left');
assert.equal(evalShell('beosEdge', { beosEdge: 'center' }), 'right');
assert.equal(evalShell('beosHeight', { beosHeight: 'full' }), 'full');
assert.equal(evalShell('beosHeight', { beosHeight: 'stretch' }), 'auto');
assert.equal(evalShell('beosWidth', { beosWidth: 100 }), 168);
assert.equal(evalShell('beosWidth', { beosWidth: 400 }), 280);
assert.equal(evalShell('beosWidth', { beosWidth: 212.6 }), 213);
assert.equal(evalShell('beosWidth', { beosWidth: '212' }), 212);
assert.equal(evalShell('beosSurface', { beosSurface: 'flat' }), 'flat');
assert.equal(evalShell('beosSurface', { beosSurface: 'beveled' }), 'bevel');
assert.equal(evalShell('beosWindowList', { beosWindowList: 'submenu' }), 'submenu');
assert.equal(evalShell('beosWindowList', { beosWindowList: 'flat' }), 'expando');
assert.equal(evalShell('beosExpandNew', { beosExpandNew: true }), true);
assert.equal(evalShell('beosExpandNew', { beosExpandNew: 'true' }), false);
assert.equal(evalShell('beosSort', { beosSort: 'alpha' }), 'alpha');
assert.equal(evalShell('beosSort', { beosSort: 'pid' }), 'launch');
assert.equal(evalShell('beosVisibility', { beosVisibility: 'autohide' }), 'autohide');
assert.equal(evalShell('beosVisibility', { beosVisibility: 'dodge' }), 'always');
assert.equal(plain(evalShell('beosAllReplicants', {})).length, 8);
assert.deepEqual(plain(evalShell('beosReplicants', {})), ['workspaces', 'pulse', 'ai', 'media', 'meeting', 'care', 'shelf']);
assert.deepEqual(plain(evalShell('beosReplicants', { beosReplicants: ['pulse', 'quotas', 'weather', 'bogus'] })), ['pulse', 'weather']);
assert.equal(evalShell('beosTabDoubleClick', { beosTabDoubleClick: 'maximize' }), 'maximize');
assert.equal(evalShell('beosTabDoubleClick', { beosTabDoubleClick: 'shade' }), 'minimize');
assert.equal(evalShell('beosTabMiddleClick', { beosTabMiddleClick: 'close' }), 'close');
assert.equal(evalShell('beosTabMiddleClick', { beosTabMiddleClick: 'none' }), 'none');
assert.equal(evalShell('beosTabMiddleClick', { beosTabMiddleClick: 'focus' }), 'lower');

assert.equal(evalShell('plasmaEdge', { plasmaEdge: 'top' }), 'top');
assert.equal(evalShell('plasmaEdge', { plasmaEdge: 'left' }), 'left');
assert.equal(evalShell('plasmaEdge', { plasmaEdge: 'right' }), 'bottom');
assert.equal(evalShell('plasmaWidth', { plasmaWidth: 'fit' }), 'fit');
assert.equal(evalShell('plasmaWidth', { plasmaWidth: 'full' }), 'fill');
assert.equal(evalShell('plasmaHeight', { plasmaHeight: 20 }), 32);
assert.equal(evalShell('plasmaHeight', { plasmaHeight: 80 }), 60);
assert.equal(evalShell('plasmaHeight', { plasmaHeight: '44' }), 44);
assert.equal(evalShell('plasmaFloating', {}), true);
assert.equal(evalShell('plasmaFloating', { plasmaFloating: false }), false);
assert.equal(evalShell('plasmaDeFloat', {}), true);
assert.equal(evalShell('plasmaDeFloat', { plasmaDeFloat: false }), false);
assert.equal(evalShell('plasmaVisibility', { plasmaVisibility: 'dodge' }), 'dodge');
assert.equal(evalShell('plasmaVisibility', { plasmaVisibility: 'autohide' }), 'autohide');
assert.equal(evalShell('plasmaVisibility', { plasmaVisibility: 'smart' }), 'always');
assert.equal(evalShell('plasmaOpacity', { plasmaOpacity: 10 }), 0.4);
assert.equal(evalShell('plasmaOpacity', { plasmaOpacity: 120 }), 1);
assert.equal(evalShell('plasmaOpacity', {}), 0.9);
assert.equal(evalShell('plasmaLauncher', { plasmaLauncher: 'launchpad' }), 'launchpad');
assert.equal(evalShell('plasmaLauncher', { plasmaLauncher: 'rofi' }), 'kickoff');
assert.equal(evalShell('plasmaTasks', {}), 'icons-only');
assert.equal(evalShell('plasmaTasks', { plasmaTasks: 'icons-only' }), 'icons-only');
assert.equal(evalShell('plasmaTasks', { plasmaTasks: 'icons-text' }), 'icons-text');
assert.equal(evalShell('plasmaTasks', { plasmaTasks: 'text' }), 'icons-only');
assert.equal(evalShell('plasmaGroupTasks', {}), true);
assert.equal(evalShell('plasmaGroupTasks', { plasmaGroupTasks: false }), false);
assert.equal(evalShell('plasmaClickActive', { plasmaClickActive: 'none' }), 'none');
assert.equal(evalShell('plasmaClickActive', { plasmaClickActive: 'close' }), 'minimize');
assert.equal(evalShell('plasmaMiddleClick', { plasmaMiddleClick: 'close' }), 'close');
assert.equal(evalShell('plasmaMiddleClick', { plasmaMiddleClick: 'pin' }), 'new');
assert.equal(evalShell('plasmaClockLines', { plasmaClockLines: 'one' }), 'one');
assert.equal(evalShell('plasmaClockLines', { plasmaClockLines: 1 }), 'two');
assert.equal(evalShell('plasmaPeek', {}), true);
assert.equal(evalShell('plasmaPeek', { plasmaPeek: false }), false);
assert.equal(plain(evalShell('plasmaAllTrayItems', {})).length, 15);
assert.deepEqual(plain(evalShell('plasmaTrayInline', {})), ['network', 'volume', 'microphone', 'notifications']);
assert.deepEqual(plain(evalShell('plasmaTrayInline', { plasmaTrayInline: ['network', 'power', 'doctor', 'battery'] })), ['network', 'doctor']);

const makeClearanceCtx = flags => {
    const ctx = vm.createContext({ dockPosition: 'bottom', dockClearances: {}, isDock: false, isBeos: false, isPlasma: false, ...flags });
    for (const fn of ['setDockClearance', 'dockClearanceFor', 'dockEdgeClearanceFor']) {
        vm.runInContext(shellSrc.match(new RegExp(`^    function ${fn}\\([\\s\\S]*?^    \\}`, 'm'))[0], ctx);
    }
    return ctx;
};
{
    const beosClr = makeClearanceCtx({ isBeos: true });
    const oldBar = {}, newBar = {};
    for (const edge of ['right', 'left', 'top', 'bottom']) {
        beosClr.setDockClearance('DP-3', oldBar, 212, edge);
        assert.equal(beosClr.dockEdgeClearanceFor('DP-3', edge), 212);
    }
    beosClr.setDockClearance('DP-3', newBar, 240, 'left');
    beosClr.setDockClearance('DP-3', oldBar, 0, 'left');
    assert.equal(beosClr.dockEdgeClearanceFor('DP-3', 'left'), 240, 'stale owner cannot clear new owner');
    assert.equal(beosClr.dockClearanceFor('DP-3'), 0);
}
{
    const plasmaClr = makeClearanceCtx({ isPlasma: true });
    const panel = {};
    for (const edge of ['bottom', 'top', 'left']) {
        plasmaClr.setDockClearance('DP-3', panel, 52, edge);
        assert.equal(plasmaClr.dockEdgeClearanceFor('DP-3', edge), 52);
    }
    plasmaClr.setDockClearance('DP-3', panel, 52, 'bottom');
    assert.equal(plasmaClr.dockClearanceFor('DP-3'), 52);
}
{
    const classicClr = makeClearanceCtx({});
    classicClr.setDockClearance('DP-3', {}, 52, 'bottom');
    assert.equal(classicClr.dockClearanceFor('DP-3'), 0);
    assert.equal(classicClr.dockEdgeClearanceFor('DP-3', 'bottom'), 0);
}

assert.equal(evalShell('requestedLayout', {}, { envStyle: 'beos' }), 'beos');
assert.equal(evalShell('requestedLayout', { layout: 'classic' }, { envStyle: 'plasma' }), 'classic');

const qmlBeosReplicants = plain(evalShell('beosAllReplicants', {}));
const jsBeosReplicants = plain(beos.REPLICANT_CATALOG).map(r => r.id);
assert.deepEqual(jsBeosReplicants, qmlBeosReplicants);

const qmlPlasmaTray = plain(evalShell('plasmaAllTrayItems', {}));
const plasmaSettingsSrc = readBar('PlasmaSettings.qml');
const settingsTrayMatch = plasmaSettingsSrc.match(/readonly property var toggleableInline: \[([\s\S]*?)\n    \]/);
assert.ok(settingsTrayMatch, 'toggleableInline missing in PlasmaSettings.qml');
const settingsPlasmaTray = [...settingsTrayMatch[1].matchAll(/id:\s*"([^"]+)"/g)].map(x => x[1]);
assert.deepEqual(settingsPlasmaTray, qmlPlasmaTray);
const allTrayIds = new Set(trayItems.map(i => i.id));
for (const id of qmlPlasmaTray) {
    assert.ok(allTrayIds.has(id), `Tray item ${id} missing from PlasmaLogic.TRAY_ITEMS`);
}

const catalog = loadLib('SettingsCatalog.js');
for (const q of [
    'beos', 'haiku', 'deskbar', 'replicants', 'window tab',
    'plasma', 'breeze', 'kickoff', 'task manager', 'inline system tray', 'peek at desktop',
    'дескбар', 'беос', 'хайку', 'репликанты', 'плазма', 'бриз', 'кикофф', 'панель задач', 'трей',
]) {
    assert.ok(catalog.search(q).some(p => p.id === 'panels'), `Search '${q}' did not match panels`);
}

const appearancePanelSrc = readBar('AppearancePanel.qml');
const beosSettingsSrc = readBar('BeosSettings.qml');
const targetTabsExpr = appearancePanelSrc.match(/readonly property var targetTabs: \((\{[\s\S]*?\n    \})\)/)[1];
const targetTabs = vm.runInNewContext(`(${targetTabsExpr})`, {});

const expectedCatalogTargets = [
    ['deskbar', 'Deskbar', 'layout', 'BeosSettings.qml'],
    ['replicants', 'Deskbar replicants', 'widgets', 'BeosSettings.qml'],
    ['window tab', 'Window tab double-click', 'layout', 'BeosSettings.qml'],
    ['plasma panel', 'Plasma panel', 'layout', 'PlasmaSettings.qml'],
    ['kickoff', 'Application launcher', 'layout', 'PlasmaSettings.qml'],
    ['task manager', 'Task Manager style', 'layout', 'PlasmaSettings.qml'],
    ['inline system tray', 'Inline System Tray', 'look', 'PlasmaSettings.qml'],
    ['peek at desktop', 'Peek at Desktop button', 'layout', 'PlasmaSettings.qml'],
];
const tabMap = {
    'BeosSettings.qml': { layout: 'deskbar', widgets: 'replicants' },
    'PlasmaSettings.qml': { layout: 'panel', look: 'tray' },
};
for (const [query, target, tab, file] of expectedCatalogTargets) {
    const matched = plain(catalog.matches(query, 'panels'));
    assert.ok(matched.some(m => m.target === target), `matches('${query}', 'panels') missing '${target}'`);
    assert.deepEqual(plain(targetTabs[target]), ['panelTab', tab], `targetTabs['${target}']`);
    const src = file === 'BeosSettings.qml' ? beosSettingsSrc : plasmaSettingsSrc;
    const expectedGroupTab = tabMap[file][tab];
    const groups = src.split(/SettingsGroup\s*\{/).slice(1);
    const matchingGroups = groups.filter(g => g.includes(`visible: root.tab === "${expectedGroupTab}"`));
    assert.ok(matchingGroups.some(g => g.includes(`title: "${target}"`)), `${file} tab '${expectedGroupTab}' missing title '${target}'`);
}

assert.match(appearancePanelSrc, /id: styleGrid[\s\S]*?id: "classic"[\s\S]*?id: "omarchy"[\s\S]*?id: "lagoon"[\s\S]*?id: "beos"[\s\S]*?id: "plasma"[\s\S]*?DesktopStyleCard \{/);
const panelTabs = appearancePanelSrc.split('id: panelTabs')[1].split('current: root.panelTab')[0];
assert.deepEqual([...panelTabs.matchAll(/id: "(\w+)"/g)].map(m => m[1]), ['layout', 'widgets', 'look', 'windows', 'text', 'cards']);
assert.doesNotMatch(panelTabs, /ShellLayout/);
assert.match(appearancePanelSrc, /id: styleGrid\s+columns: panelTabs\.narrow \? 3 : 5/);
assert.match(appearancePanelSrc, /active: root\.section === "panels" && root\.panelTab === "widgets" && !ShellLayout\.isBeos/,
    'the Deskbar has its own replicants editor');
assert.ok(appearancePanelSrc.indexOf('id: panelTabs') < appearancePanelSrc.indexOf('title: "Desktop style"'));
assert.match(appearancePanelSrc, /PanelEditor \{ visible: root\.section === "panels" && ShellLayout\.layout === "classic" && root\.panelTab === "layout"/);
assert.match(appearancePanelSrc, /SettingsGroup \{\s*visible: root\.section === "panels" && ShellLayout\.layout === "classic" && root\.panelTab === "look"\s*title: "Panel shape"/);
assert.match(appearancePanelSrc, /LayoutSettings \{ visible: root\.section === "panels" && ShellLayout\.layout === "classic" && root\.panelTab === "look"/);
assert.doesNotMatch(appearancePanelSrc, /!ShellLayout\.isDock/);
assert.match(appearancePanelSrc, /BeosSettings \{[\s\S]*?tab: root\.panelTab === "widgets" \? "replicants" : root\.panelTab === "look" \? "surface" : "deskbar"/);
assert.match(appearancePanelSrc, /PlasmaSettings \{ visible: root\.section === "panels" && ShellLayout\.isPlasma && \(root\.panelTab === "layout" \|\| root\.panelTab === "look"\); tab: root\.panelTab === "look" \? "tray" : "panel"/);
assert.match(appearancePanelSrc, /\{id: "classic", title: "Classic"\}, \{id: "omarchy", title: "Omarchy"\}, \{id: "haiku", title: "Haiku"\}, \{id: "breeze", title: "Breeze"\}/);
const matchMapExpr = appearancePanelSrc.match(/id: matchEffectsRow\s+readonly property string matchedEffect: \((\{[^}]+\})\)\[ShellLayout\.layout\]/)[1];
assert.deepEqual(plain(vm.runInNewContext(`(${matchMapExpr})`, {})), { classic: 'classic', omarchy: 'omarchy', lagoon: 'omarchy', beos: 'haiku', plasma: 'breeze' });

const entrypoint = fs.readFileSync(path.join(__dirname, '../shell.qml'), 'utf8');
const beosDeskbarSrc = readBar('BeosDeskbar.qml');
const beosMenuSrc = readBar('BeosMenu.qml');
const plasmaPanelSrc = readBar('PlasmaPanel.qml');
const kickoffSrc = readBar('KickoffPopup.qml');
const trayPopupSrc = readBar('PlasmaTrayPopup.qml');
const toolsPanelSrc = readBar('ToolsPanel.qml');

assert.match(entrypoint, /BeosDeskbar \{[\s\S]*?onOpenPanel: page => shell\.openPanel\(page\)[\s\S]*?onOpenTool: tool => shell\.openTool\(tool\)/);
assert.match(entrypoint, /PlasmaPanel \{[\s\S]*?onOpenPanel: page => shell\.openPanel\(page\)[\s\S]*?onOpenTool: tool => shell\.openTool\(tool\)/);
assert.match(beosDeskbarSrc, /BeosMenu \{[\s\S]*?onOpenPanel: page => deskbarWindow\.openPanel\(page\)[\s\S]*?onOpenTool: tool => deskbarWindow\.openTool\(tool\)/);
assert.match(plasmaPanelSrc, /KickoffPopup \{[\s\S]*?onOpenPanel: page => plasmaWindow\.openPanel\(page\)[\s\S]*?onOpenTool: tool => plasmaWindow\.openTool\(tool\)/);
assert.match(plasmaPanelSrc, /PlasmaTrayPopup \{[\s\S]*?onOpenPanel: page => plasmaWindow\.openPanel\(page\)[\s\S]*?onOpenTool: tool => plasmaWindow\.openTool\(tool\)/);

for (const toolLabel of ['Windows', 'Clipboard', 'Keyboard shortcuts', 'Diagnostics', 'Soundcheck', 'Frame time logs']) {
    assert.ok(toolsPanelSrc.includes(`label: "${toolLabel}"`), `ToolsPanel missing ${toolLabel}`);
}
for (const bar of ['BarWindow.qml', 'OmarchyTopBar.qml']) {
    assert.match(readBar(bar), /PinnedApps\.launch\("folio"\)/);
}

assert.doesNotMatch(beosMenuSrc, /clipboardOpen\s*=\s*true/);
assert.doesNotMatch(beosDeskbarSrc, /Shared\.DesktopStyle\.px\(460\)/);
for (const snippet of [
    'root.openPanel("controls")',
    'root.openPanel("notebook")',
    'root.openPanel("launchpad")',
    'DesktopData.shelfToggleRequested()',
    'DesktopData.notificationsToggleRequested()',
    'root.openTool("clipboard")',
    'root.openTool("overview")',
    'oninix-frametimes',
    'DesktopData.act("mode", ["normal"])',
    'DesktopData.act("mode", ["work"])',
    'DesktopData.act("mode", ["call"])',
    'DesktopData.act("mode", ["game"])',
    'DesktopData.act("mode", ["music"])',
    'oninix-soundcheck',
    'root.openPanel("audio")',
    'root.openPanel("panels")',
    'root.openPanel("appearance")',
    'root.openPanel("wallpaper")',
    'root.openPanel("displays")',
    'root.openPanel("system")',
    'root.openPanel("agents")',
    'toggle_desktop()',
    'loginctl',
    'systemctl", "suspend"',
    'systemctl", "reboot"',
    'systemctl", "poweroff"',
]) {
    assert.ok(beosMenuSrc.includes(snippet), `BeosMenu.qml missing '${snippet}'`);
}

assert.match(beosDeskbarSrc, /CalendarCard \{[\s\S]*?deskbarWindow\.openPanel\("calendars"\)/);
assert.match(beosDeskbarSrc, /AgendaCard \{[\s\S]*?deskbarWindow\.openCalendar\(\)/);
assert.match(beosDeskbarSrc, /model: \["controls", "network", "volume", "microphone", "notifications", "capture", "recording", "awake", "battery"\]/);
assert.match(beosDeskbarSrc, /model: SystemTray\.items\.values/);
assert.match(beosDeskbarSrc, /ShelfChip \{[\s\S]*?backgroundWatch: deskbarWindow\.vertical && !deskbarWindow\.mini/);
assert.match(beosDeskbarSrc, /require\(\\"windowmode\\"\)\.pin_window/);
for (const repFlag of ['repWorkspaces', 'repPulse', 'repQuotas', 'repMedia', 'repMeeting', 'repCare', 'repWeather', 'repShelf']) {
    assert.ok(beosDeskbarSrc.includes(repFlag), `BeosDeskbar.qml missing ${repFlag}`);
}

assert.doesNotMatch(kickoffSrc, /clipboardOpen\s*=\s*true/);
assert.doesNotMatch(kickoffSrc, /"dolphin"/);
for (const snippet of [
    'root.openPanel("controls")',
    'root.openPanel("notebook")',
    'folio',
    'PinnedApps.toggle',
    'root.openPanel("launchpad")',
    'DesktopData.shelfToggleRequested()',
    'DesktopData.notificationsToggleRequested()',
    'root.openTool("clipboard")',
    'root.openTool("overview")',
    'root.openPanel("appearance")',
    'root.openPanel("displays")',
    'root.openPanel("audio")',
    'root.openPanel("agents")',
    'DesktopData.act("mode", ["music"])',
    'DesktopData.act("mode", ["work"])',
    'DesktopData.act("mode", ["normal"])',
    'oninix-soundcheck',
    'oninix-frametimes',
    'activeCategory === "places"',
    'loginctl',
    'systemctl", "suspend"',
    'systemctl", "reboot"',
    'systemctl", "poweroff"',
]) {
    assert.ok(kickoffSrc.includes(snippet), `KickoffPopup.qml missing '${snippet}'`);
}

for (const tileId of ['controls', 'network', 'volume', 'microphone', 'doctor', 'updates', 'resources', 'ai', 'media', 'weather', 'tools', 'shelf', 'notebook', 'capture', 'notifications', 'power']) {
    assert.ok(trayPopupSrc.includes(`id: "${tileId}"`), `PlasmaTrayPopup.qml missing tile '${tileId}'`);
}
assert.match(trayPopupSrc, /model: SystemTray\.items\.values/);
assert.match(trayPopupSrc, /root\.openPanel\("panels"\)/);

assert.match(plasmaPanelSrc, /ShellLayout\.plasmaLauncher === "launchpad"[\s\S]*?kickoff\.toggle\(\)/);
assert.match(plasmaPanelSrc, /id: taskFlow/);
assert.match(plasmaPanelSrc, /partitionTray\(ShellLayout\.effectivePlasmaTrayInline, attentionMap\)/);
assert.match(plasmaSettingsSrc, /ShellLayout\.togglePlasmaTrayInline\(trayRow\.modelData\.id\)/);
assert.match(plasmaPanelSrc, /id: trayExpandBtn[\s\S]*?PlasmaTrayPopup/);
assert.match(plasmaPanelSrc, /ShelfChip \{[\s\S]*?backgroundWatch: true/);
assert.match(plasmaPanelSrc, /CalendarCard \{[\s\S]*?plasmaWindow\.openPanel\("calendars"\)/);
assert.match(plasmaPanelSrc, /AgendaCard \{[\s\S]*?plasmaWindow\.openCalendar\(\)/);
assert.match(plasmaPanelSrc, /id: peekBtn[\s\S]*?toggle_desktop\(\)/);
assert.match(plasmaPanelSrc, /PinnedApps\.contains/);
assert.match(plasmaPanelSrc, /PinnedApps\.toggle/);
assert.match(plasmaPanelSrc, /AppIcons\.icon/);
assert.match(plasmaPanelSrc, /TintedIcon/);
assert.match(readBar('BarApplet.qml'), /heightLimit:[\s\S]*?root\.bar\.vertical/);
assert.match(readBar('BarSystem.qml'), /GridLayout/);

const themesDir = path.join(repoRoot, 'themes');
const paletteTemplate = fs.readFileSync(path.join(themesDir, 'templates/quickshell.tpl'), 'utf8')
    .split('\n').filter(line => !line.startsWith('#')).join('\n');
const themeDirs = fs.readdirSync(themesDir, { withFileTypes: true })
    .filter(d => d.isDirectory() && fs.existsSync(path.join(themesDir, d.name, 'colors.toml')))
    .map(d => d.name)
    .sort();
assert.ok(themeDirs.length > 0, 'Generated theme palettes are available');
for (const name of themeDirs) {
    const colors = fs.readFileSync(path.join(themesDir, name, 'colors.toml'), 'utf8');
    const values = Object.fromEntries([...colors.matchAll(/^([a-z_]+)\s*=\s*"([^"]+)"/gm)].map(([, key, value]) => [key, value]));
    const pal = JSON.parse(paletteTemplate.replace(/\{\{(\w+)\}\}/g, (_, key) => values[key] || ''));
    const b = beos.bevelPalette(pal, true);
    const surfRgb = beos.parseHexRgb(pal.background);
    const fgRgb = beos.parseHexRgb(pal.foreground);
    const accRgb = beos.parseHexRgb(pal.accent);
    if (beos.rgbLuminance(surfRgb) < 0.999) {
        assert.ok(beos.rgbLuminance(b.bevelLight) > beos.rgbLuminance(b.bevelSurface), `${name}: bevelLight > bevelSurface`);
    }
    assert.ok(beos.rgbLuminance(b.bevelDark) < beos.rgbLuminance(b.bevelSurface), `${name}: bevelDark < bevelSurface`);
    if (!b.isLight) {
        assert.ok(beos.rgbContrast(b.bevelLight, b.bevelSurface) >= 1.30, `${name}: dark bevelLight contrast >= 1.30`);
        assert.ok(beos.rgbContrast(b.bevelSurface, b.bevelDark) >= 1.30, `${name}: dark bevelDark contrast >= 1.30`);
    }
    assert.ok(beos.rgbContrast(fgRgb, b.bevelSurface) >= 4.5, `${name}: fg on bevelSurface >= 4.5`);
    assert.ok(beos.rgbContrast(b.bevelMuted, b.bevelSurface) >= 4.5, `${name}: bevelMuted on bevelSurface >= 4.5`);
    assert.ok(beos.rgbContrast(b.wellMuted, b.wellFill) >= 4.5, `${name}: wellMuted on wellFill >= 4.5`);
    assert.ok(beos.rgbContrast(accRgb, b.bevelSurface) >= 3.0, `${name}: accent on bevelSurface >= 3.0`);
}

{
    const classApps = {
        'claude': { name: 'Claude', startupClass: 'Claude' },
        'obsidian': { name: 'Obsidian', startupClass: 'obsidian' },
    };
    const classClients = [
        { address: '0xc1', class: 'com.anthropic.claude', title: 'Claude', mapped: true, workspace: { id: 1 } },
        { address: '0xc2', class: 'md.obsidian.obsidian', title: 'Vault', mapped: true, workspace: { id: 2 } },
    ];
    const pTasks = plain(plasma.buildTasks(classClients, ['claude'], classApps, '0xc1', true));
    assert.equal(pTasks[0].key, 'app:claude');
    assert.equal(pTasks[0].count, 1);
    assert.equal(pTasks[1].key, 'app:obsidian');
    const bApps = plain(beos.buildRunningApps(classClients, classApps, '0xc1', 'launch', {}, false));
    assert.deepEqual(bApps.map(t => t.key), ['app:claude', 'app:obsidian']);
}

const dock = loadLib('DockLogic.js');
{
    const mons = [{ id: 1, name: 'DP-3', x: 0, y: 0, width: 1920, height: 1080, scale: 1, transform: 0, activeWorkspace: { id: 1 } }];
    const leftWin = [{ monitor: 1, mapped: true, hidden: false, visible: true, workspace: { id: 1 }, at: [20, 1020], size: [380, 60] }];
    const centerWin = [{ monitor: 1, mapped: true, hidden: false, visible: true, workspace: { id: 1 }, at: [800, 1020], size: [150, 60] }];
    assert.equal(dock.isCoveredByWindow(leftWin, mons, 'DP-3', 44, 8, 'bottom', 0, 420), false, 'fit bottom skips corner window outside centered 420px');
    assert.equal(dock.isCoveredByWindow(centerWin, mons, 'DP-3', 44, 8, 'bottom', 0, 420), true, 'fit bottom detects window under centered 420px');

    assert.deepEqual(plain(dock.panelCatcherRect('bottom', 1920, 1080, 1920, 52, { x: 750, y: 0, width: 420, height: 44 })), {
        x: 750, y: 1028, width: 420, height: 44,
    });
    assert.deepEqual(plain(dock.panelCatcherRect('top', 1920, 1080, 1920, 52, { x: 12, y: 8, width: 1896, height: 44 })), {
        x: 12, y: 8, width: 1896, height: 44,
    });
    assert.deepEqual(plain(dock.panelCatcherRect('left', 1920, 1080, 52, 1080, { x: 0, y: 12, width: 44, height: 1056 })), {
        x: 0, y: 12, width: 44, height: 1056,
    });
}

{
    const traySrc = readBar('PlasmaTrayPopup.qml');
    assert.ok(traySrc.includes('id: "volume"') && traySrc.includes('id: "microphone"'), 'PlasmaTrayPopup exposes audio tiles');
    assert.ok(traySrc.includes('root.detailId === "volume"') && traySrc.includes('root.detailId === "microphone"'), 'PlasmaTrayPopup has AudioChannel loaders');

    const drawerSrc = readBar('NotificationDrawer.qml');
    assert.ok(drawerSrc.includes('readonly property bool anchorLeft:'), 'NotificationDrawer computes anchorLeft');
    assert.ok(drawerSrc.includes('surface.anchorLeft ? -Shared.DesktopStyle.px(24)'), 'NotificationDrawer mirrors slide direction');
    assert.match(drawerSrc, /readonly property int availW:\s*root\.width > 0 \? root\.width : \(root\.activeScreen \? root\.activeScreen\.width : Shared\.DesktopStyle\.px\(1920\)\)/, 'NotificationDrawer guards width pre-configure via availW');
    assert.match(drawerSrc, /x:\s*surface\.anchorLeft\s*\?\s*surface\.leftDockInset \+ Shared\.DesktopStyle\.space2\s*:\s*Math\.max\(Shared\.DesktopStyle\.space2,\s*availW - width - surface\.rightDockInset - Shared\.DesktopStyle\.space2\)/, 'NotificationDrawer positions surface with explicit x using availW');
    assert.match(drawerSrc, /y:\s*surface\.topEdge/, 'NotificationDrawer positions surface with explicit y');
    assert.doesNotMatch(drawerSrc, /anchors\s*\{[\s\S]*?(?:left|right|top|bottom):\s*[^;\n]*undefined/, 'NotificationDrawer has no dynamic undefined anchors');

    const calSrc = readBar('MonthCalendar.qml');
    assert.ok(calSrc.includes('anchors { top: true; bottom: true; left: true; right: true }'), 'MonthCalendar uses static full-screen anchors');
    assert.ok(calSrc.includes('readonly property bool anchorLeft:') && calSrc.includes('readonly property bool anchorBottom:'), 'MonthCalendar mirrors left and bottom edges');
    assert.ok(calSrc.includes('Shared.ClickCatcher { active: root.opened; exceptScreen: root.targetScreen; onClicked: root.opened = false }'), 'MonthCalendar dismisses on secondary screens via ClickCatcher');
}

{
    const beosSrc = readBar('BeosDeskbar.qml');
    assert.match(beosSrc, /onFullscreenChanged:[\s\S]*?PopupState\.closeForScreen\(modelData \? modelData\.name : ""\)/, 'BeosDeskbar scopes fullscreen popup dismissal');
    for (const [id, rep] of [['hCareBtn', 'care'], ['hWeatherBtn', 'weather']]) {
        const re = new RegExp(`id:\\s*${id}\\s*\\n\\s*visible:\\s*Beos\\.hasReplicant\\(ShellLayout\\.beosReplicants,\\s*"${rep}"\\)`);
        assert.match(beosSrc, re, `Horizontal ${id} gates on Beos.hasReplicant(..., "${rep}")`);
    }
    assert.match(beosSrc, /id:\s*hShelfChip[\s\S]*?backgroundWatch:\s*!deskbarWindow\.vertical \|\| deskbarWindow\.mini[\s\S]*?Beos\.hasReplicant\(ShellLayout\.beosReplicants,\s*"shelf"\)/, 'Horizontal hShelfChip gates on shelf replicant and keeps backgroundWatch');

    const plasmaSrc = readBar('PlasmaPanel.qml');
    assert.match(plasmaSrc, /onFullscreenChanged:[\s\S]*?PopupState\.closeForScreen\(modelData \? modelData\.name : ""\)/, 'PlasmaPanel scopes fullscreen popup dismissal');
    assert.match(plasmaSrc, /WheelHandler\s*\{[\s\S]*?orientation:\s*Qt\.Horizontal\s*\|\s*Qt\.Vertical/, 'PlasmaPanel task WheelHandler accepts horizontal and vertical wheels');
    assert.match(plasmaSrc, /readonly property var liveHoverWindows:\s*hoverTask \? \(taskWindowsByKey\[hoverTask\.key\] \|\| \[\]\) : \[\]/, 'PlasmaPanel preview derives live windows from taskWindowsByKey');
    assert.match(plasmaSrc, /model:\s*plasmaWindow\.liveHoverWindows/, 'PlasmaPanel preview Repeater binds to liveHoverWindows');
    assert.match(plasmaSrc, /readonly property bool ultraCompact:\s*plasmaWindow\.vertical && plasmaWindow\.barHeight <= Shared\.DesktopStyle\.px\(36\)/, 'PlasmaPanel defines ultraCompact clock');
    assert.match(plasmaSrc, /visible:\s*taskBtn\.running && !plasmaWindow\.vertical\s*\n\s*anchors\.horizontalCenter:\s*parent\.horizontalCenter\s*\n\s*y:\s*plasmaWindow\.edge === "bottom" \? 0 : Math\.max\(0, parent\.height - height\)/, 'PlasmaPanel horizontal task indicator uses explicit y without conditional anchors');
    assert.match(plasmaSrc, /visible:\s*taskBtn\.running && plasmaWindow\.vertical\s*\n\s*anchors\.verticalCenter:\s*parent\.verticalCenter\s*\n\s*x:\s*plasmaWindow\.edge === "left" \? Math\.max\(0, parent\.width - width\) : 0/, 'PlasmaPanel vertical task indicator uses explicit x without conditional anchors');
    assert.doesNotMatch(plasmaSrc, /anchors\.\w+:\s*[^\n]*:\s*undefined/, 'PlasmaPanel has no conditional : undefined anchors');

    const popupStateSrc = readBar('PopupState.qml');
    assert.match(popupStateSrc, /function closeForScreen\(screenName\)/, 'PopupState exposes closeForScreen');

    const traySrc = readBar('PlasmaTrayPopup.qml');
    assert.match(traySrc, /if\s*\(opened\)\s*\{\s*\n\s*detailId\s*=\s*""\s*\n\s*detailTitle\s*=\s*""/, 'PlasmaTrayPopup resets detail on reopen during fade-out');
    assert.match(traySrc, /readonly property string doctorGlyph:\s*\(\{[\s\S]*?ok:\s*"\\u\{F1663\}"[\s\S]*?warn:\s*"\\u\{F04D9\}"[\s\S]*?fail:\s*"\\u\{F0BC6\}"[\s\S]*?stale:\s*"\\u\{F14C7\}"[\s\S]*?\}\)\[doctorLevel\]/, 'PlasmaTrayPopup uses dynamic Doctor glyph map');
    assert.match(traySrc, /id:\s*"doctor"[\s\S]*?glyph:\s*root\.doctorGlyph/, 'PlasmaTrayPopup Doctor tile uses root.doctorGlyph');

    assert.match(beosSrc, /readonly property string doctorGlyph:\s*\(\{[\s\S]*?ok:\s*"\\u\{F1663\}"[\s\S]*?warn:\s*"\\u\{F04D9\}"[\s\S]*?fail:\s*"\\u\{F0BC6\}"[\s\S]*?stale:\s*"\\u\{F14C7\}"[\s\S]*?\}\)\[DoctorData\.level\]/, 'BeosDeskbar defines dynamic doctorGlyph map');
    assert.match(beosSrc, /id:\s*careRep[\s\S]*?text:\s*deskbarWindow\.doctorGlyph[\s\S]*?text:\s*"\\u\{F06B0\}"/, 'BeosDeskbar careRep shows dynamic doctorGlyph and updates glyph');
    assert.match(beosSrc, /id:\s*hCareBtn[\s\S]*?deskbarWindow\.doctorGlyph/, 'BeosDeskbar hCareBtn uses dynamic doctorGlyph');
    for (const pillId of ['wsCell', 'pulseRep', 'quotaRep', 'mediaRep', 'meetRep', 'careRep', 'weatherRep']) {
        const start = beosSrc.indexOf(`id: ${pillId}`);
        assert.notEqual(start, -1, `BeosDeskbar defines ${pillId}`);
        const header = beosSrc.slice(start, beosSrc.indexOf('Item {', start));
        assert.doesNotMatch(header, /clip:\s*true/, `Bordered Rectangle ${pillId} does not set clip: true directly on outer border`);
    }
    assert.match(beosSrc, /id:\s*carePopup[\s\S]*?Segmented\s*\{[\s\S]*?id:\s*"doctor"[\s\S]*?id:\s*"updates"/, 'BeosDeskbar carePopup has Doctor and Updates Segmented tabs');

    assert.match(shellSrc, /function togglePlasmaTrayInline\(id\)[\s\S]*?change\(\["plasma-tray-inline",\s*cur\.join\(","\)\]\)/, 'ShellLayout serializes shared plasma-tray-inline pin toggles across monitors');
    assert.match(traySrc, /function togglePinInline\(id\)[\s\S]*?ShellLayout\.togglePlasmaTrayInline\(id\)/, 'PlasmaTrayPopup delegates pin toggle to shared ShellLayout helper');
    assert.match(traySrc, /id:\s*pinCorner[\s\S]*?root\.togglePinInline\(tileCard\.modelData\.id\)/, 'PlasmaTrayPopup exposes corner pin button on pinnable tiles');
    assert.match(plasmaSrc, /id:\s*windowModeBtn[\s\S]*?WindowMode\.floating \? "\\u\{F0137\}" : "\\u\{F0574\}"[\s\S]*?DesktopData\.act\("window-mode",\s*\["toggle"\]\)/, 'PlasmaPanel includes Tiling/Floating WindowMode switcher button');
    assert.match(beosSrc, /id:\s*launchpadBtn[\s\S]*?text:\s*"\\u\{F003B\}"[\s\S]*?deskbarWindow\.openPanel\("launchpad"\)/, 'BeosDeskbar vertical header includes Launchpad grid button');
    assert.match(beosSrc, /id:\s*hLaunchpadBtn[\s\S]*?text:\s*"\\u\{F003B\}"[\s\S]*?deskbarWindow\.openPanel\("launchpad"\)/, 'BeosDeskbar horizontal/mini bar includes Launchpad grid button');
}

{
    const appearancePy = fs.readFileSync(path.join(repoRoot, 'lib/oninix_desktop/appearance.py'), 'utf8');
    const pyMatch = appearancePy.match(/PLASMA_TRAY_ITEMS\s*=\s*\{([^}]*)\}/);
    assert.ok(pyMatch, 'appearance.py defines PLASMA_TRAY_ITEMS');
    const pyItems = [...pyMatch[1].matchAll(/'([\w-]+)'/g)].map(m => m[1]).sort();
    const qmlMatch = shellSrc.match(/plasmaAllTrayItems:\s*\[([^\]]*)\]/);
    assert.ok(qmlMatch, 'ShellLayout defines plasmaAllTrayItems');
    const qmlItems = [...qmlMatch[1].matchAll(/"([\w-]+)"/g)].map(m => m[1]).sort();
    assert.deepEqual(pyItems, qmlItems, 'PLASMA_TRAY_ITEMS in appearance.py matches ShellLayout.qml');
    assert.ok(!pyItems.includes('backups'), 'Plasma tray has no backups item');
    assert.doesNotMatch(kickoffSrc, /\/Projects/, 'Kickoff places stay on standard XDG folders');
    assert.match(kickoffSrc, /title: "Home"/, 'Kickoff places include Home');
    const plasmaSrc = readBar('PlasmaLogic.js');
    for (const place of ['Documents', 'Downloads', 'Pictures', 'Music', 'Videos']) {
        assert.match(plasmaSrc, new RegExp(`title: "${place}"`), `Kickoff places include ${place}`);
    }
}

{
    const deskbar = readBar('BeosDeskbar.qml');
    const barPopup = readBar('BarPopup.qml');
    const menu = readBar('BeosMenu.qml');
    assert.match(deskbar, /readonly property string popupEdge: Beos\.popupEdge\(ShellLayout\.beosMode, edge\)/);
    assert.match(deskbar, /readonly property int popupClearance: Beos\.popupClearance\(ShellLayout\.beosMode, geom\)/);
    assert.match(deskbar, /id: revealStrip[\s\S]*?width: deskbarWindow\.revealGeometry\.width/);
    assert.match(barPopup, /readonly property string barEdge: barWindow \? \(barWindow\.popupEdge \|\| barWindow\.edge/);
    assert.match(barPopup, /readonly property string sideEdge: Dock\.isVertical\(barEdge\)/);
    assert.match(menu, /readonly property string edge: barWindow \? \(barWindow\.popupEdge \|\| barWindow\.edge\)/);
    assert.match(menu, /readonly property bool openLeftOfBar: barEdge === "right"/);
    assert.match(menu, /right: openLeftOfBar \? \(sideBar \? clearance : 0\)/);
    assert.match(menu, /implicitWidth: Math\.min\(availableWidth,/);
    assert.match(menu, /id: primaryPane\s*Layout\.preferredWidth: root\.primaryWidth/);
    assert.match(menu, /Layout\.preferredWidth: root\.submenuWidth/);
    assert.match(kickoffSrc, /implicitWidth: Math\.min\(Shared\.DesktopStyle\.px\(640\), Math\.max\(1, screenWidth - sideReserve - Shared\.DesktopStyle\.space3\)\)/);
    assert.doesNotMatch(kickoffSrc, /implicitWidth: Math\.max\(Shared\.DesktopStyle\.px\(280\)/, 'Kickoff never forces a floor wider than the screen');
    assert.match(kickoffSrc, /Layout\.preferredWidth: Math\.min\(Shared\.DesktopStyle\.px\(176\), Math\.floor\(root\.implicitWidth \/ 2\)\)/);
    assert.match(menu, /readonly property int availableWidth: Math\.max\(1,/);
    assert.doesNotMatch(menu, /availableWidth: Math\.max\(Shared\.DesktopStyle\.px\(160\)/);
    assert.match(menu, /readonly property bool stackSubmenu: availableWidth < Shared\.DesktopStyle\.px\(248\) \+ Shared\.DesktopStyle\.px\(120\)/);
    assert.match(menu, /submenuWidth: stackSubmenu \? primaryWidth/);
    assert.match(menu, /GridLayout \{\s*id: menuRowWrap[\s\S]*?columns: root\.stackSubmenu \? 1 : 2/);
    const menuWidths = (screenWidth, clearance) => {
        const availableWidth = Math.max(1, screenWidth - clearance - 2 * 4);
        const stack = availableWidth < 248 + 120;
        const primaryWidth = Math.min(248, availableWidth);
        const submenuWidth = stack ? primaryWidth : Math.min(272, availableWidth - primaryWidth);
        return { availableWidth, stack, total: Math.min(availableWidth, primaryWidth + (stack ? 0 : submenuWidth)) };
    };
    for (const [w, c] of [[320, 212], [400, 212], [360, 0], [1920, 212]]) {
        const m = menuWidths(w, c);
        assert.ok(m.total <= m.availableWidth && m.total + c <= w, `BeosMenu fits ${w}px with ${c}px bar`);
    }
    assert.equal(menuWidths(400, 0).stack, false);
    assert.equal(menuWidths(360, 0).stack, true);
    assert.equal(menuWidths(1920, 212).stack, false);
    assert.match(kickoffSrc, /Plasma\.userDirPlaces\(root\.homeDir, root\.userDirsText, root\.userDirEnv\)/);
    assert.match(kickoffSrc, /FileView \{\s*path: root\.userDirsPath/);
    const userDirs = [
        'XDG_DESKTOP_DIR="$HOME/Desktop"',
        '# comment',
        'XDG_DOCUMENTS_DIR="$HOME/Dokumente"',
        'XDG_DOWNLOAD_DIR="/data/dl/"',
        'XDG_MUSIC_DIR="$HOME"',
        'XDG_VIDEOS_DIR="relative/bad"',
    ].join('\n');
    const places = plain(plasma.userDirPlaces('/home/u', userDirs, { XDG_PICTURES_DIR: '$HOME/Bilder', XDG_DOCUMENTS_DIR: '' }));
    assert.deepEqual(places.map(p => [p.title, p.path]), [
        ['Documents', '/home/u/Dokumente'],
        ['Downloads', '/data/dl'],
        ['Pictures', '/home/u/Bilder'],
        ['Videos', '/home/u/Videos'],
    ], 'Kickoff places follow user-dirs.dirs and env, skip dirs disabled as $HOME, fall back to defaults');
    assert.deepEqual(plain(plasma.userDirPlaces('/home/u', '', {})).map(p => p.path),
        ['/home/u/Documents', '/home/u/Downloads', '/home/u/Pictures', '/home/u/Music', '/home/u/Videos']);
    const barLeftMatch = barPopup.match(/readonly property real barLeftX: ([\s\S]*?)\n    readonly property/);
    assert.ok(barLeftMatch, 'BarPopup defines barLeftX');
    assert.match(barPopup, /Dock\.cardLeft\(barLeftX \+ anchorX,/);
    assert.match(barPopup, /Math\.min\(body\.width, barLeftX \+ anchorX - viewLeft - body\.x\)/);
    assert.doesNotMatch(barPopup, /barWindow\?\.margins\.left \?\? 0\) \+ anchorX/);
    const dock = loadLib('DockLogic.js');
    const barLeftX = new Function('barWindow', 'screenWidth', `return ${barLeftMatch[1]}`);
    const screenWidth = 2560;
    const miniGeom = beos.deskbarGeometry('mini', 'right', 212, 'auto', 1440, px2);
    const anchorsFor = edge => ({ top: true, bottom: true, left: !beos.isVertical(edge) || edge === 'left', right: !beos.isVertical(edge) || edge === 'right' });
    const popupLeft = (edge, anchorX) => {
        const win = { anchors: anchorsFor(edge), width: miniGeom.width, margins: { left: 0, right: 0 } };
        const center = barLeftX(win, screenWidth) + anchorX;
        return Math.round(dock.cardLeft(center, 360, screenWidth, 8, 8));
    };
    assert.match(deskbar, /left: !vertical \|\| edge === "left"\n\s*right: !vertical \|\| edge === "right"/);
    assert.equal(beos.popupEdge('mini', 'right'), 'top', 'mini on right uses a top popup edge, so BarPopup positions horizontally');
    const rightX = popupLeft('right', 40);
    assert.ok(rightX > screenWidth / 2, `mini on right opens BarPopup near the right edge (x=${rightX})`);
    assert.equal(rightX, screenWidth - miniGeom.width + 40 - 180);
    assert.equal(popupLeft('left', 40), 8, 'mini on left still opens near the left edge');
    assert.equal(barLeftX({ anchors: { left: true, right: true }, width: screenWidth, margins: { left: 12, right: 12 } }, screenWidth), 12);
    assert.equal(barLeftX({ anchors: { left: false, right: true }, width: 300, margins: { right: 10 } }, screenWidth), screenWidth - 310);
    assert.equal(barLeftX(null, screenWidth), 0);
}

console.log('beos-plasma: all 9 sections passed');
