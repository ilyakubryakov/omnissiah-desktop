const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
function load(file) {
    const source = read(file).replace('.pragma library', '');
    const context = vm.createContext({});
    vm.runInContext(source, context);
    return context;
}

{
    const panel = read('bar/ToolsPanel.qml');
    const groups = vm.runInNewContext(panel.match(/readonly property var groups: (\[[\s\S]*?^    \])/m)[1]);
    assert.deepEqual(Array.from(groups, g => g.title), ['Desktop', 'System']);
    const tiles = Array.from(groups, g => Array.from(g.tiles)).reduce((left, right) => left.concat(right), []);
    assert.ok(tiles.every(tile => tile.label && tile.command.length >= 2));
    const shell = read('shell.qml');
    for (const kind of ['overview', 'clipboard']) {
        assert.ok(tiles.some(tile => tile.command.join(' ') === 'oninix-shell ipc call tools toggle ' + kind));
        assert.ok(shell.includes('tool === "' + kind + '"'));
    }
    assert.match(shell, /target: "tools"/);
    for (const name of ['bar/BarWindow.qml', 'bar/OmarchyTopBar.qml']) {
        assert.match(read(name), /id: toolsPopup[\s\S]+?catchBarClicks: true[\s\S]+?ToolsPanel \{/);
        assert.match(read(name), /glyph: "\\u\{F1064\}"\s+Accessible\.name: "Tools"/, name + ': crossed tools glyph');
    }
    const card = read('bar/ControlCenterCard.qml');
    assert.doesNotMatch(card, /ToolsPanel|title: "Tools"|Mpris|lock-session|"power"/);
}

{
    const { bindHint } = load('ShortcutLogic.js');
    const description = 'project contexts: switch to a project';
    const binds = [
        { description: 'another project action', modmask: 64, key: 'P' },
        { description, modmask: 64 | 8, key: 'x' },
    ];
    assert.equal(bindHint(binds, description), 'Super+Alt+X');
    assert.equal(bindHint([{ description, modmask: 4 | 1, key: 'Return' }], description), 'Ctrl+Shift+Enter');
    assert.equal(bindHint([{ description, modmask: 64 | 4 | 8 | 1, key: 'x' }], description), 'Super+Ctrl+Alt+Shift+X');
    const range = 'switch to workspace (1..0)';
    assert.equal(bindHint([{ description: range, modmask: 64, key: '1' }], range), 'Super+1…0');
    assert.equal(bindHint([{ description, modmask: 0, key: '', keycode: 107 }], description), 'Code 107');
    assert.equal(bindHint(binds, ''), '');
    assert.equal(bindHint(binds, 'unbound'), '');
    assert.equal(bindHint({}, description), '');
}

{
    const briefing = read('bar/PanelBriefing.qml');
    const started = [];
    const ui = vm.createContext({viewers: {ai: []}, active: true, refresh: () => started.push('refresh')});
    vm.runInContext(briefing.match(/^    function watch\([^\n]*\) \{[\s\S]*?^    \}/m)[0], ui);
    vm.runInContext(briefing.match(/^    function wanted\(kind\) \{[^\n]*\}$/m)[0], ui);
    const chip = {}, second = {};
    assert.equal(ui.wanted('ai'), false);
    ui.watch('ai', chip, true); ui.watch('ai', chip, true);
    assert.equal(ui.viewers.ai.length, 1);
    assert.equal(ui.wanted('ai'), true);
    assert.deepEqual(started, ['refresh']);
    ui.watch('ai', second, true);
    assert.deepEqual(started, ['refresh']);
    ui.watch('ai', chip, false);
    assert.equal(ui.wanted('ai'), true);
    ui.watch('ai', second, false);
    assert.equal(ui.wanted('ai'), false);
    ui.watch('ai', chip, true); ui.active = false;
    assert.equal(ui.wanted('ai'), false);
    assert.match(briefing, /if \(wanted\("ai"\) && !usageFetch\.running\)/);
    assert.match(briefing, /root\.wanted\("ai"\)/);
    const idle = read('bar/IdleBriefing.qml');
    assert.match(idle, /PanelBriefing\.watch\("ai", aiSeg, visible\)/);
    assert.match(idle, /active: root\.showAi; visible: active/);
}

{
    const source = read('bar/SystemSounds.qml');
    const button = read('bar/SystemSoundsButton.qml');
    const notifications = [], deferred = [];
    const state = vm.createContext({
        audio: {}, pending: '', known: true, on: true, error: '', helper: 'audio-helper',
        Quickshell: {execDetached: args => notifications.push(args.at(-1))},
        Qt: {callLater: fn => deferred.push(fn)},
    });
    state.root = state;
    Object.defineProperty(state, 'busy', {get: () => !!state.pending});
    for (const method of ['request', 'toggle', 'finish'])
        vm.runInContext(source.match(new RegExp(`^    function ${method}\\([^\\n]*\\) \\{[\\s\\S]*?^    \\}`, 'm'))[0], state);
    vm.runInContext(source.match(/^    (function refresh\(\) \{.*\})$/m)[1], state);
    assert.match(source, /^pragma Singleton/m);
    assert.match(button, /enabled: SystemSounds\.known && !SystemSounds\.busy/);
    state.toggle();
    assert.equal(state.audio.command.at(-1), 'off');
    assert.equal(state.busy, true);
    state.refresh();
    state.toggle();
    assert.equal(state.audio.command.at(-1), 'off');
    assert.equal(deferred.length, 0);
    state.finish(1, '{"error":"WirePlumber rejected the setting"}');
    assert.deepEqual(notifications, ['WirePlumber rejected the setting']);
    assert.equal(state.known, false);
    deferred.shift()();
    assert.equal(state.audio.command.at(-1), 'status');
    state.finish(0, '{"on":true}');
    assert.ok(state.known && state.on);
    assert.equal(state.error, notifications[0]);
    state.toggle();
    state.finish(0, '{"on":false}');
    deferred.shift()();
    state.finish(0, '{"on":false}');
    assert.ok(state.known && !state.on);
    assert.equal(notifications.length, 1);
}

{
    const source = read('bar/IdleBriefing.qml');
    const sample = source.match(/function quotaSample[\s\S]*?\n    \}/)[0];
    const stale = {stale: true, error: 'Usage update unavailable', windows: [{usedPercent: 99}]};
    const samples = [stale, {windows: [{usedPercent: 99}]}, {windows: [{usedPercent: 85}]}, {}];
    const readQuota = vm.runInNewContext(`${sample}\nquotaSample`, {PanelBriefing: {
        chipStale: data => !!data.stale, chipLimit: data => data.windows?.[0],
    }});
    assert.deepEqual(samples.map(data => {
        const {used, level} = readQuota(data, 'max'); return [used, level];
    }), [[-1, 'stale'], [99, 'bad'], [85, 'warn'], [-1, 'stale']]);
    assert.equal(stale.windows[0].usedPercent, 99);
    assert.match(source, /usageBlock\.usageData\.error \|\|/);
    assert.match(source, /value: u\.used >= 0 \? [^\n]* : '--'/);
}

{
    const briefing = read('bar/PanelBriefing.qml');
    const visibleWindows = briefing.match(/function visibleWindows\(data\) \{[\s\S]*?\n    \}/)[0];
    const tightest = briefing.match(/function tightest\(data\) \{[\s\S]*?\n    \}/)[0];
    const chipLimit = briefing.match(/function chipLimit\(data, kind\) \{[\s\S]*?\n    \}/)[0];
    const pickCtx = vm.runInNewContext(`${visibleWindows}\n${tightest}\n${chipLimit}\n({visibleWindows, chipLimit})`);
    const pick = pickCtx.chipLimit;
    const windows = [{windowMinutes: 300, usedPercent: 12}, {windowMinutes: 10080, usedPercent: 20},
        {windowMinutes: 300, usedPercent: 40, label: 'other'}];
    assert.equal(pick({windows}, 'short').usedPercent, 40);
    assert.equal(pick({windows}, 'long').usedPercent, 20);
    assert.equal(pick({windows}, 'max').usedPercent, 40);
    assert.equal(pick({windows: [windows[1]]}, 'short').usedPercent, 20);
    assert.equal(pick({}, 'long'), null);
    const agyWindows = [
        {windowMinutes: 300, label: 'Gemini', usedPercent: 45, resetsAt: 2000},
        {windowMinutes: 10080, label: 'Gemini', usedPercent: 11, resetsAt: 9000},
        {windowMinutes: 300, label: 'Claude/GPT', usedPercent: 0, resetsAt: null, unused: true},
        {windowMinutes: 10080, label: 'Claude/GPT', usedPercent: 0, resetsAt: null, unused: true},
    ];
    assert.deepEqual(Array.from(pickCtx.visibleWindows({windows: agyWindows}), w => w.label), ['Gemini', 'Gemini']);
    const mixedGroup = [
        {windowMinutes: 300, label: 'Gemini', usedPercent: 45, resetsAt: 500},
        {windowMinutes: 10080, label: 'Gemini', usedPercent: 0, resetsAt: null, unused: true},
        {windowMinutes: 300, label: 'Claude/GPT', usedPercent: 0, resetsAt: null, unused: true},
    ];
    assert.equal(pick({windows: mixedGroup}, 'long').windowMinutes, 10080);
    const agyReversedUnused = [
        {windowMinutes: 300, label: 'Claude/GPT', usedPercent: 0, resetsAt: null, unused: true},
        {windowMinutes: 10080, label: 'Claude/GPT', usedPercent: 0, resetsAt: null, unused: true},
        {windowMinutes: 300, label: 'Gemini', usedPercent: 0, resetsAt: null, unused: true},
        {windowMinutes: 10080, label: 'Gemini', usedPercent: 0, resetsAt: null, unused: true},
    ];
    assert.deepEqual(Array.from(pickCtx.visibleWindows({windows: agyReversedUnused}), w => w.label), ['Gemini', 'Gemini']);
    const agyUsed3p = agyWindows.map(w => w.label === 'Claude/GPT' ? {...w, usedPercent: 15, unused: false} : w);
    assert.equal(pickCtx.visibleWindows({windows: agyUsed3p}).length, 4);
    const staleFn = briefing.match(/function chipStale\(data, limit\) \{[\s\S]*?\n    \}/)[0];
    const chipStale = vm.runInNewContext(`${staleFn}\nchipStale`, {stale: data => !!data.old, clock: 1000});
    assert.equal(chipStale({}, {resetsAt: 2000}), false);
    assert.equal(chipStale({}, {resetsAt: 900}), true);
    assert.equal(chipStale({old: true}, {resetsAt: 2000}), true);
    assert.equal(chipStale({}, null), false);
    const periodFn = briefing.match(/function period\(minutes\) \{[\s\S]*?\n    \}/)[0];
    const titleFn = briefing.match(/function windowTitle\(window\) \{[\s\S]*?\n    \}/)[0];
    const resetFn = briefing.match(/function resetText\(window\) \{[\s\S]*?\n    \}/)[0];
    const helpers = vm.runInNewContext(`${periodFn}\n${titleFn}\n${resetFn}\n({windowTitle, resetText})`, {
        clock: 1000, Qt: {formatDateTime: () => 'Wed 16:00'}
    });
    assert.equal(helpers.windowTitle({windowMinutes: 300, label: 'Gemini'}), '5h · Gemini');
    assert.equal(helpers.windowTitle({windowMinutes: 10080, label: 'All models'}), '7d');
    assert.equal(helpers.windowTitle({windowMinutes: 10080, label: 'codex'}), '7d');
    assert.equal(helpers.resetText({usedPercent: 0, unused: true, resetsAt: null}), 'Starts on first use');
    assert.equal(helpers.resetText({usedPercent: 0, resetsAt: null}), 'Reset time unavailable');
    assert.equal(helpers.resetText({usedPercent: 12, resetsAt: null}), 'Reset time unavailable');
    const providerOrder = [...briefing.match(/providers:\s*\[[\s\S]*?\]/)[0].matchAll(/id:\s*'([^']+)'/g)].map(m => m[1]);
    assert.deepEqual(providerOrder.slice(0, 3), ['google', 'claude', 'codex']);
    assert.match(briefing, /id:\s*'google',\s*label:\s*'Antigravity',\s*glyph:\s*'\\u\{F0674\}'/);
    const idle = read('bar/IdleBriefing.qml');
    assert.match(idle, /usedRounded: Math\.max\(0, Math\.min\(100, Math\.round\(modelData\.usedPercent\)\)\)/);
    assert.match(idle, /\(100 - quotaRow\.usedRounded\) \+ '% remaining/);
    assert.match(idle, /'Panel: ' \+ PanelBriefing\.windowTitle\(usageBlock\.panelWindow\)/);
    const shown = idle.match(/function selectedProviders[^\n]+/)[0];
    const choose = vm.runInNewContext(`${shown}\nselectedProviders`);
    const providers = ['codex', 'claude', 'google'].map(id => ({id, used: id === 'claude' ? 100 : 27}));
    assert.deepEqual(choose(providers, []), []);
    assert.deepEqual(choose(providers, ['codex']), [providers[0]]);
    assert.deepEqual(choose(providers, ['google', 'codex']), [providers[0], providers[2]]);
    assert.deepEqual(choose(providers, providers.map(p => p.id)), providers);
    assert.match(idle, /glyph: meters\.length \? "" : '\\u\{F06A9\}'/);
    assert.match(idle, /text: usageBlock\.pinned \? 'Pinned' : 'Pin'/);
    assert.match(idle, /Accessible\.checked: usageBlock\.pinned/);
    assert.match(idle, /ShellPrefs\.setAiPin\(usageBlock\.modelData\.id, !usageBlock\.pinned\)/);

    const prefs = read('bar/ShellPrefs.qml');
    const readFn = name => prefs.match(new RegExp(`function ${name}[^]*?\\n    \\}`))[0];
    const preview = vm.runInNewContext(`${readFn('aiChipPrefs')}\n${readFn('aiChipPreview')}\naiChipPreview`);
    const pin = (id, enabled) => ['ai-chip-pin', {id, enabled}];
    const state = (saved, ...queued) => JSON.parse(JSON.stringify(preview(saved, [null, ...queued])));
    assert.deepEqual(state({pinned: 'codex', window: 'long'}), {pinned: ['codex'], window: 'long'});
    assert.deepEqual(state({pinned: ['claude'], window: 'short'}, pin('google', true), pin('codex', true),
        ['ai-chip', {window: 'long'}], pin('claude', false)), {pinned: ['codex', 'google'], window: 'long'});
    assert.deepEqual(state({pinned: ['claude'], window: 'max'}, pin('codex', true), pin('claude', false),
        pin('codex', false)), {pinned: [], window: 'max'});
}

{
    assert.ok(!fs.existsSync(path.join(__dirname, '../bar/AuthPrompt.qml')));
    assert.doesNotMatch(read('shell.qml'), /\bAuthPrompt\s*\{/);
    const desktopNix = fs.readFileSync(path.join(__dirname, '../../../nix/modules/desktop.nix'), 'utf8');
    assert.match(desktopNix, /oninix-polkit-agent = \{[\s\S]*?polkit-kde-authentication-agent-1/);
}
console.log('Tools panel: desktop tools, AI chip quotas, system sounds and polkit guard passed');
