const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(__dirname + '/../bar/SettingsCatalog.js', 'utf8').replace('.pragma library', ''), context);
for (const [query, section] of [['gap', 'panels'], ['микрофон', 'audio'], ['wi-fi', 'network'], ['обои', 'themes'], ['update', 'system'], ['record', 'modes']]) {
  assert.ok(context.search(query).some(p => p.id === section), query);
}
assert.equal(context.target('gap'), 'Between tiled windows');
assert.ok(context.search('font').some(p => p.id === 'panels'));
assert.ok(context.search('геометрия').some(p => p.id === 'panels'));
assert.equal(context.target('font size'), 'Font size (pt)');
assert.equal(context.target('шрифт'), 'UI font');
assert.equal(context.target('radius'), 'UI metrics');
assert.ok(context.pages.every(p => context.groups.includes(p.group)), 'every page has a sidebar group');
assert.equal(context.search('unsupported setting').length, 0);
assert.equal(context.page('not-a-page').id, 'network');
assert.ok(!context.pages.some(p => ['quick', 'overview', 'clipboard'].includes(p.id)), 'tools are not settings pages');
assert.equal(context.matches('mic', 'audio').map(i => i.target).join(), 'Microphone,Noise cancelling');
assert.ok(context.search('system sounds').some(p => p.id === 'audio'));
const sounds = context.matches('system sounds', 'audio')[0];
assert.equal(sounds.title, 'System sounds');
assert.match(fs.readFileSync(__dirname + '/../bar/SoundPage.qml', 'utf8'), new RegExp(`title: "${sounds.target}"`));
assert.ok(context.search('bluetooth').some(p => p.id === 'network'), 'item words find their page');
assert.equal(context.matches('radius', 'panels')[0].title, 'UI metrics');
assert.equal(context.matches('', 'audio').length, 0);
assert.ok(context.matches('a', 'network').length <= 3);
assert.ok(context.search('desktop cards').some(p => p.id === 'panels'));
assert.equal(context.matches('today', 'panels')[0].target, 'Show Today card');
assert.equal(context.matches('show agent office', 'panels')[0].target, 'Show agent office');
{
  const desktop = fs.readFileSync(__dirname + '/../bar/DesktopPanel.qml', 'utf8');
  const appearance = fs.readFileSync(__dirname + '/../bar/AppearancePanel.qml', 'utf8');
  const aliases = vm.runInNewContext('(' + desktop.match(/const gallery = (\{[^}]+\})/)[1] + ')');
  const targetTabs = vm.runInNewContext(appearance.match(/property var targetTabs: (\(\{[\s\S]+?\}\))/)[1]);
  const reveal = appearance.match(/^    function reveal\(target\) \{[\s\S]*?^    \}/m)[0];
  for (const [legacyTarget, title] of [['Show Today card', 'Meeting agenda'], ['Show agent office', 'Agent office'],
                                       ['Show music visualizer', 'Visualizer'], ['Desktop cards', 'Widget gallery']]) {
    const calls = [];
    const panel = {root:{panelTab:'look'}, targetTabs, widgetLoader:{item:{showTool: t => calls.push(t)}}};
    vm.runInNewContext(reveal, panel);
    assert.equal(aliases[legacyTarget], title);
    assert.equal(panel.reveal(title), true);
    assert.equal(panel.root.panelTab, 'cards');
    assert.equal(panel.reveal(title), false);
    assert.deepEqual(calls, title === 'Widget gallery' ? [] : [title]);
  }
}
assert.equal(context.matches('autostart', 'session')[0].target, 'Startup Apps');
const apps = fs.readFileSync(__dirname + '/../bar/ApplicationSettings.qml', 'utf8');
for (const [query, label] of [['duotone', 'Icon tint'], ['monochrome', 'Icon tint'], ['монохром', 'Icon tint'],
                              ['tint dock', 'Tint dock icons'], ['tint panel', 'Tint panel launchers'], ['tint launchpad', 'Tint Launchpad icons']]) {
  assert.ok(context.search(query).some(p => p.id === 'apps'), query);
  assert.ok(context.matches(query, 'apps').some(i => i.target === label), query + ' -> ' + label);
  assert.ok(apps.includes(`title: "${label}"`), label + ' is a label on the page');
}
for (const [query, label] of [['sign in', 'Accounts'], ['login', 'Accounts'], ['default agent', 'Default agent'],
                              ['panel quota', 'Panel quota window'], ['budget', 'Budget']]) {
  assert.ok(context.search(query).some(p => p.id === 'agents'), query);
  assert.equal(context.matches(query, 'agents')[0].target, label, query);
}
const agentsPage = fs.readFileSync(__dirname + '/../bar/AgentsPage.qml', 'utf8');
for (const item of context.items.agents) assert.match(agentsPage, new RegExp(`title: "${item[0].replace(/[()]/g, '\\$&')}"`), item[0]);
{
  const page = (...files) => files.map(file => fs.readFileSync(__dirname + '/../bar/' + file, 'utf8')).join('\n');
  const sources = {
    system: page('SystemPage.qml', 'DoctorCard.qml'),
    displays: page('DisplaysPage.qml', 'NightLightSettings.qml'),
    power: page('PowerPage.qml'),
    network: page('ConnectionsPage.qml'),
  };
  for (const [id, source] of Object.entries(sources))
    for (const item of context.items[id])
      if (item[0] !== 'Screens') assert.ok(source.includes(`"${item[0]}"`), `${id}: ${item[0]}`);
  assert.equal(context.matches('night light', 'displays')[0].target, 'Night light');
  assert.equal(context.matches('night light', 'system').length, 0);
  assert.match(sources.displays, /NightLightSettings \{\}/);
  assert.doesNotMatch(sources.system, /nightlight|Night light/);
  assert.equal(context.matches('system management', 'agents')[0].target, 'Default agent');
  assert.doesNotMatch(sources.power, /lock-session|power-menu\.sh|systemctl/);
  assert.match(sources.power, /visible: !root\.powerChip\n\s+stacked: true\n\s+title: "Session"[\s\S]{0,400}sourceComponent: PowerMenu \{ active: true \}/);
  const menu = fs.readFileSync(__dirname + '/../bar/PowerMenu.qml', 'utf8');
  assert.match(menu, /if \(action\.confirm && armed !== action\.id\) \{ armed = action\.id; disarm\.restart\(\); return \}/);
  assert.match(sources.system, /active: !root\.stationChips[\s\S]{0,200}title: "System updates"[\s\S]{0,120}UpdatesCard \{/);
  assert.equal(context.matches('do not disturb', 'notifications')[0].target, 'Do not disturb');
  assert.equal(context.matches('power menu', 'power').length, 0);
  assert.equal(context.matches('dns', 'network')[0].target, 'DNS provider');
  for (const file of fs.readdirSync(__dirname + '/../bar').filter(name => /(Page|Settings|Panel)\.qml$/.test(name))) {
    const text = fs.readFileSync(__dirname + '/../bar/' + file, 'utf8');
    assert.doesNotMatch(text, /text: [^\n]*\? "On" : "Off"[^\n]*\n\s+selected:/, file);
    assert.doesNotMatch(text, /Segmented \{\s+(?:[^\n]*\n\s+){0,2}model: \[\{id: "on", title: "On"\}, \{id: "off", title: "Off"\}\]/, file);
  }
}
console.log('Settings catalog: item matches, English/Russian search, targets and safe fallback passed');
assert.equal(context.matches('window grouping', 'panels', false, 'classic')[0].scope, 'Omarchy / Lagoon');
assert.equal(context.matches('window grouping', 'panels', false, 'lagoon')[0].scope, undefined);
assert.equal(context.page('widgetLibrary').id, 'widgetLibrary');
assert.equal(context.matches('island', 'panels', false, 'lagoon').some(hit => hit.target === 'Island'), true);
