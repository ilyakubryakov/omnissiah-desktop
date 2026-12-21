from .common import runtime
from .common import run
from .common import read_json
from .modes import nightlight
from . import modes as modes_module
from .settings import capture_settings
import json
import os
from pathlib import Path
import re
import shutil
import time
import subprocess

from oninix_power import PPD_NAMES
import tempfile
from uuid import uuid4

def split_nm(line):
    fields, field, escaped = [], '', False
    for char in line:
        if escaped:
            field += char
            escaped = False
        elif char == chr(92):
            escaped = True
        elif char == ':':
            fields.append(field)
            field = ''
        else:
            field += char
    fields.append(field)
    return fields

def battery_watts(battery):
    try:
        if (battery / 'power_now').exists():
            return round(int((battery / 'power_now').read_text()) / 1e6, 1)
        return round(int((battery / 'current_now').read_text()) * int((battery / 'voltage_now').read_text()) / 1e12, 1)
    except (OSError, ValueError):
        return None

def laptop_state():
    result = {'battery': None, 'brightness': None, 'kbd_brightness': None, 'profile': None, 'profiles': []}
    for battery in Path('/sys/class/power_supply').glob('*'):
        try:
            if (battery / 'type').read_text().strip() != 'Battery':
                continue
            if (battery / 'scope').exists() and (battery / 'scope').read_text().strip() == 'Device':
                continue
            result['battery'] = {'percent': int((battery / 'capacity').read_text()),
                                 'status': (battery / 'status').read_text().strip(),
                                 'watts': battery_watts(battery)}
            break
        except (OSError, ValueError):
            continue
    try:
        result['brightness'] = round(int(run(['brightnessctl', '-c', 'backlight', 'get'])) * 100 /
                                     int(run(['brightnessctl', '-c', 'backlight', 'max'])))
    except (OSError, ValueError, ZeroDivisionError, subprocess.SubprocessError):
        pass
    try:
        result['kbd_brightness'] = round(int(run(['brightnessctl', '-d', '*kbd*', 'get'])) * 100 /
                                         int(run(['brightnessctl', '-d', '*kbd*', 'max'])))
    except (OSError, ValueError, ZeroDivisionError, subprocess.SubprocessError):
        pass
    for destination in PPD_NAMES:
        bus = ['busctl', '--system', '--json=short', 'get-property', *destination]
        try:
            active = json.loads(run([*bus, 'ActiveProfile'], timeout=2))
            raw = json.loads(run([*bus, 'Profiles'], timeout=2))
            result.update(profile=active['data'], profiles=[item['Profile']['data'] for item in raw['data']])
            break
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            continue
    return result

def network_counters(device):
    stats = Path('/sys/class/net', device, 'statistics')
    def counter(name):
        try:
            return int((stats / name).read_text())
        except (OSError, ValueError):
            return None
    return {'received': counter('rx_bytes'), 'sent': counter('tx_bytes')}

def networkmanager_state():
    fields = ['GENERAL.DEVICE', 'GENERAL.TYPE', 'GENERAL.STATE', 'GENERAL.CONNECTION', 'GENERAL.CON-UUID',
              'IP4.ADDRESS', 'IP4.GATEWAY', 'IP4.DNS', 'IP6.ADDRESS', 'IP6.GATEWAY', 'IP6.DNS']
    details = run(['nmcli', '-t', '-f', ','.join(fields), 'device', 'show']).decode().splitlines()
    devices, values = {}, None
    for line in details:
        key, _, raw = line.partition(':')
        if not raw:
            continue
        value = split_nm(raw)[0]
        if key == 'GENERAL.DEVICE':
            values = devices.setdefault(value, {})
        elif values is not None:
            values.setdefault(key.split('[')[0], []).append(value)

    def first(values, key):
        return next(iter(values.get(key, [])), '')

    active = {device: values for device, values in devices.items()
              if first(values, 'GENERAL.TYPE') in {'ethernet', 'wifi'}
              and first(values, 'GENERAL.STATE').split(' ', 1)[0] == '100'}
    primary, gateway, family = None, None, 4
    ip = shutil.which('ip') or '/usr/sbin/ip'
    for version in (4, 6) if active else ():
        try:
            routes = json.loads(run([ip, '-j', f'-{version}', 'route', 'show', 'default'], timeout=2))
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        candidates = [route for route in routes
                      if route.get('dev') in active and 'linkdown' not in route.get('flags', [])]
        if candidates:
            route = min(candidates, key=lambda row: row.get('metric', 0))
            primary, gateway, family = route['dev'], route.get('gateway'), version
            break
    if primary is None and active:
        primary = min(active, key=lambda device: first(active[device], 'GENERAL.TYPE') != 'ethernet')

    links = []
    for device, values in active.items():
        prefix = f'IP{family if device == primary else 4}'
        links.append({'device': device, 'name': first(values, 'GENERAL.CONNECTION'),
                      'type': first(values, 'GENERAL.TYPE'), 'uuid': first(values, 'GENERAL.CON-UUID'),
                      'address': first(values, prefix + '.ADDRESS'),
                      'gateway': (gateway if device == primary else None) or first(values, prefix + '.GATEWAY'),
                      'dns': values.get('IP4.DNS', []) + values.get('IP6.DNS', []),
                      **network_counters(device)})
    links.sort(key=lambda link: link['device'] != primary)
    connectivity = run(['nmcli', '-t', '-f', 'CONNECTIVITY', 'general']).decode().strip()
    return {'manager': 'NetworkManager', 'editor': bool(shutil.which('nm-connection-editor')),
            'connectivity': connectivity, 'links': links}

def system_network_state():
    try:
        data = json.loads(run(['networkctl', '--json=short', '--no-pager', 'list'], timeout=2))
        managed = {link['Name']: link for link in data['Interfaces'] if link.get('NetworkFile')}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        managed = {}
    ip = shutil.which('ip') or '/usr/sbin/ip'
    routes = {}
    for family, flag in [('inet', '-4'), ('inet6', '-6')]:
        rows = json.loads(run([ip, '-j', flag, 'route', 'show', 'default'], timeout=2))
        for row in sorted(rows, key=lambda r: r.get('metric', 0)):
            if row.get('dev') and 'linkdown' not in row.get('flags', []):
                routes.setdefault((row['dev'], family), row.get('gateway', ''))
    links = []
    routed = set()
    for link in json.loads(run([ip, '-j', 'address', 'show', 'up'], timeout=2)):
        if {'LOOPBACK', 'NO-CARRIER'} & set(link['flags']):
            continue
        device = link['ifname']
        addresses = [a for a in link.get('addr_info', []) if a['scope'] in {'global', 'site'} and not a.get('tentative')]
        if not addresses:
            continue
        address = min(addresses, key=lambda a: ((device, a['family']) not in routes, a['family'] != 'inet'))
        route = (device, address['family'])
        if route in routes:
            routed.add(device)
        wireless = Path('/sys/class/net', device, 'phy80211').exists()
        kind = 'wifi' if wireless else 'ethernet' if link['link_type'] == 'ether' else 'other'
        links.append({'device': device, 'name': device, 'type': kind, 'uuid': '',
                      'address': f"{address['local']}/{address['prefixlen']}", 'gateway': routes.get(route, ''),
                      'dns': [server['AddressString'] for server in managed.get(device, {}).get('DNS', [])
                              if server.get('AddressString')], **network_counters(device)})
    links.sort(key=lambda link: link['device'] not in routed)
    networkd = links[0]['device'] in managed if links else bool(managed)
    return {'manager': 'systemd-networkd' if networkd else 'system',
            'connectivity': 'full' if routed else 'limited' if links else 'none', 'links': links}

def network_state():
    try:
        state = networkmanager_state()
    except (OSError, subprocess.SubprocessError):
        state = None
    if state is None:
        state = system_network_state()
    elif not state['links']:
        try:
            fallback = system_network_state()
            if fallback['connectivity'] == 'full':
                state = fallback
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            pass
    primary = next((link['device'] for link in state['links']), None)
    return {**state, 'primary': primary, 'timestamp': time.monotonic()}

def network_dns(provider, uuid):
    state = network_state()
    link = next((x for x in state['links'] if uuid and x['uuid'] == uuid), None)
    if not link:
        raise ValueError('Connection is no longer active')
    servers = {'dhcp': '', 'cloudflare': '1.1.1.1,1.0.0.1', 'google': '8.8.8.8,8.8.4.4'}.get(provider)
    if servers is None:
        raise ValueError('Unknown DNS provider')
    run(['nmcli', 'connection', 'modify', 'uuid', uuid,
         'ipv4.ignore-auto-dns', 'no' if provider == 'dhcp' else 'yes', 'ipv4.dns', servers,
         'ipv6.ignore-auto-dns', 'no' if provider == 'dhcp' else 'yes', 'ipv6.dns', ''])
    run(['nmcli', 'device', 'reapply', link['device']])

def controls():
    result = {'mode': read_json(runtime() / 'mode.json', {}).get('name', 'normal'), 'capture': capture_settings()}
    if os.environ.get('ONINIX_LAPTOP') == '1':
        result['laptop'] = laptop_state()
    for key, fn in [('dnd', lambda: 'do-not-disturb' in modes_module.modes()), ('nightlight', nightlight)]:
        try:
            result[key] = fn()
        except Exception:
            result[key] = None
    try:
        result['connections'] = saved_connections()
        result['vpns'] = nm_vpns(result['connections'])
    except Exception:
        result['connections'] = None
        result['vpns'] = None
    try:
        result['network'] = network_state()
    except Exception:
        result['network'] = None
    try:
        status = json.loads(run(['tailscale', 'status', '--json'], timeout=2))
        state = status.get('BackendState', 'Unknown')
        result['tailscale'] = {
            'state': state,
            'online': state == 'Running' and status.get('Self', {}).get('Online', False),
            'ips': status.get('TailscaleIPs') or [],
        }
    except Exception:
        result['tailscale'] = {'state': 'Unavailable', 'online': False, 'ips': []}
    try:
        run(['systemctl', '--user', 'is-active', '--quiet', 'oninix-keep-awake.service'])
        result['awake'] = True
    except subprocess.CalledProcessError:
        result['awake'] = False
    except Exception:
        result['awake'] = None
    return result

def saved_connections():
    fields = 'UUID,NAME,TYPE,ACTIVE,STATE,FILENAME'
    lines = run(['nmcli', '-t', '-f', fields, 'connection', 'show']).decode().splitlines()
    result = []
    for line in lines:
        row = split_nm(line)
        if len(row) != 6:
            continue
        uuid, name, kind, active, state, filename = row
        connection = dict(uuid=uuid, name=name, type=kind, active=active)
        if kind in ('vpn', 'wireguard'):
            connection['editable'] = Path(filename).parent == Path('/etc/NetworkManager/system-connections')
            connection['phase'] = state
        result.append(connection)
    return result

def nm_vpns(connections):
    profiles = []
    for c in connections:
        if (c.get('type') not in ('wireguard', 'vpn') or not c.get('editable') or not c.get('name')
                or c.get('active') not in ('yes', 'no')
                or not re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', c.get('uuid', ''), re.I)):
            continue
        state = {'activated': 'connected', 'activating': 'connecting', 'deactivating': 'disconnecting'}.get(
            c.get('phase'), 'connecting' if c['active'] == 'yes' else 'disconnected')
        profiles.append({'source': 'nm', 'id': 'nm-' + c['uuid'], 'uuid': c['uuid'], 'name': c['name'], 'type': c['type'],
                         'active': 'yes' if state == 'connected' else 'no', 'state': state,
                         'provider': 'WireGuard' if c['type'] == 'wireguard' else 'NetworkManager VPN'})
    return profiles

def set_nm_vpn(ident, action):
    if action not in ('up', 'down', 'ask'):
        raise ValueError('Invalid VPN action')
    try:
        profile = next((p for p in nm_vpns(saved_connections()) if p['id'] == ident), None)
        if profile is None:
            raise RuntimeError('VPN profile unavailable. Refresh Connections.')
        if profile['state'] == 'disconnecting' or profile['state'] == 'connecting' and action != 'down':
            raise RuntimeError('Wait for the current VPN operation.')
        if (profile['state'] != 'disconnected') == (action != 'down'):
            return
        if action == 'ask':
            subprocess.Popen(['oninix-app', 'kitty', '--hold', '--title', 'VPN sign-in', 'nmcli',
                              '--ask', 'connection', 'up', 'uuid', profile['uuid']], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return
        run(['nmcli', '--wait', '0', 'connection', action, 'uuid', profile['uuid']], timeout=8)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if isinstance(error, subprocess.CalledProcessError) and b'secret' in (error.stderr or b'').lower():
            raise RuntimeError('VPN credentials required. Use Sign in to connect with a prompt.') from None
        raise RuntimeError('VPN action failed. Check NetworkManager, credentials and permissions.') from None

def wifi_device():
    for fields in map(split_nm, run(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE', 'device']).decode().splitlines()):
        if len(fields) >= 3 and fields[1] == 'wifi' and fields[2] != 'unmanaged':
            return fields[0]
    return None

def wifi_auth(security):
    flags = security.upper().split()
    if not flags or flags == ['--']:
        return 'open'
    if all(flag in ('OWE', 'OWE-TM') for flag in flags):
        return 'owe'
    if all(flag in ('WPA', 'WPA1', 'WPA2', 'WPA3') for flag in flags):
        return 'password'
    return 'other'

def wifi():
    device = wifi_device()
    if not device:
        return {'device': None, 'enabled': False, 'networks': []}
    enabled = run(['nmcli', '-t', '-f', 'WIFI', 'radio']).decode().strip() == 'enabled'
    active_uuids = set()
    try:
        for fields in map(split_nm, run(['nmcli', '-t', '-f', 'UUID,TYPE,DEVICE', 'connection', 'show', '--active']).decode().splitlines()):
            if len(fields) >= 3 and fields[1] == '802-11-wireless' and fields[2] == device:
                active_uuids.add(fields[0])
    except subprocess.SubprocessError:
        pass
    known = {}
    for fields in map(split_nm, run(['nmcli', '-t', '-f', 'UUID,TYPE,AUTOCONNECT-PRIORITY', 'connection', 'show']).decode().splitlines()):
        if len(fields) >= 2 and fields[1] == '802-11-wireless':
            raw_ssid = run(['nmcli', '-g', '802-11-wireless.ssid', 'connection', 'show', 'uuid', fields[0]]).decode().rstrip('\r\n')
            try:
                prio = int(fields[2]) if len(fields) >= 3 and fields[2] else 0
            except ValueError:
                prio = 0
            key = split_nm(raw_ssid)[0] if raw_ssid else ''
            if key not in known or fields[0] in active_uuids:
                known[key] = (fields[0], prio)
    networks = {}
    if enabled:
        listing = run(['nmcli', '-t', '-f', 'IN-USE,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list',
                       'ifname', device, '--rescan', 'no']).decode().splitlines()
        for fields in map(split_nm, listing):
            if len(fields) < 4 or not fields[1]:
                continue
            saved = known.get(fields[1])
            row = {'ssid': fields[1], 'signal': int(fields[2] or 0), 'security': fields[3].strip(),
                   'auth': wifi_auth(fields[3]),
                   'active': fields[0] == '*', 'known': saved[0] if saved else None,
                   'priority': saved[1] if saved else None}
            best = networks.get(row['ssid'])
            if not best or row['active'] or (not best['active'] and row['signal'] > best['signal']):
                networks[row['ssid']] = row
    rows = sorted(networks.values(), key=lambda r: (not r['active'], r['known'] is None, -r['signal']))
    return {'device': device, 'enabled': enabled, 'networks': rows[:30]}

def wifi_priority(uuid, value):
    if not isinstance(value, int) or isinstance(value, bool) or not (-999 <= value <= 999):
        raise ValueError('Priority must be between -999 and 999')
    saved = {fields[0] for fields in map(split_nm, run(['nmcli', '-t', '-f', 'UUID,TYPE', 'connection', 'show']).decode().splitlines())
             if len(fields) >= 2 and fields[1] == '802-11-wireless'}
    if uuid not in saved:
        raise ValueError('Saved Wi-Fi network is unavailable')
    run(['nmcli', 'connection', 'modify', 'uuid', uuid, 'connection.autoconnect-priority', str(value)])

def wifi_forget(uuid):
    row = next((n for n in wifi()['networks'] if n['known'] == uuid and uuid), None)
    if not row:
        raise ValueError('Saved network is unavailable')
    if not delete_inactive_wifi(uuid, row['active']):
        raise ValueError('Disconnect this network before forgetting it')

def delete_inactive_wifi(uuid, active_in_scan=False):
    active = run(['nmcli', '-g', 'UUID', 'connection', 'show', '--active']).decode().splitlines()
    if active_in_scan or uuid in active:
        return False
    run(['nmcli', 'connection', 'delete', 'uuid', uuid])
    return True

class WifiAuthError(ValueError):
    def __init__(self, uuid):
        super().__init__('Could not authenticate. Check the Wi-Fi password.')
        self.uuid = uuid

def wifi_connect(ssid, password, expected_uuid=None, expected_auth=None):
    state = wifi()
    net = next((n for n in state['networks'] if n['ssid'] == ssid), None)
    if net is None:
        raise ValueError('Network not found; scan again')
    security = net['security']
    auth = wifi_auth(security)
    if expected_uuid is not None and (net['known'] or '') != expected_uuid:
        raise ValueError('Wi-Fi profile changed. Choose the network again.')
    if (expected_auth is not None and auth != expected_auth) or (password and auth != 'password'):
        raise ValueError('Wi-Fi security changed. Choose the network again.')
    if '\n' in password or '\r' in password:
        raise ValueError('Invalid Wi-Fi password')
    if net['active']:
        return
    if net['known'] and not password:
        try:
            if auth == 'owe':
                key = run(['nmcli', '-g', 'wifi-sec.key-mgmt', 'connection', 'show', 'uuid', net['known']])
                if key.strip() != b'owe':
                    raise ValueError('Saved profile is not Enhanced Open. Review Network settings.')
            run(['nmcli', 'connection', 'up', 'uuid', net['known']], timeout=60)
        except subprocess.SubprocessError as error:
            if auth == 'password' and re.search(rb'secrets|password|authentication', getattr(error, 'stderr', b'') or b'', re.I):
                raise WifiAuthError(net['known']) from None
            raise ValueError('Could not connect to ' + ssid)
        return
    if auth == 'open':
        run(['nmcli', 'device', 'wifi', 'connect', ssid, 'ifname', state['device']], timeout=60)
        return
    if auth == 'other':
        raise ValueError('Unsupported Wi-Fi security. Use Network settings.')
    if auth == 'password' and not password:
        raise ValueError('Password required')
    uuid, created = net['known'], False
    if not uuid:
        key = 'owe' if auth == 'owe' else 'sae' if 'WPA3' in security and 'WPA2' not in security else 'wpa-psk'
        uuid = str(uuid4())
        run(['nmcli', 'connection', 'add', 'type', 'wifi', 'ifname', state['device'], 'con-name', ssid,
                    'connection.uuid', uuid, 'ssid', ssid, 'wifi-sec.key-mgmt', key])
        created = True
    try:
        up = ['nmcli', 'connection', 'up', 'uuid', uuid]
        if auth == 'owe':
            run(up, timeout=60)
        else:
            with tempfile.NamedTemporaryFile(mode='w', dir=runtime()) as secret:
                secret.write(f'802-11-wireless-security.psk:{password}\n')
                secret.flush()
                run(up + ['passwd-file', secret.name], timeout=60)
    except subprocess.SubprocessError:
        if created:
            try:
                if not delete_inactive_wifi(uuid):
                    return
            except subprocess.SubprocessError:
                pass
        if auth == 'password':
            raise WifiAuthError(net['known'] or '') from None
        raise ValueError('Could not connect using Enhanced Open') from None
