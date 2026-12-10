from contextlib import contextmanager
from copy import deepcopy
import fcntl
import json
import math
import os
from pathlib import Path
import re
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
         'notifications')
LAYOUT = {'top': list(GROUPS[:3]), 'bottom': list(GROUPS[3:]), 'hidden': []}
ITEMS = {'launchers': ['applications', 'notebook'],
         'status': ['tray', 'recording', 'awake', 'capture', 'network', 'battery',
                    'microphone', 'volume', 'notifications', 'clock', 'controls']}
APP_ITEM = re.compile(r'app:[\w.+-]{1,200}')
DESKTOP_CARDS = {'today': True, 'visualizer': False}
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
DEFAULT = {'version': 1, 'favorites': list(TILES[:6]),
           'layouts': {'primary': deepcopy(LAYOUT), 'secondary': deepcopy(LAYOUT)},
           'items': deepcopy(ITEMS),
           'desktopCards': DESKTOP_CARDS.copy(),
           'desktopCardLayouts': {key: {'locked': True} for key in DESKTOP_CARDS},
           'launchpad': LAUNCHPAD.copy(),
           'notificationPopups': NOTIFICATION_POPUPS.copy(),
           'aiChip': AI_CHIP.copy(),
           'ui': {'last': 'quick', 'scroll': {}}}
LOOK_FILES = ('name', 'shell.json', 'panels.json', 'desktop.conf', 'icons.conf', 'launchers.json', 'schedule.conf')

def state():
    return Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state'))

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

def preferences():
    value = read(state() / 'theme/control-center.json', DEFAULT)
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
    layouts = value.get('desktopCardLayouts')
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
        subprocess.run(['oninix-theme'] + (['set', palette] if palette else []), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    if files.get('desktop.conf') != before['files'].get('desktop.conf'):
        oninix_hypr.run('reload', check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=10)

def data():
    looks = read(state() / 'theme/looks.json', {})
    undo = read(state() / 'oninix/appearance-undo.json', {})
    if not isinstance(undo, dict):
        undo = {}
    return {'prefs': preferences(), 'looks': sorted(looks) if isinstance(looks, dict) else [],
            'undo': bool(undo.get('snapshot')), 'undoLabel': undo.get('label', ''),
            'devices': read(state() / 'oninix/work-mode-devices.json', {})}

def dispatch(args):
    command = args[0] if args else 'data'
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
        elif command == 'desktop-card':
            if (not isinstance(value, dict) or value.get('id') not in tuple(DESKTOP_CARDS)
                    or not isinstance(value.get('enabled'), bool)):
                raise ValueError('Invalid desktop card setting')
            prefs['desktopCards'][value['id']] = value['enabled']
            save_preferences(prefs)
        elif command == 'desktop-card-layout':
            if not isinstance(value, dict) or value.get('id') not in tuple(DESKTOP_CARDS):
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
