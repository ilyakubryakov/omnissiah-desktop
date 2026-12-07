import fcntl
import json
import re
import subprocess
import time
import oninix_notifications as notes

from . import common
from . import modes

def notification_owner():
    return common.run(['busctl', '--user', 'call', 'org.freedesktop.DBus',
                '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'GetNameOwner',
                's', 'org.freedesktop.Notifications']).decode().strip()

def notification_state(owner):
    state = common.read_json(common.runtime() / 'notifications-state.json', {})
    return state if state.get('owner') == owner else {'owner': owner}

def write_state(owner, change):
    with (common.runtime() / 'notifications.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            if notification_owner() != owner:
                return None
        except (OSError, subprocess.SubprocessError):
            return None
        state = notification_state(owner)
        if change(state) is False:
            return state
        common.save(common.runtime() / 'notifications-state.json', state)
        return state

def notification_update(owner, **changes):
    write_state(owner, lambda state: state.update(changes))

GROUP_LIMIT = 200
ARRIVALS_LIMIT = 512

def note_arrivals(owner, current, history=None, now=None):
    now = int(time.time() if now is None else now)
    full = history is not None
    ids = [n['id'] for n in current + (history or []) if isinstance(n.get('id'), int)]
    state = notification_state(owner)
    known = state.get('arrived')
    if known is not None and all(str(i) in known for i in ids) and (state.get('arrivalsFull') or not full):
        return known
    live = {n.get('id') for n in current}
    missing = [i for i in ids if str(i) not in (known or {})]
    found = re.search(r':\d+\.\d+', owner or '')
    try:
        logged = notes.arrivals(found[0] if found else '', missing, now=now) if missing else {}
    except OSError:
        logged = {}

    def change(state):
        first = full and not state.get('arrivalsFull')
        arrived = state.get('arrived', {})
        for identifier in ids:
            if str(identifier) not in arrived:
                arrived[str(identifier)] = logged.get(identifier) or (0 if first and identifier not in live else now)
        if full:
            state['arrivalsFull'] = True
        state['arrived'] = dict(sorted(arrived.items(), key=lambda item: int(item[0]), reverse=True)[:ARRIVALS_LIMIT])

    written = write_state(owner, change)
    return written['arrived'] if written else (known or {})

def notifications(popup_only=False, include_suggestions=False):
    result = {}
    if popup_only:
        try:
            marker = common.runtime().parent / 'oninix-mako-notify'
            with marker.open('ab'):
                pass
        except (OSError, RuntimeError):
            pass
    result['owner'] = notification_owner()
    for kind, command in ([('current', 'list')] if popup_only else [('current', 'list'), ('history', 'history')]):
        raw = json.loads(common.run(['makoctl', command, '-j']))
        rows = raw.get('data', []) if isinstance(raw, dict) else raw
        result[kind] = [item for row in rows for item in (row if isinstance(row, list) else [row]) if isinstance(item, dict)]
    if notification_owner() != result['owner']:
        raise RuntimeError('Notification service restarted; retry')
    if popup_only:
        active_modes = modes.modes()
        rules = notes.load_rules()
        rows = []
        groups = {}
        for n in result['current']:
            n['tier'] = 'critical' if n.get('urgency') == 'critical' else notes.tier(n.get('app_name', ''), n.get('summary', ''), rules)
            n['actionable'] = bool(n.get('actions'))
            if n['tier'] in ('quiet', 'hidden'):
                continue
            game_prompt = n.get('app_name') == 'Game mode' and n['actionable']
            if 'gaming' in active_modes and not game_prompt:
                continue
            if n['tier'] != 'critical' and 'do-not-disturb' in active_modes and not game_prompt:
                continue
            quiet_mode = 'fullscreen-quiet-actions' if n['actionable'] else 'fullscreen-quiet'
            if n['tier'] not in ('critical', 'important') and quiet_mode in active_modes and not game_prompt:
                continue
            key = None if n['actionable'] or n['tier'] == 'critical' else (n.get('app_name', ''), n.get('summary', ''), n['tier'])
            if key is not None and key in groups:
                first = groups[key]
                first['count'] += 1
                first['group_ids'].append(n.get('id'))
                if n.get('id', 0) > first.get('id', 0):
                    first.update({k: v for k, v in n.items() if k not in ('count', 'group_ids')})
                continue
            n['count'] = 1
            n['group_ids'] = [n.get('id')]
            if key is not None:
                groups[key] = n
            rows.append(n)
        ids = [n['id'] for n in result['current'] if isinstance(n.get('id'), int)]
        known = common.read_json(common.runtime() / 'notifications-state.json', {}).get('arrived', {})
        owner = ''
        if rows or any(str(i) not in known for i in ids):
            raw_owner = result['owner']
            found = re.search(r':\d+\.\d+', raw_owner)
            owner = found[0] if found else ''
            try:
                note_arrivals(raw_owner, result['current'])
            except OSError:
                pass
        for n in rows:
            n['owner'] = owner
            n['group_ids'] = n['group_ids'][:GROUP_LIMIT]
        return {'current': rows, 'modes': active_modes}
    ids = {n['id'] for n in result['current'] + result['history'] if isinstance(n.get('id'), int)}
    state = notification_state(result['owner'])
    cleared, hidden = state.get('cleared', 0), set(state.get('hidden', []))
    rules = notes.load_rules()
    quiet = set()
    for kind in ('current', 'history'):
        result[kind] = [n for n in result[kind] if n.get('id', 0) > cleared and n.get('id') not in hidden]
        for n in result[kind]:
            n['tier'] = 'critical' if n.get('urgency') == 'critical' else notes.tier(n.get('app_name', ''), n.get('summary', ''), rules)
            if n['tier'] in {'quiet', 'hidden'}:
                quiet.add(n.get('id'))
    try:
        arrived = note_arrivals(result['owner'], result['current'], result['history'])
    except OSError:
        arrived = {}
    for n in result['current'] + result['history']:
        n['time'] = arrived.get(str(n.get('id')), 0)
    result['latest'] = max(ids, default=0)
    result['unread'] = sum(1 for i in ids if i > max(state.get('seen', 0), cleared) and i not in hidden and i not in quiet)
    result['rules'] = rules
    result['suggestions'] = []
    if include_suggestions:
        try:
            result['suggestions'] = notes.suggestions(rules=rules)
        except OSError:
            pass
    return result

def notification_hide(identifier, snapshot=None):
    data = snapshot or notifications()
    if notification_owner() != data['owner']:
        return
    if any(n.get('id') == identifier for n in data['current']):
        try:
            common.run(['makoctl', 'dismiss', '-n', str(identifier), '--no-history'])
        except subprocess.CalledProcessError:
            pass
    def change(state):
        state['hidden'] = sorted(set(state.get('hidden', [])) | {identifier})[-512:]

    write_state(data['owner'], change)

def daemon_name():
    found = re.search(r':\d+\.\d+', notification_owner())
    return found[0] if found else ''

def same_daemon(owner):
    try:
        return daemon_name() == owner
    except (OSError, subprocess.SubprocessError):
        return False

def popup_dismiss(owner, identifiers):
    if not same_daemon(owner):
        return
    for identifier in identifiers:
        try:
            common.run(['makoctl', 'dismiss', '-n', str(identifier)])
        except subprocess.CalledProcessError:
            pass

def popup_open(owner, identifier):
    if not same_daemon(owner):
        return
    raw = json.loads(common.run(['makoctl', 'list', '-j']))
    rows = raw.get('data', []) if isinstance(raw, dict) else raw
    item = next((n for row in rows for n in (row if isinstance(row, list) else [row])
                 if isinstance(n, dict) and n.get('id') == identifier), None)
    if item and 'default' in (item.get('actions') or {}) and same_daemon(owner):
        try:
            common.run(['makoctl', 'invoke', '-n', str(identifier), '--', 'default'])
        except subprocess.CalledProcessError:
            pass
    popup_dismiss(owner, [identifier])

def notification_open(identifier):
    data = notifications()
    item = next((n for n in data['current'] if n.get('id') == identifier), None)
    if item and 'default' in (item.get('actions') or {}):
        try:
            common.run(['makoctl', 'invoke', '-n', str(identifier), '--', 'default'])
        except subprocess.CalledProcessError:
            pass
    notification_hide(identifier)
