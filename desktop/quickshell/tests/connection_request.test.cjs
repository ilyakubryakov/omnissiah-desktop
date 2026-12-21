const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const read = name => fs.readFileSync(__dirname + '/../bar/' + name + '.qml', 'utf8');
const processQml = read('ConnectionRequest');
const start = processQml.match(/onStarted: (\{[\s\S]*?\n            \})/)[1];
const change = processQml.match(/onRunningChanged: (.*)/)[1];
const finish = processQml.match(/function finish\(timeout\) \{[\s\S]*?\n            \}/)[0];
function request() {
    const replies = [];
    const root = {task: null, watchdog: {restart() {}, stop() {}}, finished: r => replies.push(r)};
    const ctx = vm.createContext({root, replies, launched: false, running: false, reply: null, result: null,
        write() {}, input: '{}', destroy() {}});
    ctx.job = ctx;
    root.task = vm.runInContext('job', ctx);
    vm.runInContext(finish, ctx);
    return ctx;
}
{
    const ctx = request();
    vm.runInContext(change, ctx);
    assert.equal(ctx.replies[0].error, 'Helper unavailable');
    assert.equal(ctx.root.task, null);
}
for (const resultFirst of [true, false]) {
    const ctx = request();
    ctx.running = true;
    vm.runInContext(change, ctx);
    vm.runInContext('(function () ' + start + ')()', ctx);
    assert.equal(ctx.input, '');
    ctx.running = false;
    vm.runInContext(change, ctx);
    const exited = () => { ctx.result = 0; ctx.finish(false); };
    const eof = () => { ctx.reply = {ok: true}; ctx.finish(false); };
    (resultFirst ? exited : eof)();
    assert.equal(ctx.replies.length, 0);
    (resultFirst ? eof : exited)();
    ctx.finish(true);
    assert.deepEqual(ctx.replies, [{ok: true}]);
}
{
    const dialog = {visible: false, open() {}};
    const ctx = vm.createContext({DesktopData: {}, vpnFile: dialog, pick: dialog, importer: {},
        canAct: true, opened: true, pending: null});
    vm.runInContext(read('ConnectionsPage').match(/function chooseVpn\(kind\) \{[\s\S]*?\n    \}/)[0], ctx);
    vm.runInContext(read('MobileDevices').match(/function begin\(action, row\) \{[\s\S]*?\n    \}/)[0], ctx);
    ctx.chooseVpn('wireguard');
    assert.equal(ctx.DesktopData.choosingFile, false);
    assert.equal(ctx.importer.failed, true);
    ctx.begin('share', {});
    assert.equal(ctx.DesktopData.choosingFile, false);
    assert.equal(ctx.pending, null);
}
console.log('Connections: spawn failures, exit and EOF ordering, unavailable file pickers passed');
