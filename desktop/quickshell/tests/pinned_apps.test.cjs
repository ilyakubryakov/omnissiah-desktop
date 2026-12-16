const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const barDir = path.join(__dirname, '../bar');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(barDir, 'PinnedLogic.js'), 'utf8').replace('.pragma library', ''), ctx);
const migrate = (ids, apps) => JSON.parse(JSON.stringify(ctx.migrateFileManager(ids, apps)));

const luciole = { 'dev.noctalia.luciole': {}, kitty: {} };
assert.deepEqual(migrate(['kitty', 'org.kde.dolphin', 'firefox'], luciole), ['kitty', 'dev.noctalia.luciole', 'firefox']);
assert.deepEqual(migrate(['org.kde.dolphin', 'kitty', 'dev.noctalia.luciole'], luciole), ['dev.noctalia.luciole', 'kitty']);
assert.deepEqual(migrate(['dev.noctalia.luciole', 'org.kde.dolphin', 'kitty'], luciole), ['dev.noctalia.luciole', 'kitty']);
assert.deepEqual(migrate(['kitty', 'org.kde.dolphin'], { ...luciole, 'org.kde.dolphin': {} }), ['kitty', 'org.kde.dolphin']);
assert.deepEqual(migrate(['kitty', 'org.kde.dolphin'], { kitty: {} }), ['kitty', 'org.kde.dolphin']);
assert.deepEqual(migrate(['kitty'], luciole), ['kitty']);
assert.deepEqual(migrate(['org.kde.dolphin'], {}), ['org.kde.dolphin']);

const pinned = fs.readFileSync(path.join(barDir, 'PinnedApps.qml'), 'utf8');
assert.match(pinned, /import "PinnedLogic\.js" as Pinned/);
assert.match(pinned, /root\.loaded = true\s*\n\s*root\.migrate\(\)/);
assert.match(pinned, /function onAppsChanged\(\) \{ root\.migrate\(\) \}/);

console.log('pinned_apps: ok');
