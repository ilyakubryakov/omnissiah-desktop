import argparse
import json
import os
import re
import select
import sys
import time
from pathlib import Path

COREDUMP = 'fc2e22bc6ee647b6b90729ab34a250b1'
UNIT_OOM = 'fe6faa94e7774663a0da52717891d8ef'
UNIT_OOMD = 'd989611b15e44c9dbf31e3c81256e4ed'
JOURNAL_MATCHES = [f'MESSAGE_ID={COREDUMP}', f'MESSAGE_ID={UNIT_OOM}', f'MESSAGE_ID={UNIT_OOMD}',
                   '+', '_SYSTEMD_UNIT=systemd-oomd.service', '+', '_TRANSPORT=kernel']

HOLD = 1.5
LATE = 3
SUPPRESS = 60
DEDUPE = 60
HISTORY = 20

KERNEL_VICTIM = re.compile(r'out of memory: killed process (\d+) \(([^)]*)\)(?:.*\bUID:(\d+))?', re.I)
KERNEL_SUMMARY = re.compile(r'^oom-kill:')
OOMD_KILL = re.compile(r'^(?:Marked|Killed) (/\S+) (?:for killing )?due to')
GENERIC_PARTS = {'desktop', 'app', 'client', 'application'}
LAUNCHERS = ('Hyprland-', 'hyprland-', 'flatpak-', 'uwsm-')

def text(value):
    if isinstance(value, list):
        try:
            return bytes(value).decode('utf-8', 'replace')
        except (TypeError, ValueError):
            return ''
    return '' if value is None else str(value)

def unit_of_cgroup(path):
    for part in reversed(text(path).split('/')):
        if part.endswith(('.scope', '.service')):
            return part
    return ''

def scope_of_cgroup(path):
    path = text(path)
    unit = unit_of_cgroup(path)
    if not unit:
        return None
    match = re.search(r'/user@(\d+)\.service/', path)
    return ('user', match[1], unit) if match else ('system', unit)

def cgroup_key(path):
    parts = text(path).split('/')
    for index in range(len(parts) - 1, -1, -1):
        if parts[index].endswith(('.scope', '.service')):
            return '/'.join(parts[:index + 1])
    return ''

def unescape(name):
    return re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m[1], 16)), name)

def desktop_dirs():
    home = Path.home()
    data = os.environ.get('XDG_DATA_HOME') or str(home / '.local/share')
    dirs = [data] + [d for d in os.environ.get('XDG_DATA_DIRS', '').split(':') if d]
    user = os.environ.get('USER', '')
    dirs += [f'/etc/profiles/per-user/{user}/share', '/run/current-system/sw/share',
             str(home / '.local/share/flatpak/exports/share'), '/var/lib/flatpak/exports/share']
    return [Path(d) / 'applications' for d in dict.fromkeys(dirs)]

def desktop_name(app_id, dirs=None):
    for folder in dirs if dirs is not None else desktop_dirs():
        for candidate in dict.fromkeys((app_id, app_id.removesuffix('-stable'), app_id.lower())):
            if not candidate or '/' in candidate:
                continue
            try:
                lines = (folder / f'{candidate}.desktop').read_text(errors='replace').splitlines()
            except OSError:
                continue
            section = ''
            for line in lines:
                line = line.strip()
                if line.startswith('['):
                    section = line
                elif section == '[Desktop Entry]' and line.startswith('Name='):
                    return line[5:].strip()
    return ''

def app_name(unit, dirs=None):
    if not unit.startswith('app-') or not unit.endswith(('.scope', '.service')):
        return ''
    name = unescape(unit.rsplit('.', 1)[0][4:])
    for prefix in LAUNCHERS:
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    name = name.split('@', 1)[0]
    head, _, tail = name.rpartition('-')
    if head and re.fullmatch(r'[0-9a-f]{8}|[0-9]+', tail):
        name = head
    if not name:
        return ''
    found = desktop_name(name, dirs)
    if found:
        return found
    if name.count('.') >= 2:
        parts = [p for p in name.split('.') if p and p.lower() not in GENERIC_PARTS]
        name = parts[-1] if parts else name
    return name

def place(path=None, ident=None):
    key = cgroup_key(path) if path else ''
    ident = ident or (scope_of_cgroup(path) if path else None)
    return ({key} if key else set()), ({ident} if ident else set())

def same_place(a, b):
    if a['paths'] and b['paths']:
        return bool(a['paths'] & b['paths'])
    return bool(a['ids'] & b['ids'])

def oom_record(path=None, ident=None, pids=(), comm='', source='kernel', confirmed=True):
    paths, ids = place(path, ident)
    return 'oom', dict(paths=paths, ids=ids, units={x[-1] for x in ids}, pids=set(pids), comm=comm,
                       source=source, confirmed=confirmed)

def classify(entry):
    message_id = text(entry.get('MESSAGE_ID'))
    message = text(entry.get('MESSAGE'))
    if message_id == COREDUMP:
        uid = text(entry.get('COREDUMP_UID')) or text(entry.get('_UID'))
        ident = None
        if text(entry.get('COREDUMP_USER_UNIT')):
            ident = ('user', text(entry.get('COREDUMP_OWNER_UID')) or uid, text(entry.get('COREDUMP_USER_UNIT')))
        elif text(entry.get('COREDUMP_UNIT')):
            ident = ('system', text(entry.get('COREDUMP_UNIT')))
        cgroup = text(entry.get('COREDUMP_CGROUP'))
        paths, ids = place(cgroup or None, None if cgroup else ident)
        return 'crash', dict(uid=uid, comm=text(entry.get('COREDUMP_COMM')), pid=text(entry.get('COREDUMP_PID')),
                             exe=text(entry.get('COREDUMP_EXE')), signal=text(entry.get('COREDUMP_SIGNAL_NAME')),
                             paths=paths, ids=ids)
    if message_id in (UNIT_OOM, UNIT_OOMD):
        source = 'systemd-oomd' if message_id == UNIT_OOMD else 'kernel'
        if text(entry.get('USER_UNIT')):
            return oom_record(ident=('user', text(entry.get('_UID')), text(entry.get('USER_UNIT'))), source=source)
        if text(entry.get('UNIT')):
            return oom_record(ident=('system', text(entry.get('UNIT'))), source=source)
        return None
    if text(entry.get('_SYSTEMD_UNIT')) == 'systemd-oomd.service':
        match = OOMD_KILL.match(message)
        if not match or not cgroup_key(match[1]):
            return None
        return oom_record(match[1], source='systemd-oomd', confirmed=message.startswith('Killed '))
    if text(entry.get('_TRANSPORT')) == 'kernel':
        if KERNEL_SUMMARY.match(message):
            fields = dict(re.findall(r'(task_memcg|task|pid|uid)=([^,]*)', message))
            pid = fields.get('pid', '')
            return oom_record(fields.get('task_memcg') or None, pids={pid} if pid.isdigit() else (),
                              comm=fields.get('task', ''))
        match = KERNEL_VICTIM.search(message)
        if match:
            return oom_record(pids={match[1]}, comm=match[2])
    return None

def clean(value):
    value = re.sub(r'[\t\r\n]+', ' ', text(value)).strip()
    return value or '-'

class Watch:
    def __init__(self, state_dir=None, clock=time.monotonic, wall=time.time, out=None, dirs=None):
        self.state_dir = Path(state_dir) if state_dir else None
        self.clock, self.wall = clock, wall
        self.out = out or sys.stdout
        self.dirs = dirs
        self.pending = []
        self.recent = []
        self.announced = {}

    def emit(self, *fields):
        self.out.write('\t'.join(clean(f) for f in fields) + '\n')
        self.out.flush()

    def belongs(self, event, record, now, late):
        if record['pids']:
            return bool(event['pids'] & record['pids']) or (
                not event['pids'] and not late and same_place(event, record))
        return same_place(event, record) and (not late or now - event['last'] < LATE)

    def feed(self, entry):
        self.flush()
        found = classify(entry)
        if not found:
            return
        kind, record = found
        now = self.clock()
        if kind == 'crash':
            pid = record['pid'] if record['pid'].isdigit() else None
            for event in self.pending + self.recent:
                if event['confirmed'] and (pid in event['pids'] or same_place(event, record)):
                    print(f'crash-watch: crash of {record["comm"] or record["exe"]} folded into the OOM kill '
                          f'of {self.name(event)}', file=sys.stderr, flush=True)
                    return
            self.emit('crash', record['uid'], record['comm'], record['pid'], record['exe'], record['signal'])
            return
        event = next((e for e in reversed(self.pending) if self.belongs(e, record, now, False)), None)
        event = event or next((e for e in reversed(self.recent) if self.belongs(e, record, now, True)), None)
        if event:
            for key in ('pids', 'paths', 'ids', 'units'):
                event[key] |= record[key]
            event['comm'] = event['comm'] or record['comm']
            event['sources'].add(record['source'])
            event['confirmed'] = event['confirmed'] or record['confirmed']
            event['last'] = now
            return
        self.pending.append(dict(at=now, last=now, wall=self.wall(), pids=set(record['pids']), paths=set(record['paths']),
                                 ids=set(record['ids']), units=set(record['units']), comm=record['comm'],
                                 sources={record['source']}, confirmed=record['confirmed']))

    def name(self, event):
        for unit in sorted(event['units']):
            name = app_name(unit, self.dirs)
            if name:
                return name
        if event['comm']:
            return event['comm']
        for unit in sorted(event['units']):
            return unescape(unit.rsplit('.', 1)[0])
        return 'a process'

    def detail(self, event):
        who = 'systemd-oomd stopped it under memory pressure' if 'systemd-oomd' in event['sources'] \
            else 'The kernel OOM killer stopped it'
        parts = []
        if event['comm']:
            parts.append(event['comm'])
        if event['pids']:
            parts.append('pid ' + ', '.join(sorted(event['pids'], key=int)))
        unit = sorted(event['units'])[0] if event['units'] else ''
        if unit and not unit.startswith('app-'):
            parts.append(unit)
        return who + (f' ({", ".join(parts)})' if parts else '') + '.'

    def flush(self):
        now = self.clock()
        self.recent = [e for e in self.recent if now - e['last'] < SUPPRESS]
        ready = [e for e in self.pending if e['confirmed'] and now - e['at'] >= HOLD]
        self.pending = [e for e in self.pending if e not in ready and (e['confirmed'] or now - e['at'] < LATE)]
        for event in ready:
            self.recent.append(event)
            name = self.name(event)
            self.record(event, name)
            if now - self.announced.get(name, -DEDUPE) < DEDUPE:
                continue
            self.announced[name] = now
            self.emit('oom', name, self.detail(event))

    def timeout(self):
        if not self.pending:
            return None
        return max(0.0, min(e['at'] + (HOLD if e['confirmed'] else LATE) for e in self.pending) - self.clock())

    def record(self, event, name):
        if not self.state_dir:
            return
        path = self.state_dir / 'oom.json'
        try:
            history = json.loads(path.read_text())
            history = history if isinstance(history, list) else []
        except (OSError, ValueError):
            history = []
        history.append(dict(at=int(event['wall']), name=name, comm=event['comm'],
                            pids=sorted(event['pids'], key=int), units=sorted(event['units']),
                            source='systemd-oomd' if 'systemd-oomd' in event['sources'] else 'kernel'))
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(history[-HISTORY:]) + '\n')
            os.replace(tmp, path)
        except OSError as error:
            print(f'crash-watch: cannot write {path}: {error}', file=sys.stderr, flush=True)

def run(stream, watch):
    fd = stream.fileno()
    buffer = b''
    while True:
        ready, _, _ = select.select([fd], [], [], watch.timeout())
        if not ready:
            watch.flush()
            continue
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        buffer += chunk
        *lines, buffer = buffer.split(b'\n')
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                watch.feed(entry)
    for event in watch.pending:
        event['at'] -= LATE
    watch.flush()

def belongs_to_user(entry, uid):
    uid = str(uid)
    message = text(entry.get('MESSAGE'))
    if text(entry.get('USER_UNIT')) and text(entry.get('_UID')) == uid:
        return True
    if re.search(r'(?:^|[\s/,])UID:' + uid + r'(?:\D|$)', message):
        return True
    return bool(re.search(r'/user@' + uid + r'\.service(?:/|\s|,|$)', message)
                or re.search(r'(?:^|,)uid=' + uid + r'(?:,|$)', message))

def batch(rows, uid):
    from io import StringIO
    at = [0.0]
    watch = Watch(out=StringIO(), clock=lambda: at[0], wall=lambda: at[0])
    for entry in rows:
        try:
            at[0] = int(entry['__REALTIME_TIMESTAMP']) / 1e6
        except (KeyError, TypeError, ValueError):
            continue
        if belongs_to_user(entry, uid):
            watch.feed(entry)
    at[0] += HOLD + LATE
    watch.flush()
    return watch.recent, watch
def main(argv=None):
    parser = argparse.ArgumentParser(description='Combine kernel and systemd out-of-memory events')
    parser.add_argument('--state', help='directory for oom.json (OniNix Doctor reads it)')
    parser.add_argument('--matches', action='store_true', help='print the journalctl matches, one per line')
    args = parser.parse_args(argv)
    if args.matches:
        print('\n'.join(JOURNAL_MATCHES))
        return 0
    run(sys.stdin.buffer, Watch(args.state))
    return 0

if __name__ == '__main__':
    sys.exit(main())
