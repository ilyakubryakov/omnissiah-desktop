"""Public Shelf rows for the OniNix Command Palette.

Only the session holds action keys. Display text is never used as a command.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

from oninix_shelf import CREDENTIAL_MARKER, history_path, is_remote_path

UNSAFE = {'.desktop', '.sh', '.bash', '.zsh', '.exe', '.appimage', '.run', '.cmd', '.bat', '.p12', '.pem', '.key', '.ovpn'}
HISTORY = 'history:'
SECRET_PART = re.compile(
    r'(?:^|[. _-])(?:tokens?|keys?|passw(?:or)?ds?|secret[s]?|credential[s]?|id_rsa|id_ed25519)(?:[. _-]|$)',
    re.I,
)


def secret_name(path):
    return any(SECRET_PART.search(part) or not part.isprintable() for part in Path(path).parts)


def sensitive(text):
    return bool(CREDENTIAL_MARKER.search(str(text)))


def _launch(argv):
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def _read(path):
    try:
        info = path.lstat()
        if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_size <= 1024 * 1024:
            return json.loads(path.read_text())
    except (OSError, ValueError):
        pass
    return None


def _public(item):
    if not isinstance(item, dict) or item.get('sensitive') is not False or item.get('citrix') is True:
        return False
    name, key, expires = item.get('name'), item.get('id'), item.get('expires')
    return (isinstance(name, str) and isinstance(key, str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,79}', key)
            and (expires is None or isinstance(expires, (float, int)) and expires > time.time())
            and not sensitive(name) and not secret_name(Path(name)))


def _shelf_items():
    # Reading the existing snapshots avoids taking the model lock, generating
    # thumbnails, reading text files or writing the shelf while typing.
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR') or '')
    if not runtime.is_absolute():
        return
    snapshot = runtime / 'oninix-desktop/shelf/view.json'
    try:
        snapshot.lstat()
    except FileNotFoundError:
        # The persistent history can precede this login's first live snapshot.
        view = {'items': []}
    except OSError:
        return
    else:
        view = _read(snapshot)
    if not isinstance(view, dict) or not isinstance(view.get('items'), list):
        return
    live = set()
    for item in view['items']:
        if isinstance(item, dict) and isinstance(item.get('id'), str):
            live.add(item['id'])
        if _public(item):
            yield item['id'], item
    state = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    entries = _read(state / 'oninix/shelf/history.json')
    if isinstance(entries, list):
        for item in entries:
            if _public(item) and item['id'] not in live and history_path(item):
                yield HISTORY + item['id'], item


def shelf():
    for key, item in _shelf_items():
        if key.startswith(HISTORY):
            detail = 'Earlier · Put back on Shelf'
        else:
            detail = 'Copy from Shelf' + (' · pinned' if item.get('pinned') else '')
        yield item['name'], detail, key, None


def open_shelf(value, action=None, *, resolve=None):
    resolve = resolve or shutil.which
    # Recheck the latest tags and expiry, including transitions between live
    # and history. Never use a path supplied by the UI.
    item = next((row for key, row in _shelf_items() if key == value), None)
    if not item or action not in (None, 'open'):
        raise ValueError()
    if action == 'open':
        if value.startswith(HISTORY) or not isinstance(item.get('path'), str):
            raise ValueError()
        path = Path(item['path'])
        if (not path.is_absolute() or path.suffix.casefold() in UNSAFE or secret_name(path)
                or sensitive(str(path)) or is_remote_path(path) or path.is_symlink() or not path.is_file()):
            raise ValueError()
        opener = resolve('xdg-open')
        if not opener:
            raise FileNotFoundError('xdg-open')
        _launch([opener, str(path)])
        return
    shelf_bin = resolve('oninix-shelf')
    if not shelf_bin:
        raise FileNotFoundError('oninix-shelf')
    command = 'readd' if value.startswith(HISTORY) else 'copy'
    subprocess.run([shelf_bin, command, item['id']], check=True, timeout=8,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
