import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oninix_release import clean

UNIT = 'oninix-system-apply'
ACTIVATION_UNIT = 'nixos-rebuild-switch-to-configuration.service'
FLAKE_DIR = Path('/etc/nixos')
RUN_DIR = Path('/run/oninix')
STATE_DIR = Path('/var/lib/oninix')
PROFILE = Path('/nix/var/nix/profiles/system')
CURRENT = Path('/run/current-system')
STORE = Path('/nix/store')
ROOT_UID = 0
TRANSACTION = 'transaction'
JOURNAL = 'journal.json'
FILE_LIMIT = 1024 * 1024
STATUS_LIMIT = 4096
BUSY_EXIT, REFUSED_EXIT, STALE_EXIT, RECOVER_EXIT = 75, 2, 3, 4
KINDS = ('update', 'settings', 'undo')
WHO = ('update', 'spirit', 'recover')
UNFINISHED = ('none', 'interrupted', 'failed', 'unknown')
TRACKED = ('flake.nix', 'flake.lock', 'settings.nix')
KIND_FILE = {'update': 'flake.lock', 'settings': 'settings.nix', 'undo': 'settings.nix'}
JOURNAL_KEYS = {'schema', 'kind', 'who', 'target', 'previousGeneration', 'files', 'started', 'finished', 'failed', 'error'}
SAFE_BUILD = ['--option', 'pure-eval', 'true', '--option', 'allow-import-from-derivation', 'false',
              '--no-accept-flake-config', '--no-update-lock-file']

class Busy(RuntimeError):
    pass

class Refusal(RuntimeError):
    def __init__(self, message, code=REFUSED_EXIT):
        super().__init__(message)
        self.code = code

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

def open_dir(path, parent_fd=None, create=False, private=False):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    if create:
        try:
            os.mkdir(path, 0o700 if private else 0o755, dir_fd=parent_fd)
        except FileExistsError:
            pass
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

def replace_file(dir_fd, name, data, mode):
    temporary = f'.{name}.oninix-new'
    with contextlib.suppress(FileNotFoundError):
        os.unlink(temporary, dir_fd=dir_fd)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            os.fchmod(handle.fileno(), mode)
            os.fchown(handle.fileno(), ROOT_UID, -1)
            handle.flush()
            os.fsync(handle.fileno())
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

def flake_digest(path_or_fd, check=False):
    digest = hashlib.sha256()
    opened = None
    if isinstance(path_or_fd, int):
        fd = path_or_fd
    else:
        fd = opened = os.open(path_or_fd, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for name in TRACKED:
            try:
                data = read_trusted(fd, name, optional=True)[0] if check else read_bounded(name, FILE_LIMIT, dir_fd=fd)[0]
            except FileNotFoundError:
                data = None
            digest.update(name.encode() + b'\0' + (b'absent' if data is None else sha256(data).encode()) + b'\0')
    finally:
        if opened is not None:
            os.close(opened)
    return digest.hexdigest()

def generation(profile=None):
    try:
        parts = os.readlink(Path(profile or PROFILE)).split('-')
    except OSError:
        return None
    return int(parts[1]) if len(parts) == 3 and parts[1].isdigit() and parts[2] == 'link' else None

def generation_link(number):
    return PROFILE.parent / f'{PROFILE.name}-{number}-link'

def verify_toplevel(target):
    path = Path(target).resolve(strict=True)
    if path.parent != STORE or not path.is_dir() or not (path / 'nixos-version').is_file() \
            or not os.access(path / 'bin/switch-to-configuration', os.X_OK):
        raise Refusal(f'{target} is not a NixOS system in the store.')
    return path

def valid_journal(record):
    try:
        files = record['files']
        return (set(record) == JOURNAL_KEYS and record['schema'] == 1 and record['kind'] in KINDS and record['who'] in WHO
                and isinstance(record['target'], str) and isinstance(record['previousGeneration'], int)
                and not isinstance(record['previousGeneration'], bool) and record['previousGeneration'] >= 0
                and isinstance(files, dict) and files and set(files) <= {'flake.lock', 'settings.nix'}
                and all(isinstance(item, dict) and set(item) == {'before', 'after', 'mode'}
                        and all(item[key] is None or (isinstance(item[key], str) and len(item[key]) == 64) for key in ('before', 'after'))
                        and item['after'] is not None and isinstance(item['mode'], int) and 0 <= item['mode'] <= 0o7777
                        for item in files.values())
                and isinstance(record['started'], (int, float)) and (record['finished'] is None or isinstance(record['finished'], (int, float)))
                and isinstance(record['failed'], bool) and isinstance(record['error'], str))
    except (KeyError, TypeError):
        return False

def load_journal(state_fd):
    try:
        data, info = read_bounded(JOURNAL, FILE_LIMIT, dir_fd=state_fd)
    except FileNotFoundError:
        return 'none', None
    except OSError:
        return 'unknown', None
    try:
        record = json.loads(data)
    except ValueError:
        return 'unknown', None
    if not trusted(info) or not isinstance(record, dict) or not valid_journal(record):
        return 'unknown', None
    return ('none' if record['finished'] else 'unfinished'), record

def save_journal(state_fd, record):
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
    except (OSError, Refusal):
        return 'unknown'
    try:
        state, record = load_journal(state_fd)
    finally:
        os.close(state_fd)
    if state == 'unknown':
        return 'unknown'
    if state == 'none':
        return 'none'
    return 'failed' if record['failed'] else 'interrupted'

def publish(busy=False, who=None, since=None):
    RUN_DIR.mkdir(parents=True, exist_ok=True, mode=0o755)
    data = json.dumps({'busy': busy, 'who': who, 'since': since, 'unfinished': classify()}).encode()
    fd = open_dir(RUN_DIR)
    try:
        replace_file(fd, 'status.json', data, 0o644)
    finally:
        os.close(fd)

def read_status(path=None):
    try:
        data = json.loads(read_bounded(Path(path) if path else RUN_DIR / 'status.json', STATUS_LIMIT)[0])
        busy, who, since, unfinished = data['busy'], data['who'], data['since'], data['unfinished']
        if not isinstance(busy, bool) or who not in (None, *WHO) or unfinished not in UNFINISHED:
            return None
        if since is not None and (isinstance(since, bool) or not isinstance(since, int) or not 0 < since < 4 * 10**9):
            return None
        return {'busy': busy, 'who': who, 'since': since, 'unfinished': unfinished}
    except (OSError, ValueError, KeyError, TypeError):
        return None

def unfinished_text(status=None):
    status = status or read_status()
    if not status or status['unfinished'] == 'none':
        return None
    reason = {'interrupted': 'was interrupted', 'failed': 'failed',
              'unknown': 'left a record that cannot be read'}[status['unfinished']]
    return f'The last OniNix update {reason}. Run sudo oninix-maintenance recover to retry it or go back, or choose the previous generation in the boot menu.'

class Lock:
    def __init__(self, who, path):
        self.who = who
        self.path = Path(path)
        self.fd = None

    def holder(self):
        try:
            data = json.loads(os.pread(self.fd, 4096, 0))
            who, pid, since = data['who'], data['pid'], data['since']
            if isinstance(who, str) and isinstance(pid, int) and isinstance(since, (int, float)) and math.isfinite(since) and 0 < since < 4e9:
                return f'{clean(who)[:64]}, process {pid}, since {stamp(since)}'
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            pass
        return None

    def __enter__(self):
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            who = self.holder()
            os.close(self.fd)
            self.fd = None
            raise Busy('Another system change is running' + (f': {who}' if who else '') + '. Wait for it to finish, then try again.') from None
        with contextlib.suppress(OSError):
            os.ftruncate(self.fd, 0)
            os.pwrite(self.fd, json.dumps({'who': self.who, 'pid': os.getpid(), 'since': time.time()}).encode(), 0)
        return self

    def __exit__(self, *_):
        if self.fd is not None:
            with contextlib.suppress(OSError):
                os.ftruncate(self.fd, 0)
            os.close(self.fd)
            self.fd = None

def rebuild_switch(target):
    subprocess.run(['nixos-rebuild', 'switch', '--store-path', str(target)], check=True)

def activation_running():
    return subprocess.run(['systemctl', 'is-active', '--quiet', ACTIVATION_UNIT], stdin=subprocess.DEVNULL).returncode == 0

def build_system(snapshot):
    link = Path(snapshot) / 'system-result'
    subprocess.run(['nix', 'build', *SAFE_BUILD, '--out-link', str(link),
                    f'path:{snapshot}#nixosConfigurations.oninix.config.system.build.toplevel'], check=True, stdin=subprocess.DEVNULL)
    return verify_toplevel(link.resolve(strict=True))

def copy_tree(dir_fd, destination):
    Path(destination).mkdir(mode=0o700, exist_ok=True)
    for entry in os.scandir(dir_fd):
        if entry.name in ('.git', 'result') or entry.name.startswith('.') and entry.name.endswith('.oninix-new'):
            continue
        if entry.is_dir(follow_symlinks=False):
            child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)
            try:
                if os.fstat(child).st_uid != ROOT_UID or os.fstat(child).st_mode & 0o022:
                    raise Refusal(f'{entry.name} must belong to root and not be writable by others.')
                copy_tree(child, Path(destination) / entry.name)
            finally:
                os.close(child)
        elif entry.is_file(follow_symlinks=False):
            data = read_trusted(dir_fd, entry.name)[0]
            (Path(destination) / entry.name).write_bytes(data)
        else:
            raise Refusal(f'{entry.name} is neither a plain file nor a directory.')

def snapshot_digest(root):
    digest = hashlib.sha256()
    for name in TRACKED:
        path = Path(root) / name
        data = path.read_bytes() if path.is_file() else None
        digest.update(name.encode() + b'\0' + (b'absent' if data is None else sha256(data).encode()) + b'\0')
    return digest.hexdigest()

def guard(state_fd):
    state, record = load_journal(state_fd)
    if state != 'none' or activation_running():
        raise Refusal('An earlier update is unfinished or still activating. Run sudo oninix-maintenance recover.', RECOVER_EXIT)

def write_state(state_fd, record, backups):
    for name, data in backups.items():
        replace_file(state_fd, 'backup-' + name, data, 0o600)
    save_journal(state_fd, record)

def apply(options, proposal):
    name = KIND_FILE[options.kind]
    if sha256(proposal) != options.sha256 or len(proposal) > FILE_LIMIT:
        raise Refusal('The proposal does not match its checksum.')
    dir_fd = open_dir(FLAKE_DIR)
    state_fd = open_state(create=True)
    try:
        guard(state_fd)
        if generation() != options.generation or PROFILE.resolve() != CURRENT.resolve():
            raise Refusal('The system changed since the preview. Run the request again.', STALE_EXIT)
        before, info = read_trusted(dir_fd, name, optional=True)
        if flake_digest(dir_fd, check=True) != options.digest:
            raise Refusal('The system changed since the preview. Run the request again.', STALE_EXIT)
        with tempfile.TemporaryDirectory(prefix='apply-', dir=RUN_DIR) as work:
            snapshot = Path(work) / 'flake'
            copy_tree(dir_fd, snapshot)
            if snapshot_digest(snapshot) != options.digest:
                raise Refusal('The system changed since the preview. Run the request again.', STALE_EXIT)
            (snapshot / name).write_bytes(proposal)
            target = build_system(snapshot)
            if read_trusted(dir_fd, name, optional=True)[0] != before:
                raise Refusal('The system changed since the preview. Run the request again.', STALE_EXIT)
            mode = stat.S_IMODE(info.st_mode) if info else 0o644
            record = {'schema': 1, 'kind': options.kind, 'who': options.who, 'target': str(target),
                      'previousGeneration': generation(), 'started': time.time(), 'finished': None, 'failed': False,
                      'error': '', 'files': {name: {'before': None if before is None else sha256(before),
                                                     'after': sha256(proposal), 'mode': mode}}}
            write_state(state_fd, record, {name: before} if before is not None else {})
            replace_file(dir_fd, name, proposal, mode)
            try:
                rebuild_switch(target)
            except Exception as error:
                record['failed'] = True
                record['error'] = clean(str(error))[:300] or type(error).__name__
                save_journal(state_fd, record)
                print(f'The switch failed: {record["error"]}', file=sys.stderr)
                try:
                    notes = go_back(dir_fd, state_fd, record)
                    print('The previous system was restored.' + ''.join(' ' + note for note in notes), file=sys.stderr)
                except Exception as second:
                    print(f'Going back also failed: {second}. Run sudo oninix-maintenance recover.', file=sys.stderr)
                raise Refusal('The update did not complete.') from None
            record['finished'] = time.time()
            save_journal(state_fd, record)
    finally:
        os.close(state_fd)
        os.close(dir_fd)

def current_sha(dir_fd, name):
    data = read_trusted(dir_fd, name, optional=True)[0]
    return None if data is None else sha256(data)

def go_back(dir_fd, state_fd, record):
    target = verify_toplevel(generation_link(record['previousGeneration']))
    plan, notes = [], []
    for name, item in record['files'].items():
        now = current_sha(dir_fd, name)
        if now == item['after'] and now != item['before']:
            if item['before'] is None:
                plan.append((name, None, 0))
            else:
                data = read_trusted(state_fd, 'backup-' + name)[0]
                if sha256(data) != item['before']:
                    raise Refusal(f'The backup of {name} does not match the record.')
                plan.append((name, data, item['mode']))
        elif now != item['before']:
            notes.append(f'{name} was edited since the update, so I left it as it is.')
    rebuild_switch(target)
    for name, data, mode in plan:
        if data is None:
            remove_file(dir_fd, name)
        else:
            replace_file(dir_fd, name, data, mode)
    record['finished'] = time.time()
    save_journal(state_fd, record)
    return notes

def retry(dir_fd, state_fd, record):
    target = verify_toplevel(record['target'])
    for name, item in record['files'].items():
        if current_sha(dir_fd, name) != item['after']:
            raise Refusal(f'{name} is not the file that was reviewed for this update. Go back or run the update again.')
    rebuild_switch(target)
    record['finished'] = time.time()
    record['failed'] = False
    record['error'] = ''
    save_journal(state_fd, record)

def recover_action(action):
    dir_fd = open_dir(FLAKE_DIR)
    state_fd = open_state(create=True)
    try:
        state, record = load_journal(state_fd)
        if activation_running():
            raise Refusal('The system is still activating. Wait and try again.', RECOVER_EXIT)
        if state == 'unknown':
            if action != 'discard':
                raise Refusal('The update record cannot be read. Only discarding it is possible.', RECOVER_EXIT)
            os.rename(JOURNAL, f'{JOURNAL}.unreadable-{int(time.time())}', src_dir_fd=state_fd, dst_dir_fd=state_fd)
            os.fsync(state_fd)
        elif state == 'none':
            print('There is no unfinished update.')
        elif action == 'back':
            for note in go_back(dir_fd, state_fd, record):
                print(note)
        elif action == 'retry':
            retry(dir_fd, state_fd, record)
        else:
            raise Refusal('Choose retry or back.')
    finally:
        os.close(state_fd)
        os.close(dir_fd)

def worker_main(args, stdin=None):
    parser = argparse.ArgumentParser(prog='oninix_system.py', exit_on_error=False)
    commands = parser.add_subparsers(dest='command', required=True)
    change = commands.add_parser('apply')
    change.add_argument('--kind', choices=KINDS, required=True)
    change.add_argument('--who', choices=WHO, required=True)
    change.add_argument('--sha256', required=True)
    change.add_argument('--generation', type=int, required=True)
    change.add_argument('--digest', required=True)
    fix = commands.add_parser('recover')
    fix.add_argument('--action', choices=('retry', 'back', 'discard'), required=True)
    commands.add_parser('publish-status')
    try:
        options = parser.parse_args(args)
    except (argparse.ArgumentError, SystemExit):
        print('Invalid arguments.', file=sys.stderr)
        return REFUSED_EXIT
    if os.geteuid() != 0:
        print('This needs root.', file=sys.stderr)
        return REFUSED_EXIT
    who = options.who if options.command == 'apply' else 'recover'
    RUN_DIR.mkdir(parents=True, exist_ok=True, mode=0o755)
    if options.command == 'publish-status':
        publish()
        return 0
    try:
        with Lock(who, RUN_DIR / 'system.lock'):
            publish(True, who, int(time.time()))
            try:
                if options.command == 'apply':
                    apply(options, (stdin if stdin is not None else sys.stdin.buffer).read(FILE_LIMIT + 1))
                else:
                    recover_action(options.action)
            finally:
                publish()
    except Busy as error:
        print(error, file=sys.stderr)
        return BUSY_EXIT
    except Refusal as error:
        print(error, file=sys.stderr)
        return error.code
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'Failed: {error}', file=sys.stderr)
        return REFUSED_EXIT
    return 0

def unit_active():
    return subprocess.run(['systemctl', 'is-active', '--quiet', UNIT + '.service'], stdin=subprocess.DEVNULL).returncode == 0

def launch(args, data=None):
    command = ['systemd-run', f'--unit={UNIT}', '--wait', '--collect', '--pipe', '--quiet',
               '-p', 'TimeoutStopSec=30min', '-p', 'KillMode=process', '-p', 'WorkingDirectory=/',
               '-p', 'Environment=PATH=/run/current-system/sw/bin:/nix/var/nix/profiles/default/bin',
               '--', sys.executable, str(Path(__file__).resolve()), '_worker', *args]
    code = subprocess.run(command, input=data).returncode
    return BUSY_EXIT if code == 1 and unit_active() else code

def run_change(kind, who, proposal, generation_number, digest):
    return launch(['apply', '--kind', kind, '--who', who, '--sha256', sha256(proposal),
                   '--generation', str(generation_number), '--digest', digest], proposal)

def describe_journal():
    state_fd = open_state()
    try:
        return load_journal(state_fd)
    finally:
        os.close(state_fd)

def recover_interactive(ask=None):
    ask = ask or input
    try:
        state, record = describe_journal()
    except FileNotFoundError:
        state, record = 'none', None
    except (OSError, Refusal):
        state, record = 'unknown', None
    if state == 'none':
        return None
    if state == 'unknown':
        print('The record of the last update cannot be read, so nothing was changed. It is in /var/lib/oninix/transaction.')
        choices, prompt = {'d': 'discard'}, '[d] set the unreadable record aside, anything else leaves it: '
    else:
        files = ', '.join(record['files'])
        print(f'The last update ({record["kind"]}, started {stamp(record["started"])}, {"failed: " + record["error"] if record["failed"] else "interrupted"}) '
              f'was changing {files} and was going to switch to {record["target"]}. The previous system is generation {record["previousGeneration"]}.')
        choices, prompt = {'r': 'retry', 'b': 'back'}, '[r] retry the same target, [b] go back to the previous generation, anything else leaves it: '
    if not sys.stdin.isatty():
        raise RuntimeError('Run sudo oninix-maintenance recover from a terminal.')
    action = choices.get(ask(prompt).strip().lower())
    if not action:
        return 'left'
    code = launch(['recover', '--action', action])
    if code:
        raise RuntimeError(f'Recovery did not finish (exit {code}). The record was kept.')
    return action

def layer_generation(profile):
    try:
        parts = os.readlink(profile).split('-')
    except OSError:
        return None
    return int(parts[-2]) if len(parts) >= 3 and parts[-2].isdigit() and parts[-1] == 'link' else None

def layer_rollback(profile, number):
    subprocess.run(['nix', 'profile', 'rollback', '--profile', str(profile), '--to', str(number)], check=True, stdin=subprocess.DEVNULL)
    if layer_generation(profile) != number:
        raise RuntimeError(f'The profile is not back at generation {number}.')

@contextlib.contextmanager
def interrupts_as_errors():
    def stop(signum, frame):
        raise KeyboardInterrupt
    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)

def main(args):
    if args[:1] == ['_worker']:
        return worker_main(args[1:])
    if os.geteuid() != 0:
        print('This needs root.', file=sys.stderr)
        return REFUSED_EXIT
    if args[:1] == ['apply'] or args[:1] == ['recover'] or args == ['publish-status']:
        return launch(args) if args != ['publish-status'] else worker_main(args)
    print('Usage: oninix_system.py apply|recover|publish-status ...', file=sys.stderr)
    return REFUSED_EXIT

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
