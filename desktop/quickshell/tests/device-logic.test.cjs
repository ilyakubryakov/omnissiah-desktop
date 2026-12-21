const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const d = vm.createContext({})
vm.runInContext(fs.readFileSync(path.join(__dirname, '../bar/DeviceLogic.js'), 'utf8').replace('.pragma library', ''), d)

const one = {deviceName: 'Headset', address: '00:00:00:01:AA:BB', paired: false, connected: false}
const two = {...one, address: '00:00:00:01:CC:DD'}
const adapter = {enabled: true, adapterId: 'hci0', devices: {values: [two, one]}}
const rows = d.btList(adapter)
assert.equal(rows.length, 2)
assert.equal(rows[0].label, 'Headset · AA:BB')
assert.equal(rows[1].label, 'Headset · CC:DD')
assert.equal(d.btDevice(adapter, rows[0]), one)
assert.equal(d.btDevice({...adapter, adapterId: 'hci1'}, rows[0]), null)
adapter.devices.values = [one, two]
assert.equal(d.btDevice(adapter, rows[0]), one)
one.connected = true
assert.equal(d.btDevice(adapter, rows[0]), null)
assert.equal(d.btDone('connect', one), true)
assert.equal(d.btDone('pair', one), false)
assert.equal(d.btDone('pair', {...one, paired: true, pairing: true}), false)
assert.equal(d.btDone('pair', {...one, paired: true, pairing: false}), true)
assert.equal(d.btDone('forget', one), false)
assert.equal(d.btDone('disconnect', one), false)
adapter.devices.values = [two]
assert.equal(d.btDevice(adapter, rows[0]), null)
assert.equal(d.btDone('forget', null), true)
assert.equal(d.btDone('connect', null), false)
const out = {id: 42, name: 'bluez_output.00_00_00_01_AA_BB.1', audio: {}, isSink: true}
assert.equal(d.headset([out], one.address), out)
assert.equal(d.headset([out], two.address), null)
assert.equal(d.headset([{...out, isStream: true}], one.address), null)
assert.equal(d.nodeFor([{id: 42, name: 'new'}], out), null)
assert.equal(d.nodeFor([out], out), out)
assert.equal(d.audioLabel({description: 'sof-soundwire Headphones Output'}), 'Headphones')
assert.equal(d.audioLabel({description: 'Built-in Audio Speakers'}), 'Speakers')
assert.equal(d.audioLabel({description: 'USB Recording Input'}), 'USB Recording')
for (const name of ['eDP-1', 'LVDS-1', 'DSI-2'])
    assert.equal(d.displayName({name, model:'ABC123'}), 'Built-in Display')
assert.equal(d.displayName({name:'DP-2', make:'Dell', model:'0x1234'}), 'Dell')
assert.equal(d.displayName({name:'DP-3', model:'123'}), 'DP-3')
const modes = [[3200,2000],[2560,1600],[2304,1440],[2048,1280],[1920,1200],[1920,1080],[1280,720]]
    .map(([width,height]) => ({width,height}))
assert.deepEqual(Array.from(d.quickModes({...modes[6], modes}), m => m.height), [2000,1600,1440,1280,720])
assert.deepEqual(Array.from(d.quickModes({...modes[0], modes}), m => m.height), [2000,1600,1440,1280,1200])
console.log('Bluetooth, PipeWire and display identity checks passed')
