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
const held = {sampled_at: 20, percent: 80, on_battery: false, rate_w: 0.2, charge_limit: {limited: true, limit: 80}};
assert.equal(battery.stateLabel('pending-charge', held, 21), 'At charge limit');
assert.equal(battery.stateLabel('pending-charge', held, 81), 'Not charging');
for (const change of [{rate_w: 0.3}, {percent: 60}, {on_battery: true},
    {charge_limit: {...held.charge_limit, top_up: {}}}, {charge_limit: {...held.charge_limit, limited: false}}])
    assert.equal(battery.stateLabel('pending-charge', {...held, ...change}, 21), 'Not charging');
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
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 80, original: {mode: 'Adaptive', end: 80}}}), false);
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 80, original: {mode: 'Custom', end: 80}}}), true);
assert.equal(battery.limitDescription({mode: 'Custom', start: null, value: 80}).includes('null'), false);
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 'Maximize Battery Health Management'}}), true);
assert.equal(battery.limitIs80({limit: 100, top_up: {restore: 'Let HP Manage My Battery Health'}}), false);
assert.equal(battery.canTopUp({once: true, mode: 'Adaptive', value: 100}), true);
assert.equal(battery.canTopUp({once: false, mode: 'Standard', value: 80}), false);
assert.equal(battery.canTopUp({once: true, mode: 'Custom', value: 100}), false);
assert.equal(battery.canTopUp({once: false, top_up: {restore: 80}}), true);
assert.equal(battery.limitDescription({reason: 'BIOS admin password is set'}), 'BIOS admin password is set');
assert.equal(battery.limitDescription({pending_reboot: true, reason: 'Firmware reason'}), 'Restart to apply the charge limit.\nFirmware reason');

const icon = b => ({...battery.iconState(b)});
assert.deepEqual(icon(null), {
    valid: false, percent: 0, fraction: 0, charging: false, level: 'normal', label: '--',
});
assert.deepEqual(icon({percent: Number.NaN, status: 'Discharging'}), {
    valid: false, percent: 0, fraction: 0, charging: false, level: 'normal', label: '--',
});
assert.deepEqual(icon({percent: 95, status: 'Discharging'}), {
    valid: true, percent: 95, fraction: 0.95, charging: false, level: 'normal', label: '95%',
});
assert.deepEqual(icon({percent: 25, status: 'Discharging'}), {
    valid: true, percent: 25, fraction: 0.25, charging: false, level: 'warn', label: '25%',
});
assert.deepEqual(icon({percent: 15, status: 'Discharging'}), {
    valid: true, percent: 15, fraction: 0.15, charging: false, level: 'low', label: '15%',
});
assert.deepEqual(icon({percent: 10, status: 'Charging'}), {
    valid: true, percent: 10, fraction: 0.1, charging: true, level: 'charging', label: '10%',
});
assert.deepEqual(icon({percent: 108, status: 'Full'}), {
    valid: true, percent: 100, fraction: 1, charging: false, level: 'normal', label: '100%',
});
assert.deepEqual(icon({percent: 0, status: 'Discharging'}), {
    valid: true, percent: 0, fraction: 0, charging: false, level: 'low', label: '0%',
});

const barApplet = fs.readFileSync(path.join(__dirname, '../bar/BarApplet.qml'), 'utf8');
assert.match(barApplet, /id: batterySeg[\s\S]*?Battery\.iconState\(battery\)/);
assert.match(barApplet, /id: batterySeg[\s\S]*?iconComponent: Component/);
assert.match(barApplet, /track\.width \* batterySeg\.info\.fraction/);

console.log('Battery card: status, estimates, hourly scale, icon fill states and charge limit states passed');
