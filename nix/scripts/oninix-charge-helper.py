#!@python3@ -I
import hashlib
import json
import os
import re
import subprocess
import sys

ATTRIBUTES = '/sys/class/firmware-attributes'
HP_ATTRIBUTE = 'Battery Health Manager'
ADMIN_ROLES = ('bios-admin', 'enhanced-bios-auth')
POWER_SUPPLY = '/sys/class/power_supply'
NET = '/sys/class/net'
IW = '@iw@'
FRAMEWORK_TOOL = '@framework_tool@'
THRESHOLD_MIN, THRESHOLD_MAX = 60, 100
TIMEOUT = 20
DMI_VENDOR = '/sys/class/dmi/id/sys_vendor'
DELL_MODES = ('Standard', 'Adaptive', 'Fast', 'Long Life', 'Custom', 'Trickle')

class Refused(Exception):
    pass

def read(path):
    with open(path) as handle:
        return handle.read().strip()

def write(path, value):
    fd = os.open(path, os.O_WRONLY)
    try:
        os.write(fd, value.encode())
    finally:
        os.close(fd)

def hp_tree():
    try:
        names = sorted(os.listdir(ATTRIBUTES))
    except OSError:
        return None
    for name in names:
        base = os.path.join(ATTRIBUTES, name)
        if os.path.isfile(os.path.join(base, 'attributes', HP_ATTRIBUTE, 'current_value')):
            return base
    return None

def admin_password_set(base):
    auth = os.path.join(base, 'authentication')
    try:
        names = os.listdir(auth)
    except OSError:
        return False
    for name in names:
        try:
            role = read(os.path.join(auth, name, 'role'))
            enabled = read(os.path.join(auth, name, 'is_enabled'))
        except OSError:
            continue
        if role in ADMIN_ROLES and enabled == '1':
            return True
    return False

def pending_reboot(base):
    try:
        return read(os.path.join(base, 'attributes', 'pending_reboot')) == '1'
    except OSError:
        return False

def set_mode(value):
    base = hp_tree()
    if base is None:
        raise Refused('No "' + HP_ATTRIBUTE + '" firmware attribute on this machine')
    attribute = os.path.join(base, 'attributes', HP_ATTRIBUTE)
    choices = read(os.path.join(attribute, 'possible_values')).split(';')
    if value not in choices:
        raise Refused('Value is not one of ' + '; '.join(choices))
    if admin_password_set(base):
        raise Refused('BIOS admin password is set; change it in the BIOS setup (F10)')
    before = read(os.path.join(attribute, 'current_value'))
    if before != value:
        try:
            write(os.path.join(attribute, 'current_value'), value)
        except OSError as error:
            raise Refused('Firmware refused the change: ' + (error.strerror or str(error)))
    return {'ok': True, 'kind': 'bios-mode', 'previous': before,
            'value': read(os.path.join(attribute, 'current_value')),
            'pending_reboot': pending_reboot(base)}

def threshold_files():
    found = []
    try:
        names = sorted(os.listdir(POWER_SUPPLY))
    except OSError:
        return found
    for name in names:
        path = os.path.join(POWER_SUPPLY, name, 'charge_control_end_threshold')
        try:
            if read(os.path.join(POWER_SUPPLY, name, 'type')) == 'Battery' and os.path.isfile(path):
                found.append(path)
        except OSError:
            continue
    return found

def is_dell_machine():
    try:
        return read(DMI_VENDOR).lower().startswith('dell')
    except OSError:
        return False

def dell_charge_type(types_path):
    if not is_dell_machine() or not os.path.isfile(types_path):
        return False, None
    try:
        raw = read(types_path)
    except OSError:
        return False, None
    active_match = re.search(r'\[([^\]]+)\]', raw)
    active = active_match.group(1).strip() if active_match else None
    plain = re.sub(r'\[([^\]]+)\]', r'\1', raw)
    if not re.search(r'(?<!\S)Custom(?!\S)', plain):
        return False, None
    return True, active

def _restore_sysfs(path, value):
    if path and value is not None:
        try:
            write(path, str(value))
        except OSError:
            pass

def write_threshold(end_path, value, start=None):
    bat = os.path.dirname(end_path)
    types_path = os.path.join(bat, 'charge_types')
    is_dell, prev_type = dell_charge_type(types_path)
    start_path = os.path.join(bat, 'charge_control_start_threshold') if is_dell else ''
    has_start = bool(start_path) and os.path.isfile(start_path)
    prev_end = None
    prev_start = None
    if is_dell:
        try:
            prev_end = int(read(end_path))
        except (OSError, ValueError):
            prev_end = None
        if has_start:
            try:
                prev_start = int(read(start_path))
            except (OSError, ValueError):
                prev_start = None
            if prev_end is None and (prev_start is None or prev_start < max(50, value - 5)):
                raise Refused('Cannot read current end threshold to safely coordinate Dell start threshold')
    target_start = max(50, value - 5) if start is None else start
    switched_type = False
    wrote_start_before = False
    if is_dell and prev_type != 'Custom':
        try:
            write(types_path, 'Custom')
            switched_type = True
        except OSError as error:
            raise Refused('Kernel refused Custom charge type: ' + (error.strerror or str(error)))
    if has_start and prev_start is not None and prev_start > target_start:
        try:
            write(start_path, str(target_start))
            wrote_start_before = True
        except OSError as error:
            if switched_type:
                _restore_sysfs(types_path, prev_type)
            raise Refused('Kernel refused start threshold: ' + (error.strerror or str(error)))
    try:
        write(end_path, str(value))
    except OSError as error:
        if wrote_start_before:
            _restore_sysfs(start_path, prev_start)
        if switched_type:
            _restore_sysfs(types_path, prev_type)
        raise Refused('Kernel refused the threshold: ' + (error.strerror or str(error)))
    if has_start and (prev_start is None or prev_start < target_start):
        try:
            write(start_path, str(target_start))
        except OSError as error:
            if prev_end is not None:
                _restore_sysfs(end_path, prev_end)
            if switched_type:
                _restore_sysfs(types_path, prev_type)
            raise Refused('Kernel refused start threshold: ' + (error.strerror or str(error)))

def battery_identity(bat):
    serial = read(os.path.join(bat, 'serial_number'))
    if not serial or serial.lower() in ('unknown', 'none') or not serial.strip('0'):
        raise Refused('Cannot identify the battery for a one-time charge')
    return hashlib.sha256((os.path.basename(bat) + ':' + serial).encode()).hexdigest()

def dell_policy(validate=True):
    files = threshold_files()
    if len(files) != 1 or not is_dell_machine():
        raise Refused('A single Dell battery with adjustable thresholds is required')
    bat = os.path.dirname(files[0])
    types = os.path.join(bat, 'charge_types')
    custom, mode = dell_charge_type(types)
    if not custom or mode not in DELL_MODES:
        raise Refused('Cannot determine Dell charge mode')
    policy = dict(battery=battery_identity(bat), mode=mode, start=int(read(os.path.join(bat, 'charge_control_start_threshold'))),
                  end=int(read(files[0])))
    if validate and (not 60 <= policy['end'] <= 100 or not 50 <= policy['start'] <= policy['end'] - 5):
        raise Refused('Cannot safely restore the current Dell thresholds')
    return policy

def change_dell_policy(expected, target):
    before = dell_policy()
    if expected != before:
        raise Refused('The battery or charging policy has changed')
    files = threshold_files()
    if len(files) != 1:
        raise Refused('Battery unavailable')
    end = files[0]
    types = os.path.join(os.path.dirname(end), 'charge_types')
    choices = read(types).replace('[', '').replace(']', '')
    if (not isinstance(target, dict) or target.keys() != before.keys()
            or target['battery'] != before['battery']
            or target['mode'] not in DELL_MODES
            or not re.search(r'(?<!\S)' + re.escape(target['mode']) + r'(?!\S)', choices)
            or type(target['end']) is not int or type(target['start']) is not int
            or not 60 <= target['end'] <= 100 or not 50 <= target['start'] <= target['end'] - 5):
        raise Refused('Invalid Dell charge policy')
    if dell_policy() != before:
        raise Refused('The battery or charging policy has changed')
    try:
        write_threshold(end, target['end'], target['start'])
        if target['mode'] != 'Custom':
            write(types, target['mode'])
        applied = dell_policy()
        if applied != target:
            raise Refused('Firmware did not apply the requested charging policy')
    except (OSError, ValueError, Refused) as failure:
        try:
            if battery_identity(os.path.dirname(end)) != before['battery']:
                raise Refused('Battery was replaced')
            current = dell_policy(validate=False)
            ours = (current['battery'] == before['battery']
                    and current['mode'] in (before['mode'], 'Custom', target['mode'])
                    and all(current[k] in (before[k], target[k]) for k in ('start', 'end')))
            if ours and current != before:
                write_threshold(end, before['end'], before['start'])
                if before['mode'] != 'Custom':
                    write(types, before['mode'])
                if dell_policy() != before:
                    raise Refused('Policy readback mismatch')
        except (OSError, ValueError, Refused) as rollback:
            raise Refused(f'{failure}. Could not confirm rollback: {rollback}') from failure
        raise
    return {'ok': True, 'policy': applied}

def set_threshold(raw):
    if not re.fullmatch(r'\d{2,3}', raw) or not THRESHOLD_MIN <= int(raw) <= THRESHOLD_MAX:
        raise Refused('Threshold must be %d..%d' % (THRESHOLD_MIN, THRESHOLD_MAX))
    value = int(raw)
    files = threshold_files()
    if files:
        for path in files:
            write_threshold(path, value)
        return {'ok': True, 'kind': 'threshold', 'backend': 'sysfs', 'value': value}
    if os.access(FRAMEWORK_TOOL, os.X_OK):
        result = subprocess.run([FRAMEWORK_TOOL, '--charge-limit', str(value)], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=TIMEOUT)
        if result.returncode != 0:
            raise Refused('framework_tool failed: ' + result.stderr.strip()[-200:])
        return {'ok': True, 'kind': 'threshold', 'backend': 'framework_tool', 'value': value}
    raise Refused('No charge threshold control on this machine')

def parse_limit(text):
    for token in text.replace('%', ' ').split():
        if token.isdigit() and THRESHOLD_MIN <= int(token) <= THRESHOLD_MAX:
            return int(token)
    return None

def get_threshold():
    files = threshold_files()
    if files:
        try:
            return {'ok': True, 'backend': 'sysfs', 'value': parse_limit(read(files[0]))}
        except OSError:
            return {'ok': True, 'backend': 'sysfs', 'value': None}
    if os.access(FRAMEWORK_TOOL, os.X_OK):
        result = subprocess.run([FRAMEWORK_TOOL, '--charge-limit'], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=TIMEOUT)
        value = parse_limit(result.stdout) if result.returncode == 0 else None
        return {'ok': True, 'backend': 'framework_tool', 'value': value}
    raise Refused('No charge threshold control on this machine')

def wireless_interfaces():
    try:
        names = sorted(os.listdir(NET))
    except OSError:
        return []
    return [n for n in names if os.path.isdir(os.path.join(NET, n, 'wireless'))
            or os.path.isdir(os.path.join(NET, n, 'phy80211'))]

def wifi_powersave(state, interface=None):
    if state not in ('on', 'off'):
        raise Refused('Use on or off')
    if IW.startswith('@'):
        raise Refused('iw is not configured')
    done = []
    for name in wireless_interfaces():
        if interface is not None and name != interface:
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,15}', name):
            continue
        result = subprocess.run([IW, 'dev', name, 'set', 'power_save', state], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=TIMEOUT)
        if result.returncode != 0:
            raise Refused('iw failed on ' + name + ': ' + result.stderr.strip()[-200:])
        done.append(name)
    if not done:
        raise Refused('No wireless interface')
    return {'ok': True, 'powersave': state, 'interfaces': done}

def main(argv):
    os.umask(0o077)
    try:
        if len(argv) == 2 and argv[0] == 'set-mode':
            result = set_mode(argv[1])
        elif len(argv) == 2 and argv[0] == 'set-threshold':
            result = set_threshold(argv[1])
        elif argv == ['get-threshold']:
            result = get_threshold()
        elif argv == ['get-dell-policy']:
            result = {'ok': True, 'policy': dell_policy()}
        elif len(argv) == 3 and argv[0] == 'dell-policy':
            result = change_dell_policy(json.loads(argv[1]), json.loads(argv[2]))
        elif len(argv) in (2, 3) and argv[0] == 'wifi-powersave':
            result = wifi_powersave(*argv[1:])
        else:
            raise Refused('Usage: oninix-charge-helper set-mode VALUE | set-threshold N | get-threshold | get-dell-policy | dell-policy EXPECTED TARGET | wifi-powersave on|off [INTERFACE]')
    except (Refused, OSError, ValueError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print(json.dumps({'error': 'Command timed out'}), file=sys.stderr)
        return 3
    print(json.dumps(result))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
