import fcntl
import json
import math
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
LOW_BATTERY_PROFILE = 'power-saver'
LOW_BATTERY_PCT = 20
LOW_BATTERY_HYSTERESIS_PCT = 25
CALL_PROFILE = 'balanced'
BATTERY_PROFILE_CHOICES = ('balanced', 'power-saver', 'keep')
AC_PROFILE_CHOICES = ('restore', 'balanced', 'power-saver', 'performance')
WIFI_POLICIES = ('battery', 'compatible', 'system')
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
    def user_prefs(self):
        return self.state / 'power-policy-prefs.json'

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
            'sampled_at': p.get('UpdateTime'),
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
    design_volts = _num(battery / 'voltage_min_design') or volts
    if energy is None and design_volts:
        charge = _num(battery / 'charge_now')
        energy = charge * design_volts if charge is not None else None
        full = (_num(battery / 'charge_full') or 0) * design_volts or None
        design = (_num(battery / 'charge_full_design') or 0) * design_volts or None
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

HW_SLEEP = 'power/suspend_stats/total_hw_sleep'
LPIT_SLEEP = 'devices/system/cpu/cpuidle/low_power_idle_system_residency_us'
PMC_INTERVAL = 2 ** 32 / 1e6

def counter_limit(paths):
    root = paths.sysfs.parent.parent
    limit = _num(root / 'power/suspend_stats/max_hw_sleep')
    if (root / 'bus/platform/drivers/intel_pmc_core').is_dir():
        return min(limit, PMC_INTERVAL) if limit and limit > 0 else PMC_INTERVAL
    return limit if limit and limit > 0 else None

def sleep_counter(paths):
    root = paths.sysfs.parent.parent
    if '[s2idle]' not in (_read(root / 'power/mem_sleep') or '').split():
        return None
    values = {}
    for path in (HW_SLEEP, LPIT_SLEEP):
        seconds = _num(root / path)
        if seconds is not None and seconds >= 0:
            values[path] = seconds
    return values or None

def sleep_begin(paths, battery, now):
    write_json(paths.sleep_pending, {'start': int(now), 'energy_wh': battery.get('energy_wh'),
                                     'counter': sleep_counter(paths),
                                     'suspends': _num(paths.sysfs.parent.parent / 'power/suspend_stats/success', 1),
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
    before, after = start.get('counter'), sleep_counter(paths)
    if isinstance(before, dict) and after and hours >= 0.05:
        limit = counter_limit(paths)
        stationary = None
        for source, value in after.items():
            if source == HW_SLEEP and limit and hours * 3600 >= limit:
                continue
            if not isinstance(before.get(source), (int, float)):
                continue
            seconds = value - before[source]
            if seconds == 0 and value > 0:
                stationary = source
            if 0 < seconds <= hours * 3600:
                record['s0ix_pct'] = round(seconds / (hours * 36), 1)
                record['s0ix_source'] = source
                break
        completed = _num(paths.sysfs.parent.parent / 'power/suspend_stats/success', 1)
        if ('s0ix_pct' not in record and stationary and completed is not None
                and start.get('suspends') is not None and completed > start['suspends']):
            record.update(s0ix_pct=0.0, s0ix_source=stationary)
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

def standby_hours(record, battery):
    if not record or record.get('ac') is not False or record.get('hours', 0) < 0.25:
        return None
    if (record.get('used_wh') or 0) < 0 or (record.get('used_pct') or 0) < 0:
        return None
    for value, drain in (('energy_wh', 'wh_per_h'), ('percent', 'pct_per_h')):
        if (battery.get(value) or 0) > 0 and (record.get(drain) or 0) > 0:
            return round(battery[value] / record[drain], 1)
    return None

def sleep_report(paths, last=10):
    records = []
    limit = counter_limit(paths)
    fields = ('hours', 'start', 'end', 'used_wh', 'used_pct', 'wh_per_h', 'pct_per_h', 's0ix_pct')
    try:
        # A partial or damaged sample must not take the whole battery card down.
        for line in paths.sleep_log.read_bytes().splitlines():
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    continue
                if any(type(record[k]) not in (int, float) or not math.isfinite(record[k])
                       for k in fields if record.get(k) is not None):
                    continue
                if (record.get('hours') is None or not 0 <= record['hours'] < 1e8
                        or record.get('start') is None or not 0 <= record['start'] < 253402300800
                        or abs(record.get('used_wh') or 0) > 1e9 or abs(record.get('used_pct') or 0) > 100):
                    continue
                if (record.get('s0ix_source') == HW_SLEEP and limit
                        and record['hours'] * 3600 >= limit):
                    record.pop('s0ix_pct', None)
                    record.pop('s0ix_source', None)
                records.append(record)
            except (ValueError, OverflowError, RecursionError):
                pass
    except OSError:
        pass
    valid = [r for r in records if r.get('ac') is False and r['hours'] >= 0.25
             and r.get('used_wh') is not None and r['used_wh'] >= 0 and (r.get('used_pct') or 0) >= 0]
    hours = sum(r['hours'] for r in valid)
    percent = [r for r in valid if r.get('used_pct') is not None]
    summary = {'sleeps': len(valid), 'hours': round(hours, 2),
               'wh_per_h': round(sum(r['used_wh'] for r in valid) / hours, 2) if hours else None,
               'pct_per_h': round(sum(r['used_pct'] for r in percent) / sum(r['hours'] for r in percent), 2)
               if percent else None}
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
        self.user_prefs = read_json(paths.user_prefs, {})
        self._last_saved = json.dumps(self.prefs, sort_keys=True, separators=(',', ':')) if paths.prefs.exists() else None

    def reload_prefs(self):
        self.user_prefs = read_json(self.paths.user_prefs, {})

    def save(self):
        serialized = json.dumps(self.prefs, sort_keys=True, separators=(',', ':'))
        if serialized == self._last_saved:
            return
        write_json(self.paths.prefs, self.prefs)
        self._last_saved = serialized

    def battery_profile_pref(self):
        val = self.user_prefs.get('battery_profile_pref', self.prefs.get('battery_profile_pref', BATTERY_PROFILE))
        return val if val in BATTERY_PROFILE_CHOICES else BATTERY_PROFILE

    def blur_off_pref(self):
        return bool(self.user_prefs.get('battery_blur_off', self.prefs.get('battery_blur_off', True)))

    def ac_profile_pref(self):
        choice = self.user_prefs.get('ac_profile_pref')
        return choice if choice in AC_PROFILE_CHOICES else 'restore'

    def wanted_profile(self, mode, percent=None):
        if mode == 'call':
            return CALL_PROFILE
        if percent is not None:
            if percent <= LOW_BATTERY_PCT:
                self.prefs['low_battery'] = True
            elif percent > LOW_BATTERY_HYSTERESIS_PCT:
                self.prefs['low_battery'] = False
        if self.prefs.get('low_battery'):
            return LOW_BATTERY_PROFILE
        pref = self.battery_profile_pref()
        if pref == 'keep':
            return None
        return pref

    def reconcile(self, on_battery, mode, reason='event', percent=None):
        p = self.prefs
        if on_battery != p.get('on_battery'):
            if on_battery:
                self._enter_battery(mode, percent=percent)
            elif p.get('on_battery') is not None:
                self._leave_battery()
            p['on_battery'] = on_battery
            p['since'] = int(self.now())
            p['manual'] = False
            if not on_battery:
                p['low_battery'] = False
        elif on_battery:
            want_blur_off = self.blur_off_pref()
            if reason in ('start', 'policy', 'preferences'):
                if want_blur_off and p.get('blur_ac'):
                    self.act.set_blur(False)
                elif not want_blur_off and _wanted_ac_blur(p.get('blur_ac', False), paths=self.paths,
                                                           before=p.get('blur_conf_ac', None)):
                    self.act.set_blur(True)
            current = self.act.get_profile()
            if reason != 'policy' and current and p.get('set_profile') and current != p['set_profile']:
                p['manual'] = True
            if reason == 'policy':
                p['manual'] = False
            if not p.get('manual'):
                want = self.wanted_profile(mode, percent=percent)
                if want is not None and current is not None and (current == want or self.act.set_profile(want)):
                    p['set_profile'] = want
                elif want is None:
                    p.pop('set_profile', None)
        self.save()
        return self.live(mode)

    def profile_changed(self, mode):
        p = self.prefs
        current = self.act.get_profile()
        if p.get('on_battery') and current and current != p.get('set_profile') and not p.get('manual'):
            p['manual'] = True
            self.save()
        return self.live(mode, current)

    def _enter_battery(self, mode, percent=None):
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
        want = self.wanted_profile(mode, percent=percent)
        if want is None:
            p.pop('set_profile', None)
        elif profile != want and self.act.set_profile(want):
            p['set_profile'] = want
        elif profile == want:
            p['set_profile'] = want
        blur = self.act.get_blur()
        p['blur_ac'] = bool(blur)
        p['blur_conf_ac'] = _desktop_blur_pref(self.paths)
        if blur and self.blur_off_pref():
            self.act.set_blur(False)

    def _leave_battery(self):
        p = self.prefs
        level = self.act.get_brightness()
        if level is not None:
            p['battery_brightness'] = level
        if p.get('ac_brightness') is not None and p['ac_brightness'] != level:
            self.act.set_brightness(p['ac_brightness'])
        target = self.ac_profile_pref()
        if target == 'restore':
            target = p.get('ac_profile')
        if target and self.act.get_profile() != target:
            self.act.set_profile(target)
        p.pop('set_profile', None)
        if _wanted_ac_blur(p.pop('blur_ac', False), paths=self.paths, before=p.pop('blur_conf_ac', None)):
            self.act.set_blur(True)

    def live(self, mode, profile=None):
        p = self.prefs
        on_battery = bool(p.get('on_battery'))
        return {'on_battery': on_battery, 'since': p.get('since'), 'mode': mode, 'call': mode == 'call',
                'policy_active': on_battery, 'manual_profile': bool(p.get('manual')),
                'low_battery': bool(p.get('low_battery')) and on_battery,
                'battery_profile_pref': self.battery_profile_pref(),
                'ac_profile_pref': self.ac_profile_pref(),
                'blur_off': self.blur_off_pref(),
                'profile': profile if profile is not None else self.act.get_profile()}

def policy_prefs(paths):
    user = read_json(paths.user_prefs, {})
    legacy = read_json(paths.prefs, {})
    bp = user.get('battery_profile_pref', legacy.get('battery_profile_pref', BATTERY_PROFILE))
    if bp not in BATTERY_PROFILE_CHOICES:
        bp = BATTERY_PROFILE
    blur_off = bool(user.get('battery_blur_off', legacy.get('battery_blur_off', True)))
    ac = user.get('ac_profile_pref')
    wifi = user.get('wifi_policy')
    return {
        'battery_profile': bp,
        'ac_profile': ac if ac in AC_PROFILE_CHOICES else 'restore',
        'wifi_policy': wifi if wifi in WIFI_POLICIES else 'battery',
        'blur_off': blur_off,
        'travel': isinstance(user.get('travel_restore'), dict),
        'low_battery_pct': LOW_BATTERY_PCT,
    }

def set_policy_pref(paths, key, value):
    from oninix_files import file_lock
    with file_lock(paths.user_prefs):
        return _change_policy_pref(paths, key, value)

def _change_policy_pref(paths, key, value):
    current = policy_prefs(paths)
    prefs = read_json(paths.user_prefs, {})
    prefs.setdefault('battery_profile_pref', current['battery_profile'])
    prefs.setdefault('battery_blur_off', current['blur_off'])
    if key == 'travel':
        if value not in ('on', 'off'):
            raise ValueError('Travel must be on or off')
        if value == 'on' and not current['travel']:
            prefs['travel_restore'] = {'profile': current['battery_profile'],
                                       'blur': current['blur_off']}
            prefs.update(battery_profile_pref='power-saver', battery_blur_off=True)
        elif value == 'off' and current['travel']:
            saved = prefs.pop('travel_restore')
            if current['battery_profile'] == 'power-saver' and saved.get('profile') in BATTERY_PROFILE_CHOICES:
                prefs['battery_profile_pref'] = saved['profile']
            if current['blur_off'] and isinstance(saved.get('blur'), bool):
                prefs['battery_blur_off'] = saved['blur']
    elif key == 'battery-profile':
        if value not in BATTERY_PROFILE_CHOICES:
            raise ValueError(f'battery-profile must be one of {", ".join(BATTERY_PROFILE_CHOICES)}')
        if current['travel']:
            prefs['travel_restore'].pop('profile', None)
        prefs['battery_profile_pref'] = value
    elif key == 'ac-profile':
        if value not in AC_PROFILE_CHOICES:
            raise ValueError('Unknown AC profile')
        prefs['ac_profile_pref'] = value
    elif key == 'wifi-policy':
        if value not in WIFI_POLICIES:
            raise ValueError('Unknown Wi-Fi power policy')
        prefs['wifi_policy'] = value
    elif key == 'blur-off':
        if value not in ('on', 'off', 'true', 'false', '1', '0'):
            raise ValueError('blur-off must be on or off')
        if current['travel']:
            prefs['travel_restore'].pop('blur', None)
        prefs['battery_blur_off'] = value in ('on', 'true', '1')
    else:
        raise ValueError(f'Unknown policy key: {key}')
    write_json(paths.user_prefs, prefs)
    return policy_prefs(paths)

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
    try:
        objects = json.loads(out)
    except (ValueError, TypeError):
        return None, None
    if not isinstance(objects, list):
        return None, None
    clients = {}
    for obj in objects:
        if isinstance(obj, dict) and obj.get('type') == 'PipeWire:Interface:Client':
            info = obj.get('info')
            props = info.get('props') if isinstance(info, dict) else None
            if isinstance(props, dict) and isinstance(obj.get('id'), int):
                clients[str(obj['id'])] = props.get('application.process.binary')
    capture = playback = seen = incomplete = False
    for obj in objects:
        info = obj.get('info') if isinstance(obj, dict) else None
        if not isinstance(info, dict):
            if isinstance(obj, dict) and obj.get('type') == 'PipeWire:Interface:Node':
                incomplete = True
            continue
        props = info.get('props')
        if obj.get('type') == 'PipeWire:Interface:Core' and obj.get('id') == 0 and isinstance(props, dict):
            seen = True
        if not isinstance(props, dict) or not isinstance(info.get('state'), str):
            if obj.get('type') == 'PipeWire:Interface:Node':
                incomplete = True
            continue
        kind = props.get('media.class')
        if not isinstance(kind, str):
            continue
        seen = True
        if info['state'] != 'running':
            continue
        if kind.startswith('Stream/Input/'):
            if kind == 'Stream/Input/Audio':
                binary = props.get('application.process.binary') or clients.get(str(props.get('client.id')))
                app = str(binary or '').split('/')[-1].lower().lstrip('.').removesuffix('-wrapped')
                if (props.get('node.name') in ('oninix-riff', 'capture.mic_denoised')
                        or app in ('cava', 'pavucontrol')):
                    continue
            capture = True
        elif kind.startswith('Stream/Output/Audio'):
            playback = True
    if incomplete or not seen:
        return capture or None, playback or None
    return capture, playback

def recent_capture(paths):
    data = read_json(paths.runtime_base / 'oninix-desktop/capture-mic.json', {})
    if not isinstance(data, dict) or not (data.get('mic') is True or data.get('camera') is True):
        return False
    try:
        return 0 <= time.time() - float(data.get('ts', 0)) <= 90
    except (ValueError, TypeError):
        return False

def screen_recording(paths):
    lock = paths.runtime_base / 'oninix-screenrecord.pid.lock'
    try:
        with lock.open('rb') as stream:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return False

def suspend_blockers(paths, on_battery, mode, streams):
    reasons = []
    if not on_battery:
        reasons.append('on AC')
    if mode in ('call', 'game', 'music'):
        reasons.append(f'{mode} mode')
    if screen_recording(paths):
        reasons.append('screen recording')
    capture, playback = streams
    if capture is None or playback is None:
        reasons.append('audio status unavailable')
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
