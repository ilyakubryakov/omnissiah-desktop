const assert = require('node:assert/strict')
const path = require('node:path')
const {execFileSync} = require('node:child_process')
const helper = path.resolve(__dirname, '../../bin/oninix-world-clocks')
const run = (...args) => JSON.parse(execFileSync('python3', [helper, ...args], {encoding: 'utf8'}))
const at = iso => run('--at', String(Date.parse(iso) / 1000), '--',
    'Europe/London', 'America/New_York', 'Asia/Kolkata', 'Not/A_Timezone', '../invalid')
assert.deepEqual(at('2026-07-01T12:00:00Z'), {
    'Europe/London': '13:00', 'America/New_York': '08:00', 'Asia/Kolkata': '17:30'
})
assert.deepEqual(at('2026-01-01T12:00:00Z'), {
    'Europe/London': '12:00', 'America/New_York': '07:00', 'Asia/Kolkata': '17:30'
})
assert.equal(at('2026-03-29T00:59:00Z')['Europe/London'], '00:59')
assert.equal(at('2026-03-29T01:00:00Z')['Europe/London'], '02:00')
assert.ok(run('--catalog').includes('Europe/Berlin'))
console.log('world clocks: ok')
