import argparse
import base64
import fcntl
import hashlib
import json
import math
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oninix_files import atomic_write, read_json, write_json
from oninix_release import clean

LOCK = Path(os.environ.get('ONINIX_SYSTEM_LOCK', '/run/oninix/system.lock'))
STATE_DIR = Path(os.environ.get('ONINIX_SYSTEM_STATE', '/var/lib/oninix'))
JOURNAL = STATE_DIR / 'switch-journal.json'
PROFILE = Path(os.environ.get('ONINIX_SYSTEM_PROFILE', '/nix/var/nix/profiles/system'))
CURRENT = Path(os.environ.get('ONINIX_CURRENT_SYSTEM', '/run/current-system'))
STORE = Path(os.environ.get('NIX_STORE_DIR', '/nix/store'))
STATUS_LIMIT = 4096
FILE_LIMIT = 1024 * 1024
BUSY_EXIT = 75

class Busy(RuntimeError):
    pass

class Unfinished(RuntimeError):
    pass

def stamp(value):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(value))

def read_bounded(path, limit, follow=False):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | (0 if follow else os.O_NOFOLLOW)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise OSError('not a regular file')
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise OSError('file is too large')
    return data

def status_path(path):
    return Path(str(path) + '.status')

def read_status(path):
    try:
        data = json.loads(read_bounded(status_path(path), STATUS_LIMIT))
        who, pid, since = data['who'], data['pid'], data['since']
        if not isinstance(who, str) or isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0 \
                or isinstance(since, bool) or not isinstance(since, (int, float)) or not math.isfinite(since) or not 0 < since < 4e9:
            return None
        os.kill(pid, 0)
        return {'who': clean(who)[:64], 'pid': pid, 'since': float(since)}
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None
    return {'who': clean(who)[:64], 'pid': pid, 'since': float(since)}

def busy_message(path=None):
    holder = read_status(path or LOCK)
    if not holder:
        return None
    try:
        since = f', since {stamp(holder["since"])}'
    except (OSError, ValueError, OverflowError):
        since = ''
    return f'Another system change is running: {holder["who"]}, process {holder["pid"]}{since}. Wait for it to finish, then try again.'

class Lock:
    def __init__(self, who, path=None):
        self.who = who
        self.default = path is None
        self.path = Path(path) if path else LOCK
        self.fd = None

    def __enter__(self):
        if self.default:
            if os.geteuid() != 0:
                raise RuntimeError('Only the privileged updater takes the system lock.')
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(self.fd)
            self.fd = None
            raise Busy(busy_message(self.path) or 'Another system change is running. Wait for it to finish, then try again.') from None
        try:
            atomic_write(status_path(self.path), json.dumps({'who': self.who, 'pid': os.getpid(), 'since': time.time()}),
                         mode=0o644, parent_mode=None)
        except OSError:
            pass
        return self

    def __exit__(self, *_):
        if self.fd is not None:
            status_path(self.path).unlink(missing_ok=True)
            os.close(self.fd)
            self.fd = None

def generation(profile=None):
    try:
        name = os.readlink(Path(profile or PROFILE))
    except OSError:
        return None
    parts = name.split('-')
    return int(parts[1]) if len(parts) == 3 and parts[1].isdigit() and parts[2] == 'link' else None

def verify_toplevel(target):
    path = Path(target).resolve(strict=True)
    if path.parent != STORE or not path.is_dir() \
            or not (path / 'nixos-version').is_file() or not os.access(path / 'bin/switch-to-configuration', os.X_OK):
        raise RuntimeError(f'{target} is not a NixOS system in the store.')
    return path

def encode(data):
    return None if data is None else base64.b64encode(data).decode()

def decode(text):
    return None if text is None else base64.b64decode(text)

def read_journal():
    entry = read_json(JOURNAL, None, value_type=dict)
    if not entry or not isinstance(entry.get('target'), str) or not isinstance(entry.get('files', []), list):
        return None
    return entry

def interrupted_text(entry=None):
    entry = entry or read_journal()
    if not entry:
        return None
    if not entry.get('error'):
        try:
            if Path(entry['target']).resolve() == PROFILE.resolve() == CURRENT.resolve():
                return None
        except (OSError, RuntimeError):
            pass
    who = entry.get('who') or 'an update'
    when = f" at {stamp(entry['at'])}" if isinstance(entry.get('at'), (int, float)) else ''
    text = f'The last update was interrupted or failed. {who} was switching to {entry["target"]}{when}.'
    if entry.get('error'):
        text += f' It failed with: {entry["error"]}.'
    number = entry.get('previousGeneration')
    label = f'generation {number}' if number else 'the previous generation'
    return text + f' Run sudo oninix-maintenance recover to retry it or go back to {label}, or choose {label} in the boot menu.'

def prepare_files(files):
    entries = []
    for path, new, mode in files:
        path = Path(path)
        try:
            old = read_bounded(path, FILE_LIMIT)
        except FileNotFoundError:
            old = None
        if len(new) > FILE_LIMIT:
            raise RuntimeError(f'{path.name} is too large.')
        entries.append({'path': str(path), 'mode': mode, 'old': encode(old), 'new': encode(new)})
    return entries

def begin_switch(target, who, files=()):
    previous = PROFILE.resolve(strict=True)
    entry = {'target': str(target), 'who': who, 'at': time.time(), 'previous': str(previous),
             'previousGeneration': generation(), 'files': prepare_files(files)}
    write_json(JOURNAL, entry, mode=0o600, parent_mode=0o755, fsync=True, fsync_parent=True)
    return entry

def store_journal(entry):
    write_json(JOURNAL, entry, mode=0o600, fsync=True, fsync_parent=True)

def write_entries(entries, key):
    for item in entries:
        data = decode(item[key])
        if data is None:
            Path(item['path']).unlink(missing_ok=True)
        else:
            atomic_write(item['path'], data, mode=item.get('mode'), fsync=True, fsync_parent=True)

def finish_switch():
    JOURNAL.unlink(missing_ok=True)

def rebuild_switch(target):
    subprocess.run(['nixos-rebuild', 'switch', '--store-path', str(target)], check=True)

def undo_changes(entry, activate=None):
    activate = activate or rebuild_switch
    write_entries(entry['files'], 'old')
    previous = Path(entry['previous'])
    if PROFILE.resolve() != previous or CURRENT.resolve() != previous:
        activate(verify_toplevel(previous))

def run_switch(entry, activate=None, rollback=True):
    activate = activate or rebuild_switch
    target = verify_toplevel(entry['target'])
    entry.pop('error', None)
    store_journal(entry)
    try:
        write_entries(entry['files'], 'new')
        activate(target)
    except Exception as error:
        entry['error'] = clean(str(error))[:300] or type(error).__name__
        store_journal(entry)
        if rollback:
            try:
                undo_changes(entry, activate)
            except Exception as second:
                entry['error'] += ' ' + clean(f'Going back also failed: {second}')[:150]
                store_journal(entry)
        raise
    finish_switch()

def switch_system(target, who, files=(), activate=None, rollback=True):
    if os.geteuid() != 0:
        raise RuntimeError('Switching the system needs root.')
    target = verify_toplevel(target)
    note = interrupted_text()
    if note:
        raise Unfinished(note)
    entry = begin_switch(target, who, files)
    run_switch(entry, activate, rollback)

def recover(ask=None, say=print, activate=None):
    ask = ask or input
    if os.geteuid() != 0:
        raise RuntimeError('Recovering an update needs root.')
    entry = read_journal()
    text = interrupted_text(entry)
    if not text:
        if entry:
            finish_switch()
        return None
    say(text)
    if not sys.stdin.isatty():
        raise RuntimeError('Run sudo oninix-maintenance recover from a terminal.')
    answer = ask('[r] retry the same target, [b] go back to the previous generation, anything else leaves it as it is: ')
    answer = answer.strip().lower()
    if answer == 'r':
        run_switch(entry, activate, True)
        return 'retry'
    if answer == 'b':
        undo_changes(entry, activate)
        finish_switch()
        return 'back'
    return 'left'

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def apply_settings(who, target, settings_file, flake, expect):
    if os.geteuid() != 0:
        raise SystemExit('Applying settings needs root.')
    with Lock(who):
        if PROFILE.resolve(strict=True) != CURRENT.resolve(strict=True):
            raise RuntimeError('The active and boot-default systems differ. Boot the default generation before applying.')
        if interrupted_text():
            recover()
            raise RuntimeError('Run the request again.')
        destination = Path(flake) / 'settings.nix'
        if sha256(read_bounded(destination, FILE_LIMIT)) != expect:
            raise RuntimeError('The settings changed during the preview. Run the request again.')
        new = read_bounded(Path(settings_file), FILE_LIMIT)
        new.decode('utf-8')
        switch_system(target, who, [(destination, new, 0o644)])

def main(args):
    parser = argparse.ArgumentParser(prog='oninix_system.py')
    commands = parser.add_subparsers(dest='command', required=True)
    apply = commands.add_parser('apply-settings')
    for name in ('who', 'target', 'settings-file', 'flake', 'expect-sha256'):
        apply.add_argument('--' + name, required=True)
    options = parser.parse_args(args)
    try:
        apply_settings(options.who, options.target, options.settings_file, options.flake, options.expect_sha256)
    except Busy as error:
        print(error, file=sys.stderr)
        return BUSY_EXIT
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f'Switch failed: {error}', file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
