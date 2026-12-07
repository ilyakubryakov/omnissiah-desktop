const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const logic = vm.createContext({});
vm.runInContext(fs.readFileSync(__dirname + '/../bar/ResourceLogic.js', 'utf8').replace('.pragma library', ''), logic);
const parse = text => ({...logic.gpu(text)});
assert.deepEqual(parse(''), {});
assert.deepEqual(parse('bad\nUnsupported|N/A|N/A|N/A|0'), {});
assert.deepEqual(parse('NVIDIA GPU| 82|23|2048|8192\nOther|40|0|0|8192'),
    {name: 'NVIDIA GPU', temp: 82, load: 23, used: 2048, total: 8192, vramPct: 25});
assert.deepEqual(parse('AMD GPU||0||'), {name: 'AMD GPU', temp: null, load: 0, used: null, total: null, vramPct: null});
