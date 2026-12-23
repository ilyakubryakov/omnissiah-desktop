from contextlib import contextmanager
from copy import deepcopy
import fcntl
import json
import math
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

from oninix_files import atomic_write as atomic, write_json

import oninix_hypr

GROUPS = ('launchers', 'workspaces', 'status', 'media', 'window', 'metrics')
TILES = ('network', 'bluetooth', 'dnd', 'awake', 'nightlight', 'microphone', 'output',
         )
RETIRED_TILES = ('mode:work', 'mode:call', 'mode:game', 'mode:music', 'mode:normal')
PAGES = ('quick', 'audio', 'network', 'displays', 'devices', 'power', 'session', 'system',
         'clipboard', 'calendars', 'overview', 'themes', 'panels', 'apps', 'modes', 'login', 'agents',
         'notifications', 'widgetLibrary')
LAYOUT = {'top': list(GROUPS[:3]), 'bottom': list(GROUPS[3:]), 'hidden': []}
ITEMS = {'launchers': ['applications', 'notebook'],
         'status': ['tray', 'recording', 'awake', 'displays', 'capture', 'network', 'battery',
                    'microphone', 'volume', 'notifications', 'clock', 'controls']}
APP_ITEM = re.compile(r'app:[\w.+-]{1,200}')
EXTRA_CARDS = ('continue', 'attention', 'playing', 'devices', 'network', 'focus', 'deliveries', 'note', 'guitar')
CARD_MODES = ('normal', 'work', 'music', 'call', 'game')
DESKTOP_CARDS = {'today': True, 'office': False, 'visualizer': False, 'health': False,
                 **dict.fromkeys(EXTRA_CARDS, False)}
CARD_GEOMETRY = ('x', 'y', 'width', 'height')
LAUNCHPAD = {'width': 600, 'height': 600}
LAUNCHPAD_RANGE = (300, 950)
POPUP_PLACEMENTS = ('top-left', 'top-center', 'top-right', 'bottom-left', 'bottom-right')
POPUP_ORDERS = ('edge', 'top')
POPUP_SCREEN = re.compile(r'[\w.:-]{1,64}', re.ASCII)
NOTIFICATION_POPUPS = {'placement': 'top-right', 'screen': 'main', 'order': 'edge'}
AI_CHIP_PROVIDERS = ('codex', 'claude', 'google')
AI_CHIP_WINDOWS = ('max', 'short', 'long')
AI_CHIP = {'pinned': [], 'window': 'max'}
HUB_PIN_IDS = ('resources', 'weather', 'care', 'updates', 'draw', 'ai', 'tray', 'capture', 'power')
WIDGET_STYLES = ('omarchy', 'classic', 'plasma', 'lagoon')
WIDGET_IDS = ('tray', 'network', 'battery', 'draw', 'displays', 'recording', 'awake', 'capture',
              'microphone', 'notifications', 'volume', 'notebook', 'controls', 'care', 'updates', 'ai',
              'resources', 'weather', 'power')
PROTECTED_WIDGETS = ('recording', 'microphone', 'controls')
WIDGET_GROUPS = ('g1', 'g2', 'g3', 'g4')
WIDGET_ICONS = ('layers', 'devices', 'sound', 'system', 'tools', 'cloud', 'star', 'heart')
CUSTOM_WIDGET = re.compile(r'w_[a-f0-9]{12}')
CUSTOM_WIDGET_LIMIT = 24
WIDGET_SYMBOLS = ('auto', *WIDGET_ICONS, 'thermometer', 'battery', 'cpu', 'memory', 'disk', 'network', 'shield', 'power',
                  'gear-heart', 'gear-bolt', 'gear-shield', 'skull')
WIDGET_LIMITS = {'temperature': 130, 'gpuTemp': 130, 'cpu': 100, 'memory': 100, 'disk': 100, 'gpu': 100,
                 'battery': 99, 'draw': 300, 'health': 1, 'updates': 1}
NATIVE_SOURCES = {'resources': 'temperature', 'battery': 'battery', 'care': 'health', 'updates': 'updates', 'draw': 'draw'}
DEFAULT = {'version': 1, 'favorites': list(TILES[:6]),
           'layouts': {'primary': deepcopy(LAYOUT), 'secondary': deepcopy(LAYOUT)},
           'items': deepcopy(ITEMS),
           'desktopCards': DESKTOP_CARDS.copy(), 'desktopCardSets': {},
           'desktopCardLayouts': {key: {'locked': True} for key in DESKTOP_CARDS},
           'launchpad': LAUNCHPAD.copy(),
           'clock': {'format': 0, 'sunday': False},
           'tray': {},
           'notificationPopups': NOTIFICATION_POPUPS.copy(),
           'aiChip': AI_CHIP.copy(),
           'hubPins': [],
           'hubFollowAi': True,
           'widgetLibrary': {},
           'ui': {'last': 'quick', 'scroll': {}}}
LOOK_FILES = ('name', 'shell.json', 'panels.json', 'desktop.conf', 'icons.conf', 'launchers.json', 'schedule.conf')

def state():
    return Path(os.environ.get('XDG_STATE_HOME') or str(Path.home() / '.local/state'))

def read(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return deepcopy(default)

def write(path, value):
    write_json(path, value, ensure_ascii=False, indent=2, newline=True)

@contextmanager
def change_lock():
    folder = state() / 'oninix'
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / 'shell.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield

def validate_layout(value):
    if not isinstance(value, dict) or set(value) != {'top', 'bottom', 'hidden'}:
        raise ValueError('A panel layout needs top, bottom and hidden groups')
    if not all(isinstance(items, list) and all(isinstance(i, str) for i in items) for items in value.values()):
        raise ValueError('Invalid panel groups')
    items = value['top'] + value['bottom'] + value['hidden']
    if sorted(items) != sorted(GROUPS) or 'status' in value['hidden']:
        raise ValueError('Keep every group once and keep the Control Station group visible')
    return value

def validate_items(value):
    if not isinstance(value, dict) or set(value) != set(ITEMS):
        raise ValueError('Panel icons need the launchers and status groups')
    if not all(isinstance(items, list) and all(isinstance(i, str) for i in items) for items in value.values()):
        raise ValueError('Invalid panel icons')
    tokens = value['launchers'] + value['status']
    applets = [t for t in tokens if not APP_ITEM.fullmatch(t)]
    if len(tokens) > 120 or len(set(tokens)) != len(tokens) or sorted(applets) != sorted(ITEMS['launchers'] + ITEMS['status']):
        raise ValueError('Keep every panel icon once')
    if 'controls' not in value['status']:
        raise ValueError('Keep Control Station in the status group')
    return value

def validate_card_geometry(value):
    if not isinstance(value, dict) or set(value) != set(CARD_GEOMETRY):
        raise ValueError('Invalid desktop card geometry')
    if (any(type(number) is not int or not 0 <= number <= 32768 for number in value.values())
            or not value['width'] or not value['height']):
        raise ValueError('Invalid desktop card geometry')
    return value

def validate_launchpad(value):
    low, high = LAUNCHPAD_RANGE
    if (not isinstance(value, dict) or set(value) != set(LAUNCHPAD)
            or any(type(number) is not int or not low <= number <= high for number in value.values())):
        raise ValueError('Invalid Launchpad size')
    return value

def clock_patch(value):
    if (not isinstance(value, dict) or not value or set(value) - {'format', 'sunday'}
            or ('format' in value and (type(value['format']) is not int or value['format'] not in range(4)))
            or ('sunday' in value and type(value['sunday']) is not bool)):
        raise ValueError('Invalid clock preference')
    return value

def valid_tray_id(key):
    return (isinstance(key, str) and 0 < len(key) <= 160 and key.isprintable() and key != '__proto__'
            and not re.fullmatch(r'(?:chrome_status_icon|electron)[_-]?[0-9]*', key, re.I))

def notification_popup_patch(value):
    if not isinstance(value, dict) or not value or set(value) - set(NOTIFICATION_POPUPS):
        raise ValueError('Invalid notification popup setting')
    if 'placement' in value and value['placement'] not in POPUP_PLACEMENTS:
        raise ValueError('Invalid notification popup placement')
    if 'order' in value and value['order'] not in POPUP_ORDERS:
        raise ValueError('Invalid notification popup order')
    if 'screen' in value and (not isinstance(value['screen'], str) or not POPUP_SCREEN.fullmatch(value['screen'])):
        raise ValueError('Invalid notification popup screen')
    return dict(value)

def ai_chip_patch(value):
    if not isinstance(value, dict) or not value or set(value) - set(AI_CHIP):
        raise ValueError('Invalid AI usage chip setting')
    patch = dict(value)
    if 'pinned' in value:
        pins = value['pinned']
        if (not isinstance(pins, list) or any(pin not in AI_CHIP_PROVIDERS for pin in pins)
                or len(pins) != len(set(pins))):
            raise ValueError('Invalid AI usage chip subscriptions')
        patch['pinned'] = [pin for pin in AI_CHIP_PROVIDERS if pin in pins]
    if 'window' in value and (not isinstance(value['window'], str) or value['window'] not in AI_CHIP_WINDOWS):
        raise ValueError('Invalid AI usage chip window')
    return patch

def validate_widget(widget_id, spec):
    """Validate a widget definition, including drafts before an ID is assigned."""
    if not isinstance(widget_id, str) or widget_id in PROTECTED_WIDGETS:
        raise ValueError('This widget cannot be edited')
    if not isinstance(spec, dict) or set(spec) != {'name', 'icon', 'source', 'view', 'target', 'threshold'}:
        raise ValueError('Invalid widget definition')
    name = spec['name']
    if (not isinstance(name, str) or not 1 <= len(name) <= 40 or name != name.strip()
            or not name.isprintable() or '<' in name or '>' in name):
        raise ValueError('Use a plain text name of 1 to 40 characters')
    if spec['icon'] not in WIDGET_SYMBOLS:
        raise ValueError('Invalid widget icon')
    source = spec['source']
    if widget_id in WIDGET_IDS:
        if (source != NATIVE_SOURCES.get(widget_id, 'native') or spec['target'] != 'panel'
                or spec['view'] != 'value'):
            raise ValueError('Built-in widgets have a fixed source, view and target')
    elif (widget_id and not CUSTOM_WIDGET.fullmatch(widget_id)) or not isinstance(source, str) or source not in WIDGET_LIMITS:
        raise ValueError('Invalid custom widget or source')
    if spec['target'] not in ('panel', 'desktop', 'both') or spec['view'] not in ('value', 'meter', 'trend'):
        raise ValueError('Invalid widget target or view')
    threshold = spec['threshold']
    if threshold is not None and (type(threshold) is not int or not 1 <= threshold <= WIDGET_LIMITS.get(source, 0)):
        raise ValueError('Invalid alert threshold for this source')
    return spec

def save_widget(prefs, value):
    if not isinstance(value, dict) or set(value) != {'id', 'spec'} or not isinstance(value['id'], str):
        raise ValueError('Invalid widget request')
    key, spec = value['id'], value['spec']
    library = prefs['widgetLibrary']
    if key in PROTECTED_WIDGETS or (key and key not in WIDGET_IDS and key not in library):
        raise ValueError('This widget cannot be edited')
    if spec is None:
        if not key:
            raise ValueError('Choose a widget to remove')
        library.pop(key, None)
    else:
        validate_widget(key, spec)
        if not key:
            if sum(item not in WIDGET_IDS for item in library) >= CUSTOM_WIDGET_LIMIT:
                raise ValueError(f'Keep up to {CUSTOM_WIDGET_LIMIT} custom widgets')
            key = 'w_' + secrets.token_hex(6)
            while key in library:
                key = 'w_' + secrets.token_hex(6)
        library[key] = spec
    save_preferences(normalize_preferences(prefs))
    return key

def widget_layout(spec, library):
    """Keep valid saved panel widget layout entries in order."""
    if not isinstance(spec, dict):
        return None
    allowed_ids = WIDGET_IDS + tuple(key for key in library if key not in WIDGET_IDS)

    def ids(field):
        entries = spec.get(field)
        if not isinstance(entries, list):
            return []
        return list(dict.fromkeys(key for key in entries if key in allowed_ids))

    def mapping(field):
        entries = spec.get(field)
        return entries if isinstance(entries, dict) else {}

    modes = {key: mode for key, mode in mapping('modes').items()
             if key in allowed_ids and mode in ('compact', 'expanded', 'hidden')
             and not (key in PROTECTED_WIDGETS and mode == 'hidden')}
    names = {}
    seen = {'none'}
    for group, name in mapping('names').items():
        if not isinstance(group, str) or not re.fullmatch(r'g[1-9][0-9]{0,6}', group):
            continue
        if not isinstance(name, str) or not 1 <= len(name) <= 40 or name != name.strip():
            continue
        if re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]', name) or name.lower() in seen:
            continue
        names[group] = name
        seen.add(name.lower())
    allowed = WIDGET_GROUPS + tuple(names)
    groups = {key: group for key, group in mapping('groups').items()
              if key in allowed_ids and key not in PROTECTED_WIDGETS and group in allowed}
    icons = {group: icon for group, icon in mapping('icons').items()
             if group in allowed and icon in WIDGET_ICONS}
    layout = {'order': ids('order'), 'modes': modes, 'groups': groups, 'icons': icons, 'pins': ids('pins')}
    if names:
        layout['names'] = names
    return layout if any(layout.values()) else None

def preferences():
    return normalize_preferences(read(state() / 'theme/control-center.json', DEFAULT))

def normalize_preferences(value):
    result = deepcopy(DEFAULT)
    if not isinstance(value, dict):
        return result
    favorites = value.get('favorites')
    if isinstance(favorites, list):
        favorites = [i for i in favorites if i not in RETIRED_TILES]
    if isinstance(favorites, list) and all(isinstance(i, str) and i in TILES for i in favorites) and len(set(favorites)) == len(favorites):
        result['favorites'] = favorites
    for role in ('primary', 'secondary'):
        try:
            result['layouts'][role] = validate_layout(value.get('layouts', {})[role])
        except (ValueError, KeyError, TypeError):
            pass
    try:
        result['items'] = validate_items(value.get('items'))
    except ValueError:
        pass
    cards = value.get('desktopCards')
    if isinstance(cards, dict):
        result['desktopCards'].update({key: cards[key] for key in DESKTOP_CARDS
                                       if isinstance(cards.get(key), bool)})
    sets = value.get('desktopCardSets')
    if isinstance(sets, dict):
        for mode, flags in sets.items():
            if mode in CARD_MODES and isinstance(flags, dict):
                result['desktopCardSets'][mode] = {
                    key: flags[key] for key in DESKTOP_CARDS if isinstance(flags.get(key), bool)}
    layouts = value.get('desktopCardLayouts')
    library = value.get('widgetLibrary')
    if isinstance(library, dict):
        custom = 0
        for key, spec in library.items():
            if not key or (custom >= CUSTOM_WIDGET_LIMIT and key not in WIDGET_IDS):
                continue
            try:
                result['widgetLibrary'][key] = validate_widget(key, spec)
            except ValueError:
                continue
            if key not in WIDGET_IDS:
                custom += 1
                if spec['target'] != 'panel' or (isinstance(layouts, dict) and key in layouts):
                    result['desktopCardLayouts'][key] = {'locked': True}
    if isinstance(layouts, dict):
        for key, layout in result['desktopCardLayouts'].items():
            saved = layouts.get(key)
            if not isinstance(saved, dict):
                continue
            if isinstance(saved.get('locked'), bool):
                layout['locked'] = saved['locked']
            try:
                layout['geometry'] = validate_card_geometry(saved.get('geometry'))
            except ValueError:
                pass
    try:
        result['launchpad'] = validate_launchpad(value.get('launchpad'))
    except ValueError:
        pass
    try:
        result['clock'].update(clock_patch(value.get('clock')))
    except ValueError:
        pass
    tray = value.get('tray')
    if isinstance(tray, dict):
        result['tray'] = {key: mode for key, mode in tray.items()
                          if valid_tray_id(key) and mode in ('pinned', 'hidden')}
    popups = value.get('notificationPopups')
    if isinstance(popups, dict):
        for key in NOTIFICATION_POPUPS:
            try:
                result['notificationPopups'].update(notification_popup_patch({key: popups[key]}))
            except (KeyError, ValueError):
                pass
    chip = value.get('aiChip')
    if isinstance(chip, dict):
        if isinstance(chip.get('pinned'), str):
            chip = dict(chip, pinned=[chip['pinned']] if chip['pinned'] else [])
        for key in AI_CHIP:
            try:
                result['aiChip'].update(ai_chip_patch({key: chip[key]}))
            except (KeyError, ValueError):
                pass
    hub_pins = value.get('hubPins')
    if isinstance(hub_pins, list):
        result['hubPins'] = [pin for pin in HUB_PIN_IDS if pin in hub_pins]
    widgets = value.get('widgetLayouts')
    if isinstance(widgets, dict):
        for style in WIDGET_STYLES:
            layout = widget_layout(widgets.get(style), result['widgetLibrary'])
            if layout is not None:
                result.setdefault('widgetLayouts', {})[style] = layout
    legacy = result.get('widgetLayouts', {}).get('omarchy', {})
    if 'hubFollowAi' not in value and any(legacy.get(k) for k in ('modes', 'groups', 'pins')):
        # Preserve explicitly saved pins, including an empty selection.
        if not isinstance(hub_pins, list):
            hidden = {k for k, v in legacy['modes'].items() if v == 'hidden'}
            if 'care' in hidden and 'updates' not in legacy['order'] and not legacy['modes'].get('updates'):
                hidden.add('updates')
            result['hubPins'] = [key for key in HUB_PIN_IDS if key not in hidden]
        result['hubFollowAi'] = False
    else:
        result['hubFollowAi'] = value.get('hubFollowAi') is not False
    ui = value.get('ui', {})
    if isinstance(ui, dict):
        if ui.get('last') in PAGES:
            result['ui']['last'] = ui['last']
        scroll = ui.get('scroll', {})
        if isinstance(scroll, dict):
            result['ui']['scroll'] = {k: v for k, v in scroll.items() if k in PAGES
                                      and type(v) in (int, float) and 0 <= v <= 1}
    return result

def save_preferences(value):
    write(state() / 'theme/control-center.json', value)

def look_path(name):
    if name == 'schedule.conf':
        return Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'theme-schedule.conf'
    return state() / 'theme' / name

def snapshot():
    files = {}
    for name in LOOK_FILES:
        path = look_path(name)
        files[name] = path.read_text() if path.is_file() else None
    prefs = preferences()
    return {'files': files, 'layouts': prefs['layouts'], 'items': prefs['items']}

def remember(before, label='Appearance changed'):
    if before != snapshot():
        write(state() / 'oninix/appearance-undo.json', {'snapshot': before, 'label': label, 'at': time.time()})

def apply_snapshot(value):
    if not isinstance(value, dict):
        raise ValueError('Invalid appearance preset')
    before = snapshot()
    files = value.get('files', {})
    if not isinstance(files, dict) or set(files) != set(LOOK_FILES):
        raise ValueError('Invalid appearance preset')
    for name, text in files.items():
        if text is not None and (not isinstance(text, str) or len(text) > 65536):
            raise ValueError('Appearance preset is too large')
        if text is not None and name.endswith('.json'):
            json.loads(text)
    palette = (files.get('name') or '').strip()
    if palette and not re.fullmatch(r'[a-z0-9-]{1,48}', palette):
        raise ValueError('Invalid palette name')
    layouts = {role: validate_layout(value.get('layouts', {})[role]) for role in ('primary', 'secondary')}
    items = validate_items(value['items']) if 'items' in value else None
    from oninix_desktop import appearance as desktop_appearance
    kitty_path = desktop_appearance.kitty_appearance_path()
    old_kitty = kitty_path.read_bytes() if kitty_path.exists() else None
    before_prefs = preferences()
    kitty_written = False
    theme_attempted = False
    try:
        for name, text in files.items():
            path = look_path(name)
            if text is None:
                path.unlink(missing_ok=True)
            else:
                atomic(path, text)
        prefs = preferences()
        prefs['layouts'] = layouts
        if items is not None:
            prefs['items'] = items
        save_preferences(prefs)
        if files != before['files']:
            theme_attempted = True
            subprocess.run(['oninix-theme'] + (['set', palette] if palette else []), check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        desired_prefs = desktop_appearance.desktop_preferences()
        desired_kitty = desktop_appearance.kitty_appearance_text(desired_prefs).encode()
        desktop_changed = files.get('desktop.conf') != before['files'].get('desktop.conf')
        if desktop_changed or (old_kitty is not None and old_kitty != desired_kitty):
            desktop_appearance.apply_kitty_appearance(desired_prefs)
            kitty_written = True
        if desktop_changed:
            oninix_hypr.run('reload', check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
    except Exception:
        for name, text in before['files'].items():
            path = look_path(name)
            if text is None:
                path.unlink(missing_ok=True)
            else:
                atomic(path, text)
        save_preferences(before_prefs)
        if theme_attempted:
            old_palette = (before['files'].get('name') or '').strip()
            try:
                subprocess.run(['oninix-theme'] + (['set', old_palette] if old_palette else []),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            except Exception:
                pass
        if kitty_written:
            if old_kitty is None:
                kitty_path.unlink(missing_ok=True)
            else:
                atomic(kitty_path, old_kitty)
            desktop_appearance.signal_kitty()
        raise

def recent_projects():
    home = Path.home()
    base = (home / 'Projects').resolve()
    registry = read(home / '.config/Code/User/project-manager/projects.json', [])
    result = {}
    if not isinstance(registry, list):
        return []
    for row in registry[:1000]:
        location = row.get('rootPath') if isinstance(row, dict) else None
        if not isinstance(location, str) or not location.startswith(('$home/', str(home) + '/')):
            continue
        try:
            path = Path(location.replace('$home/', str(home) + '/', 1)).resolve()
            if not path.is_relative_to(base) or path == base or (path / '.git').is_symlink():
                continue
            stamps = [item.stat().st_mtime for item in (path / '.git/HEAD', path / '.git/index', path / '.git/logs/HEAD')
                      if item.is_file() and not item.is_symlink()]
            if stamps:
                result[str(path)] = max(stamps)
        except (OSError, ValueError, RuntimeError):
            continue
    return [{'path': path, 'name': Path(path).name} for path in sorted(result, key=result.get, reverse=True)[:6]]

def data():
    looks = read(state() / 'theme/looks.json', {})
    undo = read(state() / 'oninix/appearance-undo.json', {})
    if not isinstance(undo, dict):
        undo = {}
    return {'prefs': preferences(), 'looks': sorted(looks) if isinstance(looks, dict) else [],
            'undo': bool(undo.get('snapshot')), 'undoLabel': undo.get('label', ''),
            'devices': read(state() / 'oninix/work-mode-devices.json', {})}

def application_versions():
    roots = [os.getenv('XDG_DATA_HOME') or str(Path.home() / '.local/share')]
    roots += (os.getenv('XDG_DATA_DIRS') or '/run/current-system/sw/share:/usr/local/share:/usr/share').split(':')
    seen, versions = set(), {}
    for root in dict.fromkeys(roots):
        if not root or not os.path.isabs(root):
            continue
        for desktop in (Path(root) / 'applications').glob('*.desktop'):
            if desktop.stem in seen:
                continue
            seen.add(desktop.stem)
            try:
                output = desktop.resolve(strict=True).relative_to('/nix/store').parts[0]
            except (OSError, RuntimeError, ValueError, IndexError):
                continue
            match = re.fullmatch(r'[a-z0-9]{32}-.+?-(\d+\.\d+[A-Za-z0-9.+_~]*)(?:-[A-Za-z0-9.+_~-]+)?', output)
            if match:
                versions[desktop.stem] = match[1][:64]
    return versions

def dispatch(args):
    command = args[0] if args else 'data'
    if command == 'recent-projects' and len(args) == 1:
        return {'projects': recent_projects()}
    if command == 'app-versions' and len(args) == 1:
        return {'versions': application_versions()}
    if command == 'data' and len(args) <= 1:
        return data()
    if len(args) != 2:
        raise ValueError('Invalid shell settings action')
    value = json.loads(args[1])
    with change_lock():
        prefs = preferences()
        if command == 'favorites':
            if not isinstance(value, list) or any(i not in TILES for i in value) or len(set(value)) != len(value):
                raise ValueError('Invalid favorite actions')
            prefs['favorites'] = value
            save_preferences(prefs)
        elif command == 'ui':
            if not isinstance(value, dict) or value.get('last') not in PAGES:
                raise ValueError('Invalid settings page')
            prefs['ui']['last'] = value['last']
            scroll = value.get('scroll', {})
            if not isinstance(scroll, dict):
                raise ValueError('Invalid scroll positions')
            for key, pos in scroll.items():
                if key not in PAGES:
                    continue
                if type(pos) not in (float, int) or (type(pos) is float and not math.isfinite(pos)):
                    raise ValueError('Invalid scroll position')
                prefs['ui']['scroll'][key] = min(1, max(0, pos))
            save_preferences(prefs)
        elif command == 'layout':
            if not isinstance(value, dict) or value.get('role') not in ('primary', 'secondary'):
                raise ValueError('Invalid screen role')
            before = snapshot()
            prefs['layouts'][value['role']] = validate_layout(value.get('layout'))
            save_preferences(prefs)
            remember(before, 'Panel layout changed')
        elif command == 'items':
            before = snapshot()
            prefs['items'] = validate_items(value)
            save_preferences(prefs)
            remember(before, 'Panel icons moved')
        elif command == 'desktop-card-set':
            if (not isinstance(value, dict) or value.get('mode') not in CARD_MODES
                    or not isinstance(value.get('enabled'), bool)):
                raise ValueError('Invalid desktop card set')
            mode = value['mode']
            if value['enabled']:
                prefs['desktopCardSets'].setdefault(mode, prefs['desktopCards'].copy())
            else:
                prefs['desktopCardSets'].pop(mode, None)
            save_preferences(prefs)
        elif command == 'desktop-card':
            if (not isinstance(value, dict) or value.get('id') not in tuple(DESKTOP_CARDS)
                    or not isinstance(value.get('enabled'), bool)):
                raise ValueError('Invalid desktop card setting')
            mode = value.get('mode')
            if mode is not None and (mode not in CARD_MODES or mode not in prefs['desktopCardSets']):
                raise ValueError('Desktop card set changed, refresh before editing')
            target = prefs['desktopCards'] if mode is None else prefs['desktopCardSets'][mode]
            target[value['id']] = value['enabled']
            save_preferences(prefs)
        elif command == 'desktop-card-layout':
            if (not isinstance(value, dict) or value.get('id') not in tuple(prefs['desktopCardLayouts'])
                    or prefs['widgetLibrary'].get(value['id'], {}).get('target') == 'panel'):
                raise ValueError('Invalid desktop card setting')
            layout = prefs['desktopCardLayouts'][value['id']]
            if set(value) == {'id', 'locked'} and isinstance(value['locked'], bool):
                layout['locked'] = value['locked']
            elif set(value) == {'id', 'geometry'}:
                layout['geometry'] = validate_card_geometry(value['geometry'])
            else:
                raise ValueError('Invalid desktop card layout')
            save_preferences(prefs)
        elif command == 'launchpad-size':
            prefs['launchpad'] = validate_launchpad(value)
            save_preferences(prefs)
        elif command == 'clock':
            prefs['clock'].update(clock_patch(value))
            save_preferences(prefs)
        elif command == 'tray':
            if (not isinstance(value, dict) or set(value) != {'id', 'mode'}
                    or not valid_tray_id(value['id']) or value['mode'] not in ('normal', 'hidden', 'pinned')):
                raise ValueError('Invalid tray preference')
            if value['mode'] == 'normal':
                prefs['tray'].pop(value['id'], None)
            else:
                prefs['tray'][value['id']] = value['mode']
            save_preferences(prefs)
        elif command == 'notification-popups':
            prefs['notificationPopups'].update(notification_popup_patch(value))
            save_preferences(prefs)
        elif command == 'ai-chip':
            prefs['aiChip'].update(ai_chip_patch(value))
            save_preferences(prefs)
        elif command == 'ai-chip-pin':
            if (not isinstance(value, dict) or set(value) != {'id', 'enabled'}
                    or value['id'] not in AI_CHIP_PROVIDERS or not isinstance(value['enabled'], bool)):
                raise ValueError('Invalid AI usage chip pin')
            pins = set(prefs['aiChip']['pinned'])
            if value['enabled']:
                pins.add(value['id'])
            else:
                pins.discard(value['id'])
            prefs['aiChip']['pinned'] = [pin for pin in AI_CHIP_PROVIDERS if pin in pins]
            save_preferences(prefs)
        elif command == 'hub-pin':
            if (not isinstance(value, dict) or set(value) != {'id', 'enabled'}
                    or value['id'] not in HUB_PIN_IDS or not isinstance(value['enabled'], bool)):
                raise ValueError('Invalid Status Hub pin')
            pins = set(prefs['hubPins'])
            if value['enabled']:
                pins.add(value['id'])
            else:
                pins.discard(value['id'])
            prefs['hubPins'] = [pin for pin in HUB_PIN_IDS if pin in pins]
            if value['id'] == 'ai':
                prefs['hubFollowAi'] = False
            save_preferences(prefs)
        elif command == 'widget-save':
            key = save_widget(prefs, value)
            return dict(data(), widgetId=key)
        elif command == 'widget-layout':
            if (not isinstance(value, dict) or set(value) != {'style', 'spec'}
                    or value['style'] not in WIDGET_STYLES
                    or value['spec'] != widget_layout(value['spec'], prefs['widgetLibrary'])):
                raise ValueError('Invalid panel widget layout')
            layouts = prefs.setdefault('widgetLayouts', {})
            if value['spec'] is None:
                layouts.pop(value['style'], None)
                if not layouts:
                    del prefs['widgetLayouts']
            else:
                layouts[value['style']] = value['spec']
            save_preferences(prefs)
        elif command == 'devices':
            if not isinstance(value, dict) or value.get('mode') not in ('work', 'call', 'game', 'music'):
                raise ValueError('Invalid work mode')
            devices = read(state() / 'oninix/work-mode-devices.json', {})
            if not isinstance(devices, dict):
                devices = {}
            selected = {key: value.get(key, '') for key in ('sink', 'source')}
            if any(not isinstance(v, str) or len(v) > 300 or any(ord(c) < 32 for c in v) for v in selected.values()):
                raise ValueError('Invalid audio device')
            devices[value['mode']] = selected
            write(state() / 'oninix/work-mode-devices.json', devices)
        elif command in ('look-save', 'look-apply', 'look-delete'):
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 40 or any(ord(c) < 32 for c in value):
                raise ValueError('Use a preset name of 1 to 40 characters')
            value = value.strip()
            looks = read(state() / 'theme/looks.json', {})
            if not isinstance(looks, dict):
                looks = {}
            if command == 'look-save':
                if value not in looks and len(looks) >= 12:
                    raise ValueError('Keep up to twelve appearance presets')
                looks[value] = snapshot()
            elif command == 'look-delete':
                looks.pop(value, None)
            else:
                if value not in looks:
                    raise ValueError('Appearance preset not found')
                before = snapshot()
                try:
                    apply_snapshot(looks[value])
                except Exception:
                    apply_snapshot(before)
                    raise
                remember(before, 'Applied ' + value)
            write(state() / 'theme/looks.json', looks)
        elif command == 'undo':
            undo = read(state() / 'oninix/appearance-undo.json', {})
            if not undo.get('snapshot'):
                raise ValueError('No appearance change to undo')
            before = snapshot()
            try:
                apply_snapshot(undo['snapshot'])
            except Exception:
                apply_snapshot(before)
                raise
            (state() / 'oninix/appearance-undo.json').unlink(missing_ok=True)
        else:
            raise ValueError('Unknown shell settings action')
    return data()
