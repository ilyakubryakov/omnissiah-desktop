import fcntl
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
import tempfile
import urllib.parse
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
CREDENTIAL_MARKER = re.compile(
    r'(?im)-----BEGIN [A-Z ]*PRIVATE KEY-----|\bBearer\s+\S+|'
    r'\b(?:password|api[_-]?key|secret|access[_-]?token)\s*[:=]\s*\S+'
)
from oninix_files import atomic_write

import oninix_notify

VISIBLE_MAX = 12
PINNED_MAX = 12
BYTES_MAX = 512 * 1024 * 1024
PINNED_BYTES_MAX = 1024 * 1024 * 1024
UNPINNED_TTL = 24 * 3600
ORPHAN_AGE = 10 * 60
PENDING_AGE = 2 * 3600
HISTORY_MAX = 50
TEXT_MAX = 1024 * 1024
TEXT_INLINE = 16 * 1024
DATA_MAX = 64 * 1024 * 1024
OCR_LANGUAGES = os.environ.get('ONINIX_OCR_LANGUAGES', 'eng+rus')
IMAGE_MIMES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
               '.gif': 'image/gif'}
CLIPBOARD_IMAGES = ('.png', '.jpg', '.jpeg', '.webp')
DATA_SUFFIX = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp', 'image/gif': '.gif'}
ADOPT = 'adopt'
SENSITIVE_HINT = 'x-kde-passwordManagerHint'
PATH_PART = re.compile(r'[\w.@+-]+')
AGENTS_SOCKET = 'agents'
PROC = Path('/proc')

class ShelfError(ValueError):
    code = 'error'
    exit_code = 1

class NeedsConfirm(ShelfError):
    code = 'confirm'
    exit_code = 3

    def __init__(self, reasons, action):
        self.reasons = sorted(reasons)
        what = 'looks like a secret'
        super().__init__(f'This item {what}; {action} needs --confirm')

def runtime_dir():
    base = os.environ.get('XDG_RUNTIME_DIR')
    if not base:
        raise ShelfError('The graphical session runtime directory is unavailable')
    path = Path(base) / 'oninix-desktop' / 'shelf'
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path

def state_dir():
    base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    path = base / 'oninix' / 'shelf'
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path

def home():
    return Path(os.environ.get('HOME') or Path.home())

def downloads_dir():
    return home() / 'Downloads'

def downloads_watch_flag():
    return state_dir() / 'watch-downloads'

def downloads_watch_enabled():
    return downloads_watch_flag().exists()

MOUNTINFO_PATH = Path('/proc/self/mountinfo')
REMOTE_FS_TYPES = frozenset({
    'fuse.sshfs', 'sshfs', 'fuse.gvfsd-fuse', 'fuse.rclone', 'fuse.s3fs',
    'fuse.curlftpfs', 'fuse.davfs', 'nfs', 'nfs4', 'cifs', 'smb3', 'smbfs', 'davfs', '9p',
})
THUMB_MAX_DIM = 256
THUMB_INLINE_BYTES = 64 * 1024
THUMB_MAX_PIXELS = 40_000_000
_MOUNTINFO_CACHE = (0.0, None, ())

def _unescape_mountinfo(text):
    return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), text)

def _mounted_filesystems():
    global _MOUNTINFO_CACHE
    ts, cached_path, entries = _MOUNTINFO_CACHE
    now_mono = time.monotonic()
    if cached_path == MOUNTINFO_PATH and now_mono - ts < 2.0:
        return entries
    by_mp = {}
    try:
        raw = MOUNTINFO_PATH.read_text(errors='replace')
    except OSError:
        _MOUNTINFO_CACHE = (now_mono, MOUNTINFO_PATH, ())
        return ()
    for line in raw.splitlines():
        before, sep, after = line.partition(' - ')
        if not sep:
            continue
        bf = before.split()
        af = after.split()
        if len(bf) < 5 or not af:
            continue
        mp = os.path.normpath(_unescape_mountinfo(bf[4]))
        by_mp[mp] = af[0]
    entries = tuple(sorted(by_mp.items(), key=lambda pair: len(pair[0]), reverse=True))
    _MOUNTINFO_CACHE = (now_mono, MOUNTINFO_PATH, entries)
    return entries

def _lexical_remote_mount(norm_path):
    for mp, fstype in _mounted_filesystems():
        if mp == '/':
            match = norm_path.startswith('/')
        else:
            match = norm_path == mp or norm_path.startswith(mp + '/')
        if match:
            if fstype in REMOTE_FS_TYPES or fstype.startswith(('nfs', 'cifs', 'smb')):
                return mp
            return None
    return None

def remote_mount_for(path):
    if not path:
        return None
    raw = str(path)
    if not os.path.isabs(raw):
        raw = os.path.join(os.getcwd(), raw)
    if '..' not in raw.split('/'):
        hit = _lexical_remote_mount(os.path.normpath(raw))
        if hit is not None:
            return hit
    pending = [p for p in raw.split('/') if p and p != '.']
    resolved = []
    symlinks = 0
    while pending:
        part = pending.pop(0)
        if part == '..':
            if resolved:
                resolved.pop()
            continue
        prefix = '/' + '/'.join(resolved + [part])
        hit = _lexical_remote_mount(prefix)
        if hit is not None:
            return hit
        try:
            st = os.lstat(prefix)
        except OSError:
            resolved.append(part)
            continue
        if (st.st_mode & 0o170000) == 0o120000:
            symlinks += 1
            if symlinks > 40:
                return None
            try:
                target = os.readlink(prefix)
            except OSError:
                return None
            target_parts = [p for p in target.split('/') if p and p != '.']
            if os.path.isabs(target):
                resolved = []
            pending = target_parts + pending
            continue
        resolved.append(part)
    final_path = '/' + '/'.join(resolved) if resolved else '/'
    return _lexical_remote_mount(final_path)

def is_remote_path(path):
    return remote_mount_for(path) is not None

def thumbs_dir():
    path = runtime_dir() / 'thumbs'
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path

def thumb_path_for(item_id):
    folder = runtime_dir() / 'thumbs'
    for ext in ('.jpg', '.png'):
        candidate = folder / (item_id + ext)
        if candidate.is_file():
            return candidate
    return None

def remove_thumb(item_id):
    folder = runtime_dir() / 'thumbs'
    for ext in ('.jpg', '.png'):
        try:
            (folder / (item_id + ext)).unlink(missing_ok=True)
        except OSError:
            pass

def make_thumb(source, item_id, *, force=False):
    tmp = None
    try:
        if not source or is_remote_path(source):
            return None, False, False
        src = Path(source)
        src_stat = src.stat()
        if (src_stat.st_mode & 0o170000) != 0o100000:
            return None, False, False
        from PIL import Image, ImageOps
        existing = thumb_path_for(item_id)
        if existing is not None and not force:
            try:
                src_stamp = max(src_stat.st_mtime_ns, src_stat.st_ctime_ns)
                if existing.stat().st_mtime_ns >= src_stamp:
                    return existing, False, False
            except OSError:
                pass
        folder = thumbs_dir()
        try:
            with Image.open(src) as im:
                if im.width * im.height > THUMB_MAX_PIXELS:
                    if existing is not None:
                        remove_thumb(item_id)
                    return None, True, True
                if im.width <= THUMB_MAX_DIM and im.height <= THUMB_MAX_DIM and src_stat.st_size <= THUMB_INLINE_BYTES:
                    if existing is not None:
                        remove_thumb(item_id)
                        return None, True, False
                    return None, False, False
                if im.format == 'JPEG':
                    im.draft('RGB', (THUMB_MAX_DIM * 2, THUMB_MAX_DIM * 2))
                has_alpha = (
                    im.mode in ('RGBA', 'LA', 'PA')
                    or (im.mode == 'P' and 'transparency' in im.info)
                )
                im.thumbnail((THUMB_MAX_DIM, THUMB_MAX_DIM), Image.Resampling.BILINEAR)
                im = ImageOps.exif_transpose(im)
                ext = '.png' if has_alpha else '.jpg'
                target = folder / (item_id + ext)
                candidate_tmp = folder / f'.tmp-{item_id}-{secrets.token_hex(4)}{ext}'
                fd = os.open(candidate_tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                tmp = candidate_tmp
                with os.fdopen(fd, 'wb') as stream:
                    if has_alpha:
                        if im.mode not in ('RGBA', 'LA', 'RGB', 'L'):
                            im = im.convert('RGBA')
                        im.save(stream, 'PNG', optimize=False, compress_level=3)
                    else:
                        if im.mode not in ('RGB', 'L'):
                            im = im.convert('RGB')
                        im.save(stream, 'JPEG', quality=82)
                os.replace(tmp, target)
                tmp = None
                other_ext = '.jpg' if ext == '.png' else '.png'
                (folder / (item_id + other_ext)).unlink(missing_ok=True)
                return target, True, False
        except Image.DecompressionBombError:
            if existing is not None:
                remove_thumb(item_id)
            return None, True, True
    except Exception:
        return None, False, False
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

def _warm_thumbs(entries):
    any_changed = False
    oversized_ids = set()
    cleared_ids = set()
    for item_id, path, force in entries:
        thumb, changed, oversized = make_thumb(path, item_id, force=force)
        if changed:
            any_changed = True
        if oversized:
            oversized_ids.add(item_id)
        elif changed or force:
            cleared_ids.add(item_id)
            if force:
                any_changed = True
    if not any_changed:
        return None
    with Shelf() as shelf:
        for item in shelf.data['items']:
            if item['id'] in oversized_ids:
                item['oversized'] = True
                shelf.remember(item)
            elif item['id'] in cleared_ids and item.get('oversized'):
                item['oversized'] = False
                shelf.remember(item)
        return {row['id']: row for row in shelf.view()['items']}

def inside(path, folder):
    if is_remote_path(path):
        return False
    try:
        return Path(path).resolve().is_relative_to(Path(folder).resolve())
    except (OSError, ValueError):
        return False

def shelf_owned_path(path):
    return inside(path, runtime_dir()) or inside(path, state_dir())

_TOKEN = re.compile(r'^\S{12,200}$')

def looks_secret(text):
    if CREDENTIAL_MARKER.search(text):
        return True
    stripped = text.strip()
    if _TOKEN.match(stripped) and not stripped.startswith(('http://', 'https://')) and not path_like(stripped):
        classes = sum(bool(re.search(p, stripped)) for p in (r'[a-z]', r'[A-Z]', r'\d', r'[^A-Za-z0-9]'))
        return classes >= 3
    return False

def path_like(text):
    if not text.startswith(('/', '~')):
        return False
    try:
        if Path(text).expanduser().exists():
            return True
    except (OSError, ValueError, RuntimeError):
        pass
    rest = text[2:] if text.startswith('~/') else text[1:] if text.startswith('/') else None
    if not rest:
        return False
    parts = rest.rstrip('/').split('/')
    return len(parts) >= 2 and all(PATH_PART.fullmatch(part) for part in parts)

def now():
    return time.time()

def new_id(prefix=''):
    return prefix + secrets.token_hex(4)

def clean_name(name, fallback='Item'):
    name = re.sub(r'[\x00-\x1f\x7f/]', ' ', str(name)).strip().lstrip('.') or fallback
    if len(name) > 120:
        stem, suffix = os.path.splitext(name)
        name = stem[:120 - len(suffix)] + suffix
    return name

def kind_of(path):
    suffix = Path(path).suffix.lower()
    if suffix in IMAGE_MIMES:
        return 'image'
    if suffix == '.txt':
        return 'text'
    return 'file'

def mime_of(path):
    return IMAGE_MIMES.get(Path(path).suffix.lower()) or mimetypes.guess_type(str(path))[0] or 'application/octet-stream'

def tool(name):
    return shutil.which(name) or name

def run(args, data=None, timeout=10, check=True):
    return subprocess.run([str(a) for a in args], input=data, capture_output=True, timeout=timeout, check=check)

QUIET = False

def notify(title, body=''):
    if QUIET or os.environ.get('ONINIX_SHELF_NOTIFY', '1') == '0':
        return
    try:
        oninix_notify.send('-a', 'Shelf', '-i', 'folder-bookmark', '--', title, body, binary=tool('notify-send'),
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass

def public_name(item):
    if item.get('sensitive'):
        return 'Sensitive item'
    return item.get('name') or 'Item'

def size_of(path):
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0

class Shelf:

    def __enter__(self):
        self.lock = (runtime_dir() / 'shelf.lock').open('w')
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.path = state_dir() / 'shelf.json'
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            data = None
        if not isinstance(data, dict):
            data = {'version': 1, 'session': ADOPT, 'items': [], 'stacks': [], 'retired': []}
            self.migrate(data)
        self.data = data
        for key in ('items', 'stacks', 'retired'):
            if not isinstance(data.get(key), list):
                data[key] = []
        data['items'] = [i for i in data['items'] if isinstance(i, dict) and isinstance(i.get('path'), str) and i.get('id')]
        self.history = self.load_history()
        self.history_dirty = False
        self.pending_copies = []
        self.begin_session()
        self.prune()
        self.settle_private()
        self.sweep()
        return self

    def __exit__(self, kind, value, trace):
        try:
            if kind is None:
                self.save()
        finally:
            for path in self.pending_copies:
                try:
                    self.unlink(path)
                except OSError:
                    pass
            self.lock.close()

    def migrate(self, data):
        try:
            old = json.loads((runtime_dir() / 'shelf.json').read_text())
        except (OSError, ValueError):
            return
        if not isinstance(old, list):
            return
        for entry in old:
            if isinstance(entry, dict) and isinstance(entry.get('path'), str) and 'id' not in entry \
                    and Path(entry['path']).is_file():
                data['items'].append(self.make_item(entry['path'], owned=bool(entry.get('owned')),
                                                    origin='screenshot' if entry.get('owned') else 'clipboard'))

    def save(self):
        def write(path, text, mode=None):
            try:
                if path.read_text() == text:
                    return
            except OSError:
                pass
            atomic_write(path, text)
            if mode:
                path.chmod(mode)
        write(self.path, json.dumps(self.data), 0o600)
        self.pending_copies.clear()
        if self.history_dirty:
            write(state_dir() / 'history.json', json.dumps(self.history[:HISTORY_MAX]), 0o600)
        view = self.view()
        write(runtime_dir() / 'view.json', json.dumps(view))
        write(runtime_dir() / 'shelf.json', json.dumps(view['items']))

    def load_history(self):
        try:
            data = json.loads((state_dir() / 'history.json').read_text())
            return [h for h in data if isinstance(h, dict) and h.get('id')] if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def begin_session(self):
        marker = runtime_dir() / 'session'
        try:
            token = marker.read_text().strip()
        except OSError:
            token = ''
        if not token:
            token = secrets.token_hex(8)
            atomic_write(marker, token)
        if self.data.get('session') == token:
            return
        if self.data.get('session') == ADOPT:
            self.data['session'] = token
            return
        for item in self.data['items']:
            if not item.get('pinned'):
                self.forget(item, removed=True)
        self.data['items'] = [i for i in self.data['items'] if i.get('pinned')]
        for kept in self.data['retired']:
            if isinstance(kept, dict) and isinstance(kept.get('path'), str):
                self.unlink(kept['path'])
        self.data['retired'] = []
        for item in self.data['items']:
            item['handed'] = False
        self.data['session'] = token
        self.clean_stacks()

    def make_item(self, path, owned, origin, device=None, sensitive=False, parent=None, name=None, size=None):
        path = Path(path)
        kind = kind_of(path)
        if kind == 'text' and not owned:
            kind = 'file'
        return {'id': new_id(), 'name': name or path.name, 'path': str(path), 'owned': owned,
                'kind': kind, 'mime': mime_of(path), 'size': size_of(path) if size is None else size,
                'added': now(), 'touched': now(), 'pinned': False, 'handed': False, 'origin': origin,
                'device': device, 'sensitive': bool(sensitive),
                'stack': None, 'parent': parent}

    def item_dir(self, item_id, pinned=False, private=False):
        root = runtime_dir() / 'items' if not pinned else state_dir() / ('private' if private else 'items')
        path = root / item_id
        path.parent.mkdir(mode=0o700, exist_ok=True)
        path.mkdir(mode=0o700, exist_ok=True)
        return path

    def home_of(self, item, pinned):
        if not pinned:
            return runtime_dir() / 'items'
        return state_dir() / ('private' if item.get('sensitive') else 'items')

    def relocate(self, item, pinned, defer=None):
        if inside(item['path'], self.home_of(item, pinned)):
            return
        old = item['path']
        target = self.item_dir(item['id'], pinned=pinned,
                               private=pinned and bool(item.get('sensitive'))) / Path(old).name
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
            temp = Path(handle.name)
        try:
            shutil.copyfile(old, temp)
            if defer is not None and not target.exists():
                self.pending_copies.append(target)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
        if item.get('handed'):
            self.data['retired'].append({'path': old, 'size': size_of(old)})
        elif defer is not None:
            defer.append(old)
        else:
            self.unlink(old)
        item['path'] = str(target)
        self.data['retired'] = [r for r in self.data['retired'] if r.get('path') != item['path']]

    def settle_private(self):
        for item in self.data['items']:
            if item.get('pinned') and item.get('owned') and (item.get('sensitive')) \
                    and inside(item['path'], state_dir() / 'items'):
                try:
                    self.relocate(item, pinned=True)
                except OSError:
                    pass

    def unlink(self, path):
        path = Path(path)
        if not shelf_owned_path(path):
            return
        path.unlink(missing_ok=True)
        try:
            path.parent.rmdir()
        except OSError:
            pass

    def drop_file(self, item):
        if not item.get('owned'):
            return
        if item.get('handed'):
            self.data['retired'].append({'path': item['path'], 'size': size_of(item['path'])})
        else:
            self.unlink(item['path'])

    def remove_items(self, items):
        ids = {i['id'] for i in items}
        for item in items:
            self.drop_file(item)
            remove_thumb(item['id'])
            self.forget(item, removed=True)
        self.data['items'] = [i for i in self.data['items'] if i['id'] not in ids]
        self.clean_stacks()

    def insert(self, item):
        self.commit([item])
        return item

    def commit(self, fresh, *, preserve=False):
        unique, seen = [], set()
        for item in fresh:
            if item['id'] not in seen:
                seen.add(item['id'])
                unique.append(item)
        before = list(self.data['items'])
        self.data['items'] = list(reversed(unique)) + [i for i in before if i['id'] not in seen]
        victims, fits = self.plan(keep=seen)
        if (preserve or any(i.get('parent') for i in unique)) and (victims or not fits or len(self.data['items']) > VISIBLE_MAX):
            self.data['items'] = before
            self.discard(unique)
            raise ShelfError('Make space on the shelf first. Original items have been kept.')
        if not fits:
            self.data['items'] = before
            self.discard(unique)
            raise ShelfError('The shelf is full: files handed out stay until logout')
        for item in unique:
            folder = Path(item['path']).parent
            if item.get('owned') and folder.name.startswith('pending-'):
                final = folder.parent / item['id']
                os.rename(folder, final)
                item['path'] = str(final / Path(item['path']).name)
        if victims:
            self.remove_items(victims)
        for item in unique:
            self.remember(item)

    def discard(self, fresh):
        for item in fresh:
            folder = Path(item['path']).parent
            if item.get('owned') and folder.name.startswith('pending-') and inside(folder, runtime_dir()):
                shutil.rmtree(folder, ignore_errors=True)

    def sticky(self, path, resolved=None):
        real = resolved if resolved is not None else str(Path(path).resolve())
        real_mount = remote_mount_for(real)

        def same(candidate):
            if not candidate:
                return False
            if remote_mount_for(candidate) != real_mount:
                return False
            try:
                return str(Path(candidate).resolve()) == real
            except (OSError, ValueError):
                return False
        return any(same(item['path']) and item.get('sensitive') for item in self.data['items']) or any(
            entry.get('sensitive') and (same(entry.get('path')) or any(same(p) for p in entry.get('saved_to') or []))
            for entry in self.history)

    def by_id(self, item_id):
        return next((i for i in self.data['items'] if i['id'] == item_id), None)

    def resolve(self, selectors_, allow_all=False):
        if not selectors_:
            raise ShelfError('No item given')
        chosen = []
        for key in selectors_:
            if key == '*' and allow_all:
                chosen += [i for i in self.data['items'] if not i.get('pinned')]
                continue
            stack = next((s for s in self.data['stacks'] if s['id'] == key), None)
            if stack:
                chosen += [i for i in self.data['items'] if i.get('stack') == key]
                continue
            found = [i for i in self.data['items'] if key in (i['id'], i['path'])]
            if not found:
                raise ShelfError('This item is no longer on the shelf')
            chosen += found
        seen, result = set(), []
        for item in chosen:
            if item['id'] not in seen:
                seen.add(item['id'])
                result.append(item)
        return result

    def runtime_bytes(self):
        live = sum(i['size'] for i in self.data['items'] if i.get('owned') and inside(i['path'], runtime_dir()))
        kept = sum(r.get('size', 0) for r in self.data['retired'] if inside(r.get('path', ''), runtime_dir()))
        return live + kept

    def pinned_bytes(self):
        return sum(i['size'] for i in self.data['items'] if i.get('owned') and inside(i['path'], state_dir()))

    def plan(self, keep=()):
        def in_tmpfs(item):
            return item.get('owned') and inside(item['path'], runtime_dir())
        victims, gone = [], set()

        def oldest(predicate=lambda i: True):
            for item in reversed(self.data['items']):
                if item['id'] not in gone and not item.get('pinned') and item['id'] not in keep and predicate(item):
                    return item
            return None
        while len(self.data['items']) - len(gone) > VISIBLE_MAX:
            victim = oldest()
            if not victim:
                break
            victims.append(victim)
            gone.add(victim['id'])
        total = self.runtime_bytes()
        freed = sum(v['size'] for v in victims if in_tmpfs(v) and not v.get('handed'))
        while total - freed > BYTES_MAX:
            victim = oldest(in_tmpfs)
            if not victim:
                break
            victims.append(victim)
            gone.add(victim['id'])
            if not victim.get('handed'):
                freed += victim['size']
        return victims, not keep or total - freed <= BYTES_MAX

    def enforce(self):
        victims, _ = self.plan()
        if victims:
            self.remove_items(victims)

    def prune(self):
        moment = now()
        gone = [
            i for i in self.data['items']
            if (not i.get('pinned') and moment - i.get('touched', i.get('added', 0)) > UNPINNED_TTL)
            or (not is_remote_path(i['path']) and not Path(i['path']).is_file())
        ]
        if gone:
            self.remove_items(gone)
        self.data['retired'] = [r for r in self.data['retired']
                                if isinstance(r, dict) and Path(r.get('path', '')).exists()]

    def sweep(self):
        referenced = {str(Path(i['path']).parent) for i in self.data['items']}
        referenced |= {str(Path(r['path']).parent) for r in self.data['retired'] if r.get('path')}
        private_ids = {i['id'] for i in self.data['items'] if i.get('sensitive')}
        private_ids |= {h['id'] for h in self.history if h.get('sensitive')}
        moment = now()
        for root in (runtime_dir() / 'items', state_dir() / 'items', state_dir() / 'private'):
            try:
                folders = list(root.iterdir())
            except OSError:
                continue
            for folder in folders:
                if str(folder) in referenced or not folder.is_dir() or folder.is_symlink():
                    continue
                limit = PENDING_AGE if folder.name.startswith('pending-') else ORPHAN_AGE
                if folder.name in private_ids:
                    limit = -1
                try:
                    if moment - folder.stat().st_mtime > limit:
                        shutil.rmtree(folder, ignore_errors=True)
                except OSError:
                    pass
        live_ids = {i['id'] for i in self.data['items']}
        tdir = runtime_dir() / 'thumbs'
        try:
            thumb_entries = list(tdir.iterdir())
        except OSError:
            thumb_entries = []
        for entry in thumb_entries:
            if entry.is_symlink() or not entry.is_file():
                continue
            if entry.name.startswith('.tmp-'):
                try:
                    if moment - entry.stat().st_mtime > ORPHAN_AGE:
                        entry.unlink(missing_ok=True)
                except OSError:
                    pass
            elif entry.stem not in live_ids:
                try:
                    entry.unlink(missing_ok=True)
                except OSError:
                    pass

    def clean_stacks(self):
        used = {i.get('stack') for i in self.data['items']}
        self.data['stacks'] = [s for s in self.data['stacks'] if s['id'] in used]
        valid = {s['id'] for s in self.data['stacks']}
        for item in self.data['items']:
            if item.get('stack') not in valid:
                item['stack'] = None

    def remember(self, item, **changes):
        entry = next((h for h in self.history if h['id'] == item['id']), None)
        if entry is None:
            entry = {'id': item['id'], 'saved_to': []}
            self.history.insert(0, entry)
        entry.update({'name': public_name(item), 'kind': item['kind'], 'origin': item.get('origin'),
                      'device': item.get('device'), 'added': item.get('added'), 'size': item.get('size'),
                      'sensitive': item.get('sensitive', False),
                      'pinned': item.get('pinned', False), 'removed': None})
        lasting = item.get('pinned') or not item.get('owned')
        entry['path'] = item['path'] if lasting else None
        entry.update(changes)
        self.history = self.history[:HISTORY_MAX]
        self.history_dirty = True

    def forget(self, item, removed=False):
        entry = next((h for h in self.history if h['id'] == item['id']), None)
        if entry is not None and removed:
            entry['removed'] = now()
            if item.get('owned') and not item.get('pinned'):
                entry['path'] = None
            self.history_dirty = True

    def row(self, item):
        path = Path(item['path'])
        text = preview = None
        lines = None
        if item['kind'] == 'text':
            try:
                content = path.read_bytes()[:TEXT_INLINE + 1].decode(errors='replace')
            except OSError:
                content = ''
            lines = content.count('\n') + (0 if content.endswith('\n') or not content else 1)
            if not item.get('sensitive'):
                preview = ' '.join(content[:400].split())[:200]
                text = content if len(content) <= TEXT_INLINE else None
        remote = is_remote_path(item['path'])
        thumb = None
        if item['kind'] == 'image':
            if remote or item.get('oversized'):
                thumb = ''
            else:
                cached_thumb = thumb_path_for(item['id'])
                thumb = str(cached_thumb) if cached_thumb is not None else item['path']
        expires = None if item.get('pinned') else round(item.get('touched', item['added']) + UNPINNED_TTL)
        return {'id': item['id'], 'kind': item['kind'], 'name': item['name'], 'path': item['path'],
                'uri': path.as_uri(), 'mime': item.get('mime'), 'size': item.get('size', 0),
                'image': item['kind'] == 'image', 'thumb': thumb, 'remote': remote,
                'added': round(item['added']), 'expires': expires, 'pinned': bool(item.get('pinned')),
                'owned': bool(item.get('owned')), 'handed': bool(item.get('handed')),
                'origin': item.get('origin'), 'device': item.get('device'),
                'sensitive': bool(item.get('sensitive')),
                'stack': item.get('stack'), 'parent': item.get('parent'),
                'collection': item.get('collection'), 'sources': item.get('sources', []),
                'preview': preview, 'text': text, 'lines': lines}

    def stack_row(self, stack):
        members = [i for i in self.data['items'] if i.get('stack') == stack['id']]
        return {'id': stack['id'], 'name': stack['name'], 'created': round(stack['created']),
                'members': [i['id'] for i in members], 'count': len(members),
                'paths': [i['path'] for i in members],
                'uri_list': ''.join(Path(i['path']).as_uri() + '\r\n' for i in members),
                'size': sum(i.get('size', 0) for i in members),
                'pinned': bool(members) and all(i.get('pinned') for i in members),
                'sensitive': any(i.get('sensitive') for i in members)}

    def view(self):
        items = self.data['items']
        return {'version': 1, 'items': [self.row(i) for i in items],
                'stacks': [self.stack_row(s) for s in self.data['stacks']],
                'downloads_watch': downloads_watch_enabled(),
                'capacity': {'items': len(items), 'max_items': VISIBLE_MAX,
                             'bytes': self.runtime_bytes(), 'max_bytes': BYTES_MAX,
                             'pinned': sum(1 for i in items if i.get('pinned')), 'max_pinned': PINNED_MAX,
                             'pinned_bytes': self.pinned_bytes(), 'max_pinned_bytes': PINNED_BYTES_MAX}}

def _copy_in(shelf, source, item_id, name=None):
    target = shelf.item_dir('pending-' + item_id) / clean_name(name or Path(source).name)
    shutil.copyfile(source, target)
    target.chmod(0o600)
    return target

def _write_in(shelf, data, item_id, name):
    target = shelf.item_dir('pending-' + item_id) / clean_name(name)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
    return target

def add_paths(paths, copy=False, origin=None, device=None, sensitive=False):
    origin = origin or ('screenshot' if copy else 'cli')
    sources = []
    for raw in paths:
        source = Path(raw).expanduser()
        if is_remote_path(source):
            raise ShelfError('Save a local copy before adding a remote file.')
        if not source.is_file():
            raise ShelfError('Not a file: ' + source.name)
        st_size = size_of(source)
        if copy and st_size > BYTES_MAX and not shelf_owned_path(source):
            raise ShelfError('Too large for the shelf: ' + source.name)
        resolved = str(source.resolve())
        sources.append((source, resolved, st_size))
    with Shelf() as shelf:
        fresh, rows, thumb_jobs = [], [], []
        try:
            for source, resolved, st_size in sources:
                if shelf_owned_path(source):
                    existing = next(
                        (i for i in shelf.data['items'] if i.get('owned') and str(Path(i['path']).resolve()) == resolved),
                        None,
                    )
                    if existing is None:
                        raise ShelfError('This file belongs to the shelf and is no longer on it')
                    rows.append(existing)
                    continue
                readded_ref = False
                was_secret = shelf.sticky(source, resolved=resolved)
                existing = next((i for i in shelf.data['items'] if not i.get('owned') and i['path'] == resolved), None)
                if existing is not None and not copy:
                    existing['touched'] = now()
                    existing['size'] = st_size
                    item = existing
                    readded_ref = True
                elif copy:
                    item_id = new_id()
                    target = _copy_in(shelf, source, item_id)
                    item = shelf.make_item(target, owned=True, origin=origin, device=device)
                    item['id'] = item_id
                else:
                    item = shelf.make_item(resolved, owned=False, origin=origin, device=device, size=st_size)
                secret = False
                if source.suffix.lower() == '.txt' and item['size'] <= TEXT_MAX:
                    secret = looks_secret(Path(item['path']).read_bytes().decode(errors='replace'))
                item['sensitive'] = bool(item.get('sensitive') or sensitive or secret or was_secret)
                fresh.append(item)
                rows.append(item)
                if item.get('kind') == 'image':
                    thumb_jobs.append((item, readded_ref))
            shelf.commit(fresh)
        except BaseException:
            shelf.discard(fresh)
            raise
        out_rows = [shelf.row(i) for i in rows]
        warm = [(i['id'], i['path'], force) for i, force in thumb_jobs]
    if warm:
        updated = _warm_thumbs(warm)
        if updated:
            out_rows = [updated.get(r['id'], r) for r in out_rows]
    return out_rows

def add_text(data, name=None, origin='text', parent=None, sensitive=None):
    if len(data) > TEXT_MAX:
        raise ShelfError('Text is too long for the shelf (1 MB at most)')
    text = data.decode('utf-8', errors='replace') if isinstance(data, bytes) else data
    if not text.strip():
        raise ShelfError('No text to add')
    secret = looks_secret(text) if sensitive is None else sensitive
    title = clean_name(name or time.strftime('Text %H.%M.%S'))
    if not title.lower().endswith('.txt'):
        title += '.txt'
    with Shelf() as shelf:
        item_id = new_id()
        target = _write_in(shelf, text.encode(), item_id, title)
        item = shelf.make_item(target, owned=True, origin=origin, sensitive=secret, parent=parent)
        item['id'] = item_id
        return shelf.row(shelf.insert(item))

def clipboard_types():
    try:
        done = run([tool('wl-paste'), '--list-types'], timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode(errors='replace').split() if done.returncode == 0 else None

def add_text_from_clipboard(name=None):
    before = clipboard_types()
    if before is None:
        raise ShelfError('Cannot read the clipboard')
    if SENSITIVE_HINT in before:
        raise ShelfError('A password manager copy stays off the shelf')
    try:
        done = run([tool('wl-paste'), '--no-newline', '--type', 'text'], timeout=5, check=False)
    except subprocess.TimeoutExpired:
        raise ShelfError('Reading the clipboard timed out') from None
    after = clipboard_types()
    if after is None:
        raise ShelfError('Cannot read the clipboard')
    if SENSITIVE_HINT in after:
        raise ShelfError('A password manager copy stays off the shelf')
    if done.returncode or not done.stdout:
        raise ShelfError('No text to add')
    return add_text(done.stdout, name, origin='clipboard')

def add_data(data, mime, name=None, *, screenshot=False):
    mime = (mime or '').split(';')[0].strip().lower()
    if mime.startswith('text/') and mime != 'text/uri-list':
        return [add_text(data, name, origin='drop')]
    if mime == 'text/uri-list':
        return add_uri_list(data)
    suffix = DATA_SUFFIX.get(mime)
    if not suffix:
        raise ShelfError('The shelf takes pictures, text and files')
    if not data or len(data) > DATA_MAX:
        raise ShelfError('The dropped picture is empty or too large')
    title = clean_name(name or time.strftime('Screenshot %H.%M.%S' if screenshot else 'Dropped %H.%M.%S'))
    if not title.lower().endswith(suffix):
        title += suffix
    with Shelf() as shelf:
        item_id = new_id()
        target = _write_in(shelf, data, item_id, title)
        item = shelf.make_item(target, owned=True, origin='screenshot' if screenshot else 'drop')
        item['id'] = item_id
        row = shelf.row(shelf.insert(item))
        final_path = item['path']
    updated = _warm_thumbs([(item_id, final_path, False)])
    return [updated.get(row['id'], row) if updated else row]

def add_uri_list(data, origin='drop'):
    files, links = [], []
    for line in data.decode(errors='replace').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = urllib.parse.urlsplit(line)
        if parts.scheme == 'file' and parts.netloc in ('', 'localhost'):
            path = Path(urllib.parse.unquote(parts.path))
            if path.is_file():
                files.append(str(path))
        elif parts.scheme in ('http', 'https'):
            links.append(line)
    added = []
    if files:
        added += add_paths(list(reversed(files[:VISIBLE_MAX])), origin=origin)
    for link in links[:VISIBLE_MAX]:
        host = urllib.parse.urlsplit(link).hostname or 'Link'
        added.append(add_text(link + '\n', name='Link ' + host, origin=origin))
    if not added:
        raise ShelfError('Nothing to add: the drop had no files, pictures or text')
    return added

def add_clip(data):
    paths = []
    for line in data.decode(errors='replace').splitlines():
        line = line.strip()
        if not line.startswith('file://'):
            continue
        uri = urllib.parse.urlsplit(line)
        if uri.netloc not in ('', 'localhost') or not uri.path.startswith('/'):
            continue
        path = Path(urllib.parse.unquote(uri.path))
        if path.is_file() and not shelf_owned_path(path):
            paths.append(str(path))
    if paths:
        return add_paths(list(reversed(paths[:VISIBLE_MAX])), origin='clipboard')
    return []

def readd(history_id):
    with Shelf() as shelf:
        entry = next((h for h in shelf.history if h['id'] == history_id), None)
        if entry and shelf.by_id(history_id):
            return [shelf.row(shelf.by_id(history_id))]
    if not entry:
        raise ShelfError('Not in the shelf history')
    for candidate in [entry.get('path')] + list(reversed(entry.get('saved_to') or [])):
        if candidate and Path(candidate).is_file():
            return add_paths([candidate], origin='history',
                             sensitive=entry.get('sensitive', False))
    raise ShelfError('This file is gone; only its name is in the history')

def remove(keys):
    with Shelf() as shelf:
        items = shelf.resolve(keys, allow_all=True)
        shelf.remove_items(items)
        return {'removed': [i['id'] for i in items]}

def mark_handed(items):
    for item in items:
        item['handed'] = True

def handed(keys):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        mark_handed(items)
        return {'handed': [i['id'] for i in items]}

def copy(keys):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        mark_handed(items)
        rows = [dict(i) for i in items]
    hidden = ['--sensitive'] if any(r.get('sensitive') for r in rows) else []
    if len(rows) == 1 and rows[0]['kind'] == 'image' and Path(rows[0]['path']).suffix.lower() in CLIPBOARD_IMAGES:
        command, data, what = ['wl-copy', *hidden, '--type', rows[0]['mime']], Path(rows[0]['path']).read_bytes(), 'image'
    elif len(rows) == 1 and rows[0]['kind'] == 'text':
        command = ['wl-copy', *hidden, '--type', 'text/plain;charset=utf-8']
        data, what = Path(rows[0]['path']).read_bytes(), 'text'
    else:
        command = ['wl-copy', *hidden, '--type', 'text/uri-list']
        data, what = ''.join(Path(r['path']).as_uri() + '\r\n' for r in rows).encode(), 'uris'
    subprocess.run([tool(command[0])] + command[1:], input=data, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=6, check=True)
    return {'copied': [r['id'] for r in rows], 'as': what}

def pin(keys, confirm=False, collection=None):
    if collection is not None:
        collection = clean_name(collection, '')[:48]
        if not collection or looks_secret(collection):
            raise ShelfError('Use a short, non-sensitive collection name')
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        reasons = {r for i in items if not i.get('pinned') for r in ('sensitive',) if i.get(r)}
        if reasons and not confirm:
            raise NeedsConfirm(reasons, 'keeping it on disk')
        fresh = [i for i in items if not i.get('pinned')]
        if sum(1 for i in shelf.data['items'] if i.get('pinned')) + len(fresh) > PINNED_MAX:
            raise ShelfError(f'At most {PINNED_MAX} items stay pinned')
        extra = sum(i['size'] for i in fresh if i.get('owned') and not inside(i['path'], state_dir()))
        if shelf.pinned_bytes() + extra > PINNED_BYTES_MAX:
            raise ShelfError('Pinned items are limited to 1 GB')
        old_paths = []
        for item in fresh:
            if item.get('owned'):
                shelf.relocate(item, pinned=True, defer=old_paths)
            item['pinned'] = True
            shelf.remember(item)
        if collection:
            for item in items:
                item['collection'] = collection
                shelf.remember(item)
        if old_paths:
            shelf.save()
            for old in old_paths:
                shelf.unlink(old)
        return {'pinned': [shelf.row(i) for i in items]}

def unpin(keys):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        need = sum(i['size'] for i in items if i.get('pinned') and i.get('owned')
                   and not inside(i['path'], runtime_dir()))
        if need and shelf.runtime_bytes() + need > BYTES_MAX:
            raise ShelfError('Free space on the Shelf before unpinning these files.')
        old_paths = []
        for item in items:
            if item.get('pinned'):
                if item.get('owned'):
                    shelf.relocate(item, pinned=False, defer=old_paths)
                item['pinned'] = False
                item.pop('collection', None)
                item['touched'] = now()
                shelf.remember(item)
        if old_paths:
            shelf.save()
            for old in old_paths:
                shelf.unlink(old)
        return {'unpinned': [i['id'] for i in items]}

def stack(keys, name=None):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        if len(items) < 2:
            raise ShelfError('A stack needs at least two items')
        stack_id = new_id('s-')
        title = clean_name(name or time.strftime('Stack %H.%M'), 'Stack')
        shelf.data['stacks'].append({'id': stack_id, 'name': title, 'created': now()})
        for item in items:
            item['stack'] = stack_id
        shelf.clean_stacks()
        return shelf.stack_row(next(s for s in shelf.data['stacks'] if s['id'] == stack_id))

def unstack(stack_id):
    with Shelf() as shelf:
        if not any(s['id'] == stack_id for s in shelf.data['stacks']):
            raise ShelfError('No such stack')
        for item in shelf.data['items']:
            if item.get('stack') == stack_id:
                item['stack'] = None
        shelf.clean_stacks()
        return {'unstacked': stack_id}

def export_copy(source, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    fd = None
    for _ in range(100):
        temporary = folder / f'.{secrets.token_hex(6)}.shelf.part'
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            break
        except FileExistsError:
            continue
    if fd is None:
        raise ShelfError('No free temporary name in ' + folder.name)
    try:
        with os.fdopen(fd, 'wb') as out, open(source, 'rb') as stream:
            shutil.copyfileobj(stream, out)
            out.flush()
            os.fsync(out.fileno())
        stem, suffix = os.path.splitext(name)
        for number in range(1, 1000):
            target = folder / (name if number == 1 else f'{stem} ({number}){suffix}')
            try:
                os.link(temporary, target)
            except FileExistsError:
                continue
            return target
        raise ShelfError('No free file name in ' + folder.name)
    finally:
        temporary.unlink(missing_ok=True)

def _export(keys, folder_for):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        mark_handed(items)
        rows = [dict(i) for i in items]
    done = []
    for item in rows:
        target = export_copy(item['path'], folder_for(item), item['name'])
        done.append({'id': item['id'], 'path': str(target), 'shown': public_name(item)})
    with Shelf() as shelf:
        for entry in done:
            item = shelf.by_id(entry['id'])
            if item:
                history = next((h for h in shelf.history if h['id'] == item['id']), None)
                saved = (history or {}).get('saved_to') or []
                shelf.remember(item, saved_to=(saved + [entry['path']])[-5:])
    return done

def save(keys):
    def folder(item):
        return home() / ('Pictures/Screenshots' if item['kind'] == 'image' else 'Documents')
    done = _export(keys, folder)
    notify('Saved from the shelf', ', '.join(d.pop('shown') for d in done[:3]))
    for d in done:
        d.pop('shown', None)
    return {'saved': done}

def guard(items, action, confirm):
    reasons = {r for i in items for r in ('sensitive',) if i.get(r)}
    if reasons and not confirm:
        raise NeedsConfirm(reasons, action)

def phones():
    try:
        done = run([tool('kdeconnect-cli'), '--list-available', '--id-name-only'], timeout=8)
    except (OSError, subprocess.SubprocessError):
        return []
    result = []
    for line in done.stdout.decode(errors='replace').splitlines():
        device, _, name = line.strip().partition(' ')
        if device:
            result.append({'id': device, 'name': name or device})
    return result

def to_phone(keys, device=None, confirm=False):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        guard(items, 'to-phone', confirm)
        available = phones()
        if device:
            target = next((p for p in available if device == p['id']), None)
        else:
            target = available[0] if len(available) == 1 else None
            if len(available) > 1:
                raise ShelfError('Several phones are reachable; pick one with --device')
        if not target:
            raise ShelfError('The phone is not reachable over KDE Connect')
        mark_handed(items)
        paths = [i['path'] for i in items]
    for path in paths:
        run([tool('kdeconnect-cli'), '--device', target['id'], '--share', path], timeout=30)
    notify('Sent to ' + target['name'], f'{len(paths)} item(s); they land in the phone downloads')
    return {'sent': [i['id'] for i in items], 'device': target}

def live_agents():
    try:
        done = run([tool('oninix-agents-live')], timeout=15)
        snapshot = json.loads(done.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ShelfError('Cannot read the live agents') from None
    result = []
    for agent in snapshot.get('agents', []):
        if agent.get('kind') == 'interactive' and agent.get('tmux') and re.fullmatch(r'(agy|claude|codex|opencode):\d+', agent.get('id', '')):
            result.append({'id': agent['id'], 'agent': agent.get('agent'), 'label': agent.get('label'),
                           'state': agent.get('state'), 'tmux': agent['tmux']})
    return result

def stat_field(pid, index):
    try:
        stat = (PROC / str(pid) / 'stat').read_text()
        return int(stat.rsplit(')', 1)[1].split()[index])
    except (OSError, ValueError, IndexError):
        return None

def parent_pid(pid):
    return stat_field(pid, 1)

def agent_in_foreground(agent, pane):
    pid = int(agent['id'].split(':', 1)[1])
    group = stat_field(pid, 2)
    return group is not None and group > 0 and stat_field(pane['pid'], 5) == group

def agent_pane(agent):
    pid = int(agent['id'].split(':', 1)[1])
    done = run([tool('tmux'), '-L', AGENTS_SOCKET, 'list-panes', '-s', '-t', '=' + agent['tmux'],
                '-F', '#{pane_id}\t#{pane_pid}\t#{pane_in_mode}\t#{pane_dead}'], timeout=5, check=False)
    if done.returncode:
        raise ShelfError("The agent's terminal session has ended")
    panes = {}
    for line in done.stdout.decode(errors='replace').splitlines():
        fields = line.split('\t')
        if len(fields) == 4 and fields[1].isdigit():
            panes[int(fields[1])] = {'pane': fields[0], 'pid': int(fields[1]), 'in_mode': fields[2] == '1',
                                     'dead': fields[3] == '1'}
    current = pid
    for _ in range(16):
        if current in panes:
            return panes[current]
        current = parent_pid(current)
        if not current or current <= 1:
            break
    raise ShelfError("Cannot find the agent's pane")

def send_agent(keys, agent_id, dry_run=False, confirm=False):
    agent = next((a for a in live_agents() if a['id'] == agent_id), None)
    if not agent:
        raise ShelfError('This agent is not running in a terminal session')

    def ready_pane():
        pane = agent_pane(agent)
        if pane['dead']:
            raise ShelfError("The agent's pane has exited")
        if pane['in_mode']:
            raise ShelfError("The agent's pane is scrolled back (copy mode); leave it first")
        if not agent_in_foreground(agent, pane):
            raise ShelfError("The agent does not have its pane's keyboard; nothing was sent")
        return pane
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        guard(items, 'send-agent', confirm)
        paths = [i['path'] for i in items]
        text = ' '.join(shlex.quote(p) for p in paths) + ' '
        if re.search(r'[\x00-\x1f\x7f]', text):
            raise ShelfError('A file name has control characters; drag it instead')
        pane = ready_pane()
        target = {'agent': agent['id'], 'label': agent['label'], 'kind': agent['agent'], 'tmux': agent['tmux'],
                  'pane': pane['pane']}
        if dry_run:
            return {'target': target, 'paths': paths}
        mark_handed(items)
        shelf.save()
        pane = ready_pane()
        run([tool('tmux'), '-L', AGENTS_SOCKET, 'send-keys', '-t', pane['pane'], '-l', '--', text], timeout=5)
        return {'target': dict(target, pane=pane['pane']), 'sent': [i['id'] for i in items]}
def ocr(key, tile=False):
    with Shelf() as shelf:
        items = shelf.resolve([key])
        if len(items) != 1 or items[0]['kind'] != 'image':
            raise ShelfError('OCR works on one picture')
        item = dict(items[0])
    done = run([tool('tesseract'), '-l', OCR_LANGUAGES, item['path'], '-'], timeout=90, check=False)
    text = done.stdout.decode(errors='replace').strip()
    if done.returncode or not text:
        raise ShelfError('No text found')
    hidden = looks_secret(text) or bool(item.get('sensitive'))
    subprocess.run([tool('wl-copy')] + (['--sensitive'] if hidden else []) + ['--type', 'text/plain;charset=utf-8'],
                   input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6, check=True)
    result = {'copied': True, 'chars': len(text), 'lines': text.count('\n') + 1, 'sensitive': hidden, 'item': None}
    if tile:
        result['item'] = add_text(text + '\n', name=Path(item['name']).stem + ' (text)', origin='ocr',
                                  parent=item['id'], sensitive=hidden)
    notify('Text copied', f"{result['chars']} characters from {public_name(item)}")
    return result

def annotate(source, output=None, sensitive=False):
    with tempfile.TemporaryDirectory(dir=runtime_dir()) as private:
        env = dict(os.environ, XDG_CACHE_HOME=private, XDG_STATE_HOME=private,
                   OMASNAP_RECENT_DIR=str(Path(private) / 'recent'))
        for flag in ('ONINIX_SHOT_BACKDROP', 'ONINIX_SHOT_SAVE', 'ONINIX_SHOT_POINTER',
                     'ONINIX_CLIP_EDIT', 'ONINIX_SHELF_PRIVATE', 'ONINIX_SHELF_OUTPUT'):
            env.pop(flag, None)
        if output is None:
            original = Path(source)
            if not original.is_file() or original.stat().st_size > DATA_MAX:
                raise ShelfError('Clipboard picture unavailable or too large')
            source = Path(private) / 'clipboard.png'
            shutil.copyfile(original, source)
            env.update(ONINIX_CLIP_EDIT='1', ONINIX_SHOT_SAVE='0',
                       OMASNAP_SCREENSHOT_DIR=str(Path.home() / 'Pictures/Screenshots'))
        else:
            env['ONINIX_SHELF_OUTPUT'] = str(output)
            if sensitive:
                env['ONINIX_SHELF_PRIVATE'] = '1'
        subprocess.run([tool('omasnap'), '--file', str(source)], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=3600, check=False)

def edit(key):
    with Shelf() as shelf:
        items = shelf.resolve([key])
        if len(items) != 1 or items[0]['kind'] != 'image':
            raise ShelfError('Only a picture can be edited')
        item = dict(items[0])
        item_id = new_id()
        name = clean_name(Path(item['name']).stem + ' (edited).png')
        target = shelf.item_dir('pending-' + item_id) / name
    try:
        annotate(item['path'], target, item.get('sensitive'))
    except subprocess.TimeoutExpired:
        pass
    except OSError as exc:
        shutil.rmtree(target.parent, ignore_errors=True)
        raise ShelfError('Omasnap could not open this image') from exc
    if not target.is_file() or target.stat().st_size == 0:
        try:
            target.parent.rmdir()
        except OSError:
            pass
        return {'item': None}
    target.chmod(0o600)
    with Shelf() as shelf:
        new = shelf.make_item(target, owned=True, origin='edit',
                              parent=item['id'], sensitive=bool(item.get('sensitive')))
        new['id'] = item_id
        row = shelf.row(shelf.insert(new))
        final_path = new['path']
    updated = _warm_thumbs([(item_id, final_path, False)])
    return {'item': updated.get(row['id'], row) if updated else row}

def copy_path(keys):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        mark_handed(items)
        paths = [i['path'] for i in items]
        hidden = any(i.get('sensitive') for i in items)
        shelf.save()
    text = '\n'.join(paths)
    subprocess.run([tool('wl-copy')] + (['--sensitive'] if hidden else []) + ['--type', 'text/plain;charset=utf-8'],
                   input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6, check=True)
    notify('Path copied', f'{len(paths)} path(s) on the clipboard')
    return {'copied': [i['id'] for i in items], 'paths': paths}

def zip_items(keys, name=None):
    with Shelf() as shelf:
        items = shelf.resolve(keys)
        stack_name = None
        if len(keys) == 1:
            matched_stack = next((s for s in shelf.data['stacks'] if s['id'] == keys[0]), None)
            if matched_stack:
                stack_name = matched_stack['name']
        base_name = (name or '').strip() or stack_name or time.strftime('Shelf-%Y%m%d-%H%M')
        if not base_name.lower().endswith('.zip'):
            base_name += '.zip'
        archive_name = clean_name(base_name, 'Shelf.zip')
        sources = [(i['path'], clean_name(i['name'], 'file')) for i in items]
        total_bytes = 0
        for src_path, _ in sources:
            try:
                total_bytes += Path(src_path).stat().st_size
            except OSError as exc:
                raise ShelfError('Source file is no longer readable') from exc
        if total_bytes > BYTES_MAX:
            raise ShelfError('The selected files exceed the shelf archive size limit')
        item_id = new_id()
        target = shelf.item_dir('pending-' + item_id) / archive_name
        sensitive = any(i.get('sensitive') for i in items)
        parent = keys[0] if len(keys) == 1 else None
    used_arcnames = set()
    read_total = 0
    try:
        with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for src_path, raw_name in sources:
                arcname = raw_name
                suffix_n = 2
                stem, suffix = os.path.splitext(raw_name)
                while arcname.casefold() in used_arcnames:
                    arcname = f'{stem} ({suffix_n}){suffix}'
                    suffix_n += 1
                used_arcnames.add(arcname.casefold())
                zinfo = zipfile.ZipInfo.from_file(src_path, arcname=arcname)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                with open(src_path, 'rb') as inp, zf.open(zinfo, 'w') as out:
                    while True:
                        chunk = inp.read(1024 * 1024)
                        if not chunk:
                            break
                        read_total += len(chunk)
                        if read_total > BYTES_MAX:
                            raise ShelfError('The selected files exceed the shelf archive size limit')
                        out.write(chunk)
                if target.stat().st_size > BYTES_MAX:
                    raise ShelfError('The archive is too large for the shelf')
        target.chmod(0o600)
        if target.stat().st_size > BYTES_MAX:
            raise ShelfError('The archive is too large for the shelf')
        with Shelf() as shelf:
            new = shelf.make_item(target, owned=True, origin='zip', sensitive=sensitive, parent=parent)
            new['id'] = item_id
            try:
                shelf.commit([new], preserve=True)
            except BaseException:
                shelf.discard([new])
                raise
            row = shelf.row(new)
    except BaseException:
        shutil.rmtree(target.parent, ignore_errors=True)
        raise
    notify('Archive created', f"{public_name(new)} ({len(sources)} files)")
    return {'item': row, 'count': len(sources)}

OPTIMIZE_FORMATS = {'webp': '.webp', 'png': '.png', 'jpg': '.jpg', 'jpeg': '.jpg'}
INPUT_CODERS = {'.png': 'png:', '.jpg': 'jpeg:', '.jpeg': 'jpeg:', '.webp': 'webp:', '.gif': 'gif:'}

def optimize(key, max_dim=1920, fmt=None):
    try:
        max_dim = int(max_dim)
    except (TypeError, ValueError):
        raise ShelfError('--max must be a positive integer') from None
    if max_dim < 64 or max_dim > 8192:
        raise ShelfError('--max must be between 64 and 8192')
    with Shelf() as shelf:
        items = shelf.resolve([key])
        if len(items) != 1 or items[0]['kind'] != 'image':
            raise ShelfError('Optimize works on one picture')
        item = dict(items[0])
        src_path = Path(item['path'])
        before_size = src_path.stat().st_size
        if fmt:
            fmt_key = fmt.lower().lstrip('.')
            if fmt_key not in OPTIMIZE_FORMATS:
                raise ShelfError('Supported formats: webp, png, jpg')
            ext = OPTIMIZE_FORMATS[fmt_key]
        else:
            ext = src_path.suffix.lower()
            if ext not in IMAGE_MIMES or ext == '.gif':
                ext = '.png'
        coder = INPUT_CODERS.get(src_path.suffix.lower())
        if not coder:
            raise ShelfError('Unsupported image format')
        item_id = new_id()
        out_name = clean_name(f"{Path(item['name']).stem} ({max_dim}px){ext}", f'image{ext}')
        target = shelf.item_dir('pending-' + item_id) / out_name
    cmd = [tool('magick'), f'{coder}{src_path}', '-auto-orient', '-resize', f'{max_dim}x{max_dim}>', '-strip']
    if ext in ('.jpg', '.webp'):
        cmd += ['-quality', '85']
    cmd.append(str(target))
    try:
        done = run(cmd, timeout=60, check=False)
        if done.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            raise ShelfError('Image optimization failed')
        target.chmod(0o600)
        after_size = target.stat().st_size
        if after_size > BYTES_MAX:
            raise ShelfError('Optimized image is too large for the shelf')
        with Shelf() as shelf:
            new = shelf.make_item(target, owned=True, origin='optimize',
                                  sensitive=item.get('sensitive', False),
                                  parent=item['id'])
            new['id'] = item_id
            try:
                shelf.commit([new])
            except BaseException:
                shelf.discard([new])
                raise
            row = shelf.row(new)
            final_path = new['path']
        updated = _warm_thumbs([(item_id, final_path, False)])
        if updated:
            row = updated.get(row['id'], row)
    except BaseException:
        shutil.rmtree(target.parent, ignore_errors=True)
        raise
    notify('Picture optimized', f"{public_name(new)} ({after_size // 1024} KB)")
    return {'item': row, 'before': before_size, 'after': after_size}

PREVIEW_TEXT_MAX = 32 * 1024
TEXT_PREVIEW_MIMES = ('text/', 'application/json', 'application/xml', 'application/yaml',
                      'application/x-yaml', 'application/toml', 'application/javascript',
                      'application/x-shellscript')
TEXT_PREVIEW_EXTS = {'.txt', '.md', '.json', '.yaml', '.yml', '.toml', '.nix', '.py', '.js', '.cjs',
                     '.ts', '.qml', '.lua', '.sh', '.zsh', '.bash', '.conf', '.ini', '.cfg', '.log',
                     '.csv', '.xml', '.html', '.css', '.rs', '.go', '.c', '.h', '.cpp', '.java', '.sql'}

def preview_item(key):
    with Shelf() as shelf:
        stack_obj = next((s for s in shelf.data['stacks'] if s['id'] == key), None)
        if stack_obj is not None:
            row = shelf.stack_row(stack_obj)
            members = [shelf.row(i) for i in shelf.data['items'] if i.get('stack') == stack_obj['id']]
            return {'preview': {'id': row['id'], 'kind': 'stack', 'name': row['name'],
                                'count': row['count'], 'size': row['size'],
                                'sensitive': row['sensitive'],
                                'members': [{'id': m['id'], 'name': m['name'], 'kind': m['kind'],
                                             'size': m['size'], 'thumb': m['thumb']} for m in members]}}
        items = shelf.resolve([key])
        if len(items) != 1:
            raise ShelfError('Preview works on one item or stack')
        row = shelf.row(items[0])
    result = {'id': row['id'], 'kind': row['kind'], 'name': row['name'], 'path': row['path'],
              'uri': row['uri'], 'mime': row['mime'], 'size': row['size'], 'thumb': row['thumb'],
              'sensitive': row['sensitive'], 'text': None, 'truncated': False,
              'blocked': None}
    if row['sensitive']:
        result['blocked'] = 'sensitive'
        return {'preview': result}
    if row['kind'] == 'image' or row['remote']:
        return {'preview': result}
    path = Path(row['path'])
    mime = row.get('mime') or ''
    is_text = row['kind'] == 'text' or path.suffix.lower() in TEXT_PREVIEW_EXTS or any(
        mime.startswith(prefix) for prefix in TEXT_PREVIEW_MIMES)
    if is_text and path.is_file():
        try:
            with path.open('rb') as stream:
                raw = stream.read(PREVIEW_TEXT_MAX + 1)
        except OSError:
            return {'preview': result}
        if b'\x00' not in raw[:4096]:
            result['truncated'] = len(raw) > PREVIEW_TEXT_MAX
            result['text'] = raw[:PREVIEW_TEXT_MAX].decode(errors='replace')
    return {'preview': result}

def downloads_watch(action=None):
    flag = downloads_watch_flag()
    if action in (None, 'status'):
        return {'enabled': flag.exists()}
    if action == 'on':
        flag.write_text('1\n')
        flag.chmod(0o600)
    elif action == 'off':
        flag.unlink(missing_ok=True)
    else:
        raise ShelfError('downloads-watch accepts status, on or off')
    with Shelf() as shelf:
        shelf.save()
    return {'enabled': flag.exists()}

def listing():
    with Shelf() as shelf:
        pending = [
            (i['id'], i['path'], False)
            for i in shelf.data['items']
            if i.get('kind') == 'image' and not i.get('oversized') and not is_remote_path(i['path'])
        ]
        view = shelf.view()
    if pending:
        updated = _warm_thumbs(pending)
        if updated is not None:
            with Shelf() as shelf:
                return shelf.view()
    return view

def history():
    def _exists_fast(candidate):
        if not candidate:
            return False
        if is_remote_path(candidate):
            return True
        return Path(candidate).is_file()

    with Shelf() as shelf:
        live = {i['id'] for i in shelf.data['items']}
        rows = []
        for entry in shelf.history:
            row = dict(entry)
            row['live'] = entry['id'] in live
            path = entry.get('path') or next((p for p in reversed(entry.get('saved_to') or []) if _exists_fast(p)), None)
            row['path'] = path if _exists_fast(path) else None
            if row['path'] and entry.get('kind') == 'image':
                row['thumb'] = '' if (entry.get('oversized') or is_remote_path(row['path'])) else row['path']
            else:
                row['thumb'] = None
            rows.append(row)
        return {'history': rows}

def search(text):
    needle = text.casefold().strip()
    if not needle:
        raise ShelfError('Nothing to search for')
    view = listing()
    stacks = {s['id']: s['name'] for s in view['stacks']}
    items = []
    for row in view['items']:
        hay = ' '.join(str(v) for v in (row['name'], stacks.get(row['stack'], ''), row['origin'], row['device'] or '', row.get('collection') or '',
                                        'pinned' if row['pinned'] else ''))
        if row['kind'] == 'text' and not row['sensitive']:
            try:
                hay += ' ' + Path(row['path']).read_bytes()[:64 * 1024].decode(errors='replace')
            except OSError:
                pass
        if needle in hay.casefold():
            items.append(row)
    past = [h for h in history()['history'] if not h['live'] and needle in ' '.join(
        str(h.get(k) or '') for k in ('name', 'origin', 'device', 'kind', 'collection')).casefold()]
    return {'items': items, 'history': past}

ROW_MARK = '⁣'
ROFI_PROMPT = '\U000F1296  Shelf'
ICONS = {'image': 'image-x-generic', 'text': 'text-x-generic', 'file': 'text-x-generic'}

def rofi(argv):
    from html import escape

    retv = int(os.environ.get('ROFI_RETV', '0'))
    info = os.environ.get('ROFI_INFO', '')
    if retv in (1, 10) and info:
        kind, _, key = info.partition(':')
        try:
            if kind == 'live' and retv == 1:
                copy([key])
            elif kind == 'live':
                row = next((i for i in listing()['items'] if i['id'] == key), None)
                if row:
                    subprocess.Popen([tool('xdg-open'), row['path']], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
            elif kind == 'hist':
                readd(key)
        except ShelfError as error:
            notify('Shelf', str(error))
        return 0
    print(f'\0prompt\x1f{ROFI_PROMPT}')
    print('\0message\x1fEnter: copy (history: put back on the shelf)  ·  Shift+Enter: open')
    print('\0no-custom\x1ftrue')
    print('\0use-hot-keys\x1ftrue')
    print('\0markup-rows\x1ftrue')
    view = listing()
    stacks = {s['id']: s['name'] for s in view['stacks']}

    def clean(text):
        return str(text).replace('\0', ' ').replace('\x1f', ' ').replace('\n', ' ')

    def header(title, count):
        return (f'<span size="small" weight="bold" letter_spacing="1024" alpha="72%">'
                f'{escape(title.upper())}</span>  <span size="small" alpha="45%">· {count}</span>')

    live_items = view['items']
    earlier = [entry for entry in history()['history'] if not entry['live'] and entry['path']]
    for row in live_items:
        extra = [x for x in (stacks.get(row['stack']), 'pinned' if row['pinned'] else None,
                             row['device']) if x]
        detail = f'   <span alpha="55%">{escape(clean(" · ".join(extra)))}</span>' if extra else ''
        display = f"  <b>{escape(clean(row['name']))}</b>{detail}"
        icon = (row['thumb'] or ICONS['image']) if row['kind'] == 'image' else ICONS[row['kind']]
        flag = '\x1factive\x1ftrue' if row['pinned'] else ''
        print(f"{ROW_MARK}{clean(row['name'])}\0display\x1f{display}\x1finfo\x1flive:{row['id']}\x1ficon\x1f{icon}{flag}")
    if earlier and live_items:
        print(f"{header('\U000F0954  Earlier', len(earlier))}\0nonselectable\x1ftrue")
    for entry in earlier:
        display = f"  {escape(clean(entry['name']))}   <span alpha=\"50%\">· earlier</span>"
        icon = entry['thumb'] or ICONS.get(entry.get('kind'), 'text-x-generic')
        print(f"{ROW_MARK}{clean(entry['name'])}\0display\x1f{display}\x1finfo\x1fhist:{entry['id']}\x1ficon\x1f{icon}")
    return 0

USAGE = 'Usage: oninix-shelf COMMAND ... (see oninix-shelf --help)'
ACTIONS_WITH_NOTICE = {'add', 'add-text', 'copy', 'copy-path', 'pin', 'unpin', 'stack', 'zip', 'optimize',
                       'send-agent', 'ocr', 'edit', 'save', 'readd', 'remove'}

def take(args, flag, has_value=False):
    if flag not in args:
        return None if has_value else False
    index = args.index(flag)
    if has_value:
        if index + 1 >= len(args):
            raise ShelfError(f'{flag} needs a value')
        value = args[index + 1]
        del args[index:index + 2]
        return value
    del args[index]
    return True

def dispatch(argv, stdin=None):
    stdin = stdin if stdin is not None else sys.stdin.buffer
    if not argv:
        raise ShelfError(USAGE)
    command, args = argv[0], list(argv[1:])
    global QUIET
    take(args, '--json')
    QUIET = take(args, '--quiet')
    if command == 'list':
        return listing()
    if command == 'add':
        copy_flag = take(args, '--copy')
        uri_list = take(args, '--uri-list')
        mime = take(args, '--data', True)
        name = take(args, '--name', True)
        origin = take(args, '--origin', True)
        sensitive_flag = take(args, '--sensitive')
        if uri_list:
            return {'added': add_uri_list(stdin.read(DATA_MAX + 1))}
        if mime:
            return {'added': add_data(stdin.read(DATA_MAX + 1), mime, name,
                                     screenshot=origin == 'screenshot' and mime.split(';')[0].strip().lower() == 'image/png')}
        if args and args[0] == '--':
            args = args[1:]
        if not args:
            raise ShelfError('add needs paths, --uri-list or --data MIME')
        return {'added': add_paths(args, copy=copy_flag, origin=origin, sensitive=sensitive_flag)}
    if command == 'add-text':
        name = take(args, '--name', True)
        if take(args, '--from-clipboard'):
            return {'added': [add_text_from_clipboard(name)]}
        return {'added': [add_text(stdin.read(TEXT_MAX + 1), name)]}
    if command == 'clip':
        if os.environ.get('CLIPBOARD_STATE', 'data') != 'data':
            return {'added': []}
        return {'added': add_clip(stdin.read(256 * 1024))}
    if command == 'remove':
        return remove(args)
    if command == 'handed':
        return handed(args)
    if command == 'copy':
        return copy(args)
    if command == 'copy-path':
        return copy_path(args)
    if command == 'pin':
        confirm = take(args, '--confirm')
        return pin(args, confirm)
    if command == 'collect':
        confirm = take(args, '--confirm')
        name = take(args, '--name', True)
        if name is None:
            raise ShelfError('Choose a collection name')
        return pin(args, confirm, collection=name)
    if command in ('pdf', 'convert', 'cutout', 'read-text'):
        from oninix_shelf_actions import derive
        fmt = take(args, '--format', True)
        return derive(command, args, fmt)
    if command == 'unpin':
        return unpin(args)
    if command == 'stack':
        name = take(args, '--name', True)
        return stack(args, name)
    if command == 'unstack' and len(args) == 1:
        return unstack(args[0])
    if command == 'zip':
        name = take(args, '--name', True)
        if not args:
            raise ShelfError('zip needs one or more items or a stack')
        return zip_items(args, name)
    if command == 'optimize':
        max_dim = take(args, '--max', True) or 1920
        fmt = take(args, '--format', True)
        if len(args) != 1:
            raise ShelfError('optimize needs one picture')
        return optimize(args[0], max_dim=max_dim, fmt=fmt)
    if command == 'preview' and len(args) == 1:
        return preview_item(args[0])
    if command == 'downloads-watch':
        return downloads_watch(args[0] if args else None)
    if command == 'agents':
        return {'agents': live_agents()}
    if command == 'send-agent':
        agent = take(args, '--agent', True)
        dry = take(args, '--dry-run')
        confirm = take(args, '--confirm')
        if not agent:
            raise ShelfError('send-agent needs --agent ID')
        return send_agent(args, agent, dry, confirm)
    if command == 'ocr' and args:
        tile = take(args, '--tile')
        return ocr(args[0], tile)
    if command == 'clip-edit' and len(args) == 1:
        annotate(args[0])
        return {}
    if command == 'edit' and len(args) == 1:
        return edit(args[0])
    if command == 'phones':
        return {'phones': phones()}
    if command == 'link-devices' and not args:
        from oninix_desktop import mobile
        reply = mobile.request('{"action":"status"}')
        return {'link-devices': [{k: d[k] for k in ('id', 'kind', 'name')} for d in reply.get('devices', [])
                                 if d.get('online') is True and all(d.get(k) for k in ('id', 'kind', 'name'))]}
    if command == 'to-link' and len(args) == 1:
        from oninix_shelf_actions import send_link
        return send_link(args[0], stdin.read(4096))
    if command == 'to-phone':
        device = take(args, '--device', True)
        confirm = take(args, '--confirm')
        return to_phone(args, device, confirm)
    if command == 'save':
        return save(args)
    if command == 'history':
        return history()
    if command == 'search':
        if take(args, '--stdin') or not args:
            return search(stdin.read(4096).decode(errors='replace'))
        return search(' '.join(args))
    if command == 'readd' and len(args) == 1:
        return {'added': readd(args[0])}
    raise ShelfError(USAGE)

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (['-h'], ['--help']):
        print('Usage: oninix-shelf list|add|add-text|clip|copy|copy-path|handed|pin|collect|unpin|stack|unstack|zip|optimize|preview|downloads-watch|agents|send-agent|ocr|edit|clip-edit|pdf|convert|cutout|read-text|phones|to-phone|link-devices|to-link|save|history|search|readd|remove|rofi')
        return 0
    if argv[:1] == ['rofi']:
        return rofi(argv[1:])
    quiet = '--quiet' in argv
    try:
        result = dispatch(argv)
    except ShelfError as error:
        payload = {'ok': False, 'error': error.code, 'message': str(error)}
        if isinstance(error, NeedsConfirm):
            payload['reasons'] = error.reasons
        print(json.dumps(payload))
        if not quiet and argv and argv[0] in ACTIONS_WITH_NOTICE:
            notify('Shelf', str(error))
        return error.exit_code
    except (OSError, subprocess.SubprocessError) as error:
        message = 'The action failed' if not isinstance(error, subprocess.TimeoutExpired) else 'The action timed out'
        print(json.dumps({'ok': False, 'error': 'failed', 'message': message}))
        if not quiet and argv and argv[0] in ACTIONS_WITH_NOTICE:
            notify('Shelf', message)
        return 1
    print(json.dumps({'ok': True, **result}, ensure_ascii=False))
    return 0
