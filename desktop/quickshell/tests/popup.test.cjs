const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const popup = vm.createContext({});
const read = name => fs.readFileSync(__dirname + '/../' + name, 'utf8');
vm.runInContext(read('bar/PopupLogic.js').replace('.pragma library', ''), popup);

const hover = {hoverOpens: true, engaged: true, opened: false, suppressed: false, pinned: false, holding: false,
    focusOnPin: true, idleClose: 0, lastActivity: 0};
assert.equal(popup.hoverMayOpen(hover), true);
assert.equal(popup.hoverMayOpen({...hover, suppressed: true}), false, 'just dismissed under the pointer');
assert.equal(popup.hoverMayOpen({...hover, opened: true}), false);
assert.equal(popup.leaveCloses({...hover, engaged: false, opened: true}), true);
assert.equal(popup.leaveCloses({...hover, engaged: false, opened: true, pinned: true}), false);
assert.equal(popup.leaveCloses({...hover, engaged: false, opened: true, holding: true}), false, 'a drag out keeps the card');
assert.equal(popup.outsideCloses({...hover, opened: true}), false, 'a hover preview has no click catcher');
assert.equal(popup.outsideCloses({...hover, opened: true, pinned: true}), true);
assert.equal(popup.idleCloses({...hover, opened: true}, 1e9), false, 'no idle close unless asked for');

const click = {...hover, hoverOpens: false, idleClose: 15000};
assert.equal(popup.hoverMayOpen(click), false, 'resting on the chip does not open it');
const open = {...click, opened: true, engaged: false, lastActivity: 100000};
assert.equal(popup.leaveCloses(open), false, 'leaving does not close it');
assert.equal(popup.outsideCloses(open), true, 'a click outside closes it, pinned or not');
assert.equal(popup.outsideCloses({...open, holding: true}), false, 'the catcher is away while a tile is dragged out');
assert.equal(popup.outsideCloses({...open, opened: false}), false);
assert.equal(popup.idleCloses(open, 100000 + 14999), false);
assert.equal(popup.idleCloses(open, 100000 + 15000), true, '15 s without interaction');
assert.equal(popup.idleCloses({...open, lastActivity: 110000}, 100000 + 15000), false, 'a pointer move or key starts the 15 s again');
assert.equal(popup.idleCloses({...open, holding: true}, 1e9), false, 'a drag or a running action keeps it');
assert.equal(popup.idleCloses({...open, opened: false}, 1e9), false);
assert.equal(popup.idleCloses({...open, pinned: true}, 100000 + 15000), true, 'the pinned form (a text field) times out as well');

assert.equal(popup.passive(null), false);
assert.equal(popup.passive(open), true, 'the unpinned click-only card');
assert.equal(popup.passive({...open, pinned: true}), false, 'pinned with focus: its own Escape handler');
assert.equal(popup.passive({...hover, opened: true, pinned: true, focusOnPin: false}), true);
assert.equal(popup.passive({...hover, opened: true}), false, 'a hover preview just follows the pointer');
assert.equal(popup.passive({...open, opened: false}), false);

assert.equal(popup.sticky(open), true, 'the click-opened Shelf, unpinned');
assert.equal(popup.sticky({...hover, opened: true}), false, 'a hover preview gives way');
assert.equal(popup.sticky({...hover, opened: true, pinned: true}), true);
assert.equal(popup.sticky({...hover, opened: true, holding: true}), true, 'a drag out of a hover card');
assert.equal(popup.sticky({...open, opened: false}), false);
const other = {...hover};
assert.equal(popup.mayClaim(open, other, false), false, 'hovering another chip for 180 ms does not replace the Shelf');
assert.equal(popup.mayClaim(open, other, true), true, 'a click on another chip does');
assert.equal(popup.mayClaim(open, open, false), true, 'the card itself');
assert.equal(popup.mayClaim(null, other, false), true);
assert.equal(popup.mayClaim({...hover, opened: true}, other, false), true, 'previews replace each other');
assert.equal(popup.mayClaim({...hover, opened: true, holding: true}, other, false), false, 'not during a drag');
const chip = {}, workspace = {};
const shelfCard = {...open, triggerItem: chip};
assert.equal(popup.barPressCloses(shelfCard, workspace), true, 'a workspace number in the Classic panel');
assert.equal(popup.barPressCloses(shelfCard, chip), false, 'its own chip: onClicked closes it');
assert.equal(popup.barPressCloses({...shelfCard, holding: true}, workspace), false, 'never during a drag');
assert.equal(popup.barPressCloses({...shelfCard, opened: false}, workspace), false);
assert.equal(popup.barPressCloses({...hover, opened: true, pinned: true, triggerItem: chip}, workspace), false, 'pinned hover cards keep their rule');
assert.equal(popup.barPressCloses(null, workspace), false);

const card = read('bar/BarPopup.qml');
assert.match(card, /property bool hoverOpens: true/);
assert.match(card, /property int idleClose: 0/);
assert.match(card, /running: root\.opened && root\.idleClose > 0; onTriggered: if \(Popup\.idleCloses\(root, Date\.now\(\)\)\) root\.dismiss\(\)/);
assert.match(card, /active: Popup\.outsideCloses\(root\) && !root\.dockCatcher/);
assert.match(card, /model: Popup\.outsideCloses\(root\) && root\.dockCatcher \? Quickshell\.screens : \[\]/);
assert.match(card, /HoverHandler \{ id: hover; onPointChanged: root\.touch\(\) \}/);
assert.match(card, /PopupState\.claim\(root, pin \|\| !hoverOpens\)/, 'a click replaces another pinned card');
assert.match(card, /WlrLayershell\.keyboardFocus: pinned && focusOnPin \? WlrKeyboardFocus\.OnDemand : WlrKeyboardFocus\.None/);
assert.match(card, /Keys\.onEscapePressed: root\.dismiss\(\)/);
assert.match(read('bar/PopupState.qml'), /passiveCardOpen: Popup\.passive\(current\)/);

const shelf = read('bar/ShelfChip.qml');
const shelfPopup = shelf.slice(shelf.indexOf('id: shelfPopup'), shelf.indexOf('onOpenedChanged', shelf.indexOf('id: shelfPopup')));
assert.match(shelfPopup, /hoverOpens: false/);
assert.match(shelfPopup, /idleClose: 15000/);
assert.match(shelf, /onClicked: \{\s+if \(shelfPopup\.opened\) shelfPopup\.dismiss\(\)\s+else shelfPopup\.reveal\(false\)\s+\}/);
for (const name of fs.readdirSync(__dirname + '/../bar').filter(name => name.endsWith('.qml') && name !== 'ShelfChip.qml' && name !== 'BarPopup.qml'))
    assert.doesNotMatch(read('bar/' + name), /hoverOpens: false/, name);
const state = read('bar/PopupState.qml');
assert.match(state, /if \(!Popup\.mayClaim\(current, card, explicit\)\) return false/);
assert.match(state, /function barPressed\(source\) \{ if \(Popup\.barPressCloses\(current, source\)\) current\.dismiss\(\) \}/);
assert.match(card, /property Item triggerItem: anchorItem/);
assert.match(shelfPopup, /triggerItem: root/);
assert.match(read('bar/Seg.qml'), /onPressed: PopupState\.barPressed\(root\)\n\s+onClicked:/);
assert.match(read('bar/BarWorkspaces.qml'), /onPressed: PopupState\.barPressed\(wsMouse\)\n\s+onClicked: Hyprland\.dispatch/);
assert.match(read('bar/AppButton.qml'), /onPressed: PopupState\.barPressed\(button\)\n\s+onClicked:/);
const field = shelf.slice(shelf.indexOf('component ShelfField: TextField'), shelf.indexOf('component ShelfField: TextField') + 600);
for (const signal of ['onTextChanged', 'onCursorPositionChanged', 'onSelectedTextChanged'])
    assert.match(field, new RegExp(signal + ': shelfPopup\\.touch\\(\\)'), signal);
assert.match(shelf, /boundsBehavior: Flickable\.StopAtBounds\n\s+onContentYChanged: shelfPopup\.touch\(\)/);
assert.match(card, /readonly property var glass: Colors\.glass\(surfaceBase, 0\.86\)/);
assert.match(card, /Qt\.rgba\(surfaceBase\.r, surfaceBase\.g, surfaceBase\.b, glass\.alpha\)/, 'the opacity that goes with the edge');
assert.match(card, /border\.color: ShellLayout\.glassPopups \? glass\.edge : Colors\.windowOutline/);
assert.match(read('bar/Colors.qml'), /const black = Qt\.color\("black"\), white = Qt\.color\("white"\)\n\s+return \[mix\(black, base, alpha\), mix\(white, base, alpha\)\]/);
const dock = read('bar/StationDock.qml'), top = read('bar/OmarchyTopBar.qml');
assert.match(dock, /onPressed: PopupState\.barPressed\(tileMouse\)\n\s+onClicked:/, 'pinned and running apps in the dock');
assert.match(dock, /onPressed: PopupState\.barPressed\(utilMouse\)\n\s+onClicked:/, 'dock utilities');
assert.match(top, /onPressed: PopupState\.barPressed\(wsMouse\)\n\s+onClicked: Hyprland\.dispatch/, 'workspace numbers in the Dock top bar');
assert.match(top, /acceptedButtons: Qt\.AllButtons\n\s+onPressed: PopupState\.barPressed\(emptyBar\)\n\s+onClicked: m => \{ if \(m\.button === Qt\.RightButton\) topBar\.openPanel\("panels"\) \}/,
    'empty top bar: every button closes the card, only the right one opens the editor');
assert.match(read('bar/StationBar.qml'), /acceptedButtons: Qt\.AllButtons\n\s+onPressed: PopupState\.barPressed\(emptyBar\)\n\s+onClicked: m => \{\n\s+if \(m\.button !== Qt\.RightButton\) return/, 'the empty Classic bar too');
assert.match(read('bar/BarApplet.qml'), /acceptedButtons: Qt\.LeftButton \| Qt\.RightButton \| Qt\.MiddleButton\n(\s+\/\/.*\n)*\s+onPressed: PopupState\.barPressed\(hover\)\n\s+onClicked: m => \{/,
    'tray icons: left, right (menu) and middle presses');
assert.doesNotMatch(card, /Qt\.alpha\(Colors\.foreground, 0\.24\)/);
