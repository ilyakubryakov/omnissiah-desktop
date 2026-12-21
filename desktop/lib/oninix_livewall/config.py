import fcntl
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re

from . import state as wall_state
from oninix_files import read_json, write_json as write_state

BATTERY_MODES = ('play', 'freeze', 'poster')
DEFAULT_BATTERY = 'poster' if os.environ.get('ONINIX_LAPTOP') == '1' else 'play'

def read_config():
    try:
        data = read_json(wall_state.CONFIG)
        if isinstance(data, dict) and data.get('mode') in {'static', 'live'}:
            placement = data.get('placement') if isinstance(data.get('placement'), dict) else {}
            properties = data.get('properties') if isinstance(data.get('properties'), dict) else {}
            broken = [str(i) for i in data.get('broken') or [] if isinstance(i, (str, int))]
            return {'mode': data['mode'], 'item': str(data.get('item') or ''), 'placement': placement,
                    'properties': properties, 'broken': broken, 'paused': data.get('paused') is True,
                    'battery': data.get('battery') if data.get('battery') in BATTERY_MODES else DEFAULT_BATTERY}
    except (OSError, ValueError):
        pass
    return {'mode': 'static', 'item': '', 'placement': {}, 'properties': {}, 'broken': [],
            'paused': False, 'battery': DEFAULT_BATTERY}

PROPERTY_TYPES = {'bool', 'slider', 'combo', 'color', 'textinput'}

def order_of(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return number if math.isfinite(number) else 0.0

def item_properties(item, config):
    try:
        project = json.loads((Path(item['path']) / 'project.json').read_text(encoding='utf-8-sig'))
        general = project.get('general') if isinstance(project, dict) else None
        defined = general.get('properties') if isinstance(general, dict) else None
    except (OSError, ValueError):
        return []
    if not isinstance(defined, dict):
        return []
    saved = config.get('properties', {}).get(item['id'], {})
    saved = saved if isinstance(saved, dict) else {}
    result = []
    for key, prop in defined.items():
        if not isinstance(prop, dict) or prop.get('type') not in PROPERTY_TYPES:
            continue
        entry = {'key': key, 'text': re.sub(r'<[^>]+>', '', str(prop.get('text') or key)), 'type': prop['type'],
                 'default': prop.get('value'), 'value': saved.get(key, prop.get('value')),
                 'order': order_of(prop.get('order')), 'condition': str(prop.get('condition') or '')}
        if prop['type'] == 'combo':
            options = prop.get('options') if isinstance(prop.get('options'), list) else []
            entry['options'] = [{'label': str(o.get('label')), 'value': str(o.get('value'))}
                                for o in options if isinstance(o, dict)]
        if prop['type'] == 'slider':
            entry.update(min=prop.get('min', 0), max=prop.get('max', 1), step=prop.get('step', 0.01),
                         integer=bool(prop.get('fraction') is False))
        result.append(entry)
    result.sort(key=lambda e: (e['order'], e['text'].lower()))
    return result

def property_args(item, config):
    args = []
    saved = config.get('properties', {}).get(item['id'], {})
    for key, value in sorted(saved.items() if isinstance(saved, dict) else []):
        if isinstance(value, bool):
            value = '1' if value else '0'
        args += ['--set-property', f'{key}={value}']
    return args

DEFAULT_PLACEMENT = {'fit': 'fill', 'x': 0.5, 'y': 0.5}

def placement_of(config, item_id):
    saved = config.get('placement', {}).get(str(item_id))
    result = dict(DEFAULT_PLACEMENT)
    if isinstance(saved, dict):
        if saved.get('fit') in {'fill', 'fit'}:
            result['fit'] = saved['fit']
        for axis in ('x', 'y'):
            try:
                result[axis] = min(1.0, max(0.0, float(saved.get(axis, result[axis]))))
            except (TypeError, ValueError):
                pass
    return result

@contextmanager
def config_lock():
    wall_state.CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with open(wall_state.CONFIG.with_name('.livewall.lock'), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield

def write_json(path, data, mode=0o644):
    write_state(path, data, newline=True, mode=mode)

def effective(placement):
    return placement if placement['fit'] == 'fill' else dict(placement, x=0.5, y=0.5)
