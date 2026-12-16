'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const repo = path.resolve(__dirname, '..', '..');
const logicPath = path.join(repo, 'quickshell/bar/ScreenshotLogic.js');
const qmlPath = path.join(repo, 'quickshell/bar/ScreenshotToast.qml');

const rawLogic = fs.readFileSync(logicPath, 'utf8').replace(/^\s*\.pragma\s+library\s*\n/, '');
const sandbox = {};
vm.runInNewContext(rawLogic, sandbox, { filename: logicPath });

const {
    DEFAULT_DURATION_MS,
    MIN_RESUME_MS,
    validPreviewPath,
    validSavedPath,
    pickOutput,
    fileUrl,
    editCommand,
    saveCommand,
    resumeDuration,
} = sandbox;

assert.equal(DEFAULT_DURATION_MS, 5000);
assert.equal(MIN_RESUME_MS, 1500);

assert.equal(validPreviewPath('/run/user/1000/oninix-shot-preview/shot-abc123.png', '/run/user/1000'), true);
assert.equal(validPreviewPath('/run/user/1000/oninix-shot-preview/shot-abc123.png', '/run/user/1000/'), true);
assert.equal(validPreviewPath('/run/user/1000/oninix-shot-preview/../etc/passwd.png', '/run/user/1000'), false);
assert.equal(validPreviewPath('/run/user/1000/oninix-shot-preview/sub/shot.png', '/run/user/1000'), false);
assert.equal(validPreviewPath('/run/user/1000/oninix-shot-preview/shot.sh', '/run/user/1000'), false);
assert.equal(validPreviewPath('/tmp/shot.png', '/run/user/1000'), false);
assert.equal(validPreviewPath('/run/user/1000/oninix-shot-preview/shot.png\n', '/run/user/1000'), false);
assert.equal(validPreviewPath('', '/run/user/1000'), false);

assert.equal(validSavedPath('', '/home/demo'), true);
assert.equal(validSavedPath('/home/demo/Pictures/Screenshots/Screenshot 2026-12-15 12.00.00.png', '/home/demo'), true);
assert.equal(validSavedPath('/home/demo/../etc/passwd', '/home/demo'), false);
assert.equal(validSavedPath('/tmp/outside.png', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo2/evil.png', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo/notes.png', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo/Pictures/Screenshots/sub/shot.png', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo/Pictures/Screenshots/../x.png', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo/Pictures/Screenshots/shot.txt', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo/Pictures/Screenshots/.png', '/home/demo'), false);
assert.equal(validSavedPath('/home/demo/Pictures/Screenshots/shot.png', '/home/demo/'), true);

assert.equal(pickOutput('DP-1', 'DP-3', 'DP-3', ['DP-1', 'DP-3']), 'DP-1');
assert.equal(pickOutput('missing', 'DP-3', 'DP-1', ['DP-1', 'DP-3']), 'DP-3');
assert.equal(pickOutput('', 'missing', 'DP-3', ['DP-1', 'DP-3']), 'DP-3');
assert.equal(pickOutput('missing', '', '', ['HDMI-A-1']), 'HDMI-A-1');
assert.equal(pickOutput('missing', '', '', []), '');

assert.equal(
    fileUrl('/run/user/1000/oninix-shot-preview/shot #1?.png'),
    'file:///run/user/1000/oninix-shot-preview/shot%20%231%3F.png'
);

assert.deepEqual(
    Array.from(editCommand('/run/user/1000/oninix-shot-preview/shot-1.png', '')),
    ['oninix-app', 'oninix-shot-edit', '--', '/run/user/1000/oninix-shot-preview/shot-1.png']
);
assert.deepEqual(
    Array.from(editCommand('/run/user/1000/oninix-shot-preview/shot-1.png', '/home/demo/Pictures/Screenshots/a.png')),
    [
        'oninix-app', 'oninix-shot-edit',
        '--saved', '/home/demo/Pictures/Screenshots/a.png',
        '--', '/run/user/1000/oninix-shot-preview/shot-1.png',
    ]
);
assert.deepEqual(
    Array.from(saveCommand('/run/user/1000/oninix-shot-preview/shot-1.png')),
    ['oninix-shot-edit', '--save-only', '--', '/run/user/1000/oninix-shot-preview/shot-1.png']
);

assert.equal(resumeDuration(400), MIN_RESUME_MS);
assert.equal(resumeDuration(3200), 3200);
assert.equal(resumeDuration(99999), DEFAULT_DURATION_MS);

const qml = fs.readFileSync(qmlPath, 'utf8');
const shell = fs.readFileSync(path.join(repo, 'quickshell/shell.qml'), 'utf8');
assert.match(shell, /target: "screenshotPreview"[\s\S]*?function show\(path: string, savedPath: string, output: string\): string[\s\S]*?screenshotToast\.showShot\(path, savedPath, output\) \? "ok" : "err"/);
assert.match(qml, /if \(!Logic\.validPreviewPath\(path, runtimeDir\)\) return false/);
const saveProcBlock = qml.slice(qml.indexOf('id: saveProc'));
assert.match(saveProcBlock, /onStreamFinished:[\s\S]*?saveProc\.streamDone = true[\s\S]*?saveProc\.finish\(\)/);
assert.match(saveProcBlock, /onExited:[\s\S]*?saveProc\.exited = true[\s\S]*?saveProc\.finish\(\)/);
assert.match(saveProcBlock, /function finish\(\) \{\s*if \(!exited \|\| !streamDone\) return/);
assert.match(qml, /saveProc\.streamDone = false[\s\S]*?saveProc\.running = true/);
assert.match(qml, /anchors\s*\{\s*left:\s*true;\s*bottom:\s*true\s*\}/);
assert.match(qml, /WlrLayershell\.keyboardFocus:\s*WlrKeyboardFocus\.None/);
assert.match(qml, /focusable:\s*false/);
assert.match(qml, /WlrLayershell\.namespace:\s*"oninix-screenshot-preview"/);
assert.doesNotMatch(qml, /Behavior\s+on\s+margins\./);
assert.doesNotMatch(qml, /saveProc\.running\s*=\s*false/);
assert.match(saveProcBlock, /onRunningChanged:[\s\S]*?Qt\.callLater\([\s\S]*?token !== saveProc\.shotToken[\s\S]*?!saveProc\.pending[\s\S]*?saveProc\.exited[\s\S]*?saveProc\.abandon\(\)/);
const abandonBlock = saveProcBlock.slice(saveProcBlock.indexOf('function abandon()'), saveProcBlock.indexOf('function finish()'));
assert.match(abandonBlock, /pending = false/);
assert.match(abandonBlock, /saveProc\.sourcePath = ""/);
assert.match(abandonBlock, /saveProc\.savedOutput = ""/);
assert.match(abandonBlock, /root\.saveFailed = true/);
assert.match(abandonBlock, /root\.remainingMs = Logic\.resumeDuration\(root\.remainingMs\)/);
const saveBtnBlock = qml.slice(qml.indexOf('id: saveBtn'), qml.indexOf('onClicked: root.saveNow()'));
assert.match(saveBtnBlock, /opacity: root\.saveBusy \?/);
assert.match(saveBtnBlock, /enabled: !root\.saveBusy/);
assert.doesNotMatch(saveBtnBlock, /saveProc\.running/);
assert.match(qml, /saveFailed/);
assert.match(qml, /removePreview/);

console.log('screenshot_toast: ok');
