import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from oninix_charge import ac_online as charger_online
from oninix_files import atomic_write, read_json
from oninix_files import write_json as write_state

import oninix_hypr

UPOWER = ['org.freedesktop.UPower', '/org/freedesktop/UPower']
PPD_NAMES = [
    ('org.freedesktop.UPower.PowerProfiles', '/org/freedesktop/UPower/PowerProfiles',
     'org.freedesktop.UPower.PowerProfiles'),
    ('net.hadess.PowerProfiles', '/net/hadess/PowerProfiles', 'net.hadess.PowerProfiles'),
]
STATES = {0: 'unknown', 1: 'charging', 2: 'discharging', 3: 'empty', 4: 'full',
          5: 'pending-charge', 6: 'pending-discharge'}
SYSFS_STATES = {'Charging': 'charging', 'Discharging': 'discharging', 'Full': 'full',
                'Not charging': 'pending-charge'}
KEEP_S = 48 * 3600
SAMPLE_EVERY_S = 300
JOIN_GAP_S = 900
BATTERY_PROFILE = 'power-saver'
CALL_PROFILE = 'balanced'
FIRST_BATTERY_BRIGHTNESS = 50
ENV = {**os.environ, 'LC_ALL': 'C'}

class Paths:
    def __init__(self, state=None, runtime=None, sysfs='/sys/class/power_supply'):
        home = Path.home()
        self.state = Path(state or os.environ.get('XDG_STATE_HOME') or home / '.local/state') / 'oninix'
        base = runtime or os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'
        self.runtime_base = Path(base)
        self.runtime = self.runtime_base / 'oninix-power'
        self.sysfs = Path(sysfs)

    @property
    def samples(self):
        return self.state / 'battery.jsonl'

    @property
    def sleep_log(self):
        return self.state / 'battery-sleep.jsonl'

    @property
    def sleep_pending(self):
        return self.state / 'battery-sleep-pending.json'

    @property
    def prefs(self):
        return self.state / 'power-policy.json'

    @property
    def live(self):
        return self.runtime / 'state.json'

    @property
    def screen(self):
        return self.runtime / 'screen'

    @property
    def mode(self):
        return self.runtime_base / 'oninix-desktop' / 'mode.json'

def run(args, timeout=4):
    env = dict(ENV)
    if args and args[0] == 'hyprctl' and not env.get('HYPRLAND_INSTANCE_SIGNATURE'):
        sig = hypr_signature()
        if sig:
            env['HYPRLAND_INSTANCE_SIGNATURE'] = sig
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                             stdin=subprocess.DEVNULL, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None

def hypr_signature():
    base = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}') / 'hypr'
    try:
        dirs = [d for d in base.iterdir() if (d / '.socket.sock').exists()]
    except OSError:
        return None
    return max(dirs, key=lambda d: d.stat().st_mtime).name if dirs else None

def write_json(path, value):
    write_state(path, value, separators=(',', ':'), parent_mode=0o700)

def busctl_props(dest, path, iface):
    out = run(['busctl', '--system', '--json=short', 'call', dest, path,
               'org.freedesktop.DBus.Properties', 'GetAll', 's', iface])
    if out is None:
        return None
    try:
        data = json.loads(out)['data'][0]
        return {k: v.get('data') for k, v in data.items()}
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None

def _positive(value):
    return value if isinstance(value, (int, float)) and value > 0 else None

def read_upower():
    root = busctl_props(*UPOWER, 'org.freedesktop.UPower')
    out = run(['busctl', '--system', '--json=short', 'call', *UPOWER,
               'org.freedesktop.UPower', 'EnumerateDevices'])
    if root is None or out is None:
        return None
    try:
        devices = json.loads(out)['data'][0]
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    for path in devices:
        if '/battery_' not in path:
            continue
        p = busctl_props(UPOWER[0], path, 'org.freedesktop.UPower.Device')
        if not p or p.get('Type') != 2 or not p.get('PowerSupply') or not p.get('IsPresent', True):
            continue
        full, design = _positive(p.get('EnergyFull')), _positive(p.get('EnergyFullDesign'))
        health = _positive(p.get('Capacity')) or (full / design * 100 if full and design else None)
        cycles = p.get('ChargeCycles')
        state = STATES.get(p.get('State'), 'unknown')
        return {
            'percent': round(float(p.get('Percentage') or 0), 1),
            'state': state,
            'energy_wh': round(float(p.get('Energy') or 0), 2),
            'full_wh': round(full, 2) if full else None,
            'design_wh': round(design, 2) if design else None,
            'health_pct': round(health, 1) if health else None,
            'cycles': cycles if isinstance(cycles, int) and cycles > 0 else None,
            'rate_w': round(float(p.get('EnergyRate') or 0), 2),
            'time_to_empty_s': _positive(p.get('TimeToEmpty')),
            'time_to_full_s': _positive(p.get('TimeToFull')),
            'on_battery': bool(root.get('OnBattery')),
            'source': 'upower',
        }
    return None

def _read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None

def _num(path, scale=1e6):
    raw = _read(path)
    try:
        return int(raw) / scale if raw is not None else None
    except ValueError:
        return None

def read_sysfs(paths):
    battery = None
    try:
        supplies = sorted(paths.sysfs.iterdir())
    except OSError:
        return None
    for d in supplies:
        if _read(d / 'type') == 'Battery' and battery is None and _read(d / 'scope') != 'Device':
            battery = d
    ac_online = charger_online(paths.sysfs)
    if battery is None:
        return None
    volts = _num(battery / 'voltage_now')
    energy = _num(battery / 'energy_now')
    full = _num(battery / 'energy_full')
    design = _num(battery / 'energy_full_design')
    if energy is None and volts:
        charge = _num(battery / 'charge_now')
        energy = charge * volts if charge is not None else None
        full = (_num(battery / 'charge_full') or 0) * volts or None
        design = (_num(battery / 'charge_full_design') or 0) * volts or None
    rate = _num(battery / 'power_now')
    if rate is None and volts:
        current = _num(battery / 'current_now')
        rate = abs(current) * volts if current is not None else None
    status = SYSFS_STATES.get(_read(battery / 'status'), 'unknown')
    percent = _num(battery / 'capacity', 1)
    cycles = _num(battery / 'cycle_count', 1)
    on_battery = status == 'discharging' if ac_online is None else not ac_online
    tte = ttf = None
    if rate and energy is not None:
        if status == 'discharging':
            tte = int(energy / rate * 3600)
        elif status == 'charging' and full:
            ttf = int(max(0, full - energy) / rate * 3600)
    return {
        'percent': float(percent) if percent is not None else None,
        'state': status,
        'energy_wh': round(energy, 2) if energy is not None else None,
        'full_wh': round(full, 2) if full else None,
        'design_wh': round(design, 2) if design else None,
        'health_pct': round(full / design * 100, 1) if full and design else None,
        'cycles': int(cycles) if cycles else None,
        'rate_w': round(rate, 2) if rate is not None else None,
        'time_to_empty_s': tte,
        'time_to_full_s': ttf,
        'on_battery': on_battery,
        'source': 'sysfs',
    }

def read_battery(paths):
    return read_upower() or read_sysfs(paths)

def get_profile():
    for dest, path, iface in PPD_NAMES:
        out = run(['busctl', '--system', '--json=short', 'get-property', dest, path, iface, 'ActiveProfile'], 2)
        if out:
            try:
                return json.loads(out)['data']
            except (ValueError, KeyError, TypeError):
                continue
    return None

def set_profile(name):
    for dest, path, iface in PPD_NAMES:
        if run(['busctl', '--system', 'set-property', dest, path, iface, 'ActiveProfile', 's', name], 3) is not None:
            return True
    return False

def get_brightness():
    out = run(['brightnessctl', '-c', 'backlight', '-m'])
    try:
        return int(out.strip().splitlines()[0].split(',')[3].rstrip('%'))
    except (AttributeError, IndexError, ValueError):
        return None

def set_brightness(percent):
    return run(['brightnessctl', '-c', 'backlight', '-q', 'set', f'{max(1, min(100, int(percent)))}%']) is not None

def get_blur():
    out = run(oninix_hypr.argv('-j', 'getoption', 'decoration:blur:enabled'))
    try:
        value = json.loads(out)
        return bool(value.get('bool', value.get('int')))
    except (TypeError, ValueError, AttributeError):
        return None

def set_blur(enabled):
    expr = 'hl.config({ decoration = { blur = { enabled = %s } } })' % ('true' if enabled else 'false')
    out = run(oninix_hypr.argv('eval', expr))
    return out is not None and out.strip() == 'ok'

def screen_on(paths):
    out = run(oninix_hypr.argv('-j', 'monitors'), 3)
    try:
        monitors = json.loads(out)
        if isinstance(monitors, list) and monitors:
            return any(m.get('dpmsStatus', True) for m in monitors if isinstance(m, dict))
    except (TypeError, ValueError):
        pass
    return _read(paths.screen) != 'off'

def desktop_mode(paths):
    return read_json(paths.mode, {}).get('name', 'normal')

def make_sample(battery, screen, now, event=None):
    sample = {'t': int(now), 'percent': battery.get('percent'), 'energy_wh': battery.get('energy_wh'),
              'rate_w': battery.get('rate_w'), 'ac': not battery.get('on_battery'),
              'screen_on': bool(screen), 'state': battery.get('state')}
    if event:
        sample['event'] = event
    return sample

def load_samples(path, now=None, keep=KEEP_S):
    now = time.time() if now is None else now
    result = []
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return result
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and isinstance(item.get('t'), (int, float)) and item['t'] >= now - keep:
            result.append(item)
    result.sort(key=lambda s: s['t'])
    return result

def append_sample(path, sample, keep=KEEP_S):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('a') as f:
        f.write(json.dumps(sample, separators=(',', ':')) + '\n')
    try:
        with path.open() as f:
            first = json.loads(f.readline() or '{}').get('t', sample['t'])
    except (OSError, ValueError):
        first = 0
    if first < sample['t'] - keep - 3600:
        kept = load_samples(path, sample['t'], keep)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name)
        with os.fdopen(fd, 'w') as f:
            f.writelines(json.dumps(s, separators=(',', ':')) + '\n' for s in kept)
        os.replace(tmp, path)

def _hour_start(t):
    t = int(t)
    return t - (t + time.localtime(t).tm_gmtoff) % 3600

def history(samples, now, hours=24):
    current = _hour_start(now)
    starts = []
    t = current
    for _ in range(hours):
        starts.append(t)
        t = _hour_start(t - 1)
    starts.reverse()
    buckets = [{'hour': s, 'label': time.strftime('%H', time.localtime(s)), 'percent_end': None,
                'used_pct': 0.0, 'screen_on_s': 0, 'charging': False} for s in starts]
    ends = starts[1:] + [current + 3600 * 2]

    def index(t):
        for i in range(len(starts) - 1, -1, -1):
            if t >= starts[i]:
                return i if t < ends[i] else None
        return None

    for s in samples:
        i = index(s['t'])
        if i is None:
            continue
        if s.get('percent') is not None:
            buckets[i]['percent_end'] = s['percent']
        if s.get('state') == 'charging':
            buckets[i]['charging'] = True
    for a, b in zip(samples, samples[1:]):
        if not a.get('ac') and a.get('percent') is not None and b.get('percent') is not None:
            drop = a['percent'] - b['percent']
            i = index(b['t'])
            if drop > 0 and i is not None:
                buckets[i]['used_pct'] += drop
        if a.get('ac') and b.get('ac') and (b.get('percent') or 0) > (a.get('percent') or 0):
            i = index(b['t'])
            if i is not None:
                buckets[i]['charging'] = True
        if a.get('screen_on') and 0 < b['t'] - a['t'] <= JOIN_GAP_S:
            lo, hi = a['t'], min(b['t'], now)
            for i, start in enumerate(starts):
                overlap = min(hi, ends[i]) - max(lo, start)
                if overlap > 0:
                    buckets[i]['screen_on_s'] += int(overlap)
    for b in buckets:
        b['used_pct'] = round(b['used_pct'], 1)
    return {'history': buckets,
            'screen_on_24h_s': sum(b['screen_on_s'] for b in buckets),
            'used_24h_pct': round(sum(b['used_pct'] for b in buckets), 1)}

def sleep_begin(paths, battery, now):
    write_json(paths.sleep_pending, {'start': int(now), 'energy_wh': battery.get('energy_wh'),
                                     'percent': battery.get('percent'), 'ac': not battery.get('on_battery')})

def sleep_end(paths, battery, now):
    start = read_json(paths.sleep_pending, None)
    try:
        paths.sleep_pending.unlink()
    except OSError:
        pass
    if not isinstance(start, dict) or not isinstance(start.get('start'), (int, float)):
        return None
    hours = max(0.0, (now - start['start']) / 3600)
    record = {'start': start['start'], 'end': int(now), 'hours': round(hours, 3),
              'used_wh': None, 'used_pct': None, 'wh_per_h': None, 'pct_per_h': None,
              'ac': bool(start.get('ac')) or not battery.get('on_battery')}
    if start.get('energy_wh') is not None and battery.get('energy_wh') is not None:
        record['used_wh'] = round(start['energy_wh'] - battery['energy_wh'], 2)
    if start.get('percent') is not None and battery.get('percent') is not None:
        record['used_pct'] = round(start['percent'] - battery['percent'], 1)
    if hours >= 0.05:
        if record['used_wh'] is not None:
            record['wh_per_h'] = round(record['used_wh'] / hours, 2)
        if record['used_pct'] is not None:
            record['pct_per_h'] = round(record['used_pct'] / hours, 2)
    paths.sleep_log.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with paths.sleep_log.open('a') as f:
        f.write(json.dumps(record, separators=(',', ':')) + '\n')
    _trim_lines(paths.sleep_log, 200)
    return record

def _trim_lines(path, keep):
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return
    if len(lines) > keep:
        atomic_write(path, '\n'.join(lines[-keep:]) + '\n', parent_mode=None)

def sleep_report(paths, last=10):
    records = []
    try:
        for line in paths.sleep_log.read_text().splitlines():
            try:
                records.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    valid = [r for r in records if not r.get('ac') and r.get('hours', 0) >= 0.25 and r.get('used_wh') is not None]
    hours = sum(r['hours'] for r in valid)
    summary = {'sleeps': len(valid), 'hours': round(hours, 2),
               'wh_per_h': round(sum(r['used_wh'] for r in valid) / hours, 2) if hours else None,
               'pct_per_h': round(sum(r['used_pct'] or 0 for r in valid) / hours, 2) if hours else None}
    return {'summary': summary, 'records': records[-last:]}

class Actuators:
    get_profile = staticmethod(get_profile)
    set_profile = staticmethod(set_profile)
    get_brightness = staticmethod(get_brightness)
    set_brightness = staticmethod(set_brightness)
    get_blur = staticmethod(get_blur)
    set_blur = staticmethod(set_blur)

class Policy:

    def __init__(self, paths, act=None, now=time.time):
        self.paths, self.act, self.now = paths, act or Actuators(), now
        self.prefs = read_json(paths.prefs, {})

    def save(self):
        write_json(self.paths.prefs, self.prefs)

    def wanted_profile(self, mode):
        return CALL_PROFILE if mode == 'call' else BATTERY_PROFILE

    def reconcile(self, on_battery, mode, reason='event'):
        p = self.prefs
        if on_battery != p.get('on_battery'):
            if on_battery:
                self._enter_battery(mode)
            elif p.get('on_battery') is not None:
                self._leave_battery()
            p['on_battery'] = on_battery
            p['since'] = int(self.now())
            p['manual'] = False
        elif on_battery:
            if reason == 'start' and p.get('blur_ac'):
                self.act.set_blur(False)
            current = self.act.get_profile()
            if current and p.get('set_profile') and current != p['set_profile']:
                p['manual'] = True
            if not p.get('manual'):
                want = self.wanted_profile(mode)
                if current not in (None, want) and self.act.set_profile(want):
                    p['set_profile'] = want
        self.save()
        return self.live(mode)

    def profile_changed(self, mode):
        p = self.prefs
        current = self.act.get_profile()
        if p.get('on_battery') and current and current != p.get('set_profile') and not p.get('manual'):
            p['manual'] = True
            self.save()
        return self.live(mode, current)

    def _enter_battery(self, mode):
        p = self.prefs
        profile = self.act.get_profile()
        if profile:
            p['ac_profile'] = profile
        level = self.act.get_brightness()
        if level is not None:
            p['ac_brightness'] = level
            target = p.get('battery_brightness')
            if target is None:
                target = min(level, FIRST_BATTERY_BRIGHTNESS)
            if target != level:
                self.act.set_brightness(target)
        want = self.wanted_profile(mode)
        if profile != want and self.act.set_profile(want):
            p['set_profile'] = want
        elif profile == want:
            p['set_profile'] = want
        blur = self.act.get_blur()
        p['blur_ac'] = bool(blur)
        p['blur_conf_ac'] = _desktop_blur_pref(self.paths)
        if blur:
            self.act.set_blur(False)

    def _leave_battery(self):
        p = self.prefs
        level = self.act.get_brightness()
        if level is not None:
            p['battery_brightness'] = level
        if p.get('ac_brightness') is not None and p['ac_brightness'] != level:
            self.act.set_brightness(p['ac_brightness'])
        if p.get('ac_profile') and self.act.get_profile() != p['ac_profile']:
            self.act.set_profile(p['ac_profile'])
        p.pop('set_profile', None)
        if _wanted_ac_blur(p.pop('blur_ac', False), paths=self.paths, before=p.pop('blur_conf_ac', None)):
            self.act.set_blur(True)

    def live(self, mode, profile=None):
        p = self.prefs
        on_battery = bool(p.get('on_battery'))
        return {'on_battery': on_battery, 'since': p.get('since'), 'mode': mode, 'call': mode == 'call',
                'policy_active': on_battery, 'manual_profile': bool(p.get('manual')),
                'profile': profile if profile is not None else self.act.get_profile()}

def _desktop_blur_pref(paths=None):
    state = paths.state.parent if paths is not None else Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    path = state / 'theme/desktop.conf'
    try:
        values = dict(line.split('=', 1) for line in path.read_text().splitlines() if '=' in line)
    except FileNotFoundError:
        values = {}
    except (OSError, UnicodeError):
        return None
    effects = values.get('effects') or os.environ.get('ONINIX_HYPR_EFFECTS', '')
    if effects == 'omarchy':
        return ['omarchy', values.get('effects_blur', 'glass') != 'off']
    if effects == 'haiku':
        return ['haiku', False]
    if effects == 'breeze':
        return ['breeze', True]
    return ['classic', True]

def _wanted_ac_blur(saved_blur_ac, paths=None, before=None):
    current = _desktop_blur_pref(paths)
    if current is None:
        return bool(saved_blur_ac)
    if not current[1]:
        return False
    baseline = before if before is not None else ['classic', True]
    if current != baseline:
        return bool(current[1])
    return bool(saved_blur_ac)

def audio_streams_running():
    out = run(['pw-dump'], 5)
    capture = playback = False
    try:
        objects = json.loads(out) if out else []
    except ValueError:
        objects = []
    for o in objects:
        info = (o.get('info') if isinstance(o, dict) else None) or {}
        props = info.get('props') or {}
        if info.get('state') != 'running':
            continue
        kind = props.get('media.class', '')
        if kind.startswith('Stream/Input/'):
            capture = True
        elif kind.startswith('Stream/Output/Audio'):
            playback = True
    return capture, playback

def suspend_blockers(paths, on_battery, mode, streams):
    reasons = []
    if not on_battery:
        reasons.append('on AC')
    if mode in ('call', 'game', 'music'):
        reasons.append(f'{mode} mode')
    capture, playback = streams
    if capture:
        reasons.append('microphone in use')
    if playback:
        reasons.append('audio playing')
    return reasons

def charge_limit():
    try:
        import oninix_charge as sc
        data = sc.read()
    except Exception as error:
        return {'supported': False, 'kind': None, 'value': None, 'once': False, 'reason': str(error)}
    return data if isinstance(data, dict) else {'supported': False, 'kind': None, 'value': None, 'once': False}

def wifi_powersave_wanted(on_battery, mode):
    return bool(on_battery) and mode != 'call'

def on_ac_now(paths):
    battery = read_sysfs(paths)
    return battery is None or not battery['on_battery']
