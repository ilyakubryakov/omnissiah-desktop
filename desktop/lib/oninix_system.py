import argparse
import contextlib
import errno
import fcntl
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oninix_files import atomic_write
from oninix_release import clean

UNIT = 'oninix-system-apply'
ACTIVATION_UNIT = 'nixos-rebuild-switch-to-configuration.service'
TOOLS = Path('/run/current-system/sw/bin')
FLAKE_DIR = Path('/etc/nixos')
RUN_DIR = Path('/run/oninix')
STATE_DIR = Path('/var/lib/oninix')
GCROOTS = Path('/nix/var/nix/gcroots/oninix')
PROFILE = Path('/nix/var/nix/profiles/system')
CURRENT = Path('/run/current-system')
STORE = Path('/nix/store')
ROOT_UID = 0
TRANSACTION = 'transaction'
JOURNAL = 'journal.json'
FILE_LIMIT = 1024 * 1024
TREE_BYTES, TREE_ENTRIES, TREE_DEPTH = 64 * 1024 * 1024, 4000, 8
STATUS_LIMIT = 4096
BUSY_EXIT, REFUSED_EXIT, STALE_EXIT, RECOVER_EXIT, KEEP_EXIT = 75, 2, 3, 4, 5
KINDS = ('update', 'settings', 'undo')
WHO = ('update', 'spirit', 'recover')
UNFINISHED = ('none', 'interrupted', 'failed', 'unknown')
RESOLUTIONS = (None, 'done', 'back', 'retry', 'kept')
KIND_FILE = {'update': 'flake.lock', 'settings': 'settings.nix', 'undo': 'settings.nix'}
JOURNAL_KEYS = {'schema', 'id', 'kind', 'who', 'target', 'previousGeneration', 'previousTarget', 'treeAfter', 'files',
                'started', 'finished', 'resolution', 'failed', 'error'}
WORKER_TEMP = re.compile(r'\.(?:flake\.lock|settings\.nix)\.[0-9a-f]{8}\.oninix-new')
HEX64 = re.compile(r'[0-9a-f]{64}')
HEX32 = re.compile(r'[0-9a-f]{32}')
REQUEST = re.compile(r'[0-9a-f]{16}')
STORE_NAME = re.compile(r'[A-Za-z0-9+._?=-]{1,200}')
SAFE_ARGUMENT = re.compile(r'[A-Za-z0-9_./+=-]+')
REPAIR = 'sudo nix-store --verify --check-contents --repair'
BUSY_STATES = ('active', 'activating', 'deactivating', 'reloading', 'refreshing')
SAFE_BUILD = ['--option', 'pure-eval', 'true', '--option', 'allow-import-from-derivation', 'false',
              '--no-accept-flake-config', '--no-update-lock-file']
LOG = None

class Busy(RuntimeError):
    pass

class CannotAsk(RuntimeError):
    pass

class ToolError(RuntimeError):
    pass

class Refusal(RuntimeError):
    def __init__(self, message, code=REFUSED_EXIT):
        super().__init__(message)
        self.code = code

def visible_terminal():
    return all(getattr(stream, 'isatty', lambda: False)() for stream in (sys.stdin, sys.stdout, sys.stderr))

def confirm(prompt, ask=None):
    if not visible_terminal():
        raise CannotAsk('I could not ask for confirmation on this terminal; run it in a terminal window. Nothing was changed.')
    try:
        answer = (ask or input)(prompt + ' [y/N] ')
    except (EOFError, OSError):
        raise CannotAsk('I could not ask for confirmation on this terminal; run it in a terminal window. Nothing was changed.') from None
    return answer.strip().lower() in ('y', 'yes')

def tool(name):
    return str(TOOLS / name)

def say(text, stream=None):
    print(text, file=stream or sys.stderr, flush=True)
    if LOG is not None:
        with contextlib.suppress(OSError):
            os.write(LOG, (text + '\n').encode())

def stamp(value):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(value))

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def read_bounded(path, limit, follow=False, dir_fd=None):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | (0 if follow else os.O_NOFOLLOW)
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), 'rb') as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise OSError('not a regular file')
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise OSError('file is too large')
    return data, info

def trusted(info):
    return info.st_uid == ROOT_UID and not info.st_mode & 0o022

def sync_path(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def open_dir(path, parent_fd=None, create=False, private=False):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    if create:
        parent = parent_fd if parent_fd is not None else os.open(Path(path).parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.mkdir(Path(path).name if parent_fd is None else path, 0o700 if private else 0o755, dir_fd=parent)
            os.fsync(parent)
        except FileExistsError:
            pass
        finally:
            if parent_fd is None:
                os.close(parent)
    fd = os.open(path, flags, dir_fd=parent_fd)
    info = os.fstat(fd)
    if info.st_uid != ROOT_UID or info.st_mode & (0o077 if private else 0o022):
        os.close(fd)
        raise Refusal(f'{path} must belong to root and not be writable by others.')
    return fd

def read_trusted(dir_fd, name, optional=False):
    try:
        data, info = read_bounded(name, FILE_LIMIT, dir_fd=dir_fd)
    except FileNotFoundError:
        if optional:
            return None, None
        raise Refusal(f'{name} is missing.') from None
    except OSError as error:
        raise Refusal(f'{name} cannot be used: {error}.') from None
    if not trusted(info):
        raise Refusal(f'{name} must belong to root and not be writable by others.')
    return data, info

def replace_file(dir_fd, name, data, mode, gid=-1, *, before_rename=None):
    temporary = f'.{name}.{secrets.token_hex(4)}.oninix-new'
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            os.fchmod(handle.fileno(), mode)
            os.fchown(handle.fileno(), ROOT_UID, gid)
            handle.flush()
            os.fsync(handle.fileno())
        if before_rename:
            before_rename()
        os.rename(temporary, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary, dir_fd=dir_fd)
        raise
    os.fsync(dir_fd)

def remove_file(dir_fd, name):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(name, dir_fd=dir_fd)
    os.fsync(dir_fd)

def read_tree(dir_fd, check):
    entries, totals = [], [0, 0]

    def walk(fd, prefix, depth):
        if depth > TREE_DEPTH:
            raise Refusal(f'The flake directory is nested more than {TREE_DEPTH} levels deep.')
        for entry in sorted(os.scandir(fd), key=lambda item: item.name):
            name = entry.name
            if not prefix and (WORKER_TEMP.fullmatch(name) or name == '.git' or (name == 'result' and entry.is_symlink())):
                continue
            relative = prefix + name
            totals[0] += 1
            if totals[0] > TREE_ENTRIES:
                raise Refusal(f'The flake directory has more than {TREE_ENTRIES} entries.')
            if entry.is_dir(follow_symlinks=False):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                try:
                    if check and not trusted(os.fstat(child)):
                        raise Refusal(f'{relative} must belong to root and not be writable by others.')
                    before = len(entries)
                    walk(child, relative + '/', depth + 1)
                    if len(entries) == before:
                        entries.append((relative + '/', False, b''))
                finally:
                    os.close(child)
            elif entry.is_file(follow_symlinks=False):
                try:
                    if check:
                        data, info = read_trusted(fd, name)
                    else:
                        data, info = read_bounded(name, FILE_LIMIT, dir_fd=fd)
                except OSError as error:
                    raise Refusal(f'{relative} cannot be read: {error}.') from None
                totals[1] += len(data)
                if totals[1] > TREE_BYTES:
                    raise Refusal(f'The flake directory holds more than {TREE_BYTES // 2**20} MiB.')
                entries.append((relative, bool(info.st_mode & 0o111), data))
            else:
                raise Refusal(f'{relative} is a symlink or special file, which the update cannot copy.')

    scan = os.open('.', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=dir_fd)
    try:
        walk(scan, '', 0)
    finally:
        os.close(scan)
    return entries

def entries_digest(entries):
    digest = hashlib.sha256()
    for relative, executable, data in sorted(entries):
        digest.update(f'{relative}\0{int(executable)}\0{sha256(data)}\0'.encode())
    return digest.hexdigest()

def tree_digest(path_or_fd, check=False):
    if isinstance(path_or_fd, int):
        return entries_digest(read_tree(path_or_fd, check))
    fd = os.open(path_or_fd, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        return entries_digest(read_tree(fd, check))
    finally:
        os.close(fd)

def with_file(entries, name, data):
    kept = [item for item in entries if item[0] != name]
    executable = next((item[1] for item in entries if item[0] == name), False)
    return kept + [(name, executable, data)]

def write_tree(entries, destination):
    root = Path(destination)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for relative, executable, data in entries:
        path = root / relative
        if relative.endswith('/'):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o755 if executable else 0o644)

def generation(profile=None):
    try:
        parts = os.readlink(Path(profile or PROFILE)).split('-')
    except OSError:
        return None
    return int(parts[1]) if len(parts) == 3 and parts[1].isdigit() and parts[2] == 'link' else None

def generation_link(number):
    return PROFILE.parent / f'{PROFILE.name}-{number}-link'

def verify_toplevel(target):
    try:
        path = Path(target).resolve(strict=True)
    except OSError:
        raise Refusal(f'{target} is not available.') from None
    if path.parent != STORE or not path.is_dir() or not (path / 'nixos-version').is_file() \
            or not os.access(path / 'bin/switch-to-configuration', os.X_OK):
        raise Refusal(f'{target} is not a NixOS system in the store.')
    return path

def mismatch_text():
    try:
        active, chosen = CURRENT.resolve(strict=True), PROFILE.resolve(strict=True)
    except OSError:
        return 'The running system or the system profile cannot be read.'
    if active == chosen:
        return None
    match = next((link for link in sorted(PROFILE.parent.glob(f'{PROFILE.name}-*-link'))
                  if link.resolve() == active), None)
    second = (f'sudo nix-env --profile {PROFILE} --switch-generation {match.name.split("-")[1]}'
              if match else 'no generation matches the running system, so reboot instead')
    return ('The running system is not the one the system profile points to, for example because an older boot entry '
            'was chosen. Two ways forward: reboot into the newest generation, or make the profile follow what runs with: '
            + second)

def strict_loads(data):
    def constant(name):
        raise ValueError(name)

    def number(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError(text)
        return value

    def pairs(items):
        found = {}
        for key, value in items:
            if key in found:
                raise ValueError('duplicate key')
            found[key] = value
        return found

    return json.loads(data, parse_constant=constant, parse_float=number, object_pairs_hook=pairs)

def is_int(value, low, high):
    return type(value) is int and low <= value <= high

def is_time(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 < value < 4e9

def is_store_path(value):
    return isinstance(value, str) and Path(value).parent == STORE and bool(STORE_NAME.fullmatch(Path(value).name))

def valid_mode(mode):
    return type(mode) is int and 0 <= mode <= 0o777 and not mode & 0o022

def valid_journal(record):
    try:
        files = record['files']
        names = {'update': {'flake.lock'}, 'settings': {'settings.nix'}, 'undo': {'settings.nix'}}
        return (isinstance(record, dict) and set(record) == JOURNAL_KEYS and type(record['schema']) is int and record['schema'] == 1
                and isinstance(record['id'], str) and bool(HEX32.fullmatch(record['id']))
                and record['kind'] in KINDS and record['who'] in WHO
                and is_store_path(record['target']) and is_store_path(record['previousTarget'])
                and is_int(record['previousGeneration'], 0, 10**9)
                and isinstance(record['treeAfter'], str) and bool(HEX64.fullmatch(record['treeAfter']))
                and isinstance(files, dict) and set(files) == names[record['kind']]
                and all(isinstance(item, dict) and set(item) == {'before', 'after', 'mode'}
                        and (item['before'] is None or (isinstance(item['before'], str) and HEX64.fullmatch(item['before'])))
                        and isinstance(item['after'], str) and HEX64.fullmatch(item['after'])
                        and valid_mode(item['mode']) for item in files.values())
                and is_time(record['started']) and (record['finished'] is None or (is_time(record['finished']) and record['finished'] >= record['started']))
                and record['resolution'] in RESOLUTIONS and (record['finished'] is None) == (record['resolution'] is None)
                and type(record['failed']) is bool and isinstance(record['error'], str) and len(record['error']) <= 300)
    except Exception:
        return False

def token_of(info):
    return f'unknown-{info.st_dev}-{info.st_ino}-{info.st_mtime_ns}-{info.st_size}'

def load_journal_token(state_fd):
    try:
        fd = os.open(JOURNAL, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW, dir_fd=state_fd)
    except FileNotFoundError:
        return 'none', None, None
    except OSError:
        try:
            info = os.stat(JOURNAL, dir_fd=state_fd, follow_symlinks=False)
            link = hashlib.sha256(os.readlink(JOURNAL, dir_fd=state_fd).encode(errors='replace')).hexdigest()[:12] \
                if stat.S_ISLNK(info.st_mode) else 'none'
            return 'unknown', None, f'{token_of(info)}-{stat.S_IFMT(info.st_mode):o}-{link}'
        except OSError:
            return 'unknown', None, 'unknown-unobservable'
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(handle.fileno())
        token = token_of(info)
        try:
            if not stat.S_ISREG(info.st_mode):
                raise OSError('not a regular file')
            data = handle.read(FILE_LIMIT + 1)
            if len(data) > FILE_LIMIT:
                raise OSError('too large')
            record = strict_loads(data)
            if trusted(info) and valid_journal(record):
                return ('none' if record['finished'] else 'unfinished'), record, None
        except Exception:
            pass
    return 'unknown', None, token

def load_journal(state_fd):
    state, record, _ = load_journal_token(state_fd)
    return state, record

def save_journal(state_fd, record):
    if not valid_journal(record):
        raise Refusal('The update record would not pass its own checks, so nothing was changed.')
    replace_file(state_fd, JOURNAL, json.dumps(record).encode(), 0o600)

def open_state(create=False):
    base = open_dir(STATE_DIR, create=create)
    try:
        return open_dir(TRANSACTION, parent_fd=base, create=create, private=True)
    finally:
        os.close(base)

def classify():
    try:
        state_fd = open_state()
    except FileNotFoundError:
        return 'none'
    except Exception:
        return 'unknown'
    try:
        state, record = load_journal(state_fd)
    finally:
        os.close(state_fd)
    return {'unknown': 'unknown', 'none': 'none'}.get(state) or ('failed' if record['failed'] else 'interrupted')

def unit_state(unit):
    result = subprocess.run([tool('systemctl'), 'show', '-p', 'LoadState', '-p', 'ActiveState', unit],
                            capture_output=True, text=True, stdin=subprocess.DEVNULL)
    values = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    if result.returncode or 'LoadState' not in values or 'ActiveState' not in values:
        raise Refusal(f'The state of {unit} cannot be read, so nothing was changed.', RECOVER_EXIT)
    return values['LoadState'], values['ActiveState']

def activation_running():
    _, active = unit_state(ACTIVATION_UNIT)
    if active in ('inactive', 'failed'):
        return False
    if active in BUSY_STATES:
        return True
    raise Refusal(f'{ACTIVATION_UNIT} is in the unexpected state {active}.', RECOVER_EXIT)

def wait_activation_idle(seconds=60):
    deadline = time.monotonic() + seconds
    while True:
        load, active = unit_state(ACTIVATION_UNIT)
        if load == 'not-found' or (active == 'inactive' and load != 'loaded'):
            return
        if time.monotonic() > deadline:
            raise Refusal('The previous activation is still loaded. Run sudo oninix-maintenance recover later.', RECOVER_EXIT)
        time.sleep(0.5)

def publish(busy=None, who=None, since=None):
    try:
        if busy is None:
            busy = unit_state(UNIT + '.service')[1] in BUSY_STATES
            who = who if busy else None
        RUN_DIR.mkdir(parents=True, exist_ok=True, mode=0o755)
        fd = open_dir(RUN_DIR)
        try:
            data = json.dumps({'busy': busy, 'who': who, 'since': since, 'unfinished': classify()}).encode()
            replace_file(fd, 'status.json', data, 0o644)
        finally:
            os.close(fd)
    except Exception as error:
        say(f'The status file could not be updated: {error}')

def read_status(path=None):
    try:
        data = strict_loads(read_bounded(Path(path) if path else RUN_DIR / 'status.json', STATUS_LIMIT)[0])
        busy, who, since, unfinished = data['busy'], data['who'], data['since'], data['unfinished']
        if type(busy) is not bool or who not in (None, *WHO) or unfinished not in UNFINISHED:
            return None
        if since is not None and not is_int(since, 1, 4 * 10**9):
            return None
        return {'busy': busy, 'who': who, 'since': since, 'unfinished': unfinished}
    except Exception:
        return None

def unfinished_text(status=None):
    status = status or read_status()
    if not status or status['unfinished'] == 'none':
        return None
    reason = {'interrupted': 'was interrupted', 'failed': 'failed',
              'unknown': 'left a record that cannot be used'}[status['unfinished']]
    return f'The last OniNix update {reason}. Run sudo oninix-maintenance recover to retry it, go back or close the record, or choose the previous generation in the boot menu.'

class Lock:
    def __init__(self, who, path, strict=False):
        self.who = who
        self.path = Path(path)
        self.strict = strict
        self.fd = None
        self.parent = None

    def holder(self):
        try:
            data = strict_loads(os.pread(self.fd, 4096, 0))
            who, pid, since = data['who'], data['pid'], data['since']
            if isinstance(who, str) and is_int(pid, 1, 2**31) and is_time(since):
                return f'{clean(who)[:64]}, process {pid}, since {stamp(since)}'
        except Exception:
            pass
        return None

    def __enter__(self):
        if self.strict:
            self.parent = open_dir(self.path.parent)
            self.fd = os.open(self.path.name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=self.parent)
            info = os.fstat(self.fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != ROOT_UID or info.st_mode & 0o077:
                os.close(self.fd)
                self.fd = None
                raise Refusal(f'{self.path} must be a private file owned by root.')
        else:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            who = self.holder()
            self.close()
            raise Busy('Another system change is running' + (f': {who}' if who else '') + '. Wait for it to finish, then try again.') from None
        with contextlib.suppress(OSError):
            os.ftruncate(self.fd, 0)
            os.pwrite(self.fd, json.dumps({'who': self.who, 'pid': os.getpid(), 'since': time.time()}).encode(), 0)
        return self

    def close(self):
        for name in ('fd', 'parent'):
            if getattr(self, name) is not None:
                os.close(getattr(self, name))
                setattr(self, name, None)

    def __exit__(self, *_):
        if self.fd is not None:
            with contextlib.suppress(OSError):
                os.ftruncate(self.fd, 0)
        self.close()

def run_tool(name, *args):
    result = subprocess.run([tool(name), *args], stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.returncode:
        lines = [clean(line) for line in (result.stderr or '').splitlines() if line.strip()][-8:]
        raise ToolError(f'{name} failed (exit {result.returncode})' + (': ' + ' | '.join(lines) if lines else ''))

def sync_store():
    if getattr(os, 'syncfs', None) is None:
        os.sync()
        return
    for path in (STORE, STORE.parent / 'var'):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            continue
        try:
            os.syncfs(fd)
        finally:
            os.close(fd)

def verify_path(path):
    return subprocess.run([tool('nix-store'), '--verify-path', str(path)], stdin=subprocess.DEVNULL,
                          capture_output=True).returncode == 0

def usable_system(path, what):
    try:
        target = verify_toplevel(path)
    except Refusal:
        raise Refusal(f'The {what} {path} is missing from the Nix store. This can happen after a power loss. '
                      f'If the store is damaged, repair it with: {REPAIR}') from None
    if not verify_path(target):
        raise Refusal(f'The {what} {path} fails verification. Repair the store with: {REPAIR}')
    return target

def rebuild_switch(target):
    run_tool('nixos-rebuild', 'switch', '--store-path', str(target))

def switch_to_generation(number):
    target = verify_toplevel(generation_link(number))
    run_tool('nix-env', '--profile', str(PROFILE), '--switch-generation', str(number))
    run_tool('systemd-run', '--collect', '--no-ask-password', '--quiet', '--service-type=exec', '--wait',
             '--unit=' + ACTIVATION_UNIT.removesuffix('.service'), str(target / 'bin/switch-to-configuration'), 'switch')

def build_system(snapshot, link):
    run_tool('nix', 'build', *SAFE_BUILD, '--out-link', str(link),
             f'path:{snapshot}#nixosConfigurations.oninix.config.system.build.toplevel')
    return verify_toplevel(Path(link).resolve(strict=True))

def make_durable_dir(path):
    missing = []
    probe = Path(path)
    while not probe.exists():
        missing.append(probe)
        probe = probe.parent
    for folder in reversed(missing):
        folder.mkdir(exist_ok=True)
        sync_path(folder.parent)

def pin(**targets):
    make_durable_dir(GCROOTS)
    for name, target in targets.items():
        temporary = GCROOTS / f'.{name}.{secrets.token_hex(4)}'
        temporary.symlink_to(target)
        os.replace(temporary, GCROOTS / name)
    sync_path(GCROOTS)

def unpin():
    for name in ('pending-target', 'pending-previous'):
        with contextlib.suppress(FileNotFoundError):
            (GCROOTS / name).unlink()
    with contextlib.suppress(OSError):
        sync_path(GCROOTS)

def write_state(state_fd, record, backups):
    for name, data in backups.items():
        replace_file(state_fd, 'backup-' + name, data, 0o600)
    save_journal(state_fd, record)

def close_record(state_fd, record, resolution):
    record['finished'] = max(time.time(), record['started'])
    record['resolution'] = resolution
    save_journal(state_fd, record)
    unpin()

def stale(message='The system changed since the preview. Run the request again.'):
    return Refusal(message, STALE_EXIT)

def recheck(dir_fd, identity, number, digest, previous=None):
    info = os.fstat(dir_fd)
    try:
        live = os.stat(FLAKE_DIR, follow_symlinks=False)
    except OSError:
        raise stale() from None
    if (info.st_dev, info.st_ino) != identity or (live.st_dev, live.st_ino) != identity or not trusted(info):
        raise stale()
    if number is not None and (generation() != number or mismatch_text()):
        raise stale()
    if previous is not None and PROFILE.resolve() != previous:
        raise stale()
    if tree_digest(dir_fd, True) != digest:
        raise stale()

def final_check(dir_fd, identity, name, before, info, number, previous):
    fd_info = os.fstat(dir_fd)
    try:
        live = os.stat(FLAKE_DIR, follow_symlinks=False)
    except OSError:
        raise stale() from None
    if (fd_info.st_dev, fd_info.st_ino) != identity or (live.st_dev, live.st_ino) != identity or not trusted(fd_info):
        raise stale()
    if generation() != number or mismatch_text() or PROFILE.resolve() != previous or CURRENT.resolve() != previous:
        raise stale()
    data, now = read_trusted(dir_fd, name, optional=True)
    if data != before or (now is None) != (info is None):
        raise stale()
    if now is not None and (stat.S_IMODE(now.st_mode), now.st_uid, now.st_gid) != (stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid):
        raise stale('The file changed its mode or owner since the preview. Run the request again.')

def guard(state_fd):
    state, _ = load_journal(state_fd)
    if state != 'none' or activation_running():
        raise Refusal('An earlier update is unfinished or still activating. Run sudo oninix-maintenance recover.', RECOVER_EXIT)

def request_dir(request):
    if not REQUEST.fullmatch(request):
        raise Refusal('Invalid request.')
    return RUN_DIR / 'requests' / request

def open_request(request, create=False):
    if not REQUEST.fullmatch(request):
        raise Refusal('Invalid request.')
    run_fd = open_dir(RUN_DIR, create=create)
    try:
        root_fd = open_dir('requests', parent_fd=run_fd, create=create, private=True)
        try:
            if create:
                os.mkdir(request, 0o700, dir_fd=root_fd)
            return open_dir(request, parent_fd=root_fd, private=True)
        finally:
            os.close(root_fd)
    finally:
        os.close(run_fd)

def stage_request(data):
    request = secrets.token_hex(8)
    fd = open_request(request, create=True)
    try:
        os.close(os.open('log', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd))
        if data is not None:
            proposal = os.open('proposal', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            with os.fdopen(proposal, 'wb') as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        os.fsync(fd)
    finally:
        os.close(fd)
    return request

def attach_log(request_fd):
    global LOG
    LOG = os.open('log', os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=request_fd)

def prune_requests(keep):
    try:
        root_fd = open_dir('requests', parent_fd=open_dir(RUN_DIR), private=True)
    except (OSError, Refusal):
        return
    try:
        for entry in os.scandir(root_fd):
            if entry.name != keep and entry.is_dir(follow_symlinks=False) and time.time() - entry.stat(follow_symlinks=False).st_mtime > 3600:
                shutil.rmtree(RUN_DIR / 'requests' / entry.name, ignore_errors=True)
    finally:
        os.close(root_fd)

def running_identity(root):
    try:
        data = strict_loads(read_bounded(Path(root).resolve() / 'etc/oninix/release.json', FILE_LIMIT, follow=True)[0])
    except Exception:
        return None, None
    values = [data.get(key) for key in ('revision', 'narHash')]
    return tuple(value if isinstance(value, str) and value else None for value in values)

def running_revision(root):
    return running_identity(root)[0]

def identity_equal(first, second):
    one, two = first.get('narHash'), second.get('narHash')
    if one and two:
        return one == two
    one, two = first.get('rev') or first.get('revision'), second.get('rev') or second.get('revision')
    if one and two:
        return one == two
    return None

def source_state(locked):
    if not locked.get('rev') and not locked.get('narHash'):
        return 'unknown'
    for root in (CURRENT, PROFILE):
        revision, content = running_identity(root)
        if identity_equal({'rev': revision, 'narHash': content}, locked) is not True:
            return 'pending'
    return 'applied'

def applied_here(locked):
    return source_state(locked) == 'applied'

def read_applied():
    try:
        data = strict_loads(read_bounded(STATE_DIR / 'applied.json', STATUS_LIMIT)[0])
        if is_store_path(data['target']) and isinstance(data['tree'], str) and HEX64.fullmatch(data['tree']):
            return data
    except Exception:
        pass
    return None

def configuration_state(flake):
    applied = read_applied()
    if not applied:
        return 'unknown'
    try:
        if Path(applied['target']) != CURRENT.resolve() or Path(applied['target']) != PROFILE.resolve():
            return 'unknown'
        return 'same' if tree_digest(flake) == applied['tree'] else 'differs'
    except (OSError, Refusal):
        return 'unknown'

def write_applied(target, tree):
    try:
        atomic_write(STATE_DIR / 'applied.json', json.dumps({'target': str(target), 'tree': tree}), mode=0o644,
                     fsync=True, fsync_parent=True)
        return True
    except OSError as error:
        say('The new system is active, but the note that lets the updater recognise it could not be saved '
            f'({error}). The next update rebuilds once to settle that.')
        return False

def forget_applied():
    try:
        (STATE_DIR / 'applied.json').unlink()
    except FileNotFoundError:
        pass
    except OSError as error:
        say(f'The note about the last applied configuration could not be removed ({error}). The next update rebuilds once.')

def apply(options):
    name = KIND_FILE[options.kind]
    request_fd = open_request(options.request)
    attach_log(request_fd)
    try:
        proposal, _ = read_bounded('proposal', FILE_LIMIT, dir_fd=request_fd)
        if sha256(proposal) != options.sha256:
            raise Refusal('The proposal does not match its checksum.')
        run_apply(options, name, proposal, request_fd)
    finally:
        with contextlib.suppress(OSError):
            os.unlink('proposal', dir_fd=request_fd)
        os.close(request_fd)

def run_apply(options, name, proposal, request_fd):
    dir_fd = open_dir(FLAKE_DIR)
    identity = (os.fstat(dir_fd).st_dev, os.fstat(dir_fd).st_ino)
    try:
        state_fd = open_state(create=True)
    except (OSError, Refusal) as error:
        os.close(dir_fd)
        raise Refusal(f'The update state directory cannot be used ({error}). Run sudo oninix-maintenance recover.', RECOVER_EXIT) from None
    try:
        guard(state_fd)
        problem = mismatch_text()
        if problem:
            raise Refusal(problem)
        if generation() != options.generation:
            raise stale()
        previous = verify_toplevel(PROFILE)
        entries = read_tree(dir_fd, True)
        if entries_digest(entries) != options.digest:
            raise stale()
        before, info = read_trusted(dir_fd, name, optional=True)
        mode = stat.S_IMODE(info.st_mode) if info else 0o644
        if not valid_mode(mode):
            raise Refusal(f'{name} has file mode {mode:04o}, which the update cannot keep. Use a mode such as 0644 or 0600.')
        changed = with_file(entries, name, proposal)
        with tempfile.TemporaryDirectory(prefix='apply-', dir=RUN_DIR) as work:
            snapshot = Path(work) / 'flake'
            write_tree(changed, snapshot)
            target = build_system(snapshot, Path(work) / 'result')
            if options.expect_target and str(target) != options.expect_target:
                raise stale('The build is not the one you reviewed. Run the request again.')
            sync_store()
            record = {'schema': 1, 'id': secrets.token_hex(16), 'kind': options.kind, 'who': options.who,
                      'target': str(target), 'previousGeneration': options.generation, 'previousTarget': str(previous),
                      'treeAfter': entries_digest(changed), 'started': time.time(), 'finished': None, 'resolution': None,
                      'failed': False, 'error': '',
                      'files': {name: {'before': None if before is None else sha256(before), 'after': sha256(proposal), 'mode': mode}}}
            if not valid_journal(record):
                raise Refusal('The update record would not pass its own checks, so nothing was changed.')
            pin(**{'pending-target': target, 'pending-previous': previous})
            write_state(state_fd, record, {name: before} if before is not None else {})
            publish(True, options.who, int(time.time()))
            def check_before_rename():
                recheck(dir_fd, identity, options.generation, options.digest, previous)
                final_check(dir_fd, identity, name, before, info, options.generation, previous)

            switched = False
            try:
                try:
                    replace_file(dir_fd, name, proposal, mode, info.st_gid if info else -1, before_rename=check_before_rename)
                except Refusal:
                    record['failed'] = True
                    record['error'] = 'the system changed before anything was written'
                    close_record(state_fd, record, 'back')
                    raise
                try:
                    recheck(dir_fd, identity, options.generation, record['treeAfter'], previous)
                except (Refusal, OSError):
                    raise Refusal('The configuration or generation changed after the file was written. '
                                  'No switch was attempted. Review /etc/nixos and run sudo oninix-maintenance recover.', RECOVER_EXIT) from None
                switched = True
                rebuild_switch(target)
            except Refusal:
                raise
            except Exception as error:
                full = isinstance(error, OSError) and error.errno == errno.ENOSPC
                record['failed'] = True
                record['error'] = ('the disk is full' if full else clean(str(error))[:280]) or type(error).__name__
                save_journal(state_fd, record)
                say(f'The update stopped because {record["error"]}.' if full else f'The switch failed: {record["error"]}')
                try:
                    wait_activation_idle()
                    notes = go_back(dir_fd, state_fd, record, switched)
                    say(('Nothing was switched and the files are as they were.' if not switched else 'The previous system was restored.')
                        + ''.join(' ' + note for note in notes)
                        + (' Free some disk space and run the update again.' if full else ''))
                except Exception as second:
                    say(f'Going back also failed: {second}. Run sudo oninix-maintenance recover.')
                raise Refusal('The update did not complete.') from None
            applied_number = verify_switch(dir_fd, record)
            try:
                close_record(state_fd, record, 'done')
            except Exception as error:
                raise Refusal(f'The new system is active, but the record of the update could not be closed ({error}). '
                              'Run sudo oninix-maintenance recover and choose keep.', RECOVER_EXIT) from None
            write_applied(target, record['treeAfter'])
            receipt = {'id': record['id'], 'kind': options.kind,
                       'before': {'generation': options.generation, 'target': str(previous), 'tree': options.digest},
                       'after': {'generation': applied_number, 'target': str(target), 'tree': record['treeAfter']}}
            fd = os.open('receipt.json', os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600, dir_fd=request_fd)
            with os.fdopen(fd, 'w') as handle:
                handle.write(json.dumps(receipt))
    finally:
        os.close(state_fd)
        os.close(dir_fd)

def current_file(dir_fd, name):
    data, info = read_trusted(dir_fd, name, optional=True)
    return (None if data is None else sha256(data)), info

def skip_reason(now, item, info):
    if now == item['before'] and now != item['after']:
        return 'is already at the prior version'
    if now != item['after']:
        return 'has different contents than the update wrote'
    if info is None or stat.S_IMODE(info.st_mode) != item['mode']:
        return 'has a different file mode than the update wrote'
    return 'changed'

def restore_plan(dir_fd, state_fd, record, restore_only=False):
    plan, notes = [], []
    for name, item in record['files'].items():
        now, info = current_file(dir_fd, name)
        if now == item['after'] and now != item['before']:
            if item['before'] is None:
                plan.append((name, item, None))
            else:
                data = read_trusted(state_fd, 'backup-' + name)[0]
                if sha256(data) != item['before']:
                    raise Refusal(f'The backup of {name} does not match the record.')
                plan.append((name, item, data))
        elif restore_only:
            notes.append(f'{name} {skip_reason(now, item, info)}, so I left it as it is.')
        elif now != item['before']:
            notes.append(f'{name} was edited since the update, so I left it as it is.')
    return plan, notes

def apply_restore(dir_fd, plan, notes, restore_only=False):
    restored = []
    for name, item, data in plan:
        now, info = current_file(dir_fd, name)
        if now != item['after'] or info is None or stat.S_IMODE(info.st_mode) != item['mode']:
            reason = skip_reason(now, item, info) if restore_only else 'was edited while the old system started'
            notes.append(f'{name} {reason}, so I left it as it is.')
        elif data is None:
            remove_file(dir_fd, name)
            restored.append(name)
        else:
            def check_before_restore():
                latest, metadata = current_file(dir_fd, name)
                if (latest != now or metadata is None or metadata.st_mode != info.st_mode
                        or metadata.st_gid != info.st_gid or not os.path.samestat(metadata, info)):
                    raise Refusal(f'{name} changed while preparing the restore. I left it in place. '
                                  'Review the file and run sudo oninix-maintenance recover.', RECOVER_EXIT)

            replace_file(dir_fd, name, data, item['mode'], info.st_gid, before_rename=check_before_restore)
            restored.append(name)
    return restored

def generation_state():
    return generation(), PROFILE.resolve(), CURRENT.resolve()

def check_recovery_generation(record):
    number, profile, running = generation_state()
    previous, target = Path(record['previousTarget']), Path(record['target'])
    if (number is None or profile not in (previous, target) or running not in (previous, target)
            or (profile == previous and previous != target and number != record['previousGeneration'])
            or (number == record['previousGeneration'] and profile != previous)):
        raise Refusal('The system generation changed outside this update. Review the running system and the system '
                      'profile before continuing. Use restore for files only, or archive to leave both untouched.', RECOVER_EXIT)
    return number, profile, running

def verify_switch(dir_fd, record, back=False):
    target = Path(record['previousTarget'] if back else record['target'])
    number, profile, running = check_recovery_generation(record)
    if (profile != target or running != target or not target.is_dir()
            or (back and number != record['previousGeneration'])):
        raise Refusal('The switch did not leave the running system and system profile on the expected generation. '
                      'The record is still open. Inspect the generations and run sudo oninix-maintenance recover.', RECOVER_EXIT)
    try:
        same_directory = os.path.samestat(os.fstat(dir_fd), os.stat(FLAKE_DIR, follow_symlinks=False))
    except OSError:
        same_directory = False
    if not same_directory or (not back and tree_digest(dir_fd, True) != record['treeAfter']):
        raise Refusal('The system switched, but /etc/nixos changed during activation. Your edits have been left in place. '
                      'Review them and run sudo oninix-maintenance recover.', RECOVER_EXIT)
    return number

def go_back(dir_fd, state_fd, record, switched=True):
    number = record['previousGeneration']
    target = usable_system(generation_link(number), 'previous system')
    if str(target) != record['previousTarget']:
        raise Refusal(f'Generation {number} is no longer the system that was running before the update.')
    plan, notes = restore_plan(dir_fd, state_fd, record)
    if switched:
        sync_store()
        check_recovery_generation(record)
        if generation_link(number).resolve() != target:
            raise Refusal(f'Generation {number} changed before recovery. Inspect the system profile and retry.')
        switch_to_generation(number)
    verify_switch(dir_fd, record, back=True)
    apply_restore(dir_fd, plan, notes)
    close_record(state_fd, record, 'back')
    forget_applied()
    return notes

def restore_files(dir_fd, state_fd, record):
    plan, notes = restore_plan(dir_fd, state_fd, record, True)
    restored = apply_restore(dir_fd, plan, notes, True)
    close_record(state_fd, record, 'kept')
    forget_applied()
    summary = ('Restored: ' + ', '.join(restored) + '.') if restored else 'Restored: nothing.'
    return [summary, *notes, 'The running system was not touched.']

def disagreement(record):
    try:
        dir_fd = open_dir(FLAKE_DIR)
    except (OSError, Refusal):
        return None
    try:
        if CURRENT.resolve() == Path(record['target']) and tree_digest(dir_fd, True) != record['treeAfter']:
            return ['The running system is the new version, but /etc/nixos differs from the configuration used to build it.']
        names = [name for name, item in record['files'].items()
                 if current_file(dir_fd, name)[0] == item['after'] and CURRENT.resolve() != Path(record['target'])]
        return [f'/etc/nixos/{name} already holds the new version, but the running system is not the one built from it.' for name in names]
    except Exception:
        return None
    finally:
        os.close(dir_fd)

def retry(dir_fd, state_fd, record):
    target = usable_system(record['target'], 'recorded system')
    if tree_digest(dir_fd, True) != record['treeAfter']:
        raise Refusal('The flake directory is not the one this update was built from. Go back or close the record.')
    check_recovery_generation(record)
    rebuild_switch(target)
    verify_switch(dir_fd, record)
    record['failed'] = False
    record['error'] = ''
    close_record(state_fd, record, 'retry')
    write_applied(target, record['treeAfter'])

def rebuild(dir_fd, state_fd, record):
    identity = (os.fstat(dir_fd).st_dev, os.fstat(dir_fd).st_ino)
    entries = read_tree(dir_fd, True)
    if entries_digest(entries) != record['treeAfter']:
        raise Refusal('The flake directory is not the one this update was built from, so it cannot be rebuilt as it was.')
    with tempfile.TemporaryDirectory(prefix='rebuild-', dir=RUN_DIR) as work:
        snapshot = Path(work) / 'flake'
        write_tree(entries, snapshot)
        target = build_system(snapshot, Path(work) / 'result')
        if str(target) != record['target']:
            raise Refusal(f'The rebuilt system {target} differs from the recorded {record["target"]}, so I did not switch to it. '
                          'Go back, keep the current system, or set the record aside.')
        sync_store()
        previous = usable_system(generation_link(record['previousGeneration']), 'previous system')
        if previous != Path(record['previousTarget']):
            raise Refusal('The previous generation now points to a different system. Inspect the system profile before continuing.', RECOVER_EXIT)
        pin(**{'pending-target': target, 'pending-previous': previous})
        recheck(dir_fd, identity, None, record['treeAfter'])
        check_recovery_generation(record)
        rebuild_switch(target)
    verify_switch(dir_fd, record)
    record['failed'] = False
    record['error'] = ''
    close_record(state_fd, record, 'retry')
    write_applied(target, record['treeAfter'])

def directory_part(state_fd):
    info = os.fstat(state_fd)
    return f'd{info.st_dev}-{info.st_ino}'

def directory_token(base_fd):
    try:
        fd = os.open(TRANSACTION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=base_fd)
    except OSError:
        try:
            return token_of(os.stat(TRANSACTION, dir_fd=base_fd, follow_symlinks=False))
        except OSError:
            return 'unknown-none'
    try:
        return token_of(os.fstat(fd))
    finally:
        os.close(fd)

def consent_identity(base_fd, state_fd):
    if state_fd is None:
        return 'unknown', None, directory_token(base_fd)
    state, record, token = load_journal_token(state_fd)
    return state, record, (record['id'] if state == 'unfinished' else token or 'none') + '-' + directory_part(state_fd)

def archive(base_fd, state_fd, expected):
    state, record, shown = consent_identity(base_fd, state_fd)
    if state != 'none' and ('unknown-none' in shown or 'unobservable' in shown):
        raise Refusal('I cannot identify the record reliably, so I will not set it aside.', RECOVER_EXIT)
    if shown != expected:
        raise Refusal('The record changed since you looked at it.', RECOVER_EXIT)
    if state_fd is not None:
        held = os.fstat(state_fd)
        try:
            live = os.stat(TRANSACTION, dir_fd=base_fd, follow_symlinks=False)
        except OSError:
            raise Refusal('The record directory is gone.', RECOVER_EXIT) from None
        if (held.st_dev, held.st_ino) != (live.st_dev, live.st_ino):
            raise Refusal('The record directory was replaced since you looked at it.', RECOVER_EXIT)
    os.rename(TRANSACTION, f'{TRANSACTION}.archived-{int(time.time())}-{secrets.token_hex(4)}', src_dir_fd=base_fd, dst_dir_fd=base_fd)
    os.fsync(base_fd)
    unpin()

def recover_action(options):
    request_fd = open_request(options.request)
    attach_log(request_fd)
    os.close(request_fd)
    base_fd = open_dir(STATE_DIR, create=True)
    try:
        try:
            state_fd = open_state(create=True)
        except (OSError, Refusal):
            state_fd = None
        try:
            if activation_running():
                raise Refusal('The system is still activating. Wait and try again.', RECOVER_EXIT)
            state, record, shown = consent_identity(base_fd, state_fd)
            if state == 'none':
                say('There is no unfinished update.')
                return
            if shown != options.id:
                raise Refusal('The record changed since you looked at it.', RECOVER_EXIT)
            if options.action == 'archive':
                archive(base_fd, state_fd, options.id)
                say('The record and its saved files were set aside together as one directory in /var/lib/oninix. Nothing else was changed.')
                return
            if state == 'unknown':
                raise Refusal('The update record cannot be used. Only setting it aside is possible.', RECOVER_EXIT)
            if options.action in ('back', 'retry', 'rebuild'):
                check_recovery_generation(record)
            if options.action in ('keep', 'keep-anyway'):
                problem = mismatch_text()
                if problem and options.action == 'keep':
                    raise Refusal(problem + ' The record remains open. Check the system profile before closing it.', KEEP_EXIT)
                notes = disagreement(record)
                if options.action == 'keep' and notes is None:
                    raise Refusal('I could not check whether /etc/nixos matches the running system. Close the record anyway, or fix /etc/nixos first. Nothing was changed.', KEEP_EXIT)
                if notes and options.action == 'keep':
                    raise Refusal(' '.join(notes) + ' Restore the old files first, or close the record anyway. Nothing was changed.', KEEP_EXIT)
                close_record(state_fd, record, 'kept')
                if notes is None:
                    say('I could not check whether /etc/nixos matches the running system. The record was closed and nothing else was changed.')
                for note in notes or []:
                    say(note + ' The record was closed and /etc/nixos was left as it is. Running sudo oninix-maintenance apply-system applies what /etc/nixos says.')
                return
            dir_fd = open_dir(FLAKE_DIR)
            try:
                if options.action == 'back':
                    for note in go_back(dir_fd, state_fd, record):
                        say(note)
                elif options.action == 'restore':
                    for note in restore_files(dir_fd, state_fd, record):
                        say(note)
                elif options.action == 'retry':
                    retry(dir_fd, state_fd, record)
                else:
                    rebuild(dir_fd, state_fd, record)
            finally:
                os.close(dir_fd)
        finally:
            if state_fd is not None:
                os.close(state_fd)
    finally:
        os.close(base_fd)

def worker_main(args):
    parser = argparse.ArgumentParser(prog='oninix_system.py', exit_on_error=False)
    commands = parser.add_subparsers(dest='command', required=True)
    change = commands.add_parser('apply')
    change.add_argument('--kind', choices=KINDS, required=True)
    change.add_argument('--who', choices=WHO, required=True)
    change.add_argument('--sha256', required=True)
    change.add_argument('--generation', type=int, required=True)
    change.add_argument('--digest', required=True)
    change.add_argument('--expect-target', default='')
    change.add_argument('--request', required=True)
    fix = commands.add_parser('recover')
    fix.add_argument('--action', choices=('retry', 'rebuild', 'back', 'restore', 'keep', 'keep-anyway', 'archive'), required=True)
    fix.add_argument('--id', required=True)
    fix.add_argument('--request', required=True)
    status = commands.add_parser('publish-status')
    status.add_argument('--idle', action='store_true')
    try:
        options = parser.parse_args(args)
    except (argparse.ArgumentError, SystemExit):
        say('Invalid arguments.')
        return REFUSED_EXIT
    if os.geteuid() != 0:
        say('This needs root.')
        return REFUSED_EXIT
    if options.command == 'publish-status':
        publish(False if options.idle else None)
        return 0
    who = options.who if options.command == 'apply' else 'recover'
    try:
        RUN_DIR.mkdir(parents=True, exist_ok=True, mode=0o755)
        with Lock(who, RUN_DIR / 'system.lock', strict=True):
            publish(True, who, int(time.time()))
            prune_requests(options.request)
            try:
                if options.command == 'apply':
                    apply(options)
                else:
                    recover_action(options)
            finally:
                publish(True, who, int(time.time()))
    except Busy as error:
        say(str(error))
        return BUSY_EXIT
    except Refusal as error:
        say(str(error))
        return error.code
    except (OSError, ValueError, ToolError, subprocess.SubprocessError) as error:
        say(f'Failed: {error}')
        return REFUSED_EXIT
    return 0

def checked(value):
    value = str(value)
    if not SAFE_ARGUMENT.fullmatch(value):
        raise Refusal(f'{value} cannot be passed to the update unit.')
    return value

def follow(request, proc):
    position = 0
    while True:
        done = proc.poll() is not None
        try:
            fd = open_request(request)
            try:
                log = os.open('log', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            finally:
                os.close(fd)
            with os.fdopen(log, 'rb') as handle:
                handle.seek(position)
                chunk = handle.read()
                position += len(chunk)
            if chunk:
                sys.stderr.write(chunk.decode(errors='replace'))
                sys.stderr.flush()
        except (OSError, Refusal):
            pass
        if done:
            return
        time.sleep(0.2)

def read_receipt(request):
    fd = open_request(request)
    try:
        return strict_loads(read_bounded('receipt.json', STATUS_LIMIT, dir_fd=fd)[0])
    finally:
        os.close(fd)

def launch(args, data=None):
    request = stage_request(data)
    python, script = checked(sys.executable), checked(Path(__file__).resolve())
    command = [tool('systemd-run'), f'--unit={UNIT}', '--wait', '--collect', '--quiet', '--no-ask-password',
               '-p', 'KillMode=control-group', '-p', 'TimeoutStopSec=5min', '-p', 'RuntimeMaxSec=6h',
               '-p', 'WorkingDirectory=/', '-p', 'StandardOutput=journal', '-p', 'StandardError=journal',
               '-p', f'Environment=PATH={TOOLS}:/nix/var/nix/profiles/default/bin',
               '-p', f'ExecStopPost=-{python} {script} publish-status --idle',
               '--', python, script, '_worker', *[checked(item) for item in args], '--request', request]
    finished = False
    try:
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors)
            follow(request, proc)
            finished = True
            errors.seek(0)
            message = errors.read().decode(errors='replace')
        receipt = None
        with contextlib.suppress(OSError, ValueError, Refusal):
            receipt = read_receipt(request)
        if proc.returncode == 1 and re.search(r'already loaded|UnitExists|already exists', message):
            return BUSY_EXIT, None
        if message.strip():
            sys.stderr.write(message)
        return proc.returncode, receipt
    finally:
        if finished:
            shutil.rmtree(request_dir(request), ignore_errors=True)

def run_change(kind, who, proposal, number, digest, expect_target=''):
    return launch(['apply', '--kind', kind, '--who', who, '--sha256', sha256(proposal), '--generation', str(number),
                   '--digest', digest, *(['--expect-target', str(expect_target)] if expect_target else [])], proposal)

def describe_journal():
    try:
        base_fd = open_dir(STATE_DIR)
    except (OSError, Refusal):
        return 'none', None, None
    try:
        try:
            state_fd = open_state()
        except FileNotFoundError:
            return 'none', None, None
        except Exception:
            return 'unknown', None, directory_token(base_fd)
        try:
            return consent_identity(base_fd, state_fd)
        finally:
            os.close(state_fd)
    finally:
        os.close(base_fd)

def recover_interactive(ask=None):
    ask = ask or input
    state, record, observed = describe_journal()
    if state == 'none':
        problem = mismatch_text()
        if problem:
            print(problem)
        return None
    if state == 'unknown':
        print('The record of the last update cannot be used, so nothing was changed. It is in /var/lib/oninix/transaction.')
        choices = {'a': 'archive'}
        prompt = '[a] set the record and its saved files aside together (renamed, not deleted), anything else leaves it: '
        identity = observed
    else:
        outcome = f'failed: {record["error"]}' if record['failed'] else 'was interrupted'
        print(f'Record {record["id"]}: the update ({record["kind"]}, started {stamp(record["started"])}) {outcome}. '
              f'It changes {", ".join(record["files"])} and switches to {record["target"]}. '
              f'The previous system is generation {record["previousGeneration"]}.')
        choices = {'r': 'retry', 'w': 'rebuild', 'b': 'back', 's': 'restore', 'k': 'keep', 'a': 'archive'}
        prompt = ('[r] retry the same target, [w] rebuild the same change (if the target was lost), [b] go back to the previous '
                  'generation, [s] restore the files in /etc/nixos only, [k] keep the current system and close the record, '
                  '[a] set the record aside, anything else leaves it: ')
        identity = observed
    if not sys.stdin.isatty():
        raise RuntimeError('Run sudo oninix-maintenance recover from a terminal.')
    action = choices.get(ask(prompt).strip().lower())
    if not action:
        return 'left'
    code, _ = launch(['recover', '--action', action, '--id', identity])
    if code == KEEP_EXIT and action == 'keep':
        follow_up = {'s': 'restore', 'k': 'keep-anyway'}.get(ask('[s] restore the old files first, [k] close the record anyway, anything else leaves it: ').strip().lower())
        if not follow_up:
            return 'left'
        action = follow_up
        code, _ = launch(['recover', '--action', action, '--id', identity])
    if code:
        raise RuntimeError(f'Recovery did not finish (exit {code}). Check the running system and system profile, '
                           'then run sudo oninix-maintenance recover again.')
    return action

LAYER_JOURNAL = 'layer-journal.json'
LAYER_BACKUP = 'layer-backup'

def layer_generation(profile):
    try:
        parts = os.readlink(profile).split('-')
    except OSError:
        return None
    return int(parts[-2]) if len(parts) >= 3 and parts[-2].isdigit() and parts[-1] == 'link' else None

def layer_nix():
    return shutil.which('nix') or '/nix/var/nix/profiles/default/bin/nix'

def layer_rollback(profile, number):
    result = subprocess.run([layer_nix(), '--extra-experimental-features', 'nix-command flakes', 'profile', 'rollback',
                             '--profile', str(profile), '--to', str(number)],
                            stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        tail = ' | '.join(clean(line) for line in (result.stderr or '').splitlines() if line.strip())[-300:]
        raise ToolError(f'nix profile rollback failed (exit {result.returncode})' + (f': {tail}' if tail else ''))
    if layer_generation(profile) != number:
        raise RuntimeError(f'The profile is not back at generation {number}.')

def layer_check(profile):
    if (Path(profile).parent / LAYER_JOURNAL).exists():
        raise RuntimeError('An earlier layer change did not finish. Run oninix-maintenance recover.')

def layer_begin(profile, who, file, new):
    folder = Path(profile).parent
    old = Path(file).read_bytes()
    atomic_write(folder / LAYER_BACKUP, old, mode=0o600, fsync=True, fsync_parent=True)
    atomic_write(folder / LAYER_JOURNAL, json.dumps({
        'schema': 1, 'who': who, 'file': str(file), 'generation': layer_generation(profile), 'before': sha256(old),
        'after': sha256(new), 'started': time.time()}), mode=0o600, fsync=True, fsync_parent=True)

def layer_guarded_restore(file, written, old):
    file = Path(file)
    if not file.exists() or sha256(file.read_bytes()) != sha256(written):
        return False
    atomic_write(file, old, mode=stat.S_IMODE(file.stat().st_mode), fsync=True, fsync_parent=True)
    return True

def layer_end(profile):
    folder = Path(profile).parent
    sync_path(folder)
    sync_store()
    for name in (LAYER_JOURNAL, LAYER_BACKUP):
        with contextlib.suppress(FileNotFoundError):
            (folder / name).unlink()
    sync_path(folder)

def layer_restore(profile, say_text=print):
    folder = Path(profile).parent
    try:
        record = strict_loads((folder / LAYER_JOURNAL).read_bytes())
        number, file = record['generation'], Path(record['file'])
        before, after = record['before'], record['after']
        if not (is_int(number, 0, 10**9) and HEX64.fullmatch(before) and HEX64.fullmatch(after)):
            raise ValueError('invalid record')
    except FileNotFoundError:
        say_text('There is no unfinished layer change.')
        return
    except Exception as error:
        raise RuntimeError(f'The layer record cannot be used ({error}). Move {folder / LAYER_JOURNAL} aside to continue.') from None
    now = sha256(file.read_bytes()) if file.exists() else None
    if now == after and now != before:
        backup = (folder / LAYER_BACKUP).read_bytes()
        if sha256(backup) != before:
            raise RuntimeError('The layer backup does not match its record.')
        atomic_write(file, backup, mode=stat.S_IMODE(file.stat().st_mode), fsync=True, fsync_parent=True)
    elif now != before:
        say_text(f'{file.name} was edited since the change, so I left it as it is.')
    if layer_generation(profile) != number:
        layer_rollback(profile, number)
    layer_end(profile)
    say_text(f'The profile is back at generation {number}.')

@contextlib.contextmanager
def interrupts_as_errors():
    def stop(signum, frame):
        raise KeyboardInterrupt
    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)

def read_proposal():
    data = sys.stdin.buffer.read(FILE_LIMIT + 1)
    if len(data) > FILE_LIMIT:
        raise Refusal('The proposal is too large.')
    return data

def main(args):
    if args[:1] == ['_worker']:
        return worker_main(args[1:])
    if os.geteuid() != 0:
        print('This needs root.', file=sys.stderr)
        return REFUSED_EXIT
    try:
        if args[:1] == ['publish-status']:
            return worker_main(args)
        if args[:1] == ['apply']:
            code, receipt = launch(args, read_proposal())
            if receipt:
                print(json.dumps(receipt))
            return code
    except Refusal as error:
        print(error, file=sys.stderr)
        return error.code
    print('Usage: oninix_system.py apply ...|publish-status', file=sys.stderr)
    return REFUSED_EXIT

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
