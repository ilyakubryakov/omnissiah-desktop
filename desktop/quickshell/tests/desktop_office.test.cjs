const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

function load(name) {
    const Qt = {rect: (x, y, width, height) => ({x, y, width, height})};
    const context = vm.createContext({Qt});
    vm.runInContext(fs.readFileSync(`${__dirname}/../bar/${name}.js`, 'utf8').replace('.pragma library', ''), context);
    return context;
}
const scene = load('OfficeScene');
const sprites = load('OfficeSprites');
const rawAgent = {id: 'claude:2587632', agent: 'claude', agentName: 'Claude', character: 'claude', variant: 2, kind: 'interactive',
    label: 'demo-repo', task: null, state: 'writing', detail: 'Edit development.nix',
    since: 1795999990, tmux: 'claude-demo-repo', parent: null, net: null, subagents: []};
const at = 1796000000;
const now = at * 1000;
const line = agents => JSON.stringify({version: 1, at, agents});
const agent = scene.snapshot(line([rawAgent])).agents[0];
const makeAgents = count => Array.from({length: count}, (_, index) => Object.assign({}, rawAgent, {id: `claude:${index}`}));
assert.deepEqual(JSON.parse(JSON.stringify(agent)), Object.assign({}, rawAgent, {nickname: agent.nickname}));
assert.equal(scene.snapshot('bad json'), null);
assert.equal(scene.snapshot('{"version":2,"at":10,"agents":[]}'), null);
assert.equal(scene.snapshot('{"version":1,"at":10,"agents":{}}'), null);

const four = scene.snapshot(line([
    Object.assign({}, rawAgent, {id: 'agy:1', agent: 'agy', agentName: 'Antigravity', character: 'agy'}),
    Object.assign({}, rawAgent, {id: 'claude:2', agent: 'claude', agentName: 'Claude', character: 'claude'}),
    Object.assign({}, rawAgent, {id: 'codex:3', agent: 'codex', agentName: 'Codex', character: 'codex'}),
    Object.assign({}, rawAgent, {id: 'opencode:5', agent: 'opencode', agentName: 'OpenCode', character: 'opencode'}),
])).agents;
assert.deepEqual(Array.from(four, a => a.character), ['agy', 'claude', 'codex', 'opencode']);
assert.ok(scene.names.agy.includes(four[0].nickname));
assert.ok(scene.names.claude.includes(four[1].nickname));
assert.ok(scene.names.codex.includes(four[2].nickname));
assert.ok(scene.names.opencode.includes(four[3].nickname));
assert.equal(scene.agentTitle(four[0]), 'Antigravity');
assert.equal(scene.agentTitle(four[3]), 'OpenCode');

const mixed = scene.snapshot(line([agent, null, agent, {kind: 'unknown'},
    Object.assign({}, agent, {id: 'codex:99', agent: 'codex', state: 'future', character: 'future', variant: 8})]));
assert.equal(mixed.agents.length, 2);
assert.equal(mixed.agents[1].state, 'thinking');
assert.equal(mixed.agents[1].character, 'codex');
assert.equal(mixed.agents[1].variant, 0);
const name = agent.nickname;
assert.equal(scene.snapshot(line([Object.assign({}, agent, {variant: 5, state: 'idle'})])).agents[0].nickname, name);
assert.ok(scene.names.claude.includes(name));
assert.ok(scene.names.codex.includes(mixed.agents[1].nickname));

const colliding = makeAgents(50).filter(row => scene.nameHash(row) % scene.names.claude.length === 0);
assert.ok(colliding.length > 1);
const nicknames = entries => Object.fromEntries(
    scene.snapshot(line(entries)).agents.map(row => [row.id, row.nickname]));
assert.equal(new Set(Object.values(nicknames(colliding))).size, colliding.length, 'hash collisions probe the pool');
const overflow = makeAgents(27);
const beforeReorder = nicknames(overflow);
assert.equal(new Set(Object.values(beforeReorder)).size, overflow.length, 'overflow uses unique suffixed names');
assert.deepEqual(nicknames(overflow.reverse().map(row => Object.assign({}, row, {state: 'idle'}))), beforeReorder);

const agentLabel = `${name} · demo-repo`;
assert.equal(scene.hint(agent, now, true),
    `${agentLabel}\nClaude\nWriting · 10s\nEdit development.nix\nClick for details · Double-click for terminal`);
assert.equal(scene.hint(Object.assign({}, agent, {task: 'System update', tmux: null}), now, true),
    `${agentLabel}\nClaude · System update\nWriting · 10s\nEdit development.nix\nClick for details · Double-click for terminal`);
assert.match(scene.hint(Object.assign({}, agent, {kind: 'headless'}), now, true), /Click for details$/);
assert.match(scene.hint(agent, now, false), /Click for details$/);

assert.equal(scene.summaryText([], false, false, ''), 'Connecting…');
assert.equal(scene.summaryText([], true, true, ''), 'Feed offline');
assert.equal(scene.summaryText([], false, true, 'Cannot attach'), 'Cannot attach');
assert.equal(scene.summaryText([], false, true, ''), 'Bridge standby');
assert.equal(scene.summaryText([Object.assign({}, agent, {state: 'idle'})], false, true, ''), '1 docked');
assert.equal(scene.summaryText([Object.assign({}, agent, {state: 'waiting'}), agent], false, true, ''), '1 waiting · 1 active');

const sampleForecast = {
    current: {time: '2026-12-10T09:30', day: 1, code: 71},
    daily: [{sunrise: '2026-12-10T08:30', sunset: '2026-12-10T15:52'}]
};
const daySnow = scene.skyState(sampleForecast, new Date(2026, 11, 10, 12, 0).getTime(), false);
assert.equal(daySnow.phase, 'day');
assert.equal(daySnow.weather, 'snow');
assert.equal(daySnow.isNight, false);
const dawnSnow = scene.skyState(sampleForecast, new Date(2026, 11, 10, 8, 45).getTime(), false);
assert.equal(dawnSnow.phase, 'dawn');
const duskSnow = scene.skyState(sampleForecast, new Date(2026, 11, 10, 16, 0).getTime(), false);
assert.equal(duskSnow.phase, 'dusk');
const nightClear = scene.skyState({current: {time: '2026-12-10T22:30', day: 0, code: 0},
    daily: [{sunrise: '2026-12-10T08:30', sunset: '2026-12-10T15:52'}]}, new Date(2026, 11, 10, 22, 30).getTime(), true);
assert.equal(nightClear.phase, 'night');
assert.equal(nightClear.weather, 'clear');
assert.equal(nightClear.isNight, true);
assert.equal(scene.weatherKind(3), 'cloudy');
assert.equal(scene.weatherKind(45), 'fog');
assert.equal(scene.weatherKind(61), 'rain');
assert.equal(scene.weatherKind(95), 'storm');

const validHelper = {kind: 'Explore', detail: 'Map the repo'};
const [child, legacy] = scene.snapshot(line([
    Object.assign({}, agent, {id: 'codex:99', agent: 'codex', character: 'codex', parent: agent.id, net: 'web',
        subagents: [null, {}, {kind: ''}, {kind: 'Plan', detail: 9}, ...Array(8).fill(validHelper)]}),
    {id: 'old', agent: 'claude', kind: 'headless', label: 'old', parent: 'old', net: ['web']},
])).agents;
assert.equal(child.parent, agent.id);
assert.equal(scene.targetName(child.net), 'Web');
assert.equal(child.subagents.length, 6);
assert.equal(child.subagents[0].detail, '');
assert.deepEqual(Object.assign({}, child.subagents[1]), validHelper);
assert.equal(legacy.parent, null);
assert.equal(legacy.net, null);
assert.equal(legacy.subagents.length, 0);
assert.equal(scene.snapshot(line([Object.assign({}, agent, {net: 'constructor'})])).agents[0].net, null);

for (const [width, height] of [[218, 202], [398, 298], [451, 320], [858, 678], [305, 530]]) {
    for (const count of [0, 6, 7, 12, 13, 27, 80, 180]) {
        const plan = scene.layout(width, height, count);
        assert.ok(plan.capacity >= count, 'the bridge shows the full feed');
        if (count <= 12) assert.equal((plan.scale * 4) % 1, 0, 'normal counts use quarter-step vector scaling');
        assert.ok(width - plan.width * plan.scale < Math.max(1, plan.scale));
        assert.ok(height - plan.height * plan.scale < Math.max(1, plan.scale));

        const occupants = scene.place([], makeAgents(count), plan, null, now, false);
        assert.equal(occupants.length, count);
        const desks = new Set();
        const seats = new Set();
        occupants.forEach((row, index) => {
            const {desk, lounge} = scene.station(plan, index);
            assert.ok(desk.x - 11 >= 0 && desk.x + 11 <= plan.spine - plan.halfCorridor + 1);
            assert.ok(lounge.x - 9 >= plan.spine + plan.halfCorridor - 1 && lounge.x + 9 <= plan.width);
            assert.ok(desk.y >= sprites.height && desk.lane < plan.height);
            assert.ok(desk.lane - sprites.height + 5 >= desk.y - 16,
                'a character in the aisle clears the bottom of each monitor');
            desks.add(`${desk.x},${desk.y}`);
            seats.add(`${lounge.x},${lounge.y}`);
        });
        assert.equal(desks.size, count);
        assert.equal(seats.size, count);
    }
}
const heroPlan = scene.layout(398, 298, 3);
assert.equal(heroPlan.scale, 2.25, 'few agents get the spacious Hero Bridge scale');
assert.equal(heroPlan.capacity, 6);
const plan = scene.layout(398, 298, 12);
assert.ok(plan.scale >= 1.5 && plan.scale < heroPlan.scale, '12 agents step down cleanly from Hero Bridge');
assert.ok(plan.capacity >= 12);
let layoutState = scene.selectLayout(398, 298, 6, null, now);
layoutState = scene.selectLayout(398, 298, 7, layoutState, now);
const dense = layoutState.plan;
assert.ok(dense.scale < heroPlan.scale, 'overflow reduces the scale immediately');
layoutState = scene.selectLayout(398, 298, 6, layoutState, now + 100);
assert.equal(layoutState.plan, dense);
assert.equal(layoutState.upgradeAt, Infinity, 'an upgrade needs at least one free desk');
layoutState = scene.selectLayout(398, 298, 5, layoutState, now + 200);
assert.equal(layoutState.upgradeAt, now + 200 + scene.layoutUpgradeDelay);
layoutState = scene.selectLayout(398, 298, 6, layoutState, now + 400);
assert.equal(layoutState.upgradeAt, Infinity, 'a brief drop in count does not move everyone');
layoutState = scene.selectLayout(398, 298, 4, layoutState, now + 500);
const upgradeAt = layoutState.upgradeAt;
layoutState = scene.selectLayout(398, 298, 5, layoutState, upgradeAt - 1);
assert.equal(layoutState.plan, dense);
assert.equal(layoutState.upgradeAt, upgradeAt);
assert.equal(scene.selectLayout(398, 298, 5, layoutState, upgradeAt).plan.key, heroPlan.key);
assert.equal(scene.selectLayout(400, 298, 5, layoutState, now + 600).plan.scale, 2.25,
    'resizing an edited card takes effect immediately');

function assertClearsSpineObstacles(points, testPlan, label) {
    const band = scene.spineBand(testPlan);
    for (let i = 1; i < points.length; i++) {
        const a = points[i - 1], b = points[i];
        const crosses = (a.x < testPlan.spine && b.x > testPlan.spine) || (a.x > testPlan.spine && b.x < testPlan.spine);
        if (crosses) {
            assert.ok(a.y <= band.top || a.y >= band.bottom,
                `${label}: spine crossing at y=${a.y} enters obstacle band [${band.top}..${band.bottom}]`);
        }
    }
}
const heroSlot0 = scene.station(heroPlan, 0);
const heroSlot2 = scene.station(heroPlan, 2);
assertClearsSpineObstacles(scene.route(heroPlan, heroSlot0.desk, heroSlot0.lounge), heroPlan, 'row0 desk->lounge');
assertClearsSpineObstacles(scene.route(heroPlan, heroSlot0.desk, heroPlan.coffee), heroPlan, 'row0 desk->coffee');
assertClearsSpineObstacles(scene.route(heroPlan, heroSlot0.lounge, heroPlan.door), heroPlan, 'row0 lounge->door');
assertClearsSpineObstacles(scene.route(heroPlan, heroSlot2.desk, heroSlot2.lounge), heroPlan, 'row1 desk->lounge (mascot)');
assertClearsSpineObstacles(scene.route(heroPlan, heroSlot2.lounge, heroSlot0.visit), heroPlan, 'row1 lounge->row0 visit');

const hudBox = [{x: 6, y: 268, width: 120, height: 26}];
const blRows = scene.place([], scene.snapshot(line(makeAgents(5))).agents, heroPlan, null, now, false);
const blPos = scene.positionedRows(blRows, now);
const blLabels = scene.captions(blPos, null, heroPlan, blRows[0].agent.id, now, 10, 14, 3, 156, hudBox);
const bl4 = blLabels.find(l => l.id === blRows[4].agent.id);
assert.ok(bl4, 'bottom-left agent still gets a visible caption');
assert.ok(bl4.y + bl4.height <= hudBox[0].y || bl4.x >= hudBox[0].x + hudBox[0].width,
    'bottom-left caption moves clear of the HUD pill');
const bl0 = blLabels.find(l => l.id === blRows[0].agent.id);
assert.ok(bl0.y >= Math.round((blPos[0].at.y + 1) * heroPlan.scale) || bl0.y + bl0.height <= Math.round((blPos[0].at.y - 25) * heroPlan.scale),
    'focused agent detail caption does not overlap its sprite');

const agents = makeAgents(12);
let rows = scene.place([], agents, plan, null, now, false);
rows = scene.place(rows, [...agents].reverse(), plan, plan, now, true);
assert.deepEqual(Array.from(rows, row => row.agent.id), agents.map(row => row.id));
assert.equal(scene.schedule(rows, null, null, now).interval, 340);
assert.equal(scene.schedule([], null, null, now).interval, 0);

const trace = scene.conduitPath({x: 20, y: 100}, {x: 80, y: 60});
assert.equal(trace.length, 3);
assert.deepEqual(Object.assign({}, scene.pathPoint(trace, 0)), {x: 20, y: 100});
assert.deepEqual(Object.assign({}, scene.pathPoint(trace, 1)), {x: 80, y: 60});
const mid = scene.pathPoint(trace, 0.5);
assert.ok(mid.x > 20 && mid.x < 80 && mid.y <= 100 && mid.y >= 60);

const externalSession = Object.assign({}, child, {state: 'reading'});
const activityRows = scene.place([], [agent, externalSession], plan, null, now, false);
const positions = scene.positionedRows(activityRows, now);
let activity = scene.updateActivity(new Map(), [agent, externalSession], now, true);
const bursts = activity.get(child.id);
assert.equal(bursts.packetUntil, now + scene.packetDuration);
assert.equal(bursts.messageUntil, bursts.packetUntil);
const segments = scene.connections(positions, activity, plan);
assert.equal(segments.length, 2);
assert.equal(segments[0].net, false);
assert.ok(Array.isArray(segments[0].path) && segments[0].path.length >= 2);
assert.equal(scene.packetProgress(segments[0].until, now + scene.packetDuration / 2), 0.5);
assert.equal(segments[1].net, true);
assert.equal(segments[1].to.x, Math.round(plan.rack.x * plan.scale));
assert.equal(segments[1].to.y, Math.round(plan.rack.y * plan.scale));
const geometryKey = scene.connectionKey(segments);
const shiftedPositions = delta => positions.map(position => Object.assign({}, position, {
    at: Object.assign({}, position.at, {x: position.at.x + delta}),
}));
assert.equal(scene.connectionKey(scene.connections(shiftedPositions(0.1), activity, plan)), geometryKey);
assert.notEqual(scene.connectionKey(scene.connections(shiftedPositions(1), activity, plan)), geometryKey);
const reorderedActivity = new Map(Array.from(activity).reverse());
assert.equal(scene.connectionKey(scene.connections(positions, reorderedActivity, plan)), geometryKey);
activity = scene.updateActivity(activity, [agent, externalSession], now + 1000, true);
assert.equal(activity.get(child.id).packetUntil, bursts.packetUntil);
assert.equal(scene.activityDeadline(activity, bursts.packetUntil), Infinity);
assert.ok(segments.every(segment => scene.packetProgress(segment.until, bursts.packetUntil) === -1));
assert.equal(scene.schedule([], null, null, now, activity).interval, 500);
assert.equal(scene.schedule([], null, null, bursts.packetUntil, activity).interval, 0);
assert.equal(scene.needsAnimation([], null, null, bursts.packetUntil, activity), false);
const reusedTarget = Object.assign({}, externalSession, {detail: 'Read another page'});
const quietAt = now + scene.packetCooldown;
const reuse = scene.updateActivity(activity, [agent, reusedTarget], quietAt, true);
assert.equal(scene.activityDeadline(reuse, quietAt), Infinity, 'detail changes leave a steady connection quiet');
assert.equal(scene.connectionKey(scene.connections(positions, reuse, plan)), geometryKey,
    'expired bursts leave the same lines on the canvas');

const changed = Object.assign({}, externalSession, {state: 'running', net: 'github', detail: 'Check pull requests'});
const throttledAt = bursts.packetUntil + 100;
const throttled = scene.updateActivity(activity, [agent, changed], throttledAt, true);
assert.equal(scene.schedule([], null, null, throttledAt, throttled).interval, 0,
    'a new target and state still respect the episode cooldown');
const changedAt = quietAt + 100;
activity = scene.updateActivity(activity, [agent, changed], changedAt, true);
assert.equal(activity.get(child.id).packetUntil, changedAt + scene.packetDuration);
assert.equal(activity.get(child.id).messageUntil, changedAt + scene.packetDuration);
const done = Object.assign({}, changed, {state: 'idle', net: null});
activity = scene.updateActivity(activity, [agent, done], changedAt + 100, true);
const finishedAt = activity.get(child.id).finishUntil;
assert.equal(finishedAt, changedAt + 100 + scene.finishDuration);
assert.equal(activity.get(child.id).packetUntil, 0, 'ending a call removes its beam');
activity = scene.updateActivity(activity, [agent, done], changedAt + 200, true);
assert.equal(activity.get(child.id).finishUntil, finishedAt, 'later snapshots do not extend a checkmark');
const doneRows = scene.place(activityRows, [agent, done], plan, plan, changedAt, false);
const donePositions = scene.positionedRows(doneRows, changedAt);
const labels = (points, selected, time) => scene.captions(points, activity, plan, selected, time, 11, 14, 2, 144);
assert.equal(labels(donePositions, child.id, finishedAt - 1)[0].bubble, '✓');
assert.equal(labels(donePositions, child.id, finishedAt)[0].bubble, '');
assert.equal(labels(donePositions, child.id, finishedAt)[0].detail, done.detail);
assert.equal(labels(donePositions, child.id, finishedAt)[0].status, 'Idle',
    'focused agent with detail keeps status on the nameplate');
const focusedNoDetail = [
    donePositions[0],
    { row: Object.assign({}, donePositions[1].row, { agent: Object.assign({}, done, { detail: '' }) }), at: donePositions[1].at },
];
const focusedNoDetailLabel = labels(focusedNoDetail, child.id, finishedAt)[0];
assert.equal(focusedNoDetailLabel.detail, 'Idle');
assert.equal(focusedNoDetailLabel.status, '', 'focused agent without detail does not duplicate status');
const restingLabels = labels(donePositions, '', finishedAt);
assert.equal(restingLabels.length, 2, 'at normal spacing both names are visible');
assert.ok(restingLabels.every(l => l.status !== ''), 'resting agents display their state at normal spacing');
const overlapping = [
    donePositions[0],
    Object.assign({}, donePositions[1], {at: donePositions[0].at}),
    {row: Object.assign({}, donePositions[0].row, {slot: 2, agent: Object.assign({}, agent, {id: 'claude:extra', nickname: 'Moss'})}), at: donePositions[0].at},
    {row: Object.assign({}, donePositions[0].row, {slot: 3, agent: Object.assign({}, agent, {id: 'claude:extra2', nickname: 'Wren'})}), at: donePositions[0].at},
];
const stacked = labels(overlapping, child.id, finishedAt);
assert.equal(stacked[0].id, child.id, 'the selected activity takes priority over a collision');
assert.ok(stacked.length >= 2, 'colliding agents stack without overlapping');
for (let i = 0; i < stacked.length; i++) {
    for (let j = i + 1; j < stacked.length; j++) {
        const [first, second] = [stacked[i], stacked[j]];
        assert.ok(first.y + first.height <= second.y || second.y + second.height <= first.y
            || first.x + first.width <= second.x || second.x + second.width <= first.x);
    }
}
const blocked = Object.assign({}, child, {state: 'waiting', net: 'ssh'});
activity = scene.updateActivity(activity, [blocked], changedAt + 300, false);
const blockedPositions = scene.positionedRows(scene.place([], [blocked], plan, null, now, false), now);
const waitingLabel = labels(blockedPositions, blocked.id, now + 3600000)[0];
assert.equal(waitingLabel.bubble, '', 'the wait marker is independent of caption placement');
assert.equal(waitingLabel.net, 'ssh');
assert.equal(scene.activityDeadline(activity, changedAt + 300), Infinity);
assert.equal(scene.connections(blockedPositions, activity, plan, changedAt + 300).length, 1, 'an absent parent has no edge');
activity = scene.updateActivity(activity, [blocked], changedAt + 500, true);
assert.equal(scene.activityDeadline(activity, changedAt + 500), Infinity, 'resume does not replay old effects');
const canceled = scene.updateActivity(activity, [Object.assign({}, blocked, {state: 'idle', net: null})], changedAt + 600, true);
assert.equal(canceled.get(blocked.id).finishUntil, 0, 'waiting to idle is not work completion');
const shown = scene.updateActivity(null, [agent, externalSession], now, true);
assert.equal(scene.activityDeadline(shown, now), Infinity, 'the first visible snapshot seeds activity silently');
assert.equal(scene.connectionKey(scene.connections(positions, shown, plan)), geometryKey,
    'static links are available on the first visible snapshot');

const entering = scene.place([], [agent], plan, null, now, true);
const enterWalk = entering[0].walk;
assert.equal(scene.schedule(entering, null, null, now).interval, 170);
const midway = now + 500;
const xy = ({x, y}) => ({x, y});
const entrancePos = scene.walkPosition(enterWalk, midway);
assert.ok(entrancePos.facing === -1 || entrancePos.facing === 1);
const entrancePosition = xy(entrancePos);
const exiting = scene.place(entering, [], plan, plan, midway, true);
assert.deepEqual(xy(scene.walkPosition(exiting[0].walk, midway)), entrancePosition);
assert.ok(exiting[0].walk.end - midway < enterWalk.end - now);
const returningAt = midway + 100;
const returnPosition = xy(scene.walkPosition(exiting[0].walk, returningAt));
const returning = scene.place(exiting, [agent], plan, plan, returningAt, true);
assert.deepEqual(xy(scene.walkPosition(returning[0].walk, returningAt)), returnPosition);
assert.equal(returning[0].goal, 'desk');
assert.equal(scene.advance(exiting, plan, exiting[0].walk.end, null).rows[0], null);
const paused = scene.pauseOffset(returning, 30000);
assert.deepEqual(xy(scene.walkPosition(paused[0].walk, returningAt + 30000)), returnPosition);
const settled = scene.settle(returning, plan, returningAt);
assert.equal(settled[0].walk, null);
assert.equal(settled[0].target, returning[0].target, 'motion off finishes the walk at its destination');
assert.equal(scene.settle(exiting, plan, midway)[0], null, 'motion off removes an exiting agent');

let mascot = scene.advanceMascot(null, settled, plan, now, true);
assert.equal(mascot.goal, 'home');
assert.equal(mascot.walk, null);
const mascotReady = agent.since * 1000 + scene.mascotWait;
mascot = scene.advanceMascot(mascot, settled, plan, mascotReady, true);
assert.equal(mascot.goal, 'watch');
assert.ok(mascot.walk);
assert.equal(scene.needsAnimation([], null, null, mascotReady, null, mascot), true);
const mascotArrived = mascot.walk.end;
mascot = scene.advanceMascot(mascot, settled, plan, mascotArrived, true);
assert.equal(mascot.walk, null);
assert.equal(mascot.due, mascotArrived + scene.mascotStay);
const mascotPaused = scene.pauseMascot(mascot, 5000);
assert.equal(mascotPaused.due, mascot.due + 5000);
assert.equal(mascotPaused.lastTrip, mascot.lastTrip + 5000);
mascot = scene.advanceMascot(mascot, settled, plan, mascot.due, true);
assert.equal(mascot.goal, 'home');
assert.ok(mascot.walk);
const mascotReturned = scene.advanceMascot(mascot, settled, plan, mascot.walk.end, true);
const mascotResized = scene.advanceMascot(mascotReturned, settled, heroPlan, mascot.walk.end + 100, true);
assert.equal(mascotResized.goal, 'home');
assert.equal(mascotResized.lastTrip, mascotReturned.lastTrip);
const mascotSettled = scene.settleMascot(mascot, plan);
assert.equal(mascotSettled.walk, null);
assert.equal(mascotSettled.goal, 'home');

function assertSettlesInLounge(row, time) {
    const settledRow = scene.settle([row], plan, time)[0];
    assert.equal(settledRow.goal, 'lounge');
    assert.deepEqual(settledRow.target, scene.station(plan, row.slot).lounge);
    assert.equal(settledRow.walk, null);
    assert.equal(settledRow.due, Infinity, 'an interrupted outing leaves no active deadline');
}

const idleAgents = makeAgents(2).map((row, index) => Object.assign({}, row, {state: 'idle', since: at + index}));
rows = scene.place([], idleAgents, plan, null, now, false);
let summoned = scene.summonCoffee(rows, plan, now);
assert.equal(summoned[0].goal, 'coffee');
assert.equal(summoned[1].goal, 'desk');
({rows: summoned} = scene.advance(summoned, plan, Math.ceil(summoned[0].walk.end), null));
({rows: summoned} = scene.advance(summoned, plan, summoned[0].due, null));
assert.equal(summoned[0].goal, 'lounge');
assert.ok(summoned[0].coffeeReturn);
const sleepingLounger = Object.assign({}, summoned[0], {walk: null, goal: 'lounge',
    agent: Object.assign({}, idleAgents[0], {since: at - 700})});
const summonedFromLounge = scene.summonCoffee([sleepingLounger], plan, now + 10000);
assert.equal(summonedFromLounge[0].goal, 'coffee');

assert.equal(scene.schedule(rows, null, null, now).deadline, now + scene.idleBreak);
let time = now + scene.idleBreak;
({rows} = scene.advance(rows, plan, time, null));
assert.equal(rows[0].goal, 'coffee');
assert.equal(rows[1].goal, 'desk', 'synthesizer serves one agent at a time');
assertSettlesInLounge(rows[0], time);
time = Math.ceil(rows[0].walk.end);
({rows} = scene.advance(rows, plan, time, null));
assert.equal(scene.schedule(rows, null, null, time).interval, 500);
assert.equal(scene.frame(rows[0], false, false, time, null), 'coffee');
assertSettlesInLounge(rows[0], time);
time = rows[0].due;
({rows} = scene.advance(rows, plan, time, null));
assert.equal(rows[0].goal, 'lounge');
assert.ok(rows[0].coffeeReturn);
assert.equal(rows[1].goal, 'coffee');
time = Math.ceil(Math.max(rows[0].walk.end, rows[1].walk.end));
({rows} = scene.advance(rows, plan, time, null));
time = rows[1].due;
({rows} = scene.advance(rows, plan, time, null));
time = Math.ceil(rows[1].walk.end);
let chat;
({rows, chat} = scene.advance(rows, plan, time, null));
assert.equal(scene.schedule(rows, chat, null, time).interval, 500);
assert.equal(scene.frame(rows[0], false, false, time, chat), 'chat');
assert.equal(scene.frame(rows[1], false, false, time + 500, chat), 'chat');
({rows, chat} = scene.advance(rows, plan, chat.end, chat));
assert.equal(chat, null);
assert.equal(scene.schedule(rows, chat, null, time).interval, 0);
time = now + scene.sleepAfter;
assert.equal(scene.frame(rows[0], false, false, time, null), 'sleep');
assert.equal(scene.frame(rows[1], false, false, time, null), 'rest');
assert.equal(scene.schedule(rows, null, null, time).deadline, time + 1000);
assert.equal(scene.schedule(rows, null, null, time + 1000).deadline, Infinity);

const workResumes = Object.assign({}, idleAgents[0], {state: 'waiting', since: time / 1000});
const backAtWork = scene.place(rows, [workResumes, idleAgents[1]], plan, plan, time, true);
assert.equal(backAtWork[0].goal, 'desk');
assert.ok(backAtWork[0].walk);
const waiting = scene.advance(backAtWork, plan, backAtWork[0].walk.end, null).rows[0];
assert.equal(scene.frame(waiting, false, false, time, null), 'waitA');
assert.equal(scene.frame(waiting, false, true, time, null), 'waitB');
assert.equal(scene.schedule([waiting], null, null, time).interval, 500);
assert.equal(scene.schedule([waiting], null, null, time).deadline, time + scene.waitDuration);
assert.equal(scene.needsAnimation([waiting], null, null, time), true);
assert.equal(scene.frame(waiting, false, true, time + scene.waitDuration, null), 'wait');
assert.equal(scene.schedule([waiting], null, null, time + scene.waitDuration).interval, 0);
assert.equal(scene.schedule([waiting], null, null, time + scene.waitDuration).deadline, time + scene.waitPeriod);
assert.equal(scene.needsAnimation([waiting], null, null, time + scene.waitDuration), false);
assert.equal(scene.frame(waiting, false, false, time + scene.waitPeriod, null), 'waitA');
assert.equal(scene.needsAnimation([waiting], null, null, time + scene.waitPeriod), true);
assert.equal(scene.needsAnimation([waiting, settled[0]], null, null, time + scene.waitDuration), true,
    'another active agent keeps the animation watch enabled');
const thinking = Object.assign({}, waiting, {agent: Object.assign({}, waiting.agent, {state: 'thinking'})});
assert.equal(scene.schedule([thinking], null, null, time).interval, 500);
assert.ok(scene.schedule([thinking, ...settled], null, null, time).ambient, 'thinking uses the slow phase even when another agent types');

const checkTime = now + scene.idleBreak + 14000;
const lounging = Object.assign({}, rows[0], {walk: null, goal: 'lounge'});
const blip = Object.assign({}, lounging.agent, {state: 'running', since: (checkTime + 100000) / 1000});
let after = scene.place([lounging], [blip], plan, plan, checkTime + 100000, true);
assert.equal(after[0].goal, 'lounge', 'a short task does not send the agent to the desk');
({rows: after} = scene.advance(after, plan, checkTime + 100000 + scene.busyGrace, null));
assert.equal(after[0].goal, 'desk', 'work that lasts goes to the desk');
const asked = Object.assign({}, lounging.agent, {state: 'waiting', since: (checkTime + 100000) / 1000});
assert.equal(scene.place([lounging], [asked], plan, plan, checkTime + 100000, true)[0].goal, 'desk');
const coffeeAgain = Object.assign({}, lounging, {goal: 'desk', lastBreak: checkTime});
assert.ok(scene.idleAt(coffeeAgain) >= checkTime + scene.breakCooldown, 'coffee at most every ten minutes');

const monitor = {id: 2, x: -1920, y: 50, activeWorkspace: {id: 8}, specialWorkspace: {id: -99}};
const overlap = {monitor: 2, mapped: true, workspace: {id: 8}, at: [-1900, 90], size: [400, 300]};
const bounds = {x: 20, y: 10, width: 400, height: 300};
const offset = {x: 0, y: 30};
assert.ok(scene.covered(monitor, scene.workspaceClients(monitor, [overlap]), bounds, offset));
assert.ok(!scene.covered(monitor, [overlap], bounds, {x: 0, y: 31}));
assert.ok(scene.covered(monitor, [Object.assign({}, overlap, {size: [10, 10], fullscreen: 2})], bounds, offset));
assert.ok(!scene.covered(monitor, [Object.assign({}, overlap, {size: [10, 10], fullscreen: 1})], bounds, offset));
const left = Object.assign({}, overlap, {size: [200, 300]});
const right = Object.assign({}, overlap, {at: [-1700, 90], size: [200, 300]});
assert.ok(scene.covered(monitor, [left, right], bounds, offset));
assert.ok(!scene.covered(monitor, [left, Object.assign({}, right, {at: [-1699, 90]})], bounds, offset));
assert.equal(scene.workspaceClients(monitor, [Object.assign({}, overlap, {mapped: false}),
    Object.assign({}, overlap, {monitor: 1}), Object.assign({}, overlap, {workspace: {id: 9}}),
    Object.assign({}, overlap, {hidden: true})]).length, 0);
assert.equal(scene.workspaceClients(monitor, [Object.assign({}, overlap, {workspace: {id: -99}}),
    Object.assign({}, overlap, {workspace: {id: 9}, pinned: true})]).length, 2);
assert.ok(!scene.floatingIntersects(monitor, [overlap], bounds, offset));
assert.ok(scene.floatingIntersects(monitor, [Object.assign({}, overlap, {floating: true})], bounds, offset));
assert.ok(!scene.floatingIntersects(monitor, [Object.assign({}, overlap, {floating: true, at: [-1500, 90]})], bounds, offset));
assert.ok(!scene.floatingIntersects(monitor, [Object.assign({}, overlap, {floating: true, at: null})], bounds, offset));

const themes = path.resolve(__dirname, '../../themes');
const templateBody = fs.readFileSync(path.join(themes, 'templates/quickshell.tpl'), 'utf8')
    .split('\n').filter(l => !/^# *theme:/.test(l)).join('\n');
const statusFallback = {status_warning: 'yellow', status_available: 'green', status_urgent: 'red'};
const renderPalette = tomlPath => {
    const colors = {};
    for (const line of fs.readFileSync(tomlPath, 'utf8').split('\n')) {
        const m = line.match(/^([a-z_]+)\s*=\s*"([^"]*)"/);
        if (m) colors[m[1]] = m[2];
    }
    const rendered = templateBody.replace(/\{\{([a-z_]+)\}\}/g, (_, k) => colors[k] ?? colors[statusFallback[k]] ?? '');
    return JSON.parse(rendered);
};
const decode = url => decodeURIComponent(url.slice(url.indexOf(',') + 1));
let testedThemes = 0;
for (const name of fs.readdirSync(themes)) {
    const target = path.join(themes, name, 'colors.toml');
    if (!fs.existsSync(target)) continue;
    const palette = renderPalette(target);
    testedThemes++;
    for (const identity of sprites.identities) {
        const pairs = sprites.skins[identity].variants.map(roles => roles.map(role => palette[role].toLowerCase()).join('/'));
        assert.equal(new Set(pairs).size, 6, `${name}: distinct ${identity} coats and accessories`);
    }
    if (name === 'graphite' || name === 'flexoki-light') {
        const paletteKey = JSON.stringify(palette);
        const waitBubble = sprites.waitingBubble(palette);
        assert.equal(sprites.waitingBubble(Object.assign({}, palette)), waitBubble);
        assert.ok(decode(waitBubble).includes(`stroke="${palette.statusWarning}"`));
        assert.deepEqual(Object.keys(sprites.networkPaths).sort(), Object.keys(scene.targets).sort());
        for (const target of Object.keys(sprites.networkPaths)) {
            const icon = sprites.networkIcon(target, palette.cyan);
            const xml = decode(icon);
            assert.ok(xml.includes(`stroke="${palette.cyan}"`));
            assert.ok(!xml.includes('undefined'));
            assert.equal(sprites.networkIcon(target, palette.cyan), icon);
        }
        for (const identity of sprites.identities) {
            for (let variant = 0; variant < 6; variant++) {
                const url = sprites.strip(palette, paletteKey, identity, variant);
                assert.ok(url.startsWith('data:image/svg+xml;utf8,'));
                const xml = decode(url);
                assert.ok(xml.includes(`width="${sprites.stripWidth}" height="${sprites.stripHeight}"`));
                assert.ok(!xml.includes('undefined'));
                assert.ok(xml.length < 32 * 1024, 'vector character strip stays compact');
                assert.equal(sprites.strip(Object.assign({}, palette), paletteKey, identity, variant), url);
            }
        }
        assert.equal(sprites.cachedStrips.size, 24);
        for (const pose of ['nap', 'sit', 'glideA', 'glideB', 'happy']) {
            const m = sprites.mascot(palette, paletteKey, pose);
            assert.ok(!decode(m).includes('undefined'));
        }
        assert.ok(!decode(sprites.drone(palette, paletteKey, 'cyan')).includes('undefined'));
        assert.ok(!decode(sprites.glowOrb(palette.cyan)).includes('undefined'));
        const key = [paletteKey, plan.key, plan.capacity, 'night:storm', 1, 1, 4].join('|');
        const furnished = [];
        const url = sprites.room(palette, plan, key, (roomPlan, slot) => {
            furnished.push(slot);
            return scene.station(roomPlan, slot);
        }, {phase: 'night', weather: 'storm', isNight: true}, {shutters: true, nightLamp: true, projects: 4});
        assert.deepEqual(furnished, Array.from({length: plan.capacity}, (_, slot) => slot));
        assert.equal(sprites.room(palette, plan, key, () => assert.fail('room cache missed')), url);
        const room = decode(url);
        assert.ok(room.includes(`viewBox="0 0 ${plan.width} ${plan.height}"`));
        assert.ok(!room.includes('undefined'));
        assert.equal(sprites.daylight(palette), name === 'flexoki-light');
    }
}
assert.ok(testedThemes >= 28);

const rects = new Set();
for (const pose of sprites.frames) {
    const rect = sprites.frameRect(pose);
    assert.equal(rect, sprites.frameRect(pose), 'source clips are reused');
    assert.ok(rect.x >= 0 && rect.x + rect.width <= sprites.stripWidth);
    assert.equal(rect.y, 0);
    assert.equal(rect.height, sprites.stripHeight);
    rects.add(rect.x);
}
assert.equal(rects.size, sprites.frames.length);
console.log(`Command bridge: feed, 4 identities, sky/weather, mascot, conduits, coverage and ${testedThemes} palettes passed`);
