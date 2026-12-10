const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const n = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname, '../bar/NotificationLogic.js'), 'utf8').replace('.pragma library', ''), n);

const item = (id, app, summary) => ({ id, app_name: app, summary });
const current = [item(9, 'Slack', 'New message in bots')];
const history = [item(9, 'Slack', 'New message in bots'), item(7, 'Slack', 'New message in bots'), item(8, 'Telegram', 'Chat'), item(3, 'Slack', 'New message in bots')];
const now = new Date(2026, 11, 5, 12, 0).getTime();
const at = (day, hour, minute) => new Date(2026, 11, day, hour, minute || 0).getTime() / 1000;
const shape = model => Object.fromEntries(['attention', 'today', 'earlier', 'quiet'].map(section =>
    [section, Array.from(model[section], stack => [stack.title, stack.count, Array.from(stack.rows, row => row.notification.id + (row.count > 1 ? 'x' + row.count : ''))])]));
{
    const flat = n.stacks(current, history, now);
    assert.equal(flat.flat, true, 'no arrival times: one flat list');
    assert.deepEqual(shape(flat), {attention: [], today: [['Slack', 3, ['9x3']], ['Telegram', 1, ['8']]], earlier: [], quiet: []});
    assert.deepEqual(Array.from(flat.today[0].rows[0].ids), ['9', '7', '3']);
    assert.deepEqual(Array.from(flat.today[0].ids), ['9', '7', '3'], 'clearing a stack carries every id');
    assert.equal(flat.today[0].live, true);
    assert.equal(flat.today[0].rows[0].live, true);
    assert.equal(flat.today[1].live, false);
    assert.equal(flat.count, 4);
    const empty = n.stacks([], [], now);
    assert.equal(empty.count, 0);
    assert.deepEqual(shape(empty), {attention: [], today: [], earlier: [], quiet: []});
}
{
    const timed = (id, app, summary, time, extra) => Object.assign({id, app_name: app, summary, time}, extra || {});
    const live = [
        timed(20, 'KDE Connect', 'Bank', at(5, 10, 24), {tier: 'important', body: 'Confirm payment 12.40 EUR'}),
        timed(19, 'Telegram', 'Anna', at(5, 10, 21)),
        timed(18, 'crash-watch', 'kwin crashed', at(5, 10, 20), {tier: 'critical', urgency: 'critical'}),
    ];
    const old = [
        timed(17, 'Telegram', 'Work chat', at(5, 10, 2)), timed(16, 'Telegram', 'Work chat', at(5, 10, 1)),
        timed(15, 'Telegram', 'Anna', at(5, 9, 40)),
        timed(14, 'KDE Connect', 'Telegram', at(5, 9, 0), {body: 'Anna: see you at five'}),
        timed(13, 'KDE Connect', 'Telegram', at(5, 8, 59), {body: 'Anna: ok'}),
        timed(12, 'KDE Connect', 'Gmail', at(5, 8, 0), {body: 'Invoice'}),
        timed(11, 'Screenshot', 'Screenshot copied', at(5, 0, 0)),
        timed(10, 'Telegram', 'Anna', at(4, 23, 59)),
        timed(9, 'crash-watch', 'kwin crashed', at(4, 20, 0), {tier: 'critical', urgency: 'critical'}),
        timed(8, 'Slack', 'Digest', at(5, 9, 0), {tier: 'quiet'}), timed(7, 'Slack', 'Digest', at(4, 9, 0), {tier: 'quiet'}),
        timed(6, 'Mail', 'Old mail', 0),
        timed(5, 'KDE Connect', 'Bank', at(4, 8, 0), {tier: 'important', body: 'Confirm payment 3.00 EUR'}),
    ];
    const model = n.stacks(live, old, now);
    assert.equal(model.flat, false);
    assert.deepEqual(shape(model), {
        attention: [['KDE Connect · Bank', 1, ['20']], ['crash-watch', 1, ['18']]],
        today: [['Telegram', 4, ['19x2', '17x2']], ['KDE Connect · Telegram', 2, ['14', '13']],
                ['KDE Connect · Gmail', 1, ['12']], ['Screenshot', 1, ['11']]],
        earlier: [['Telegram', 1, ['10']], ['crash-watch', 1, ['9']], ['Mail', 1, ['6']], ['KDE Connect · Bank', 1, ['5']]],
        quiet: [['Slack', 2, ['8x2']]],
    });
    assert.equal(model.count, 16);
    assert.deepEqual(Array.from(model.today[0].ids), ['19', '17', '16', '15']);
    assert.equal(model.today[0].time, at(5, 10, 21), 'a stack is as new as its newest card');
    assert.equal(n.headline(old[3]), 'Anna: see you at five');
    assert.equal(n.detail(old[3]), '');
    assert.equal(n.headline(live[1]), 'Anna');
    assert.equal(n.sender({app_name: 'KDE Connect'}).title, 'KDE Connect');
    assert.equal(n.sender({}).title, 'Application');
    assert.deepEqual(Array.from(model.today, n.shadowEdges), [1, 1, 0, 0]);
    assert.equal(n.shadowEdges({rows: [1, 2, 3, 4]}), 2);
    assert.deepEqual(Array.from(n.preview(model, 3), stack => stack.title), ['KDE Connect · Bank', 'Telegram', 'crash-watch']);
    assert.ok(!Array.from(n.preview(model, 99), stack => stack.title).includes('Slack'));
    {
        const act = (id, tier) => timed(id, 'KDE Connect', 'Bank', at(5, 11, id - 30), {tier, body: 'Confirm payment', actions: {yes: 'Approve'}});
        const answerable = n.stacks([act(33, 'important'), act(32, 'important'), act(31, 'normal'), act(30, 'normal'),
                                     timed(29, 'Telegram', 'Anna', at(5, 9, 0))],
                                    [timed(28, 'KDE Connect', 'Bank', at(5, 8, 0), {body: 'Confirm payment', actions: {yes: 'Approve'}}),
                                     timed(27, 'KDE Connect', 'Bank', at(5, 7, 0), {body: 'Confirm payment', actions: {yes: 'Approve'}})], now);
        assert.deepEqual(shape(answerable).attention, [['KDE Connect · Bank', 1, ['33']], ['KDE Connect · Bank', 1, ['32']]]);
        assert.deepEqual(shape(answerable).today, [['KDE Connect · Bank', 1, ['31']], ['KDE Connect · Bank', 1, ['30']],
                                                   ['Telegram', 1, ['29']], ['KDE Connect · Bank', 2, ['28x2']]]);
        const keys = Array.from(answerable.attention.concat(answerable.today), stack => stack.key);
        assert.equal(new Set(keys).size, keys.length, 'stack keys are unique');
        const again = n.stacks([act(33, 'important'), act(32, 'important'), act(31, 'normal'), act(30, 'normal'),
                                timed(29, 'Telegram', 'Anna', at(5, 9, 0))], [], now);
        assert.deepEqual(Array.from(again.attention, stack => stack.rows[0].key), Array.from(answerable.attention, stack => stack.rows[0].key));
        assert.ok(answerable.today.every(stack => stack.rows.every(row => typeof row.key === 'string' && row.key)));
    }
    {
        const fail = (id, body) => timed(id, 'backup', 'Sync failed', at(5, 11, id), {tier: 'important', body});
        const both = n.stacks([fail(41, 'vm disk'), fail(40, 'projects'), timed(39, 'crash-watch', 'Crash', at(5, 10), {tier: 'critical'}),
                               timed(38, 'crash-watch', 'Crash', at(5, 9), {tier: 'critical'})], [], now);
        assert.deepEqual(shape(both).attention, [['backup', 1, ['41']], ['backup', 1, ['40']], ['crash-watch', 1, ['39']], ['crash-watch', 1, ['38']]]);
        assert.deepEqual(Array.from(both.attention, stack => Array.from(stack.ids)), [['41'], ['40'], ['39'], ['38']]);
        const key = n.editorKey(':1.5', 41);
        assert.equal(n.rowEdited(both.attention[0].rows[0], ':1.5', key), true);
        assert.equal(n.rowEdited(both.attention[1].rows[0], ':1.5', key), false);
        const later = n.stacks([], [fail(41, 'vm disk'), fail(40, 'projects')], now);
        assert.notEqual(later.today[0].rows[0].key, both.attention[0].rows[0].key, 'the row key did change');
        assert.equal(n.rowEdited(later.today[0].rows[0], ':1.5', key), true);
        assert.equal(n.rowEdited(later.today[0].rows[0], ':1.6', key), false);
        assert.equal(n.rowEdited(later.today[0].rows[0], ':1.5', ''), false);
    }
    {
        const long = {id: 1, app_name: 'KDE Connect', summary: 'Telegram', body: 'Anna: first line\nsecond line\nthird line'};
        assert.equal(n.headline(long), 'Anna: first line');
        assert.equal(n.detail(long), 'second line\nthird line');
        const other = {...long, id: 2, body: 'Anna: first line\nanother ending'};
        const pair = n.stacks([], [long, other, {...long, id: 3}], now);
        assert.deepEqual(shape(pair).today, [['KDE Connect · Telegram', 3, ['3x2', '2']]]);
        assert.equal(n.headline({app_name: 'KDE Connect', summary: 'Telegram', body: ''}), 'Telegram');
        const cardSource = fs.readFileSync(path.join(__dirname, '../bar/NotificationBody.qml'), 'utf8');
        assert.match(cardSource, /maximumLineCount: root\.compact \? 2 : root\.from\.relayed \? 12 : 4/);
    }
    {
        const local = (y, m, d, h, min) => new Date(y, m - 1, d, h, min || 0).getTime();
        assert.equal(n.timeLabel(local(2025, 10, 26, 0, 30) / 1000, local(2025, 10, 27, 12)), 'Yesterday');
        assert.equal(n.timeLabel(local(2025, 10, 25, 23, 30) / 1000, local(2025, 10, 27, 12)), '25 Oct');
        assert.equal(n.timeLabel(local(2025, 3, 29, 23, 30) / 1000, local(2025, 3, 31, 12)), '29 Mar');
        assert.equal(n.timeLabel(local(2025, 3, 30, 0, 30) / 1000, local(2025, 3, 31, 12)), 'Yesterday');
        assert.equal(n.timeLabel(local(2025, 3, 30, 4, 30) / 1000, local(2025, 3, 30, 12)), '04:30');
    }
    const next = n.stacks(live, old, now + 86400000);
    assert.deepEqual(Array.from(next.today), []);
    assert.equal(next.attention.length, 2, 'attention does not depend on the day');
    assert.deepEqual(Array.from(next.earlier.slice(0, 2), stack => [stack.title, stack.count]), [['Telegram', 5], ['KDE Connect · Telegram', 2]]);
    assert.equal(n.timeLabel(at(5, 9, 5), now), '09:05');
    assert.equal(n.timeLabel(at(4, 23, 59), now), 'Yesterday');
    assert.equal(n.timeLabel(at(1, 8), now), '1 Dec');
    assert.equal(n.timeLabel(0, now), '');
    assert.equal(n.timeLabel(undefined, now), '');
}

const rules = [{ app: 'Slack', summary: '', tier: 'quiet' }, { app: 'Slack', summary: 'Mention', tier: 'important' }];
assert.equal(n.ruleTier(rules, 'Slack', ''), 'quiet');
assert.equal(n.ruleTier(rules, 'Slack', 'Mention'), 'important');
assert.equal(n.ruleTier(rules, 'Slack', 'Other'), 'normal');
assert.equal(n.tierLabel('normal'), '');
console.log('Notifications: stacks per sender, time sections, attention, quiet and rule scopes passed');
assert.deepEqual(Array.from(n.links('<a href="https://example.org/?a=1&amp;b=2">link</a> javascript:bad https://example.org/?a=1&amp;b=2')), ['https://example.org/?a=1&b=2']);
assert.equal(n.verificationCode('Security code', 'Your code is 123456'), '123456');
assert.equal(n.verificationCode('Invoice', '123456'), '');
assert.equal(n.plainText('<b>Hello</b> &amp; goodbye'), 'Hello & goodbye');

const monitor = { id: 1, activeWorkspace: { id: 5 }, specialWorkspace: { id: 0 } };
const fullscreen = { monitor: 1, workspace: { id: 5 }, mapped: true, fullscreen: 2 };
assert.equal(n.fullscreenOn([fullscreen], monitor), true);
assert.equal(n.fullscreenOn([{ ...fullscreen, fullscreen: 3 }], monitor), true);
assert.equal(n.fullscreenOn([{ ...fullscreen, class: 'org.quickshell', title: 'Music visualizer' }], monitor), false);
assert.equal(n.fullscreenOn([{ ...fullscreen, fullscreen: 1, fullscreenClient: 2 }], monitor), false);
assert.equal(n.fullscreenOn([{ ...fullscreen, hidden: true }], monitor), false);
assert.equal(n.fullscreenOn([{ ...fullscreen, mapped: false }], monitor), false);
assert.equal(n.fullscreenOn([fullscreen], { ...monitor, id: 2 }), false);
assert.equal(n.fullscreenOn([fullscreen], { ...monitor, activeWorkspace: { id: 6 } }), false);
const withSpecial = { ...monitor, specialWorkspace: { id: -99 } };
assert.equal(n.fullscreenOn([fullscreen], withSpecial), false);
assert.equal(n.fullscreenOn([{ ...fullscreen, workspace: { id: -99 } }], withSpecial), true);
console.log('Notifications: real fullscreen on the destination output and its visible workspace passed');

{
    const popups = fs.readFileSync(path.join(__dirname, '../bar/NotificationPopups.qml'), 'utf8');
    assert.match(popups, /^    readonly property var visibleRows: Logic\.popupRows\(rows, fullscreen, prefs\.placement, prefs\.order\)$/m);
    const rows = [
        {id: 3, urgency: 'critical', tier: 'critical'},
        {id: 2, urgency: 'normal', tier: 'important'},
        {id: 1, urgency: 'normal', tier: 'normal'},
    ];
    assert.deepEqual(Array.from(n.popupRows(rows, true, 'top-right', 'edge')), rows.slice(0, 2));
    assert.deepEqual(Array.from(n.popupRows(rows, false, 'top-right', 'edge')), rows);
    assert.match(popups, /readonly property bool fullscreen: Logic\.fullscreenOn\(Hypr\.clients, Hypr\.monitors\.find\(m => m\.name === targetOutput\)\)/);
    assert.match(popups, /Binding \{ target: NotificationService; property: "fullscreen"; value: root\.fullscreen \}/);
    assert.match(popups, /readonly property var rows: NotificationService\.cards/);
}

{
    const life = (row, fullscreen) => n.arrival(Object.assign({tier: 'normal', timeout: -1}, row), !!fullscreen);
    assert.equal(life({}), 7000, 'the default');
    assert.equal(life({timeout: 21600000}), 21600000, "the sender's time, in milliseconds as on the bus");
    assert.equal(life({timeout: 0}), 0, 'the sender asked for no expiry');
    assert.equal(life({tier: 'critical', timeout: 3000}), 0, 'critical never expires');
    assert.equal(life({tier: 'important', timeout: 3000}), 0, 'important ignores the sender');
    assert.equal(life({tier: 'quiet'}), -1);
    assert.equal(life({tier: 'hidden', actions: {a: 'A'}}), -1);
    assert.equal(life({app_name: 'KDE Connect', actions: {accept: 'Accept'}, timeout: 5000}), 0, 'phone approvals persist');
    assert.equal(life({app_name: 'blueman', actions: {confirm: 'Confirm', deny: 'Deny'}}), 0, 'pairing waits for an answer');
    assert.equal(life({app_name: 'KDE Connect', timeout: 5000}), 5000, 'a plain phone notification expires');
    assert.equal(life({app_name: 'OniNix Updates', actions: {update: 'Update'}, timeout: 21600000}), 21600000);
    assert.equal(life({}, true), -1);
    assert.equal(life({timeout: 0}, true), 0);
    assert.equal(life({actions: {yes: 'Yes'}, timeout: 5000}, true), 5000);
    assert.equal(life({tier: 'important'}, true), 0);
    assert.equal(life({tier: 'critical'}, true), 0);

    const rows = [
        {id: 11, app_name: 'Slack', summary: 'Hi', tier: 'normal', body: 'newest'},
        {id: 10, app_name: 'backup', summary: 'Failed', tier: 'critical', urgency: 'critical'},
        {id: 9, app_name: 'Slack', summary: 'Hi', tier: 'normal', body: 'older'},
        {id: 7, app_name: 'KDE Connect', summary: 'Bank', tier: 'important'},
        {id: 6, app_name: 'Digest', summary: 'Weekly', tier: 'quiet'},
        {id: 5, app_name: 'KDE Connect', summary: 'Pair', tier: 'normal', actions: {accept: 'Accept'}},
        {id: 4, app_name: 'KDE Connect', summary: 'Pair', tier: 'normal', actions: {accept: 'Accept'}},
        {id: 3, app_name: 'backup', summary: 'Failed', tier: 'critical', urgency: 'critical'},
        {id: 2, app_name: 'Slack', summary: 'Hi', tier: 'normal', body: 'oldest'},
    ];
    const cards = state => Array.from(n.popupCards(rows, state), c => [c.id, c.count, Array.from(c.group_ids).join('+')]);
    assert.deepEqual(cards({}), [[11, 3, '11+9+2'], [10, 1, '10'], [7, 1, '7'], [5, 1, '5'], [4, 1, '4'], [3, 1, '3']]);
    assert.equal(n.popupCards(rows, {})[0].body, 'newest');
    assert.equal(n.popupCards(rows.slice().reverse(), {}).find(c => c.count === 3).body, 'newest', 'the card shows the newest repeat');
    assert.deepEqual(cards({dnd: true}), [[10, 1, '10'], [3, 1, '3']], 'do-not-disturb lets critical through');
    assert.deepEqual(cards({gaming: true}), [], 'gaming pauses every popup');
    assert.deepEqual(cards({dnd: true, gaming: true}), []);
    assert.equal(n.popupClick({resident: true}), 'none');
    assert.equal(rows[0].count, undefined, 'the live rows are not changed');
    assert.deepEqual(Array.from(n.popupCards([{id: 1, app_name: 'Slack', summary: 'Hi', tier: 'normal', restored: true},
        {id: 2, app_name: 'Slack', summary: 'Hi', tier: 'normal'}], {}), c => c.count), [1, 1]);
    assert.equal(n.popupClick({app_name: 'backup', urgency: 'critical', restored: true}), 'dismiss');

    assert.equal(n.uiId(12, 5), 12);
    assert.equal(n.uiId(0, 5), n.UNSTORED + 5);
    assert.equal(n.reference({row: 12, wire: 5}), 'r12');
    assert.equal(n.reference({row: 0, wire: 5}), '5');
    assert.equal(n.reference({row: 0, wire: 5, owner: ':1.23'}), ':1.23/5');
    const rules = [{app: 'Chat', summary: '', tier: 'hidden'}, {app: 'Chat', summary: 'Safe', tier: 'quiet'}];
    assert.equal(n.deliveryTier({app_name: 'Chat', summary: 'Safe'}, rules), 'quiet');
    assert.equal(n.deliveryTier({app_name: 'Chat', summary: 'Other'}, rules), 'hidden');
    assert.equal(n.deliveryTier({app_name: 'Chat', urgency: 'critical'}, rules), 'critical');
    assert.equal(n.deliveryTier({app_name: 'Mail'}, rules), 'normal');
    assert.equal(n.fallbackTier('critical'), 'critical');
    assert.equal(n.fallbackTier('low'), 'normal');
    assert.equal(JSON.stringify(n.historyRow({row: 7, wire: 3, summary: 'x'})), JSON.stringify({row: 7, wire: 0, summary: 'x', id: 7, live: false}));
    assert.deepEqual(Array.from(n.modeNames(true, false, true)), ['default', 'do-not-disturb', 'fullscreen-quiet', 'fullscreen-quiet-actions']);
    assert.deepEqual(Array.from(n.modeNames(false, true, false)), ['default', 'gaming']);
}

const desktop = fs.readFileSync(path.join(__dirname, '../bar/DesktopData.qml'), 'utf8');
const data = vm.createContext({helper: 'oninix-desktop', action: {running: false}, actionQueue: []});
for (const name of ['act', 'runNextAction']) {
    vm.runInContext(desktop.match(new RegExp(`^    function ${name}\\([^\\n]*\\) \\{[\\s\\S]*?^    \\}`, 'm'))[0], data);
}
data.act('diagnose', ['r3']);
data.act('dnd');
data.act('notification-rule', ['quiet', 'Example']);
assert.deepEqual(Array.from(data.action.command), ['oninix-desktop', 'diagnose', 'r3']);
for (const command of [['dnd'], ['notification-rule', 'quiet', 'Example']]) {
    data.action.running = false;
    data.runNextAction();
    assert.deepEqual(Array.from(data.action.command), ['oninix-desktop', ...command]);
    assert.equal(data.action.running, true);
}
assert.equal(data.actionQueue.length, 0);
assert.match(desktop, /property var notifications: NotificationService\.snapshot/);
assert.doesNotMatch(desktop, /"data", "notifications"|notificationRead|readNotifications/);
assert.match(desktop, /onActionDone: name => \{ if \(name === "notification-rule"\) NotificationService\.reloadRules\(\) \}/);
{
    const service = fs.readFileSync(path.join(__dirname, '../bar/NotificationService.qml'), 'utf8');
    assert.match(service, /if \(text !== liveText\) \{\n\s+liveText = text\n\s+live = rows/);
    assert.deepEqual(Array.from(service.matchAll(/repeat: true; running: ([^;]+); onTriggered: ([^ }]+)/g), m => m[2]), [
        'root.hello()', 'root.readModes()'
    ]);
    assert.match(service, /expiry\.interval = Math\.max\(1, Math\.min\(3600000, next - Date\.now\(\)\)\)/);
    assert.match(service, /onNotification: notification => \{[^}]*notification\.tracked = true\n\s+root\.adopt\(notification\)/);

    assert.doesNotMatch(desktop, /mark-seen|markSeen/);
    const panel = fs.readFileSync(path.join(__dirname, '../bar/DesktopPanel.qml'), 'utf8');
    const page = fs.readFileSync(path.join(__dirname, '../bar/NotificationsPage.qml'), 'utf8');
    assert.doesNotMatch(panel + page, /mark-seen|markSeen/);
    const drawerSource = fs.readFileSync(path.join(__dirname, '../bar/NotificationDrawer.qml'), 'utf8');
    assert.match(drawerSource, /onTriggered: if \(root\.opened\) NotificationService\.markSeen\(\)/);
    assert.equal((drawerSource.match(/markSeen/g) || []).length, 1);
    const ipc = panel.match(/function toggle\(page: string\): void \{[\s\S]*?\n        \}/)[0];
    const calls = [];
    let instant = false;
    const station = vm.createContext({
        PopupState: {withoutMotion: run => {
            instant = true;
            try { return run(); } finally { instant = false; }
        }},
        ControlCenterState: {toggle: () => false}, DesktopData: {notificationsToggleRequested: () => calls.push(['drawer', instant])},
        root: {toggle: which => calls.push('station:' + which), close: () => calls.push('close'), toolRequested: () => {}},
    });
    vm.runInContext(ipc.replace('function toggle(page: string): void', 'function toggle(page)'), station);
    station.toggle('notifications'); station.toggle('notifications');
    assert.deepEqual(calls, [['drawer', true], ['drawer', true]], 'each hotkey summons the drawer instantly without opening Control Station');
    station.toggle('settings');
    assert.deepEqual(calls.slice(2), ['station:controls']);
    assert.match(fs.readFileSync(path.join(__dirname, '../shell.qml'), 'utf8'), /function onNotificationsToggleRequested\(\) \{ notifications\.toggle\(\) \}/);
}
console.log('Desktop data: FIFO actions and opt-in notification suggestions passed');

assert.deepEqual({...n.popupPrefs(null)}, {placement: 'top-right', screen: 'main', order: 'edge'});
assert.deepEqual({...n.popupPrefs({placement: 'middle', screen: 'DP-3; rm', order: 'bottom'})},
    {placement: 'top-right', screen: 'main', order: 'edge'});
assert.deepEqual({...n.popupPrefs({placement: 'bottom-left', screen: 'DP-3', order: 'top'})},
    {placement: 'bottom-left', screen: 'DP-3', order: 'top'});
assert.deepEqual({...n.popupPrefs({placement: 'top-center'})}, {placement: 'top-center', screen: 'main', order: 'edge'});

const anchors = Object.fromEntries(Array.from(n.POPUP_PLACEMENTS, p => {
    const a = n.popupAnchors(p);
    return [p, (a.top ? 'T' : '') + (a.bottom ? 'B' : '') + (a.left ? 'L' : '') + (a.right ? 'R' : '')];
}));
assert.deepEqual(anchors, {'top-left': 'TL', 'top-center': 'T', 'top-right': 'TR', 'bottom-left': 'BL', 'bottom-right': 'BR'});
assert.equal(n.popupAnchors('nowhere').right && n.popupAnchors('nowhere').top, true, 'an unknown placement is top right');
assert.ok(Array.from(n.POPUP_PLACEMENTS).every(p => n.placementLabel(p) !== ''));

const stack = [{id: 4}, {id: 9}, {id: 6}];
const order = (placement, mode) => Array.from(n.popupOrder(stack, placement, mode), r => r.id);
assert.deepEqual(order('top-right', 'edge'), [9, 6, 4]);
assert.deepEqual(order('top-center', 'top'), [9, 6, 4]);
assert.deepEqual(order('bottom-right', 'edge'), [4, 6, 9], 'the newest sits next to the bottom edge');
assert.deepEqual(order('bottom-left', 'top'), [9, 6, 4]);
assert.deepEqual(stack.map(r => r.id), [4, 9, 6], 'the input is not reordered');
assert.deepEqual(Array.from(n.popupRows([{id: 1, tier: 'normal'}, {id: 2, tier: 'important'}, {id: 5, urgency: 'critical'}], true, 'bottom-right', 'edge'), r => r.id), [2, 5]);

const outputs = ['DP-3', 'DP-1', 'HDMI-A-1'];
assert.deepEqual(Array.from(n.popupOutputs(outputs, 'HDMI-A-1')), ['DP-3', 'DP-1']);
assert.equal(n.popupOutput('main', 'DP-3', 'DP-1', outputs, 'HDMI-A-1', 'known'), 'DP-3');
assert.equal(n.popupOutput('focused', 'DP-3', 'DP-1', outputs, 'HDMI-A-1', 'known'), 'DP-1');
assert.equal(n.popupOutput('focused', 'DP-3', 'HDMI-A-1', outputs, 'HDMI-A-1', 'known'), 'DP-3', 'never on the excluded output');
assert.equal(n.popupOutput('focused', 'DP-3', '', outputs, 'HDMI-A-1', 'known'), 'DP-3');
assert.equal(n.popupOutput('DP-1', 'DP-3', 'DP-3', outputs, 'HDMI-A-1', 'known'), 'DP-1');
assert.equal(n.popupOutput('HDMI-A-1', 'DP-3', 'DP-3', outputs, 'HDMI-A-1', 'known'), 'DP-3');
assert.equal(n.popupOutput('DP-9', 'DP-3', 'DP-1', outputs, 'HDMI-A-1', 'known'), 'DP-3', 'an unplugged output falls back to main');
assert.equal(n.popupOutput('main', '', '', [], '', 'known'), '');
assert.equal(n.popupOutput('main', 'HDMI-A-1', 'HDMI-A-1', outputs, 'HDMI-A-1', 'known'), 'DP-3');
assert.equal(n.popupOutput('DP-9', 'HDMI-A-1', 'DP-1', outputs, 'HDMI-A-1', 'known'), 'DP-3');
assert.equal(n.popupOutput('main', 'HDMI-A-1', '', ['HDMI-A-1'], 'HDMI-A-1', 'known'), '', 'only an excluded output: no popup screen');
for (const choice of ['main', 'focused', 'HDMI-A-1', 'DP-1'])
    assert.equal(n.popupOutput(choice, 'HDMI-A-1', 'HDMI-A-1', outputs, '', 'wait'), '', choice);
for (const choice of ['main', 'focused', 'HDMI-A-1', 'DP-1'])
    assert.equal(n.popupOutput(choice, 'DP-3', 'HDMI-A-1', outputs, '', 'main'), 'DP-3', choice);
assert.equal(n.popupOutput('focused', 'DP-9', 'HDMI-A-1', outputs, '', 'main'), '', 'no main output: nothing unverified');
assert.equal(n.popupRoles('loaded', false, false), 'known');
for (const state of ['loading', 'unreadable', 'missing'])
    for (const laptop of [false, true]) assert.equal(n.popupRoles(state, laptop, false), 'wait', state);
assert.equal(n.popupRoles('loading', false, true), 'wait', 'the station never guesses a screen without roles');
assert.equal(n.popupRoles('unreadable', false, true), 'wait', 'even main may be the edge panel then');
assert.equal(n.popupRoles('missing', false, true), 'wait', 'on the station a missing roles file is a fault');
assert.equal(n.popupRoles('missing', true, true), 'known', 'the laptop and the test VM have no edge panel');
assert.equal(n.popupRoles('unreadable', true, true), 'known', 'the laptop has no edge panel');
assert.equal(n.popupNewestY(true, 500, 200), 300);
assert.equal(n.popupNewestY(true, 150, 200), 0);
assert.equal(n.popupNewestY(false, 500, 200), 0);
assert.equal(n.popupPinned(true, 298, 500, 200, 4), true);
assert.equal(n.popupPinned(true, 0, 500, 200, 4), false);
assert.equal(n.popupPinned(false, 0, 500, 200, 4), true);
assert.equal(n.popupPinned(false, 300, 500, 200, 4), false);
assert.equal(n.popupOutput('DP-1', 'DP-3', 'DP-3', outputs, '', 'known'), 'DP-1', 'a host without an edge panel');

assert.equal(n.popupHiddenByDrawer('', 'DP-3'), false);
assert.equal(n.popupHiddenByDrawer('DP-3', 'DP-3'), true);
assert.equal(n.popupHiddenByDrawer('DP-1', 'DP-3'), false, 'a drawer on another screen leaves the stack');
assert.equal(n.popupAtEnd(296, 500, 200, 4), true);
assert.equal(n.popupAtEnd(120, 500, 200, 4), false);

const steps = (row, button) => Array.from(n.popupActions(row, button), s => [s[0], ...Array.from(s[1])]);
assert.deepEqual(steps({id: 5, app_name: 'Slack'}, 'left'), [['open', '5']]);
assert.deepEqual(steps({id: 9, app_name: 'Slack', group_ids: [7, 9, 3]}, 'left'), [['open', '9'], ['dismiss', '7', '3']]);
assert.deepEqual(steps({id: 9, app_name: 'Slack', group_ids: [7, 9, 3]}, 'right'), [['dismiss', '7', '9', '3']],
    'right click dismisses the whole folded row in one call');
assert.deepEqual(steps({id: 4, app_name: 'backup', urgency: 'critical', row: 4}, 'left'), []);
assert.deepEqual(steps({id: 4, app_name: 'backup', urgency: 'critical', actions: {retry: 'Retry'}}, 'left'), [],
    'a critical prompt with buttons is answered only by a button');
assert.deepEqual(steps({id: 4, app_name: 'backup', urgency: 'critical', actions: {default: 'Open', deny: 'Deny'}}, 'left'),
    [['open', '4']], 'a critical card with a default action opens it');
assert.deepEqual(steps({id: 4, app_name: 'backup', urgency: 'critical'}, 'right'), [['dismiss', '4']]);
assert.deepEqual(steps({id: 4, app_name: 'OniNix Notebook', urgency: 'critical'}, 'left'), [['dismiss', '4']]);
assert.deepEqual(steps({id: 6, app_name: 'KDE Connect', actions: {accept: 'Accept'}}, 'left'), [], 'a card click never answers a prompt');
assert.deepEqual(steps({id: 6, app_name: 'KDE Connect', actions: {accept: 'Accept'}}, 'right'), [['dismiss', '6']]);
assert.deepEqual(Array.from(n.popupScreenChoices(outputs, 'HDMI-A-1', 'main'), c => c.value), ['main', 'focused', 'DP-3', 'DP-1']);
assert.deepEqual(Array.from(n.popupScreenChoices(outputs, 'HDMI-A-1', 'DP-9'), c => c.label).slice(-1), ['DP-9 (not connected)']);

assert.equal(n.popupClick({app_name: 'Slack', urgency: 'normal'}), 'open');
assert.equal(n.popupClick({app_name: 'Slack', urgency: 'normal', actions: {default: 'Open'}}), 'open');
assert.equal(n.popupClick({app_name: 'oninix-doctor', urgency: 'critical'}), 'none');
assert.equal(n.popupClick({app_name: 'crash-watch', urgency: 'critical', actions: {default: 'Diagnose'}}), 'open');
assert.equal(n.popupClick({app_name: 'OniNix Notebook', urgency: 'critical'}), 'dismiss');
assert.equal(n.popupClick({app_name: 'OniNix Notebook', urgency: 'normal'}), 'dismiss');
assert.equal(n.popupClick({app_name: 'blueman', urgency: 'normal', actions: {confirm: 'Confirm', deny: 'Deny'}}), 'none',
    'a prompt without a default action is answered only by its buttons');
assert.deepEqual(Array.from(n.popupIds({id: 9, group_ids: [7, 9, 3]})), ['7', '9', '3']);
assert.deepEqual(Array.from(n.popupIds({id: 9})), ['9']);

{
    const popups = fs.readFileSync(path.join(__dirname, '../bar/NotificationPopups.qml'), 'utf8');
    const card = fs.readFileSync(path.join(__dirname, '../bar/NotificationBody.qml'), 'utf8');
    const station = fs.readFileSync(path.join(__dirname, '../shell.qml'), 'utf8');
    assert.match(station, /^    NotificationPopups \{ drawerOutput: notifications\.opened && notifications\.screen \? notifications\.screen\.name : "" \}$/m);
    assert.match(popups, /readonly property var prefs: ShellPrefs\.notificationPopups/);
    assert.match(popups, /anchors \{\s+top: root\.edges\.top; bottom: root\.edges\.bottom\s+left: root\.edges\.left \|\| root\.clampCenter; right: root\.edges\.right\s+\}/);
    assert.match(popups, /clampCenter: sideDock && !edges\.left && !edges\.right && screen !== null/);
    assert.match(popups, /top: root\.edges\.top \? PanelStyle\.topChromeHeight \+ root\.edgeGap : 0/);
    assert.match(popups, /bottom: root\.edges\.bottom \? PanelStyle\.bottomChromeHeight \+ root\.edgeGap : 0/);
    assert.match(popups, /visible: \(visibleRows\.length > 0 \|\| leavingCount > 0\) && !NotificationService\.popupGaming && targetScreen !== null && placedOn === targetScreen && !Logic\.popupHiddenByDrawer\(drawerOutput, targetOutput\)/);
    assert.match(popups, /Logic\.popupSuppressed\(row, sup\)/);
    assert.match(popups, /mask: Region \{ regions: root\.maskRegions \}/);
    assert.match(popups, /popup: true\n\s+ids: Logic\.popupIds\(slot\.modelData\)\n\s+count: slot\.modelData\.count \|\| 1/);
    assert.match(popups, /^    WlrLayershell\.keyboardFocus: WlrKeyboardFocus\.None$/m);
    assert.doesNotMatch(popups, /OnDemand|Exclusive/);
    assert.match(popups, /"", rolesMode\)/);
    assert.match(popups, /rolesMode: Logic\.popupRoles\(Shared\.Screens\.rolesState,\s+true, rolesWaited\)/);
    const screens = fs.readFileSync(path.join(__dirname, '../shared/Screens.qml'), 'utf8');
    assert.match(screens, /failure = error === FileViewError\.FileNotFound \? "missing" : "unreadable"\s+if \(root\.rolesState !== "loaded"\) root\.rolesState = failure/);
    assert.match(screens, /running: root\.rolesState === "loading" \|\| rolesFile\.failure !== ""\s+repeat: true\s+onTriggered: rolesFile\.reload\(\)/);
    assert.match(popups, /contentY = Logic\.popupNewestY\(root\.newestLast, contentHeight, height\)/);
    assert.match(popups, /function onNewestLastChanged\(\) \{ scroll\.follow\(\) \}/);

    const body = name => card.match(new RegExp(`^    function ${name}\\([a-z]*\\) \\{$[\\s\\S]*?^    \\}`, 'm'))[0];
    const click = (notification, popup) => {
        const calls = [];
        const item = vm.createContext({
            DesktopData: {busy: false, act: (name, args) => calls.push([name, ...Array.from(args)])},
            NotificationService: {
                open: (id, keep) => calls.push(['open', String(id), keep]),
                dismiss: (ids, keep) => calls.push(['dismiss', ...Array.from(ids, String), keep]),
            },
            Logic: n, notification, popup, live: true, actions: notification.actions || {},
            canOpen: true, canClear: true, actionInvoked: () => {}, preview: false, expandable: false,
            centreRequested: () => calls.push(['centre']), expandRequested: () => calls.push(['expand']),
        });
        item.ids = n.popupIds(notification);
        vm.runInContext(body('activate') + '\n' + body('run') + '\n' + body('clear') + '\n'
            + card.match(/^    function press\(\) \{[^\n]*\}$/m)[0], item);
        return {calls, item};
    };
    let run = click({id: 9, app_name: 'Slack', group_ids: [7, 9, 3]}, true); run.item.activate();
    assert.deepEqual(run.calls, [['open', '9', true], ['dismiss', '7', '3', true]], 'a popup click keeps history');
    run = click({id: 9, app_name: 'Slack', group_ids: [7, 9, 3]}, true); run.item.run('right');
    assert.deepEqual(run.calls, [['dismiss', '7', '9', '3', true]]);
    run = click({id: 9, app_name: 'Slack'}, false); run.item.activate();
    assert.deepEqual(run.calls, [['open', '9', false]], 'opening in the centre also removes the card');
    run = click({id: 9, app_name: 'Slack', group_ids: [7, 9, 3]}, true); run.item.clear();
    assert.deepEqual(run.calls, [['dismiss', '7', '9', '3', true]]);
    run = click({id: 9, app_name: 'Slack', group_ids: [9, 7]}, false); run.item.clear();
    assert.deepEqual(run.calls, [['dismiss', '9', '7', false]]);
    assert.match(card, /onClicked: event => event\.button === Qt\.RightButton \? root\.clear\(\) : root\.press\(\)/);
    run = click({id: 9, app_name: 'Slack'}, false); run.item.expandable = true; run.item.press();
    assert.deepEqual(run.calls, [['expand']], 'a collapsed stack expands on click');
    for (const [notification, popup] of [[{id: 9, app_name: 'Slack', actions: {default: 'Open'}}, false],
                                         [{id: 9, app_name: 'Slack', group_ids: [7, 9]}, true]]) {
        for (const act of ['press', 'activate']) {
            run = click(notification, popup); run.item.preview = true; run.item.expandable = act === 'press'; run.item[act]();
            assert.deepEqual(run.calls, [['centre']], act);
        }
    }
    assert.match(card, /readonly property var deeds: root\.preview \? \[\] : Logic\.cardDeeds/, 'no action buttons in a preview');
    assert.match(fs.readFileSync(path.join(__dirname, '../bar/NotificationCard.qml'), 'utf8'), /onCentreRequested: root\.detailsRequested\(\)/);
    run = click({id: 9, app_name: 'Slack', group_ids: [9, 7]}, false); run.item.preview = true; run.item.clear();
    assert.deepEqual(run.calls, [], 'a right click in the preview dismisses nothing');
    run = click({id: 9, app_name: 'Slack'}, true); run.item.preview = true; run.item.clear();
    assert.deepEqual(run.calls, []);
    assert.match(card, /id: closeButton[\s\S]*?visible: !root\.preview\n\s+enabled: root\.canClear && !root\.obscured\n\s+subtle: true; size: "small"; glyph: "\\u\{F0156\}"/, 'no close button in a preview, reachable by Tab in history');
    assert.equal((card.match(/glyph: "\\u\{F0156\}"/g) || []).length, 1, 'one close button, and it is the guarded one');
    assert.match(fs.readFileSync(path.join(__dirname, '../bar/NotificationCard.qml'), 'utf8'), /preview: true/);
    for (const file of ['NotificationPopups.qml', 'NotificationStack.qml'])
        assert.doesNotMatch(fs.readFileSync(path.join(__dirname, '../bar', file), 'utf8'), /preview: true/, file);
    assert.doesNotMatch(card, /root\.editing = |root\.wholeApp = /);
    const stackView = fs.readFileSync(path.join(__dirname, '../bar/NotificationStack.qml'), 'utf8');
    assert.match(stackView, /editing: Logic\.rowEdited\(modelData, root\.owner, root\.editingKey\)/);
    assert.match(stackView, /editing: Logic\.rowEdited\(root\.stack\.rows\[0\], root\.owner, root\.editingKey\)/);
    assert.doesNotMatch(stackView, /editingKey === [^\n]*\.key/, 'never by the grouping key');
    for (const file of ['NotificationPopups.qml', 'NotificationStack.qml', 'NotificationCard.qml'])
        assert.match(fs.readFileSync(path.join(__dirname, '../bar', file), 'utf8'), /NotificationBody \{/, file);
    assert.equal(fs.existsSync(path.join(__dirname, '../bar/NotificationItem.qml')), false);

    const centre = fs.readFileSync(path.join(__dirname, '../bar/NotificationCenter.qml'), 'utf8');
    assert.doesNotMatch(centre, /ComboBox|notification-rule|Tier/);
    assert.match(centre, /visible: !!DesktopData\.controls\.dnd\n[\s\S]{0,400}text: "Turn off"/, 'DND shows only while on, with the way out');
    assert.match(centre, /property string editingKey: ""/);
    {
        const editor = vm.createContext({editingKey: '', editedLast: '', editingWholeApp: false});
        vm.runInContext(centre.match(/^    function edit\(key\) \{[^\n]*\}$/m)[0], editor);
        editor.edit(':1.5#9'); editor.editingWholeApp = true;
        editor.edit(':1.5#9');
        assert.equal(editor.editingWholeApp, true);
        editor.edit(''); editor.edit(':1.5#9');
        assert.equal(editor.editingWholeApp, true, 'reopened: the scope is kept');
        editor.edit(':1.5#10');
        assert.equal(editor.editingWholeApp, false);
    }
    const clearHome = centre.match(/readonly property string clearHome: ([^\n]+\n[^\n]+)/)[1];
    const home = (attention, today, earlier, quiet) => vm.runInNewContext(clearHome,
        {model: {attention: Array(attention), today: Array(today), earlier: Array(earlier)}, quietCount: quiet});
    assert.equal(home(1, 1, 1, 1), 'attention');
    assert.equal(home(0, 2, 1, 0), 'today');
    assert.equal(home(0, 0, 3, 1), 'earlier');
    assert.equal(home(0, 0, 0, 4), 'quiet', 'only quiet notifications: Clear all is still there');
    assert.equal(home(0, 0, 0, 0), '');
    for (const section of ['attention', 'today', 'earlier', 'quiet'])
        assert.ok(centre.includes(`root.clearHome === "${section}"`), section);
    const bell = fs.readFileSync(path.join(__dirname, '../bar/NotificationCard.qml'), 'utf8').replace(/^\s*\/\/.*$/gm, '');
    assert.doesNotMatch(bell, /"clear"|"dnd"|unreadCount|unread/, 'no Clear, no DND, no unread number on the hover card');
    const applet = fs.readFileSync(path.join(__dirname, '../bar/BarApplet.qml'), 'utf8');
    assert.match(applet, /badge: DesktopData\.unreadCount > 0 \? \(DesktopData\.controls\.dnd \? Colors\.muted : Colors\.statusUrgent\)\s+: DesktopData\.notifications\.degraded \? Colors\.statusWarning : "transparent"/);
    assert.doesNotMatch(applet, /label: [^\n]*unreadCount/);
    const drawer = fs.readFileSync(path.join(__dirname, '../bar/NotificationDrawer.qml'), 'utf8');
    assert.match(drawer, /height: Math\.min\(tallest, chrome \+ Math\.ceil\(center\.implicitHeight\)\)/);
    assert.match(drawer, /anchors \{ top: true; bottom: true; left: true; right: true \}/);
    assert.doesNotMatch(drawer, /Behavior on (margins|height)|margins\.(top|bottom|left|right):/);
    const page = fs.readFileSync(path.join(__dirname, '../bar/NotificationsPage.qml'), 'utf8');
    for (const label of ['Delivery rules', 'Often ignored', 'Notification sounds']) assert.ok(page.includes(`title: "${label}"`), label);
    assert.match(page, /NotificationSettings \{\}/);

    const settings = fs.readFileSync(path.join(__dirname, '../bar/NotificationSettings.qml'), 'utf8');
    for (const key of ['placement', 'screen', 'order'])
        assert.match(settings, new RegExp(`ShellPrefs\\.setNotificationPopups\\(\\{${key}: `));
    const prefs = fs.readFileSync(path.join(__dirname, '../bar/ShellPrefs.qml'), 'utf8');
    assert.match(prefs, /function setNotificationPopups\(patch\) \{ send\("notification-popups", patch\) \}/);
}
console.log('Notification popups: placement, order, screen choice, click rules and settings wiring passed');

{
    const body = fs.readFileSync(path.join(__dirname, '../bar/NotificationBody.qml'), 'utf8');
    assert.match(body, /readonly property var deeds: root\.preview \? \[\] : Logic\.cardDeeds/);
    const power = fs.readFileSync(path.join(__dirname, '../bar/PowerMenu.qml'), 'utf8');
    assert.match(power, /Keys\.onReturnPressed: event => \{ if \(!event\.isAutoRepeat\) root\.run\(modelData\) \}/);
    assert.match(power, /Keys\.onSpacePressed: event => \{ if \(!event\.isAutoRepeat\) root\.run\(modelData\) \}/);
    console.log('Preview without links and power menu without auto-repeat passed');
}

{
    assert.equal(n.popupKey({id: 1000000007, wire: 7}), 'w:7');
    assert.equal(n.popupKey({id: 42, wire: 7}), 'w:7', 'wire key stays stable across store commit');
    assert.equal(n.popupKey({id: 42, wire: 0}), 'r:42');

    const rows = [
        {id: 14, wire: 14, app_name: 'Telegram', summary: 'Anna', tier: 'normal'},
        {id: 13, wire: 13, app_name: 'Telegram', summary: 'Work', tier: 'normal'},
        {id: 12, wire: 12, app_name: 'Telegram', summary: 'Ops', tier: 'normal'},
        {id: 11, wire: 11, app_name: 'Telegram', summary: 'Old', tier: 'normal'},
        {id: 10, wire: 10, app_name: 'backup', summary: 'Failed', tier: 'critical', urgency: 'critical'},
        {id: 9, wire: 9, app_name: 'Slack', summary: 'Pair', tier: 'normal', actions: {ok: 'Accept'}},
    ];
    assert.equal(n.deckGroupKey(rows[0]), 'Telegram');
    assert.equal(n.deckGroupKey(rows[4]), '#w:10');
    assert.equal(n.deckGroupKey(rows[5]), '#w:9');

    const heights = {'w:14': 80, 'w:13': 100, 'w:12': 70, 'w:11': 60, 'w:10': 90, 'w:9': 110};
    const widths = {'w:14': 240, 'w:13': 380, 'w:12': 300, 'w:11': 260, 'w:10': 420, 'w:9': 420};
    const collapsed = n.deckLayout(rows, {
        expanded: false, peek: 10, shrink: 0.035, visibleCount: 3, gap: 6, deckGap: 12,
        atBottom: false, order: 'edge', heightOf: k => heights[k], widthOf: k => widths[k],
    });
    assert.equal(collapsed.decks.length, 3);
    assert.equal(collapsed.placements['w:14'].y, 0);
    assert.equal(collapsed.placements['w:14'].front, true);
    assert.equal(collapsed.placements['w:14'].opacity, 1);
    assert.equal(collapsed.placements['w:14'].scale, 1);
    assert.equal(collapsed.placements['w:13'].y, 10);
    assert.equal(collapsed.placements['w:13'].height, 80, 'rear cards take front card height when shut');
    assert.equal(collapsed.placements['w:13'].width, 240, 'rear cards take front card width when shut');
    assert.equal(collapsed.placements['w:13'].opacity, 0.85);
    assert.ok(Math.abs(collapsed.placements['w:13'].scale - 0.965) < 1e-6);
    assert.equal(collapsed.placements['w:12'].y, 20);
    assert.equal(collapsed.placements['w:12'].opacity, 0.55);
    assert.ok(Math.abs(collapsed.placements['w:12'].scale - 0.93) < 1e-6);
    assert.equal(collapsed.placements['w:11'].hidden, true);
    assert.equal(collapsed.placements['w:11'].opacity, 0);
    assert.equal(collapsed.placements['w:10'].y, 112);
    assert.equal(collapsed.placements['w:9'].y, 112 + 90 + 12);
    assert.equal(collapsed.height, 112 + 90 + 12 + 110);
    assert.equal(collapsed.width, 420);

    const expanded = n.deckLayout(rows, {
        expanded: true, openDeck: 'Telegram', peek: 10, shrink: 0.035, visibleCount: 3, gap: 6, deckGap: 12,
        atBottom: false, order: 'edge', heightOf: k => heights[k], widthOf: k => widths[k],
    });
    assert.equal(expanded.placements['w:14'].y, 0);
    assert.equal(expanded.placements['w:13'].y, 86);
    assert.equal(expanded.placements['w:13'].height, 100);
    assert.equal(expanded.placements['w:13'].width, 380);
    assert.equal(expanded.placements['w:11'].hidden, false);
    assert.equal(expanded.placements['w:11'].opacity, 1);

    const bottom = n.deckLayout(rows.slice(0, 3), {
        expanded: false, peek: 10, shrink: 0.035, visibleCount: 3, gap: 6, deckGap: 12,
        atBottom: true, order: 'edge', heightOf: k => heights[k], widthOf: k => widths[k],
    });
    assert.equal(bottom.placements['w:14'].y, 20, 'front card sits at the bottom of the deck');
    assert.equal(bottom.placements['w:13'].y, 10, 'second card peeks upward');
    assert.equal(bottom.placements['w:12'].y, 0, 'third card peeks further upward');

    assert.equal(n.toastX('top-right', 560, 220), 340);
    assert.equal(n.toastX('top-left', 560, 220), 0);
    assert.equal(n.toastX('top-center', 560, 220), 170);

    const mid = n.deckAt({y: 0, height: 80, width: 240, scale: 1, opacity: 0},
        {y: 24, height: 100, width: 420, scale: 0.965, opacity: 1}, 0.5);
    assert.equal(mid.y, 12);
    assert.equal(mid.height, 90);
    assert.equal(mid.width, 330);
    assert.equal(mid.opacity, 0.5);

    const deeds = n.cardDeeds({
        summary: 'Login code',
        body: 'Code 482910 at https://example.org/login',
        actions: {approve: 'Approve'},
    }, true, false, true);
    assert.deepEqual(Array.from(deeds, d => d.kind), ['link', 'code', 'action', 'diagnose']);
    assert.deepEqual(Array.from(deeds, d => d.id), ['link:https://example.org/login', 'code', 'action:approve', 'diagnose']);
    assert.equal(n.cardDeeds({summary: 'Compact', body: '', actions: {}}, false, true, true).length, 0);

    const protoRows = [
        {id: 24, wire: 24, app_name: 'constructor', summary: 'One', tier: 'normal'},
        {id: 23, wire: 23, app_name: 'constructor', summary: 'Two', tier: 'normal'},
        {id: 22, wire: 22, app_name: '__proto__', summary: 'Three', tier: 'normal'},
        {id: 21, wire: 21, app_name: 'toString', summary: 'Four', tier: 'normal'},
        {id: 20, wire: 20, app_name: 'hasOwnProperty', summary: 'Five', tier: 'normal'},
    ];
    const protoLayout = n.deckLayout(protoRows, { expanded: false, peek: 10, gap: 6, deckGap: 12 });
    assert.equal(protoLayout.decks.length, 4);
    assert.equal(protoLayout.decks[0].key, 'constructor');
    assert.equal(protoLayout.decks[0].rows.length, 2);
    assert.equal(protoLayout.decks[1].key, '__proto__');
    assert.equal(protoLayout.decks[2].key, 'toString');
    assert.equal(protoLayout.decks[3].key, 'hasOwnProperty');
    const protoExpanded = n.deckLayout(protoRows, { expanded: true, openDeck: 'constructor', peek: 10, gap: 6, deckGap: 12 });
    assert.equal(protoExpanded.placements['w:23'].scale, 1);
    assert.equal(protoExpanded.placements['w:22'].front, true);
    assert.equal(n.stacks([], protoRows, now).today.length, 4);
    assert.equal(n.popupCards(protoRows, {}).length, 5);

    const wideRect = n.cardMaskRect(140, 0, 420, 80, 1, false, 560, 400);
    const narrowRect = n.cardMaskRect(360, 92, 200, 60, 1, false, 560, 400);
    assert.deepEqual({...wideRect}, {x: 140, y: 0, width: 420, height: 80});
    assert.deepEqual({...narrowRect}, {x: 360, y: 92, width: 200, height: 60});
    assert.ok(narrowRect.y > wideRect.y + wideRect.height, 'gap between toasts stays outside both mask rects');
    assert.ok(narrowRect.x > wideRect.x, 'space beside narrow toast stays outside its mask rect');
    const rearTop = n.cardMaskRect(140, 10, 420, 80, 0.965, false, 560, 400);
    assert.equal(rearTop.y, 10);
    assert.ok(rearTop.x > 140 && rearTop.width < 420);
    const rearBottom = n.cardMaskRect(140, 10, 420, 80, 0.965, true, 560, 400);
    assert.equal(rearBottom.y + rearBottom.height, 90);
    assert.deepEqual({...n.cardMaskRect(140, -100, 420, 80, 1, false, 560, 400)}, {x: 0, y: 0, width: 0, height: 0});
    const animRect = n.cardMaskRect(n.toastX('top-right', 560, 310), 0, 310, 80, 1, false, 560, 400);
    assert.deepEqual({...animRect}, {x: 250, y: 0, width: 310, height: 80});

    assert.equal(n.MASK_OPACITY_THRESHOLD, 0.5);
    assert.equal(n.cardMaskActive(false, false, 0), false, 'entering toast at t=0 never joins mask');
    assert.equal(n.cardMaskActive(false, false, 0.49), false);
    assert.equal(n.cardMaskActive(false, false, 0.5), false);
    assert.equal(n.cardMaskActive(false, false, 0.51), true);
    assert.equal(n.cardMaskActive(false, false, n.DECK_FADE), true, '3rd collapsed deck card at rest stays interactive');
    assert.equal(n.cardMaskActive(false, false, n.DECK_SECOND_OPACITY), true);
    assert.equal(n.cardMaskActive(false, false, 1), true);
    assert.equal(n.cardMaskActive(true, false, 1), false, 'leaving toast excluded immediately even at opacity 1');
    assert.equal(n.cardMaskActive(false, true, 1), false, 'hidden card excluded');

    const hundred = Array.from({length: 100}, (_, i) => ({
        id: 1000 + i, wire: 1000 + i, app_name: 'App' + i, summary: 'Toast ' + i, tier: 'normal',
    }));
    const hundredLayout = n.deckLayout(hundred, {expanded: false, peek: 10, gap: 6, deckGap: 12});
    assert.equal(hundredLayout.decks.length, 100);
    assert.equal(Object.keys(hundredLayout.placements).length, 100);

    const popupsSrc = fs.readFileSync(path.join(__dirname, '../bar/NotificationPopups.qml'), 'utf8');
    assert.match(popupsSrc, /property var keyIndices: new Map\(\)/);
    assert.match(popupsSrc, /property var regionByKey: new Map\(\)/);
    assert.match(popupsSrc, /Logic\.cardMaskActive\(isLeaving, place\.hidden, opacity\)/);
    assert.doesNotMatch(popupsSrc, /cardRepeater\.itemAt/);
    console.log('Notification deck layout, prototype safety, input masks and card deeds passed');
}
