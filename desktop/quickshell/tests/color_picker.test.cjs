const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const ctx = vm.createContext({});
vm.runInContext(
    fs.readFileSync(__dirname + '/../bar/ColorPickerLogic.js', 'utf8').replace('.pragma library', ''),
    ctx,
);

assert.equal(ctx.clampCoord(-5, 1920), 0);
assert.equal(ctx.clampCoord(9999, 1920), 1919);
assert.equal(ctx.clampCoord(42.9, 1920), 42);

assert.deepEqual({ ...ctx.nudge(10, 10, 1, 0, 100, 100, false) }, { x: 11, y: 10 });
assert.deepEqual({ ...ctx.nudge(10, 10, 1, -1, 100, 100, true) }, { x: 20, y: 0 });
assert.deepEqual({ ...ctx.nudge(95, 95, 1, 1, 100, 100, true) }, { x: 99, y: 99 });

assert.equal(ctx.zoomStep(11, 120), 9);
assert.equal(ctx.zoomStep(11, -120), 13);
assert.equal(ctx.zoomStep(7, 120), 7);
assert.equal(ctx.zoomStep(21, -120), 21);

assert.deepEqual({ ...ctx.clipRect(50, 50, 11, 200, 200) }, { x: 45, y: 45, w: 11, h: 11 });
assert.deepEqual({ ...ctx.clipRect(0, 0, 11, 200, 200) }, { x: 0, y: 0, w: 11, h: 11 });
assert.deepEqual({ ...ctx.clipRect(199, 199, 11, 200, 200) }, { x: 189, y: 189, w: 11, h: 11 });

const nearRight = ctx.loupePosition(1900, 1060, 1920, 1080, 180, 220, 16);
assert.ok(nearRight.x + 180 <= 1920 && nearRight.y + 220 <= 1080, 'Loupe stays on screen near corner');
assert.ok(nearRight.x < 1900 && nearRight.y < 1060, 'Loupe flips left/up near bottom-right corner');

assert.equal(ctx.isDarkRgb(10, 10, 10), true);
assert.equal(ctx.isDarkRgb(240, 240, 240), false);

const pickerQml = fs.readFileSync(__dirname + '/../bar/ColorPicker.qml', 'utf8');
const captureBlock = pickerQml.slice(pickerQml.indexOf('id: captureProc'), pickerQml.indexOf('id: samplerProc'));
if (!/onStreamFinished:[\s\S]*?captureProc\.streamDone = true[\s\S]*?captureProc\.finish\(\)/.test(captureBlock)) throw new Error('capture stream must call finish');
if (!/onExited:[\s\S]*?captureProc\.exited = true[\s\S]*?captureProc\.finish\(\)/.test(captureBlock)) throw new Error('capture exit must call finish');
if (!/function finish\(\) \{\s*if \(!exited \|\| !streamDone\) return/.test(captureBlock)) throw new Error('finish must wait for both exit and stream');
if (!/captureProc\.streamDone = false[\s\S]*?captureProc\.running = true/.test(pickerQml)) throw new Error('capture state must reset before start');

console.log('ColorPickerLogic: clamp, 1px/10px nudge, zoom bounds, clipRect, loupe placement and luminance passed');
