from concurrent.futures import ThreadPoolExecutor
from .common import save
from .common import runtime
from .common import run
from .common import read_json
from .common import ENV
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import shutil
import time
import subprocess
import sys
import oninix_hypr
import oninix_shell as shell

STATE_HOME = Path(os.environ.get('XDG_STATE_HOME') or str(Path.home() / '.local/state'))
ONINIX_STATE = STATE_HOME / 'oninix'
LAPTOP = os.environ.get('ONINIX_LAPTOP') == '1'
TIMEZONE_SERVICE = 'automatic-timezoned.service'
USER_AUTOSTART = Path.home() / '.config/autostart'
INPUT_DEFAULTS = {
    'layouts': 'us,ru', 'repeat_rate': '25', 'repeat_delay': '600',
    'mouse_speed': '0', 'mouse_natural': 'no',
    'touchpad_speed': '-0.15', 'touchpad_accel': 'adaptive',
    'scroll': '0.85', 'natural': 'yes', 'tap': 'yes',
    'tap_drag': 'yes', 'disable_while_typing': 'yes', 'clickfinger': 'yes',
    'gesture_horizontal': 'workspace', 'gesture_up': 'expose', 'gesture_down': 'launchpad',
    'swipe_distance': '240', 'swipe_cancel': '0.25',
    'swipe_invert': 'yes', 'swipe_create_new': 'yes',
}
INPUT_VALUES = {
    'layouts': r'[a-z]{2,3}(,[a-z]{2,3}){0,3}', 'repeat_rate': r'[1-7]\d|80', 'repeat_delay': r'[1-9]\d{2}|1000',
    'mouse_speed': r'-?(0(\.\d{1,2})?|1(\.0{1,2})?)', 'mouse_natural': 'yes|no',
    'touchpad_speed': r'-?(0(\.\d{1,2})?|1(\.0{1,2})?)', 'touchpad_accel': 'adaptive|flat',
    'scroll': r'(0\.(\d[1-9]|[1-9]\d?)|1(\.\d{1,2})?|2(\.0{1,2})?)',
    'natural': 'yes|no', 'tap': 'yes|no',
    'tap_drag': 'yes|no', 'disable_while_typing': 'yes|no', 'clickfinger': 'yes|no',
    'gesture_horizontal': 'workspace|off',
    'gesture_up': 'expose|launchpad|launcher|off',
    'gesture_down': 'expose|launchpad|launcher|off',
    'swipe_distance': r'1[2-9]\d|[2-4]\d{2}|500',
    'swipe_cancel': r'0\.(1\d?|2\d?|3\d?|4\d?|50?)',
    'swipe_invert': 'yes|no', 'swipe_create_new': 'yes|no',
}
IDLE_DEFAULTS = (
    {'lock': 5, 'screen': 6, 'suspend': 0, 'battery_screen': 3, 'battery_suspend': 15}
    if LAPTOP else {'lock': 20, 'screen': 0, 'suspend': 0}
)
DEFAULT_APPS = [
    ('browser', 'Web browser', ['x-scheme-handler/http', 'x-scheme-handler/https', 'text/html']),
    ('mail', 'Email', ['x-scheme-handler/mailto']),
    ('files', 'Files', ['inode/directory']),
    ('pdf', 'PDF', ['application/pdf']),
    ('image', 'Images', ['image/png', 'image/jpeg', 'image/webp']),
    ('video', 'Video', ['video/mp4', 'video/x-matroska', 'video/webm']),
    ('audio', 'Music', ['audio/mpeg', 'audio/flac', 'audio/ogg']),
    ('text', 'Text', ['text/plain']),
]
SESSION_APPS = ['Quickshell panels', 'Clipboard history', 'Idle and lock (hypridle)']
WM_CLASS = re.compile(r'[A-Za-z0-9._ -]{1,64}')

def read_conf(name):
    try:
        lines = (ONINIX_STATE / f'{name}.conf').read_text().splitlines()
    except OSError:
        return {}
    return dict(line.split('=', 1) for line in lines if '=' in line)

def write_conf(name, values):
    path = ONINIX_STATE / f'{name}.conf'
    shell.atomic(path, ''.join(f'{k}={v}\n' for k, v in values.items()))

def desktop_entry(path):
    data, section = {}, None
    try:
        text = path.read_text(errors='replace')
    except OSError:
        return {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('['):
            section = line
        elif section == '[Desktop Entry]' and '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            data.setdefault(key.strip(), value.strip())
    return data

def applications():
    dirs = [Path.home() / '.local/share'] + [Path(d) for d in os.environ.get('XDG_DATA_DIRS', '').split(':') if d]
    bases = [d / 'applications' for d in dirs]
    sig = []
    user_apps = bases[0]
    for base in bases:
        try:
            st = base.stat()
            sig.append([str(base.resolve()), st.st_mtime_ns])
        except OSError:
            continue
    if user_apps.is_dir():
        for path in sorted(user_apps.rglob('*.desktop')):
            try:
                sig.append([str(path), path.stat().st_mtime_ns])
            except OSError:
                continue
    cache_path = None
    now_ts = time.time()
    if os.environ.get('XDG_RUNTIME_DIR'):
        cache_path = runtime() / 'apps-cache.json'
        cached = read_json(cache_path, None)
        if (isinstance(cached, dict) and cached.get('sig') == sig
                and now_ts - float(cached.get('at', 0)) < 60
                and isinstance(cached.get('apps'), dict)):
            return {k: {**v, 'path': Path(v['path'])} for k, v in cached['apps'].items()}
    apps = {}
    for base in bases:
        for path in sorted(base.rglob('*.desktop')) if base.is_dir() else []:
            app_id = str(path.relative_to(base))[:-8].replace('/', '-')
            if app_id in apps:
                continue
            entry = desktop_entry(path)
            apps[app_id] = {'path': path, 'name': entry.get('Name', app_id),
                            'mime': [m for m in entry.get('MimeType', '').split(';') if m],
                            'class': entry.get('StartupWMClass', ''),
                            'shown': entry.get('Type') == 'Application' and entry.get('NoDisplay') != 'true'
                            and entry.get('Hidden') != 'true'}
    if cache_path is not None:
        try:
            serial = {k: {**v, 'path': str(v['path'])} for k, v in apps.items()}
            save(cache_path, {'at': now_ts, 'sig': sig, 'apps': serial})
        except OSError:
            pass
    return apps

def applies_here(entry):
    desktops = {'Hyprland'}
    only = {d for d in entry.get('OnlyShowIn', '').split(';') if d}
    never = {d for d in entry.get('NotShowIn', '').split(';') if d}
    return (not only or only & desktops) and not never & desktops

def autostart_dirs():
    dirs = [Path(d) / 'autostart' for d in os.environ.get('XDG_CONFIG_DIRS', '/etc/xdg').split(':') if d]
    return [d for d in dirs if d.is_dir()]

def system_autostart(name):
    return next((d / f'{name}.desktop' for d in autostart_dirs() if (d / f'{name}.desktop').exists()), None)

def autostart_entries():
    names = {p.stem for d in autostart_dirs() + [USER_AUTOSTART] if d.is_dir() for p in d.glob('*.desktop')}
    rows = []
    for name in sorted(names):
        system, user = system_autostart(name), USER_AUTOSTART / f'{name}.desktop'
        entry = desktop_entry(user if user.exists() else system)
        base = desktop_entry(system) if system else entry
        rows.append({'id': name, 'name': base.get('Name', name),
                     'enabled': entry.get('Hidden') != 'true' and entry.get('X-GNOME-Autostart-enabled') != 'false',
                     'system': system is not None, 'applies': bool(applies_here(base))})
    return rows

def set_desktop_hidden(path, hidden):
    lines = [l for l in path.read_text().splitlines()
             if not l.startswith(('Hidden=', 'X-GNOME-Autostart-enabled='))]
    if hidden:
        at = lines.index('[Desktop Entry]') + 1 if '[Desktop Entry]' in lines else 0
        lines.insert(at, 'Hidden=true')
    path.write_text('\n'.join(lines) + '\n')

def autostart_set(name, on):
    system, user = system_autostart(name), USER_AUTOSTART / f'{name}.desktop'
    if not system and not user.exists():
        raise ValueError('Autostart entry is unavailable')
    USER_AUTOSTART.mkdir(parents=True, exist_ok=True)
    if on and user.exists() and desktop_entry(user).get('X-OniNix-Override') == 'true':
        user.unlink()
    elif user.exists():
        set_desktop_hidden(user, not on)
    elif not on:
        user.write_text('[Desktop Entry]\nType=Application\nName=' + desktop_entry(system).get('Name', name)
                        + '\nHidden=true\nX-OniNix-Override=true\n')

def battery_health():
    for bat in Path('/sys/class/power_supply').glob('BAT*'):
        try:
            if (bat / 'scope').exists() and (bat / 'scope').read_text().strip() == 'Device':
                continue
        except OSError:
            continue
        def read(name):
            try:
                return int((bat / name).read_text())
            except (OSError, ValueError):
                return None
        full = read('energy_full') or read('charge_full')
        design = read('energy_full_design') or read('charge_full_design')
        return {'cycles': read('cycle_count'), 'health': round(full * 100 / design) if full and design else None,
                'limit': read('charge_control_end_threshold')}
    return None

def battery_policy():
    if not LAPTOP:
        return None
    import oninix_power as sp
    paths = sp.Paths(state=STATE_HOME)
    return {**sp.policy_prefs(paths), 'sleep': sp.sleep_report(paths)['summary']}

def printers():
    if not shutil.which('lpstat'):
        return None
    queues = [line.strip() for line in run(['lpstat', '-e']).decode().splitlines() if line.strip()]
    default = run(['lpstat', '-d']).decode()
    jobs = [line for line in run(['lpstat', '-o']).decode().splitlines() if line.strip()]
    return {'queues': queues, 'default': default.split(':', 1)[1].strip() if ':' in default else '', 'jobs': len(jobs)}

def timezone_mode():
    properties = run(['systemctl', 'show', '-p', 'LoadState', '-p', 'ActiveState', TIMEZONE_SERVICE])
    unit = dict(line.split('=', 1) for line in properties.decode().splitlines())
    available = unit.get('LoadState') == 'loaded'
    active = available and unit.get('ActiveState') in {'active', 'activating'}
    if os.environ.get('ONINIX_LAYER') == '1' or platform.freedesktop_os_release().get('ID') != 'nixos':
        return 'host', available, active
    if available:
        return 'automatic', False, active
    flake = Path(os.environ.get('ONINIX_FLAKE', '/etc/nixos'))
    installed = all((flake / name).is_file() for name in ('flake.nix', 'flake.lock', 'settings.nix'))
    return 'nixos' if installed else 'readonly', False, False

def timezone():
    zone = run(['timedatectl', 'show', '-p', 'Timezone', '--value']).decode().strip()
    zones = run(['timedatectl', 'list-timezones']).decode().split()
    mode, service, auto = timezone_mode()
    return {'zone': zone, 'zones': zones, 'mode': mode, 'auto': auto, 'service': service}

def timezone_terminal(command):
    terminal = shutil.which('kitty')
    if not terminal:
        raise RuntimeError('Open a terminal to apply the time zone change with administrator privileges')
    status = subprocess.run(['systemctl', '--user', 'is-active', '--quiet', 'oninix-timezone.scope'], env=ENV)
    if status.returncode == 0:
        raise RuntimeError('Close the open time zone terminal before applying another change')
    subprocess.Popen(['systemd-run', '--user', '--scope', '--quiet', '--collect', '--unit=oninix-timezone',
                      '--', terminal, '--hold', '--title', 'Time zone', *command],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, env=ENV)

def timezone_host(command, privileged):
    try:
        run(command, timeout=30)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors='replace').strip()
        if any(text in detail.lower() for text in ('access denied', 'authentication required', 'permission denied')):
            timezone_terminal(['sudo', *privileged])
        else:
            raise RuntimeError(detail or 'The system could not change the time zone') from None

def timezone_set(zone):
    if zone not in run(['timedatectl', 'list-timezones']).decode().split():
        raise ValueError('Unknown time zone')
    mode, _, auto = timezone_mode()
    if mode == 'nixos':
        timezone_terminal(['oninix-spirit', 'set-timezone', zone])
    elif mode == 'host':
        if auto:
            raise RuntimeError('Turn off automatic time zone before choosing a time zone')
        timezone_host(['timedatectl', '--no-ask-password', 'set-timezone', zone],
                      ['timedatectl', 'set-timezone', zone])
    elif mode == 'automatic':
        raise RuntimeError('Automatic time zone is managed by your NixOS configuration')
    else:
        raise RuntimeError('Set the time zone in the installer or in your NixOS configuration')

def timezone_auto(enabled):
    _, service, active = timezone_mode()
    if not service:
        raise RuntimeError('Automatic time zone is unavailable here')
    if active != enabled:
        action = 'start' if enabled else 'stop'
        timezone_host(['systemctl', '--no-ask-password', action, TIMEZONE_SERVICE],
                      ['systemctl', action, TIMEZONE_SERVICE])

def nightlight_settings():
    theme = STATE_HOME / 'theme'
    data = read_json(theme / 'nightlight.json', {})
    if not isinstance(data, dict):
        data = {}
    try:
        raw = (theme / 'nightlight-override').read_text().strip()
    except (OSError, UnicodeError):
        raw = ''
    override = int(raw) if re.fullmatch(r'[0-9]{4}', raw) and 2500 <= int(raw) <= 6000 else None
    return {'on': (theme / 'nightlight').exists(), 'kelvin': data.get('kelvin', 4000),
            'from': data.get('from', ''), 'to': data.get('to', ''), 'override': override}

def system_info():
    profiles = Path('/nix/var/nix/profiles')
    current = int(re.search(r'(\d+)', os.readlink(profiles / 'system')).group(1))
    generations = sorted(int(m.group(1)) for p in profiles.glob('system-*-link')
                         if (m := re.match(r'system-(\d+)-link$', p.name)))
    built = (profiles / f'system-{current}-link').lstat().st_mtime
    disks, seen = [], set()
    for line in run(['df', '-B1', '--output=target,size,used', '/', '/home', '/nix']).decode().splitlines()[1:]:
        target, size, used = line.split()
        if (size, used) not in seen:
            seen.add((size, used))
            disks.append({'mount': target, 'size': int(size), 'used': int(used)})
    return {'version': run(['nixos-version']).decode().strip(), 'generation': current,
            'generations': len(generations), 'built': int(built), 'disks': disks}

def default_apps(apps):
    def query(item):
        key, label, mimes = item
        current = run(['xdg-mime', 'query', 'default', mimes[0]]).decode().strip().removesuffix('.desktop')
        choices = sorted(({'id': i, 'name': a['name']} for i, a in apps.items() if a['shown'] and mimes[0] in a['mime']),
                         key=lambda c: c['name'].lower())
        return {'key': key, 'label': label, 'current': current, 'choices': choices}
    with ThreadPoolExecutor(max_workers=len(DEFAULT_APPS)) as pool:
        return list(pool.map(query, DEFAULT_APPS))

def workspace_rules():
    rules = [{'class': k, 'workspace': int(v)} for k, v in read_conf('workspaces').items()
             if WM_CLASS.fullmatch(k) and v.isdigit()]
    try:
        clients = json.loads(run(['hyprctl', 'clients', '-j']))
        running = sorted({c['class'] for c in clients if c.get('class') and WM_CLASS.fullmatch(c['class'])})
    except (subprocess.SubprocessError, ValueError):
        running = []
    return {'rules': rules, 'running': running, 'fixed': []}

CAPTURE_DEFAULTS = {'mode': 'region', 'audio': 'yes', 'mic': 'no', 'pointer': 'no', 'backdrop': 'no',
                    'key': 'SUPER+SHIFT+S', 'key_save': 'CTRL+SUPER+SHIFT+S'}
KEY_COMBO = r'((SUPER|CTRL|ALT|SHIFT)\+){1,4}([A-Z0-9]|F([1-9]|1[0-2])|Print|space)'
CAPTURE_VALUES = {'mode': 'region|screen|video', 'audio': 'yes|no', 'mic': 'yes|no', 'pointer': 'yes|no', 'backdrop': 'yes|no',
                  'key': KEY_COMBO, 'key_save': KEY_COMBO}
MOD_BITS = {'SHIFT': 1, 'CTRL': 4, 'ALT': 8, 'SUPER': 64}

def capture_settings():
    return {**CAPTURE_DEFAULTS, **{k: v for k, v in read_conf('capture').items()
                                   if k in CAPTURE_VALUES and re.fullmatch(CAPTURE_VALUES[k], v)}}

def bind_owner(combo):
    *mods, key = combo.split('+')
    mask = sum(MOD_BITS[m] for m in set(mods))
    for bind in json.loads(run(['hyprctl', 'binds', '-j'])):
        if bind.get('modmask') == mask and bind.get('key', '').lower() == key.lower() and not bind.get('release'):
            return bind.get('description') or bind.get('dispatcher') or 'another shortcut'
    return None

def capture_set(key, value):
    if key not in CAPTURE_VALUES or not re.fullmatch(CAPTURE_VALUES[key], value):
        raise ValueError('Invalid capture setting')
    current = capture_settings()
    if key in {'key', 'key_save'}:
        other = current['key_save' if key == 'key' else 'key']
        owner = bind_owner(value)
        if value == other or owner and not owner.startswith('capture'):
            raise ValueError('Already used by: ' + (owner or 'the other capture key'))
    write_conf('capture', {**current, key: value})
    if key in {'key', 'key_save'}:
        run(['hyprctl', 'reload'])

def _workspace_key(ws):
    if not isinstance(ws, dict):
        return None
    ws_id = ws.get('id')
    if isinstance(ws_id, int) and not isinstance(ws_id, bool) and ws_id != 0:
        return ('id', ws_id)
    addr = ws.get('address')
    if isinstance(addr, str) and addr:
        return ('address', addr)
    name = ws.get('name')
    if isinstance(name, str) and name:
        return ('name', name)
    return None

def idle_inhibitors_status():
    items, seen, failed = [], set(), []
    try:
        raw = json.loads(run(['systemd-inhibit', '--list', '--json=short'], timeout=4))
        if not isinstance(raw, list):
            raise ValueError('Invalid inhibitor list')
        for row in raw:
            if not isinstance(row, dict):
                continue
            what = str(row.get('what') or '')
            parts = set(what.split(':'))
            mode = str(row.get('mode') or '')
            if not (('idle' in parts) or (mode.startswith('block') and 'sleep' in parts)):
                continue
            relevant = ':'.join(p for p in ('sleep', 'idle') if p in parts) or 'idle'
            who = str(row.get('who') or row.get('comm') or 'Unknown')[:80]
            why = str(row.get('why') or '')[:160]
            key = ('systemd', who, why, relevant, mode)
            if key in seen:
                continue
            seen.add(key)
            items.append({'who': who, 'why': why, 'what': relevant, 'mode': mode, 'source': 'systemd'})
    except (subprocess.SubprocessError, ValueError, OSError):
        failed.append('systemd-inhibit')
    try:
        monitors = json.loads(run(oninix_hypr.argv('monitors', '-j'), timeout=4))
        clients = json.loads(run(oninix_hypr.argv('clients', '-j'), timeout=4))
        if not isinstance(clients, list) or not isinstance(monitors, list):
            raise ValueError('Invalid monitor or client list')
        visible = set()
        for mon in monitors:
            if not isinstance(mon, dict) or mon.get('disabled'):
                continue
            for field in ('activeWorkspace', 'specialWorkspace'):
                key = _workspace_key(mon.get(field))
                if key is not None:
                    visible.add(key)


        for client in clients:
            if not isinstance(client, dict):
                continue
            if not client.get('mapped', True) or client.get('hidden', False):
                continue
            fs = client.get('fullscreen')
            fullscreen = fs is True or (isinstance(fs, int) and fs & 2)
            if not (fullscreen or client.get('inhibitingIdle')):
                continue
            key = _workspace_key(client.get('workspace'))
            if key is None or key not in visible:
                continue
            who = str(client.get('class') or client.get('title') or 'Window')[:80]
            title = str(client.get('title') or '')[:120]
            why = title if title and title != who else 'Window inhibits idle'
            key = ('hyprland', who, why, 'idle', 'block')
            if key in seen:
                continue
            seen.add(key)
            items.append({'who': who, 'why': why, 'what': 'idle', 'mode': 'block', 'source': 'hyprland'})
    except (subprocess.SubprocessError, ValueError, OSError):
        failed.append('Hyprland')
    items.sort(key=lambda r: (0 if r['mode'] == 'block' else 1, r['who'].lower(), r['why'].lower()))
    return items[:20], failed

def idle_inhibitors():
    return idle_inhibitors_status()[0]

def settings():
    apps = applications()
    result = {'laptop': LAPTOP}
    sections = {
        'input': lambda: {**INPUT_DEFAULTS, **{k: v for k, v in read_conf('input').items()
                                               if k in INPUT_VALUES and re.fullmatch(INPUT_VALUES[k], v)}},
        'touchpad': lambda: any('touchpad' in m['name'].lower() or 'trackpad' in m['name'].lower()
                                for m in json.loads(run(oninix_hypr.argv('devices', '-j')))['mice']),
        'idle': lambda: {**IDLE_DEFAULTS, **{k: int(v) for k, v in read_conf('idle').items()
                                             if k in IDLE_DEFAULTS and v.isdigit()}},
        'battery': battery_health,
        'batteryPolicy': battery_policy,
        'printers': printers,
        'scanners': scanners,
        'timezone': timezone,
        'nightlight': nightlight_settings,
        'system': system_info,
        'defaults': lambda: default_apps(apps),
        'autostart': autostart_entries,
        'sessionApps': lambda: SESSION_APPS,
        'apps': lambda: sorted(({'id': i, 'name': a['name']} for i, a in apps.items() if a['shown']),
                               key=lambda a: a['name'].lower()),
        'workspaces': workspace_rules,
        'capture': capture_settings,
    }
    for key, fn in sections.items():
        try:
            result[key] = fn()
        except Exception:
            result[key] = None
    result['inhibitors'], result['inhibitorsFailed'] = idle_inhibitors_status()
    return result

def scanners():
    if not shutil.which('scanimage'):
        return None
    cache, pending = runtime() / 'scanners.json', runtime() / 'scanners.pending'
    data = read_json(cache, None)
    stale = data is None or time.time() - data.get('at', 0) > 300
    busy = pending.exists() and time.time() - pending.stat().st_mtime < 60
    if stale and not busy:
        pending.touch()
        subprocess.Popen([sys.argv[0], 'scanners-refresh'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, env=ENV)
        busy = True
    return {'devices': data['devices'] if data else [], 'searching': busy}

def scanners_refresh():
    try:
        out = run(['scanimage', '-L'], timeout=40).decode(errors='replace')
        devices = [{'id': d, 'name': n} for d, n in re.findall(r"device `([^']+)' is an? (.+)", out)
                   if not d.startswith('v4l:')]
        save(runtime() / 'scanners.json', {'at': time.time(), 'devices': devices})
    finally:
        (runtime() / 'scanners.pending').unlink(missing_ok=True)

def restart_idle():
    unit = 'oninix-idle.service' if os.environ.get('ONINIX_LAYER') == '1' else 'hypridle.service'
    run(['systemctl', '--user', 'restart', unit])

def input_eval_expression(key, value, merged):
    input_paths = {
        'layouts': 'kb_layout', 'repeat_rate': 'repeat_rate', 'repeat_delay': 'repeat_delay',
        'mouse_speed': 'sensitivity', 'mouse_natural': 'natural_scroll',
        'scroll': 'touchpad.scroll_factor', 'natural': 'touchpad.natural_scroll',
        'tap': 'touchpad.tap_to_click', 'tap_drag': 'touchpad.tap_and_drag',
        'disable_while_typing': 'touchpad.disable_while_typing',
        'clickfinger': 'touchpad.clickfinger_behavior',
    }
    gesture_paths = {
        'swipe_distance': 'workspace_swipe_distance',
        'swipe_cancel': 'workspace_swipe_cancel_ratio',
        'swipe_invert': 'workspace_swipe_invert',
        'swipe_create_new': 'workspace_swipe_create_new',
    }
    if key in input_paths:
        val = json.dumps(value) if key == 'layouts' else ('true' if value == 'yes' else 'false') if key in {
            'mouse_natural', 'natural', 'tap', 'tap_drag', 'disable_while_typing', 'clickfinger'
        } else str(round(float(value))) if key in {'repeat_rate', 'repeat_delay'} else str(float(value))
        parts = input_paths[key].split('.')
        body = parts[-1] + ' = ' + val
        if len(parts) == 2:
            body = parts[0] + ' = {' + body + '}'
        return 'hl.config({ input = {' + body + '} })'
    if key in gesture_paths:
        val = ('true' if value == 'yes' else 'false') if key in {'swipe_invert', 'swipe_create_new'} else (
            str(round(float(value))) if key == 'swipe_distance' else str(float(value))
        )
        return 'hl.config({ gestures = {' + gesture_paths[key] + ' = ' + val + '} })'
    if key in {'touchpad_speed', 'touchpad_accel'}:
        speed = float(merged.get('touchpad_speed', INPUT_DEFAULTS['touchpad_speed']))
        accel = merged.get('touchpad_accel', INPUT_DEFAULTS['touchpad_accel'])
        return (
            f'if _G.oninix_apply_touchpad then _G.oninix_apply_touchpad({speed}, {json.dumps(accel)}) '
            'else for _, d in ipairs(hl.get_devices()) do '
            'local n = (d.name or ""):lower(); '
            'if d.type == "pointer" and (n:find("touchpad", 1, true) or n:find("trackpad", 1, true)) then '
            f'hl.device({{ name = d.name, sensitivity = {speed}, accel_profile = {json.dumps(accel)} }}) '
            'end end end'
        )
    if key == 'gesture_horizontal':
        fallback = (
            'pcall(hl.gesture, { fingers = 3, direction = "horizontal", action = "unset" }); '
            + ('hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })' if value == 'workspace' else '')
        )
        return (
            f'if _G.oninix_apply_gesture then _G.oninix_apply_gesture("horizontal", {json.dumps(value)}) '
            f'else {fallback} end'
        )
    if key in {'gesture_up', 'gesture_down'}:
        direction = 'up' if key == 'gesture_up' else 'down'
        if value == 'off':
            return (
                f'if _G.oninix_apply_gesture then _G.oninix_apply_gesture({json.dumps(direction)}, "off") '
                f'else pcall(hl.gesture, {{ fingers = 3, direction = {json.dumps(direction)}, action = "unset" }}) end'
            )
        lua_cmd = (
            '"oninix-shell ipc call expose gestureUp"'
            if value == 'expose' else
            '"oninix-shell ipc call expose gestureDown"'
            if value == 'launchpad' else
            '"oninix-launcher"'
        )
        return (
            f'if _G.oninix_apply_gesture then _G.oninix_apply_gesture({json.dumps(direction)}, {json.dumps(value)}) '
            f'else pcall(hl.gesture, {{ fingers = 3, direction = {json.dumps(direction)}, action = "unset" }}); '
            f'hl.gesture({{ fingers = 3, direction = {json.dumps(direction)}, '
            f'action = function() hl.exec_cmd({lua_cmd}) end }}) end'
        )
    raise ValueError('Unsupported input key')

def set_input(key, value):
    ONINIX_STATE.mkdir(parents=True, exist_ok=True)
    with (ONINIX_STATE / 'input.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = read_conf('input')
        previous = old.get(key, INPUT_DEFAULTS[key])
        if previous == value:
            return
        updated = {**old, key: value}
        merged_new = {**INPUT_DEFAULTS, **updated}
        merged_old = {**INPUT_DEFAULTS, **old, key: previous}
        result = run(oninix_hypr.argv('eval', input_eval_expression(key, value, merged_new))).decode().strip()
        if result != 'ok':
            raise RuntimeError('Hyprland could not apply the input setting')
        try:
            write_conf('input', updated)
        except Exception:
            run(oninix_hypr.argv('eval', input_eval_expression(key, previous, merged_old)))
            raise

def settings_action(command, args):
    if command == 'input-set' and len(args) == 2 and args[0] in INPUT_VALUES:
        if not re.fullmatch(INPUT_VALUES[args[0]], args[1]):
            raise ValueError('Invalid value')
        set_input(*args)
    elif command == 'idle-set' and len(args) == 2 and args[0] in IDLE_DEFAULTS and args[1].isdigit() and int(args[1]) <= 720:
        write_conf('idle', {**IDLE_DEFAULTS, **read_conf('idle'), args[0]: str(int(args[1]))})
        restart_idle()
    elif command == 'nightlight-set' and len(args) == 3:
        kelvin, start, end = args
        hm = re.compile(r'([01]\d|2[0-3]):[0-5]\d')
        if not (kelvin.isdigit() and 2500 <= int(kelvin) <= 6000) or (start or end) and not (hm.fullmatch(start) and hm.fullmatch(end)):
            raise ValueError('Invalid night light settings')
        theme = STATE_HOME / 'theme'
        theme.mkdir(parents=True, exist_ok=True)
        save(theme / 'nightlight.json', {'kelvin': int(kelvin), 'from': start, 'to': end})
        run(['oninix-theme-schedule'], timeout=20)
    elif command == 'tz-auto' and len(args) == 1 and args[0] in {'on', 'off'}:
        timezone_auto(args[0] == 'on')
    elif command == 'tz-set' and len(args) == 1:
        timezone_set(args[0])
    elif command == 'printer-default' and len(args) == 1:
        if args[0] not in (printers() or {}).get('queues', []):
            raise ValueError('Printer is unavailable')
        run(['lpoptions', '-d', args[0]])
    elif command == 'print-cancel' and not args:
        run(['cancel', '-a'])
    elif command == 'default-app' and len(args) == 2:
        category = next((c for c in DEFAULT_APPS if c[0] == args[0]), None)
        app = applications().get(args[1])
        if not category or not app or category[2][0] not in app['mime']:
            raise ValueError('Application cannot open these files')
        run(['xdg-mime', 'default', args[1] + '.desktop'] + [m for m in category[2] if m in app['mime']])
    elif command == 'autostart-set' and len(args) == 2 and args[1] in {'on', 'off'} and re.fullmatch(r'[\w.@+-]+', args[0]):
        autostart_set(args[0], args[1] == 'on')
    elif command == 'autostart-add' and len(args) == 1:
        app = applications().get(args[0])
        if not app or not app['shown']:
            raise ValueError('Application is unavailable')
        USER_AUTOSTART.mkdir(parents=True, exist_ok=True)
        target = USER_AUTOSTART / Path(app['path']).name
        if not target.exists():
            target.write_text(Path(app['path']).read_text())
    elif command == 'autostart-remove' and len(args) == 1 and re.fullmatch(r'[\w.@+-]+', args[0]):
        if system_autostart(args[0]):
            raise ValueError('System entries can only be switched off')
        (USER_AUTOSTART / f'{args[0]}.desktop').unlink(missing_ok=True)
    elif command == 'capture-set' and len(args) == 2:
        capture_set(*args)
    elif command == 'workspace-set' and len(args) == 2 and WM_CLASS.fullmatch(args[0]) and args[1].isdigit() and int(args[1]) <= 10:
        rules = {k: v for k, v in read_conf('workspaces').items() if k != args[0]}
        if int(args[1]) > 0:
            rules[args[0]] = str(int(args[1]))
        write_conf('workspaces', rules)
        run(['hyprctl', 'reload'])
    else:
        return False
    return True
