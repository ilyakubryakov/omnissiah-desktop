const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const logicPath = path.join(__dirname, '../bar/BatteryLogic.js');
const battery = vm.createContext({});
vm.runInContext(fs.readFileSync(logicPath, 'utf8').replace('.pragma library', ''), battery);

assert.equal(battery.percent(null), '-');
assert.equal(battery.percent(0), '0%');
assert.equal(battery.number(54.83, 1), '54.8');
assert.equal(battery.duration(0), '0 min');
assert.equal(battery.duration(1), '<1 min');
assert.equal(battery.duration(7500), '2 h 5 min');

assert.equal(battery.stateLabel('pending-charge'), 'Not charging');
assert.equal(battery.rateAndTime({state: 'charging', rate_w: 14.53, time_to_full_s: 1620}), '14.5 W · 27 min to full');
assert.equal(battery.rateAndTime({state: 'discharging', rate_w: null, time_to_empty_s: 7500}), '2 h 5 min left');
assert.equal(battery.rateAndTime({state: 'full', rate_w: 0, time_to_full_s: null}), '0.0 W');
assert.equal(battery.rateAndTime({state: 'pending-charge', rate_w: null, time_to_empty_s: 3600}), '');

assert.equal(battery.fraction(null), 0);
assert.equal(battery.fraction(101), 1);
assert.equal(battery.fraction(1800, 3600), 0.5);
assert.equal(battery.fraction(7200, 3600), 1);

assert.equal(battery.limitIs80({limit: 80}), true);
assert.equal(battery.limitIs80({limit: 90}), false);
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 80}}), true);
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 'Maximize Battery Health Management'}}), true);
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 'Let HP Manage My Battery Health'}}), false);
assert.equal(battery.limitDescription({reason: 'BIOS admin password is set'}), 'BIOS admin password is set');
assert.equal(battery.limitDescription({pending_reboot: true, reason: 'Firmware reason'}), 'Restart to apply the charge limit.\nFirmware reason');

console.log('Battery card: status, estimates, hourly scale and charge limit states passed');
