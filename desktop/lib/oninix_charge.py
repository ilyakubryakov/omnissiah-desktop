from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

ATTRIBUTES = Path('/sys/class/firmware-attributes')
POWER_SUPPLY = Path('/sys/class/power_supply')
BACKLIGHT = Path('/sys/class/backlight')
NET = Path('/sys/class/net')
EPP = Path('/sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference')
FRAMEWORK_TOOL = Path('/run/current-system/sw/bin/framework_tool')
DMI_VENDOR = Path('/sys/class/dmi/id/sys_vendor')
HELPER = ['/run/wrappers/bin/pkexec', '/run/current-system/sw/bin/oninix-charge-helper']
STATE_DIR = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'oninix'

HP_ATTRIBUTE = 'Battery Health Manager'
HP_LIMIT = 'Maximize Battery Health Management'
HP_ADAPTIVE = 'Let HP Manage My Battery Health'
HP_FULL = 'Minimize Battery Health Management'
HP_LIMITS = {HP_LIMIT: 80, HP_ADAPTIVE: None, HP_FULL: 100}
ADMIN_ROLES = ('bios-admin', 'enhanced-bios-auth')
THRESHOLD_LIMIT = 80
THRESHOLD_MIN, THRESHOLD_MAX = 60, 100
TOP_UP_HOURS = 24
HELPER_TIMEOUT = 60

class ChargeError(Exception):
    pass

def _read(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeDecodeError):
        return None

def _int(path):
    try:
        return int(_read(path))
    except (TypeError, ValueError):
        return None

def _state_file():
    return STATE_DIR / 'charge.json'

def _load_state():
    try:
        data = json.loads(_state_file().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def _save_state(data):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _state_file().with_suffix('.tmp')
    with open(tmp, 'w') as handle:
        handle.write(json.dumps(data, indent=1, sort_keys=True))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, _state_file())
    try:
        fd = os.open(STATE_DIR, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass

_lock_depth = 0

@contextmanager
def _locked():
    global _lock_depth
    if _lock_depth:
        _lock_depth += 1
        try:
            yield
        finally:
            _lock_depth -= 1
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(STATE_DIR / 'charge.lock', 'w') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        _lock_depth = 1
        try:
            yield
        finally:
            _lock_depth = 0

def _hp_tree():
    try:
        bases = sorted(ATTRIBUTES.iterdir())
    except OSError:
        return None
    for base in bases:
        if (base / 'attributes' / HP_ATTRIBUTE / 'current_value').is_file():
            return base
    return None

def _hp_password(base):
    try:
        entries = list((base / 'authentication').iterdir())
    except OSError:
        return False
    return any(_read(e / 'role') in ADMIN_ROLES and _read(e / 'is_enabled') == '1' for e in entries)

def _batteries():
    found = []
    try:
        entries = sorted(POWER_SUPPLY.iterdir())
    except OSError:
        return found
    for entry in entries:
        if _read(entry / 'type') != 'Battery' or _read(entry / 'scope') == 'Device':
            continue
        found.append(entry)
    return found

def _threshold_file():
    for bat in _batteries():
        if (bat / 'charge_control_end_threshold').is_file():
            return bat / 'charge_control_end_threshold'
    return None

def _dell_control():
    return (_read(DMI_VENDOR) or '').lower().startswith('dell') and any(
        (bat / 'charge_types').exists() for bat in _batteries())

def _exchange_policy(before, after, dry_run=None):
    return _helper(['dell-policy', json.dumps(before), json.dumps(after)], dry_run)

def _dell_snapshot(info):
    path = _threshold_file()
    serial = _read(path.parent / 'serial_number') if path else None
    if not serial or serial.lower() in ('unknown', 'none') or not serial.strip('0'):
        raise ChargeError('Cannot identify the battery for a one-time charge')
    identity = hashlib.sha256((path.parent.name + ':' + serial).encode()).hexdigest()
    return {'battery': identity, 'mode': info.get('mode'), 'start': info.get('start'), 'end': info.get('value')}

def detect():
    base = _hp_tree()
    if base is not None:
        attribute = base / 'attributes' / HP_ATTRIBUTE
        choices = [c for c in (_read(attribute / 'possible_values') or '').split(';') if c]
        password = _hp_password(base)
        return {'supported': True, 'kind': 'bios-mode', 'backend': 'hp-bioscfg', 'choices': choices,
                'writable': not password and HP_LIMIT in choices,
                'password': password,
                'reason': 'BIOS admin password is set' if password else None}
    threshold = _threshold_file()
    if threshold is not None:
        return {'supported': True, 'kind': 'threshold', 'backend': 'sysfs',
                'choices': [THRESHOLD_MIN, THRESHOLD_MAX], 'writable': True, 'password': False, 'reason': None}
    if FRAMEWORK_TOOL.exists():
        return {'supported': True, 'kind': 'threshold', 'backend': 'framework_tool',
                'choices': [THRESHOLD_MIN, THRESHOLD_MAX], 'writable': True, 'password': False, 'reason': None}
    return {'supported': False, 'kind': None, 'backend': None, 'choices': [], 'writable': False,
            'password': False, 'reason': 'No charge limit control found'}

def _framework_limit():
    if _dry(None):
        return None
    try:
        return _helper(['get-threshold']).get('value')
    except ChargeError:
        return None

def read():
    info = detect()
    state = _load_state()
    info.update({'value': None, 'limit': None, 'limited': False, 'pending_reboot': False,
                 'once': False, 'top_up': state.get('top_up')})
    if info['kind'] == 'bios-mode':
        base = _hp_tree()
        value = _read(base / 'attributes' / HP_ATTRIBUTE / 'current_value')
        info['value'] = value
        info['limit'] = HP_LIMITS.get(value)
        info['limited'] = value == HP_LIMIT
        info['pending_reboot'] = _read(base / 'attributes' / 'pending_reboot') == '1'
        info['once'] = info['writable'] and not state.get('hp_needs_reboot', False)
        if state.get('hp_needs_reboot'):
            info['reason'] = info['reason'] or 'Battery Health Manager changes apply after a restart'
    elif info['kind'] == 'threshold':
        path = _threshold_file() if info['backend'] == 'sysfs' else None
        value = (_int(path) if path else None) if info['backend'] == 'sysfs' else _framework_limit()
        info['value'] = value
        info['limit'] = value
        info['limited'] = value is not None and value < THRESHOLD_MAX
        if info['backend'] == 'sysfs' and _dell_control():
            types = (_read(path.parent / 'charge_types') or '') if path else ''
            info['mode'] = types.partition('[')[2].partition(']')[0] or None
            info['start'] = _int(path.parent / 'charge_control_start_threshold') if path else None
            info['limited'] = info['limited'] and '[Custom]' in types
            if not info['limited']:
                info['limit'] = None
            saved = state.get('saved_limit') or {}
            applied = saved.get('applied') or {}
            if (info['mode'], info['start'], value) == (applied.get('mode'), applied.get('start'), applied.get('end')):
                info['restore_mode'] = (saved.get('original') or {}).get('mode')
        info['once'] = value is not None
        if 'mode' in info:
            info['once'] = value is not None and (info['mode'] in ('Adaptive', 'Long Life')
                                                  or info['mode'] == 'Custom' and value < THRESHOLD_MAX)
            if not info['mode'] or info['start'] is None:
                info['once'] = False
                info['reason'] = 'Cannot read the complete Dell charging policy'
        if value is None:
            info['reason'] = info['reason'] or 'The current charge limit cannot be read'
    return info

def _dry(dry_run):
    return dry_run if dry_run is not None else os.environ.get('ONINIX_CHARGE_DRY_RUN') == '1'

def _helper(args, dry_run=None):
    command = HELPER + args
    if _dry(dry_run):
        return {'ok': True, 'dry_run': True, 'command': command}
    if not Path(HELPER[-1]).exists():
        raise ChargeError('oninix-charge-helper is not installed on this machine')
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=HELPER_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ChargeError('Charge helper timed out')
    if result.returncode != 0:
        try:
            message = json.loads(result.stderr.strip().splitlines()[-1])['error']
        except (ValueError, KeyError, IndexError, TypeError):
            message = result.stderr.strip()[-200:] or 'Not authorized'
        raise ChargeError(message)
    try:
        return json.loads(result.stdout)
    except ValueError:
        raise ChargeError('Unexpected helper output')

def set(kind, value, dry_run=None):
    info = detect()
    if not info['supported'] or info['kind'] != kind:
        raise ChargeError('This machine has no %s charge control' % kind)
    if kind == 'bios-mode':
        if value not in info['choices']:
            raise ChargeError('Unknown mode: %s' % value)
        if info['password']:
            raise ChargeError(info['reason'])
        result = _helper(['set-mode', value], dry_run)
        if result.get('pending_reboot') and not result.get('dry_run'):
            state = _load_state()
            state['hp_needs_reboot'] = True
            _save_state(state)
        return result
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ChargeError('Threshold must be a number')
    if not THRESHOLD_MIN <= number <= THRESHOLD_MAX:
        raise ChargeError('Threshold must be %d..%d' % (THRESHOLD_MIN, THRESHOLD_MAX))
    return _helper(['set-threshold', str(number)], dry_run)

def _limit_value(kind, on):
    if kind == 'bios-mode':
        return HP_LIMIT if on else HP_ADAPTIVE
    return THRESHOLD_LIMIT if on else THRESHOLD_MAX

def set_limit(on, dry_run=None):
    info = detect()
    if not info['supported']:
        raise ChargeError(info['reason'])
    with _locked():
        if info['backend'] == 'sysfs' and _dell_control():
            preview = _dry(dry_run)
            state = _load_state()
            if state.get('top_up'):
                raise ChargeError('Cancel the one-time charge first')
            current = _dell_snapshot(read()) if preview else _helper(['get-dell-policy'])['policy']
            saved = state.get('saved_limit')
            if saved and saved.get('applied') != current:
                state.pop('saved_limit')
                if not preview:
                    _save_state(state)
                if not on:
                    raise ChargeError('Battery or charging policy changed. Review the current limit.')
                saved = None
            if not on and saved:
                target = saved['original']
            else:
                end = _limit_value(info['kind'], on)
                target = dict(current, mode='Custom', start=end - 5, end=end)
                if not preview and on and not saved and current != target:
                    state['saved_limit'] = {'original': current, 'applied': target}
                    _save_state(state)
            try:
                result = _exchange_policy(current, target, dry_run)
            except BaseException:
                if not preview and on and not saved and 'saved_limit' in state:
                    try:
                        unchanged = _dell_snapshot(read()) == current
                    except ChargeError:
                        unchanged = False
                    if unchanged:
                        state.pop('saved_limit')
                        _save_state(state)
                raise
            if preview:
                return result
            if not on and saved:
                state.pop('saved_limit')
                _save_state(state)
            return dict(result, value=target['end'], kind='threshold', backend='sysfs')
        result = set(info['kind'], _limit_value(info['kind'], on), dry_run)
        if not _dry(dry_run):
            _drop_top_up()
    return result

def _full_value(kind):
    return HP_FULL if kind == 'bios-mode' else THRESHOLD_MAX

def top_up_start(now=None, dry_run=None):
    with _locked():
        return _top_up_start(now, dry_run)

def _top_up_start(now, dry_run):
    info = read()
    if not info['supported']:
        raise ChargeError(info['reason'])
    if not info['once']:
        raise ChargeError(info['reason'] or 'Top up is not available here')
    if info['top_up']:
        return {'ok': True, 'already': True, 'top_up': info['top_up']}
    restore = info['value']
    if restore is None:
        raise ChargeError('The current charge limit cannot be read')
    if restore == _full_value(info['kind']) and info.get('mode') not in ('Adaptive', 'Long Life'):
        raise ChargeError('Charging to 100% already')
    now = time.time() if now is None else now
    full = _full_value(info['kind'])
    dell = info['backend'] == 'sysfs' and _dell_control()
    if dell:
        original = _dell_snapshot(info) if _dry(dry_run) else _helper(['get-dell-policy'])['policy']
        if (original['mode'], original['start'], original['end']) != (info.get('mode'), info.get('start'), restore):
            raise ChargeError('Battery limit changed while preparing the one-time charge')
        target = dict(original, mode='Custom', start=95, end=100)
    if _dry(dry_run):
        return _exchange_policy(original, target, dry_run) if dell else set(info['kind'], full, dry_run)
    state = _load_state()
    state['top_up'] = {'kind': info['kind'], 'restore': restore, 'wrote': full, 'started': now,
                       'deadline': now + TOP_UP_HOURS * 3600, 'ac_seen': bool(battery().get('ac'))}
    if dell:
        state['top_up'].update(original=original, applied=target)
    _save_state(state)
    try:
        if dell:
            result = _exchange_policy(original, target)
            state['top_up']['applied'] = result['policy']
            _save_state(state)
        else:
            result = set(info['kind'], full)
    except BaseException:
        if dell:
            try:
                current = _dell_snapshot(read())
            except ChargeError:
                current = None
            if current == original:
                _drop_top_up()
        elif _current_value(info['kind']) != full:
            _drop_top_up()
        raise
    if result.get('pending_reboot'):
        state = _load_state()
        state['hp_needs_reboot'] = True
        _save_state(state)
        try:
            set(info['kind'], restore)
        except ChargeError as error:
            raise ChargeError('This firmware applies Battery Health Manager only after a restart, '
                              'and putting the previous mode back failed (%s); it is retried' % error)
        _drop_top_up()
        raise ChargeError('This firmware applies Battery Health Manager only after a restart')
    return {'ok': True, 'top_up': _load_state().get('top_up')}

def _drop_top_up():
    state = _load_state()
    if state.pop('top_up', None) is not None:
        _save_state(state)

def _current_value(kind):
    info = read()
    return info['value'] if info.get('kind') == kind else None

def top_up_cancel(reason='cancelled', dry_run=None):
    with _locked():
        return _top_up_cancel(reason, dry_run)

def _top_up_cancel(reason, dry_run):
    state = _load_state()
    top = state.get('top_up')
    if not top:
        return {'ok': True, 'restored': None}
    if top.get('original') or (top['kind'] == 'threshold' and _dell_control()):
        if not top.get('original') or not top.get('applied'):
            if not _dry(dry_run):
                _drop_top_up()
            return {'ok': False, 'restored': None, 'reason': 'unknown',
                    'error': 'Previous Dell policy was not recorded. Set the limit manually.'}
        if _dry(dry_run):
            return _exchange_policy(top['applied'], top['original'], dry_run)
        try:
            current_policy = _helper(['get-dell-policy'])['policy']
            if current_policy != top['applied']:
                _drop_top_up()
                return {'ok': True, 'restored': None, 'reason': 'changed'}
            _exchange_policy(current_policy, top['original'])
        except ChargeError as error:
            return {'ok': False, 'error': str(error), 'top_up': top}
        _drop_top_up()
        return {'ok': True, 'restored': top['restore'], 'reason': reason}
    wrote = top.get('wrote', _full_value(top['kind']))
    current = _current_value(top['kind'])
    if current is None:
        if not _dry(dry_run):
            _drop_top_up()
        return {'ok': False, 'restored': None, 'reason': 'unknown',
                'error': 'The current charge limit cannot be read; set it again by hand if needed'}
    if current != wrote:
        if not _dry(dry_run):
            _drop_top_up()
        return {'ok': True, 'restored': None, 'reason': 'changed', 'kept': current}
    try:
        set(top['kind'], top['restore'], dry_run)
    except ChargeError as error:
        return {'ok': False, 'error': str(error), 'top_up': top}
    if not _dry(dry_run):
        _drop_top_up()
    return {'ok': True, 'restored': top['restore'], 'reason': reason}

def top_up_tick(bat=None, now=None, dry_run=None):
    with _locked():
        return _top_up_tick(bat, now, dry_run)

def _top_up_tick(bat, now, dry_run):
    state = _load_state()
    top = state.get('top_up')
    if not top:
        return None
    bat = battery() if bat is None else bat
    now = time.time() if now is None else now
    if (bat.get('percent') or 0) >= 100 or bat.get('status') == 'Full':
        return top_up_cancel('full', dry_run)
    if bat.get('ac') is False and top.get('ac_seen'):
        return top_up_cancel('unplugged', dry_run)
    if now >= top.get('deadline', 0):
        return top_up_cancel('expired', dry_run)
    if bat.get('ac') and not top.get('ac_seen'):
        top['ac_seen'] = True
        state['top_up'] = top
        _save_state(state)
    return {'ok': True, 'active': True, 'reason': None}

def _wireless():
    try:
        return [n.name for n in sorted(NET.iterdir()) if (n / 'wireless').is_dir() or (n / 'phy80211').is_dir()]
    except OSError:
        return []

def wifi_powersave_state():
    iw = shutil.which('iw')
    states = {}
    for name in _wireless():
        states[name] = None
        if not iw:
            continue
        try:
            out = subprocess.run([iw, 'dev', name, 'get', 'power_save'], stdin=subprocess.DEVNULL,
                                 capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        if 'Power save:' in out:
            states[name] = out.rsplit(':', 1)[1].strip() == 'on'
    return states

def wifi_auto_context(interface):
    device = NET / interface / 'device'
    vendor, product = _read(device / 'vendor'), _read(device / 'device')

    def field(name, *args):
        return subprocess.check_output(['nmcli', '-g', name, *args], env={**os.environ, 'LC_ALL': 'C'},
                                       stderr=subprocess.DEVNULL, text=True, timeout=2).strip()
    try:
        uuid = field('GENERAL.CON-UUID', 'device', 'show', interface)
        if not uuid or uuid == '--':
            return None
        preference = field('802-11-wireless.powersave', 'connection', 'show', 'uuid', uuid)
    except (OSError, subprocess.SubprocessError):
        return None
    if preference != 'default' and preference.split(' ', 1)[0] != '0':
        return None
    tag = hashlib.sha256(f'{interface}/{vendor}/{product}/{uuid}'.encode()).hexdigest()
    return {'tag': tag, 'be211': vendor == '0x8086' and product == '0xe440'}

def wifi_powersave(on, dry_run=None, interface=None):
    return _helper(['wifi-powersave', 'on' if on else 'off'] + ([interface] if interface else []), dry_run)

AC_TYPES = ('Mains', 'USB', 'USB_C', 'USB_PD')

def ac_online(root=None):
    root = POWER_SUPPLY if root is None else Path(root)
    found = None
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return None
    for entry in entries:
        if _read(entry / 'type') in AC_TYPES and _read(entry / 'scope') != 'Device':
            try:
                online = int(_read(entry / 'online'))
            except (TypeError, ValueError):
                continue
            if online > 0:
                return True
            found = False
    return found

def _ac_online():
    return ac_online()

def battery():
    bats = _batteries()
    if not bats:
        return {}
    bat = bats[0]
    volts = _int(bat / 'voltage_now')
    energy, full, design = (_int(bat / f) for f in ('energy_now', 'energy_full', 'energy_full_design'))
    design_volts = _int(bat / 'voltage_min_design') or volts
    if energy is None and design_volts:
        charge, cfull, cdesign = (_int(bat / f) for f in ('charge_now', 'charge_full', 'charge_full_design'))
        energy, full, design = ((c * design_volts // 1_000_000) if c is not None else None for c in (charge, cfull, cdesign))
    power = _int(bat / 'power_now')
    if power is None:
        current = _int(bat / 'current_now')
        power = current * volts // 1_000_000 if current is not None and volts else None
    def wh(v):
        return round(v / 1e6, 3) if v is not None else None
    return {'name': bat.name, 'percent': _int(bat / 'capacity'), 'status': _read(bat / 'status'),
            'energy_wh': wh(energy), 'full_wh': wh(full), 'design_wh': wh(design),
            'power_w': round(abs(power) / 1e6, 2) if power is not None else None,
            'cycles': _int(bat / 'cycle_count'), 'ac': _ac_online()}

def _brightness():
    try:
        for dev in sorted(BACKLIGHT.iterdir()):
            now, top = _int(dev / 'brightness'), _int(dev / 'max_brightness')
            if now is not None and top:
                return round(now * 100 / top)
    except OSError:
        pass
    return None

def _profile():
    tool = shutil.which('powerprofilesctl')
    if tool:
        try:
            out = subprocess.run([tool, 'get'], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                 timeout=3).stdout.strip()
            if out:
                return out
        except (OSError, subprocess.SubprocessError):
            pass
    return None

def context():
    return {'profile': _profile(), 'epp': _read(EPP), 'brightness': _brightness(),
            'wifi_powersave': wifi_powersave_state()}

def measure(minutes=10, scenario='', note='', interval=15, sleep=time.sleep, clock=time.time, out=None):
    if not math.isfinite(minutes) or minutes <= 0 or not math.isfinite(interval) or interval <= 0:
        raise ChargeError('Minutes must be positive')
    first = battery()
    if not first:
        raise ChargeError('No battery')
    if first.get('ac') or first.get('status') in ('Charging', 'Full', 'Not charging'):
        raise ChargeError('On AC power: unplug the charger to measure')
    ctx = context()
    start = clock()
    samples = [first]
    partial = False
    invalid = None
    try:
        while clock() - start < minutes * 60:
            sleep(min(interval, max(0.0, minutes * 60 - (clock() - start))))
            sample = battery()
            if not sample or sample.get('name') != first.get('name'):
                invalid = 'Battery changed or unavailable'
                break
            if sample.get('ac') or sample.get('status') in ('Charging', 'Full', 'Not charging'):
                invalid = 'AC connected during the measurement'
                break
            samples.append(sample)
    except KeyboardInterrupt:
        partial = True
        if clock() - start < 60:
            raise ChargeError('Interrupted before one minute')
    elapsed = clock() - start
    last = samples[-1]
    watts = None
    if not invalid and first.get('energy_wh') is not None and last.get('energy_wh') is not None and elapsed > 0:
        drop = first['energy_wh'] - last['energy_wh']
        if drop > 0:
            watts = round(drop * 3600 / elapsed, 2)
    reported = [s['power_w'] for s in samples if s.get('power_w')]
    record = {'ts': int(start), 'host': socket.gethostname(), 'minutes': round(elapsed / 60, 1),
              'scenario': scenario, 'note': note, 'watts': watts,
              'watts_reported': round(sum(reported) / len(reported), 2) if reported and not invalid else None,
              'valid': not invalid and not partial and watts is not None, 'error': invalid,
              'samples': len(samples), 'start_percent': first.get('percent'), 'end_percent': last.get('percent'),
              'start_wh': first.get('energy_wh'), 'end_wh': last.get('energy_wh'), 'partial': partial}
    record.update(ctx)
    path = Path(out) if out else STATE_DIR / 'battery-measure.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as handle:
        handle.write(json.dumps(record, sort_keys=True) + '\n')
    if invalid:
        raise ChargeError(invalid)
    return record
