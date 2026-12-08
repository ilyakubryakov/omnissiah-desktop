import fcntl
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oninix_files import read_json, write_json

SYSTEM_DIR = Path(os.environ.get('ONINIX_SYSTEM_STATE', '/var/lib/oninix'))
FILE = 'schema.json'

class Skipped(Exception):
    pass

class Timeout(BaseException):
    pass

def user_dir():
    return Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'oninix'

def validate(steps):
    seen = 0
    for number, name, run in steps:
        if not isinstance(number, int) or number <= seen or not name or not callable(run):
            raise ValueError(f'Migration {number!r} is out of order or incomplete.')
        seen = number

def load(directory):
    data = read_json(Path(directory) / FILE, {}, value_type=dict)
    done = data.get('done') if isinstance(data.get('done'), list) else []
    schema = data.get('schema') if isinstance(data.get('schema'), int) else 0
    failed = data.get('failed') if isinstance(data.get('failed'), dict) else None
    return {'schema': schema, 'done': done, 'failed': failed}

def save(directory, data):
    write_json(Path(directory) / FILE, data, indent=2, newline=True, mode=0o644, fsync=True, fsync_parent=True)

def run(steps, directory, log=lambda text: print(text, file=sys.stderr, flush=True)):
    validate(steps)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / 'migrate.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log('Another migration run is active; skipping.')
            raise Skipped()
        data = load(directory)
        for number, name, step in steps:
            if number <= data['schema']:
                continue
            try:
                step(directory)
            except (Exception, Timeout) as error:
                text = 'timed out' if isinstance(error, Timeout) else str(error)
                data['failed'] = {'id': number, 'name': name, 'error': text[:300], 'at': time.time()}
                save(directory, data)
                log(f'Migration {number} ({name}) failed: {text}')
                if isinstance(error, Timeout):
                    raise
                return data
            data['schema'] = number
            data['failed'] = None
            data['done'].append({'id': number, 'name': name, 'at': time.time()})
            save(directory, data)
            log(f'Migration {number} ({name}) done')
        if data['failed'] and not any(number > data['schema'] for number, _, _ in steps):
            data['failed'] = None
            save(directory, data)
        return data

def failures():
    found = []
    for scope, directory in (('system', SYSTEM_DIR), ('user', user_dir())):
        failed = load(directory)['failed']
        if failed:
            found.append((scope, failed))
    return found
