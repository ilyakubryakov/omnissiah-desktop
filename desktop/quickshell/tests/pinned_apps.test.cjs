const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const barDir = path.join(__dirname, '../bar');
const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(barDir, 'PinnedLogic.js'), 'utf8').replace('.pragma library', ''), ctx);
const migrate = (ids, apps) => JSON.parse(JSON.stringify(ctx.migrateFileManager(ids, apps)));

const folio = { 'folio': {}, kitty: {} };
assert.deepEqual(migrate(['kitty', 'org.kde.dolphin', 'firefox'], folio), ['kitty', 'folio', 'firefox']);
assert.deepEqual(migrate(['org.kde.dolphin', 'kitty', 'folio'], folio), ['folio', 'kitty']);
assert.deepEqual(migrate(['folio', 'org.kde.dolphin', 'kitty'], folio), ['folio', 'kitty']);
assert.deepEqual(migrate(['kitty', 'org.kde.dolphin'], { ...folio, 'org.kde.dolphin': {} }), ['kitty', 'org.kde.dolphin']);
assert.deepEqual(migrate(['kitty', 'org.kde.dolphin'], { kitty: {} }), ['kitty', 'org.kde.dolphin']);
assert.deepEqual(migrate(['kitty'], folio), ['kitty']);
assert.deepEqual(migrate(['org.kde.dolphin'], {}), ['org.kde.dolphin']);

assert.deepEqual(migrate(['dev.noctalia.luciole', 'kitty', 'folio'], folio), ['folio', 'kitty']);
assert.deepEqual(migrate(['dev.noctalia.luciole'], {...folio, 'dev.noctalia.luciole': {}}), ['dev.noctalia.luciole']);

const pinned = fs.readFileSync(path.join(barDir, 'PinnedApps.qml'), 'utf8');
assert.match(pinned, /import "PinnedLogic\.js" as Pinned/);
assert.match(pinned, /root\.loaded = true\s*\n\s*root\.migrate\(\)/);
assert.match(pinned, /function onAppsChanged\(\) \{ root\.migrate\(\) \}/);

console.log('pinned_apps: ok');
