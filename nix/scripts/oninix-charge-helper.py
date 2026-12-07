#!@python3@ -I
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

def set_threshold(raw):
    if not re.fullmatch(r'\d{2,3}', raw) or not THRESHOLD_MIN <= int(raw) <= THRESHOLD_MAX:
        raise Refused('Threshold must be %d..%d' % (THRESHOLD_MIN, THRESHOLD_MAX))
    value = int(raw)
    files = threshold_files()
    if files:
        for path in files:
            try:
                write(path, str(value))
            except OSError as error:
                raise Refused('Kernel refused the threshold: ' + (error.strerror or str(error)))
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

def wifi_powersave(state):
    if state not in ('on', 'off'):
        raise Refused('Use on or off')
    if IW.startswith('@'):
        raise Refused('iw is not configured')
    done = []
    for name in wireless_interfaces():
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
        elif len(argv) == 2 and argv[0] == 'wifi-powersave':
            result = wifi_powersave(argv[1])
        else:
            raise Refused('Usage: oninix-charge-helper set-mode VALUE | set-threshold N | get-threshold | wifi-powersave on|off')
    except Refused as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print(json.dumps({'error': 'Command timed out'}), file=sys.stderr)
        return 3
    print(json.dumps(result))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
