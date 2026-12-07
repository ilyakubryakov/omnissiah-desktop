const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const weather = vm.createContext({});
const source = fs.readFileSync(path.join(__dirname, '../bar/WeatherLogic.js'), 'utf8');
vm.runInContext(source.replace('.pragma library', ''), weather);
const plain = value => JSON.parse(JSON.stringify(value));

assert.equal(weather.weekday('2026-12-06'), 'Sun');
assert.equal(weather.weekday('2027-01-01'), 'Fri');
assert.equal(weather.weekday('2026-02-29'), '');
assert.equal(weather.weekday('2026-12-06T00:00:00Z'), '');
assert.equal(weather.roundTemp(-2.7), '-3°');
assert.equal(weather.roundTemp(null), '');

const daily = [
    {date: '2026-12-04'},
    {date: '2026-12-05'},
    {date: '2026-12-06', code: 0, tempMax: 3.8, tempMin: 1.6, precipProb: 29},
    {date: 'bad'},
    {date: '2026-12-07', code: 71, tempMax: 2, tempMin: -2.7, precipProb: 30},
    {date: '2026-12-08', code: null, tempMax: null, tempMin: 0, precipProb: 80},
    {date: '2026-12-09'}
];
assert.deepEqual(plain(weather.nextDays(daily, '2026-12-05')), [
    {weekday: 'Sun', code: 0, high: '4°', low: '2°', precipitation: ''},
    {weekday: 'Mon', code: 71, high: '2°', low: '-3°', precipitation: '30%'},
    {weekday: 'Tue', code: -1, high: '--', low: '0°', precipitation: '80%'}
]);
assert.deepEqual(plain(weather.nextDays(daily.slice(2, 3), '2026-12-05')).map(day => day.weekday), ['Sun']);
assert.deepEqual(plain(weather.nextDays(daily.slice(0, 3), '2026-12-06')), []);
assert.deepEqual(plain(weather.nextDays(null, '2026-12-05')), []);

console.log('weather: ok');
const feed = fs.readFileSync(__dirname + '/../shared/WeatherData.qml', 'utf8');
assert.match(feed, /command: \["oninix-weather", forced \? "--weather-refresh" : "--weather"\]/);
assert.match(feed, /data.location !== request/);
assert.match(feed, /request !== root.location/);
