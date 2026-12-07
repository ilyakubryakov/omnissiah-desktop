const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const logic = vm.createContext({});
const read = name => fs.readFileSync(__dirname + '/../' + name, 'utf8');
vm.runInContext(read('shared/RadiusLogic.js').replace('.pragma library', ''), logic);
const defaults = vm.runInNewContext(read('shared/UiMetricsDefaults.js').replace('.pragma library', '') + '; values');
const plain = value => JSON.parse(JSON.stringify(value));
const soft = {soft_small: 10, soft_control: 10, soft_card: 16, soft_panel: 22};

assert.deepEqual(plain(logic.radii(null, {}, defaults)), {...soft, panel_small: 0, panel_control: 0, panel_card: 0, panel_panel: 0});
assert.deepEqual(plain(logic.radii(null, null, defaults)), plain(logic.radii(null, {}, defaults)));
const current = {radius_small: 8, soft_radius_small: 8, soft_radius_control: 12, soft_radius_card: 26, soft_radius_panel: 22,
    panel_radius_small: 0, panel_radius_control: 0, panel_radius_card: 0, panel_radius_panel: 0};
assert.deepEqual(plain(logic.radii(current, {windows: 'soft'}, defaults)),
    {soft_small: 8, soft_control: 12, soft_card: 26, soft_panel: 22, panel_small: 0, panel_control: 0, panel_card: 0, panel_panel: 0},
    'the cache wins over a preference it has already resolved');
const stale = {radius_small: 0, radius_control: 0, radius_card: 0, radius_panel: 0, unified: true};
assert.deepEqual(plain(logic.radii(stale, {windows: 'flat', ui_radius_card: '26', ui_radius_small: '4'}, defaults)),
    {soft_small: 4, soft_control: 10, soft_card: 26, soft_panel: 22, panel_small: 0, panel_control: 0, panel_card: 0, panel_panel: 0});
assert.deepEqual(plain(logic.radii(stale, {windows: 'soft', ui_radius_card: '26', ui_radius_control: '14'}, defaults)),
    {soft_small: 10, soft_control: 14, soft_card: 26, soft_panel: 22, panel_small: 10, panel_control: 14, panel_card: 26, panel_panel: 22});
const native = {radius_small: 10, radius_control: 10, radius_card: 16, radius_panel: 22, unified: false};
assert.equal(logic.radii(native, {windows: 'flat'}, defaults).panel_small, 0);
assert.equal(logic.radii(native, {windows: 'soft'}, defaults).panel_small, 10);
assert.equal(logic.radii(native, {panel_corners: 'soft', window_corners: 'flat'}, defaults).panel_small, 10);
assert.equal(logic.radii(native, {panel_corners: 'flat', window_corners: 'soft'}, defaults).panel_small, 0);
assert.equal(logic.radii(native, {panel_corners: 'flat', windows: 'soft'}, defaults).panel_small, 0, 'the new key wins');
assert.equal(logic.radii(native, {panel_corners: 'junk', windows: 'soft'}, defaults).panel_small, 10, 'junk falls back');
assert.equal(logic.radii(native, {window_corners: 'soft'}, defaults).panel_small, 0);
assert.equal(logic.backgroundsSquare({panel_corners: 'flat'}), true);
assert.equal(logic.backgroundsSquare({panel_corners: 'flat', panel_backgrounds: 'follow'}), true);
assert.equal(logic.backgroundsSquare({panel_corners: 'flat', panel_backgrounds: 'own'}), false, 'migrated by another write');
assert.equal(logic.backgroundsSquare({windows: 'flat'}), false, 'a file from before the split keeps its bars');
assert.equal(logic.backgroundsSquare({panel_corners: 'soft'}), false, 'Soft leaves the bars to their own radius');
assert.equal(logic.backgroundsSquare({}), false);
assert.equal(logic.backgroundsSquare(null), false);
const style = fs.readFileSync(__dirname + '/../shared/DesktopStyle.qml', 'utf8');
assert.match(style, /readonly property bool panelBackgroundsSquare: Radius\.backgroundsSquare\(preferences\)/);
const panelStyle = fs.readFileSync(__dirname + '/../bar/PanelStyle.qml', 'utf8');
assert.match(panelStyle, /readonly property bool squareBackgrounds: Shared\.DesktopStyle\.panelBackgroundsSquare/);
assert.match(panelStyle, /readonly property int cornerRadius: squareBackgrounds \? 0 : Math\.min\(barHeight \/ 2,/);
assert.match(fs.readFileSync(__dirname + '/../bar/OmarchyTopBar.qml', 'utf8'),
    /readonly property real currentRadius: floating && !Shared\.DesktopStyle\.panelBackgroundsSquare \? /);
assert.match(fs.readFileSync(__dirname + '/../bar/LayoutSettings.qml', 'utf8'),
    /title: "Rounded corners"\n\s+subtitle: Shared\.DesktopStyle\.panelBackgroundsSquare \? "[^"]+" : ""\n\s+SettingSlider \{[^\n]*enabled: !Shared\.DesktopStyle\.panelBackgroundsSquare;/);
for (const bad of ['999', '-1', '1.5', 'x', ''])
    assert.equal(logic.radii(null, {ui_radius_card: bad}, defaults).soft_card, 16, bad);
assert.equal(logic.radii(null, {ui_radius_card: '0'}, defaults).soft_card, 0, 'zero is a choice');
assert.equal(logic.radii(null, {ui_radius_panel: '4'}, defaults).soft_panel, 22, 'radius_panel has no setting');
assert.equal(logic.radii({soft_radius_card: 'x', panel_radius_small: -3}, {windows: 'soft'}, defaults).soft_card, 16, 'junk in the cache is ignored');
const tool = fs.readFileSync(__dirname + '/../../themes/ui_metrics.py', 'utf8');
for (const [name, high] of Object.entries(plain(logic.bounds)))
    assert.match(tool, new RegExp("'radius_" + name + "': \\(0, " + high + "\\)"), name);
