import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import re
import select
import shlex
import socket
import sqlite3
import subprocess
import sys
import time

import oninix_store
import oninix_notifications
from oninix_files import read_json, write_json

STORED_MODES = oninix_store.PERSISTED_MODES
SESSION_MODES = ('gaming',)
MODES = STORED_MODES + SESSION_MODES

class Unavailable(RuntimeError):
    pass

def argv(*args, binary='notify-send'):
    return [binary, *args]

def send(*args, binary='notify-send', **options):
    return subprocess.run(argv(*args, binary=binary), **options)

def spawn(*args, binary='notify-send', **options):
    return subprocess.Popen(argv(*args, binary=binary), **options)

NOTIFY_BUS = 'org.freedesktop.Notifications'
NOTIFY_PATH = '/org/freedesktop/Notifications'
BUS_DAEMON = 'org.freedesktop.DBus'
BUS_PATH = '/org/freedesktop/DBus'
UNIQUE_NAME = re.compile(r':[0-9]+\.[0-9]+')
BOUND_ID = re.compile(r'(:[0-9]+\.[0-9]+)/([0-9]+)')
BUSCTL = ['busctl', '--user', '--json=short', '--no-pager']
BUS_TIMEOUT = 4
URGENCIES = {'low': 0, 'normal': 1, 'critical': 2}

def _bus_call(destination, path, interface, method, *args):
    if os.environ.get('ONINIX_NOTIFY_DISABLE_BUS') == '1':
        raise Unavailable('The notification bus is disabled')
    try:
        done = subprocess.run(BUSCTL + [f'--timeout={BUS_TIMEOUT}s', '--', 'call', destination, path,
                                      interface, method, *map(str, args)], capture_output=True,
                              text=True, timeout=BUS_TIMEOUT + 1, stdin=subprocess.DEVNULL, check=True)
        return json.loads(done.stdout)['data'] if done.stdout else []
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise Unavailable('The notification bus did not answer') from error

def notification_owner(*, activate=False):
    try:
        data = _bus_call(BUS_DAEMON, BUS_PATH, BUS_DAEMON, 'GetNameOwner', 's', NOTIFY_BUS)
    except Unavailable:
        if not activate:
            raise
        _bus_call(BUS_DAEMON, BUS_PATH, BUS_DAEMON, 'StartServiceByName', 'su', NOTIFY_BUS, 0)
        data = _bus_call(BUS_DAEMON, BUS_PATH, BUS_DAEMON, 'GetNameOwner', 's', NOTIFY_BUS)
    if not isinstance(data, list) or not data or not isinstance(data[0], str) or not UNIQUE_NAME.fullmatch(data[0]):
        raise Unavailable('The notification bus has no unique owner')
    return data[0]

def _send_to(owner, summary, body, app, icon, urgency, expire_ms, actions):
    pairs = [part for pair in actions.items() for part in pair]
    data = _bus_call(owner, NOTIFY_PATH, NOTIFY_BUS, 'Notify', 'susssasa{sv}i',
                     app, 0, icon, summary, body, len(pairs), *pairs, 1, 'urgency', 'y',
                     URGENCIES[urgency], expire_ms)
    if not isinstance(data, list) or not data or type(data[0]) is not int or data[0] <= 0:
        raise Unavailable('The notification server did not assign an ID')
    return data[0]

def send_tracked(summary, body='', *, app='', icon='', urgency='normal', expire_ms=-1):
    owner = notification_owner(activate=True)
    wire = _send_to(owner, summary, body, app, icon, urgency, expire_ms, {})
    return f'{owner}/{wire}'

def _event(message, owner, wire, actions):
    if message.get('type') != 'signal':
        return False, None
    sender, interface, member = (message.get(k) for k in ('sender', 'interface', 'member'))
    data = (message.get('payload') or {}).get('data') or []
    if (sender == BUS_DAEMON and interface == BUS_DAEMON and member == 'NameOwnerChanged'
            and len(data) == 3 and data[0] == NOTIFY_BUS and data[1] == owner and data[2] != owner):
        return True, None
    if (sender != owner or interface != NOTIFY_BUS or message.get('path') != NOTIFY_PATH
            or len(data) != 2 or data[0] != wire):
        return False, None
    if member == 'NotificationClosed':
        return True, None
    if member == 'ActionInvoked' and isinstance(data[1], str) and data[1] in actions:
        return True, data[1]
    return False, None

def _wait_events(stream, owner, wire, actions, deadline):
    buffered = b''
    while (left := deadline - time.monotonic()) > 0 and select.select([stream], [], [], left)[0]:
        chunk = os.read(stream.fileno(), 65536)
        if not chunk:
            return None
        lines = (buffered + chunk).split(b'\n')
        buffered = lines.pop()
        for line in lines:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict):
                matched, action = _event(message, owner, wire, actions)
                if matched:
                    return action
    return None

def wait_action(summary, body='', *, app='', icon='', urgency='normal', expire_ms=-1, actions, timeout):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Notification action wait must have a positive finite timeout')
    owner = notification_owner(activate=True)
    matches = [
        f"type='signal',sender='{owner}',interface='{NOTIFY_BUS}',path='{NOTIFY_PATH}'",
        f"type='signal',sender='{BUS_DAEMON}',interface='{BUS_DAEMON}',member='NameOwnerChanged',arg0='{NOTIFY_BUS}'",
    ]
    command = BUSCTL + [f'--match={m}' for m in matches] + ['monitor']
    wire, monitor = None, None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as ready:
            address = 'oninix-notify-' + os.urandom(16).hex()
            ready.bind('\0' + address)
            ready.settimeout(BUS_TIMEOUT)
            monitor = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, env={**os.environ, 'NOTIFY_SOCKET': '@' + address})
            if b'READY=1' not in ready.recv(128).splitlines() or notification_owner() != owner:
                raise Unavailable('The notification owner changed before the notification could be sent')
        deadline = time.monotonic() + timeout
        wire = _send_to(owner, summary, body, app, icon, urgency, expire_ms, actions)
        return _wait_events(monitor.stdout, owner, wire, actions, deadline)
    except OSError as error:
        raise Unavailable('The notification action monitor did not answer') from error
    finally:
        if monitor is not None:
            monitor.kill()
            monitor.stdout.close()
            monitor.wait()
        if wire is not None:
            try:
                _bus_call(owner, NOTIFY_PATH, NOTIFY_BUS, 'CloseNotification', 'u', wire)
            except Unavailable:
                pass

def cli():
    return str(Path(__file__).resolve().parents[1] / 'bin/oninix-notify')

def ipc_command():
    override = os.environ.get('ONINIX_NOTIFY_IPC')
    if override:
        return shlex.split(override)
    return ['oninix-shell', 'ipc', 'call', 'notify']

def ipc(*args, timeout=4):
    try:
        done = subprocess.run(ipc_command() + [str(a) for a in args], capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        raise Unavailable('The panel is not running: no notification server') from error
    if done.returncode != 0:
        raise Unavailable('The panel is not running: no notification server')
    return done.stdout.strip()

def tell(*args):
    try:
        ipc(*args)
        return True
    except Unavailable:
        return False

def open_store(*, write=False):
    try:
        return oninix_store.Store(readonly=not write, create=False)
    except (sqlite3.Error, OSError):
        return None

def present(row):
    out = dict(row)
    out['id'] = out.pop('wire', out.get('id', 0))
    out.setdefault('row', 0)
    if out.get('owner') and out['id']:
        out['ref'] = f"{out['owner']}/{out['id']}"
    return out

def live():
    try:
        rows = json.loads(ipc('list') or '[]')
    except ValueError as error:
        raise Unavailable('The panel answered with something else than a list') from error
    rules = oninix_notifications.load_rules()
    return [present(r) for r in rows if isinstance(r, dict) and _visible(r, rules)]

def history(limit=oninix_store.HISTORY_LIMIT):
    store = open_store()
    if store is None:
        return []
    try:
        rules = oninix_notifications.load_rules()
        return [present(r) for r in store.history(limit, predicate=lambda row: _visible(row, rules))]
    except sqlite3.Error:
        return []
    finally:
        store.close()

def _visible(row, rules):
    if row.get('hidden'):
        return False
    if row.get('urgency') == 'critical':
        return True
    return row.get('tier') != 'hidden' and oninix_notifications.tier(
        row.get('app_name', ''), row.get('summary', ''), rules) != 'hidden'

def lookup(reference):
    reference = str(reference)
    bound = BOUND_ID.fullmatch(reference)
    if bound or reference.isdecimal():
        owner, wire = bound.groups() if bound else (None, reference)
        try:
            found = next((n for n in live() if str(n.get('id')) == wire
                          and (owner is None or n.get('owner') == owner)
                          and n.get('tier') != 'hidden'), None)
        except Unavailable:
            found = None
        if found or bound:
            return found
    elif not (reference.startswith('r') and reference[1:].isdecimal()):
        return None
    store = open_store()
    if store is None:
        return None
    try:
        row = (store.find(store.latest_epoch(), int(reference)) if reference.isdigit()
               else store.get(int(reference[1:])))
        return present(row) if row and _visible(row, oninix_notifications.load_rules()) else None
    except sqlite3.Error:
        return None
    finally:
        store.close()

def _wire_id(identifier):
    match = BOUND_ID.fullmatch(str(identifier))
    if match:
        owner, wire = match.groups()
        return int(wire), owner
    if str(identifier).isdecimal():
        return int(identifier), notification_owner()
    raise ValueError('Expected a wire ID or an owner-bound notification reference')

def _is_wire_id(identifier):
    return identifier.isdecimal() or BOUND_ID.fullmatch(identifier) is not None

def valid_reference(identifier):
    return _is_wire_id(identifier) or re.fullmatch(r'r[0-9]+', identifier) is not None

def dismiss(identifier, keep_history=True):
    wire, owner = _wire_id(identifier)
    ipc('dismiss', wire, 'keep' if keep_history else 'drop', owner)

def dismiss_all(keep_history=True):
    ipc('dismissAll', 'keep' if keep_history else 'drop')

def invoke(identifier, key):
    wire, owner = _wire_id(identifier)
    if ipc('invoke', wire, key, owner) != 'ok':
        raise LookupError('The notification or its action is gone')

def restore():
    if ipc('restore') != 'ok':
        raise LookupError('Nothing to restore')

def session_modes_path():
    base = os.environ.get('XDG_RUNTIME_DIR')
    return Path(base) / 'oninix-desktop/notify-modes.json' if base else None

def mode_state(now=None, store=None):
    state = {'do-not-disturb': False, 'until': None, 'gaming': False, 'revision': 0, 'gamingRevision': 0,
             'dndAvailable': False, 'gamingAvailable': False}
    owned = store is None
    store = open_store() if owned else store
    if store is not None:
        try:
            saved = store.modes(now)['do-not-disturb']
            state['do-not-disturb'], state['until'], state['revision'] = saved['on'], saved['until'], saved.get('revision', 0)
            state['dndAvailable'] = True
        except (sqlite3.Error, OSError):
            pass
        finally:
            if owned:
                store.close()
    path = session_modes_path()
    if path is not None:
        try:
            session = json.loads(path.read_text())
        except FileNotFoundError:
            state['gamingAvailable'] = path.parent.parent.is_dir()
        except (OSError, ValueError):
            pass
        else:
            if isinstance(session, dict):
                state['gaming'] = session.get('gaming') is True
                state['gamingRevision'] = _revision(session)
                state['gamingAvailable'] = True
    return state

def _revision(session):
    revision = session.get('revision')
    return revision if type(revision) is int and revision >= 0 else 0

def modes(now=None):
    state = mode_state(now)
    return ['default'] + [name for name in MODES if state[name]]

def set_mode(name, on, until=None):
    if name not in MODES:
        raise ValueError(f'Unknown notification mode: {name}')
    if name in STORED_MODES:
        store = open_store(write=True)
        if store is None:
            raise Unavailable('The notification store cannot be opened')
        try:
            store.set_mode(name, on, until)
        except (sqlite3.Error, OSError) as error:
            raise Unavailable('The notification store cannot be written') from error
        finally:
            store.close()
    else:
        path = session_modes_path()
        if path is None:
            raise Unavailable('The graphical session runtime directory is unavailable')
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with path.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = read_json(path, {}, value_type=dict)
            value = state.get(name) is not True if on is None else bool(on)
            write_json(path, {**state, name: value, 'revision': _revision(state) + 1}, mode=0o600)
    tell('mode')

USAGE = """oninix-notify list [-j]
oninix-notify history [-j] [-n COUNT]
oninix-notify get ID|OWNER/ID|rROW [-j]
oninix-notify dismiss ID|OWNER/ID [--no-history]
oninix-notify dismiss --all [--no-history]
oninix-notify invoke ID|OWNER/ID ACTION
oninix-notify wait --timeout SECONDS [-a APP] [-i ICON] [-u LEVEL] [-t MS] [-A KEY=LABEL] -- SUMMARY [BODY]
oninix-notify restore
oninix-notify mode                      active modes, one per line
oninix-notify mode -a|-r|-t NAME [--minutes N]
oninix-notify reload                    notification-rules.json changed
oninix-notify events --consumer NAME [-n COUNT] [--commit EVENT]"""

def _line(row):
    return f"{row.get('ref', row.get('id', 0))}\t{row.get('app_name', '')}\t{row.get('summary', '')}"

def _wait_cli(args, out):
    parser = argparse.ArgumentParser(prog='oninix-notify wait')
    parser.add_argument('--timeout', required=True, type=float)
    parser.add_argument('-a', '--app-name', default='')
    parser.add_argument('-i', '--icon', default='')
    parser.add_argument('-u', '--urgency', default='normal', choices=URGENCIES)
    parser.add_argument('-t', '--expire-time', default=-1, type=int)
    parser.add_argument('-A', '--action', action='append', default=[])
    parser.add_argument('summary')
    parser.add_argument('body', nargs='?', default='')
    opts = parser.parse_args(args)
    actions = {}
    for pair in opts.action:
        key, separator, label = pair.partition('=')
        if not (key and separator and label):
            raise ValueError('Notification actions use KEY=LABEL')
        actions[key] = label
    action = wait_action(opts.summary, opts.body, app=opts.app_name, icon=opts.icon,
                         urgency=opts.urgency, expire_ms=opts.expire_time, actions=actions, timeout=opts.timeout)
    if action is not None:
        print(action, file=out)

def _take(args, flag, default=None):
    if flag not in args:
        return default
    index = args.index(flag)
    if index + 1 >= len(args):
        raise ValueError(USAGE)
    value = args[index + 1]
    del args[index:index + 2]
    return value

def _flag(args, *names):
    found = any(name in args for name in names)
    for name in names:
        while name in args:
            args.remove(name)
    return found

def run(args, out=None):
    out = sys.stdout if out is None else out
    args = list(args)
    if not args or args[0] in ('-h', '--help'):
        raise ValueError(USAGE)
    command, args = args[0], args[1:]
    if command in ('list', 'history'):
        as_json = _flag(args, '-j', '--json')
        count = _take(args, '-n')
        if args:
            raise ValueError(USAGE)
        rows = live() if command == 'list' else history(int(count) if count else oninix_store.HISTORY_LIMIT)
        print(json.dumps(rows, ensure_ascii=False) if as_json else '\n'.join(_line(r) for r in rows), file=out)
    elif command == 'get':
        as_json = _flag(args, '-j', '--json')
        if len(args) != 1:
            raise ValueError(USAGE)
        row = lookup(args[0])
        if not row:
            raise LookupError('No such notification')
        print(json.dumps(row, ensure_ascii=False) if as_json else _line(row), file=out)
    elif command == 'dismiss':
        keep = not _flag(args, '--no-history')
        everything = _flag(args, '--all')
        _flag(args, '-n')
        if everything and not args:
            dismiss_all(keep)
        elif not everything and len(args) == 1 and _is_wire_id(args[0]):
            dismiss(args[0], keep)
        else:
            raise ValueError(USAGE)
    elif command == 'invoke' and len(args) == 2 and _is_wire_id(args[0]):
        invoke(args[0], args[1])
    elif command == 'restore' and not args:
        restore()
    elif command == 'wait':
        _wait_cli(args, out)
    elif command == 'mode':
        minutes = _take(args, '--minutes')
        if not args:
            print('\n'.join(modes()), file=out)
        elif len(args) == 2 and args[0] in ('-a', '-r', '-t'):
            on = None if args[0] == '-t' else args[0] == '-a'
            set_mode(args[1], on, time.time() + float(minutes) * 60 if minutes else None)
        else:
            raise ValueError(USAGE)
    elif command == 'reload' and not args:
        tell('reloadRules')
    elif command == 'events':
        consumer, count, commit = _take(args, '--consumer'), _take(args, '-n'), _take(args, '--commit')
        if not consumer or args:
            raise ValueError(USAGE)
        store = open_store(write=commit is not None)
        if store is None:
            raise Unavailable('The notification store cannot be opened')
        try:
            if commit is not None:
                store.commit(consumer, int(commit))
            else:
                lost = store.retention_gap(consumer=consumer)
                if lost:
                    print(f'oninix-notify: notification events through {lost} have expired', file=sys.stderr)
                for event in store.events(consumer, limit=int(count) if count else 200):
                    print(json.dumps(event, ensure_ascii=False), file=out)
        finally:
            store.close()
    else:
        raise ValueError(USAGE)

def main(args=None):
    os.umask(0o077)
    try:
        run(sys.argv[1:] if args is None else args)
    except Unavailable as error:
        print(f'oninix-notify: {error}', file=sys.stderr)
        return 3
    except LookupError as error:
        print(f'oninix-notify: {error}', file=sys.stderr)
        return 1
    except (ValueError, sqlite3.Error) as error:
        print(str(error) if str(error) == USAGE else f'oninix-notify: {error}', file=sys.stderr)
        return 2
    return 0
