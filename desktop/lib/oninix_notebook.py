import ast
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
import ctypes
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import shutil
import subprocess
import time
from urllib.parse import quote
import uuid
from oninix_files import atomic_write, write_json as write_state

import oninix_notify

HOME = Path.home()
STATE = Path(os.environ.get('ONINIX_NOTEBOOK_STATE', str(Path(os.environ.get('XDG_STATE_HOME', HOME / '.local/state')) / 'oninix/notebook')))
DEFAULT_VAULT = HOME / 'Documents/Obsidian'
MAX_NOTE = 512 * 1024

class NotebookError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

def atomic(path, data):
    atomic_write(path, data, fsync_parent=True)

def read_json(name, fallback):
    path = STATE / name
    return json.loads(path.read_text()) if path.exists() else fallback

def write_json(name, value):
    write_state(STATE / name, value, ensure_ascii=False, newline=True, fsync_parent=True)

@contextmanager
def locked():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield

def vault():
    return Path(read_json('settings.json', {}).get('vault', str(DEFAULT_VAULT))).expanduser().resolve()

def sync_client(request):
    """Start the user's native Sync client. Never run a second sync engine."""
    root = vault()
    settings = read_json('settings.json', {})
    active = settings.get('syncVault') == str(root)
    if request.get('enabled') is False:
        settings.pop('syncVault', None)
        write_json('settings.json', settings)
        active = False
    if not active and request.get('enabled') is not True:
        return dict(enabled=False, message='Automatic start is off on this device.')
    if not shutil.which('obsidian'):
        return dict(enabled=active, message='Automatic start requires the native Obsidian app on PATH. With Flatpak, open the vault manually.')
    try:
        config = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config')
        if not config.is_absolute():
            config = HOME / '.config'
        entries = json.loads((config / 'obsidian/obsidian.json').read_text())['vaults']
        key, entry = next((k, v) for k, v in entries.items()
                          if re.fullmatch('[a-fA-F0-9]{16}', k) and Path(v['path']).resolve() == root)
        plugins = json.loads((root / '.obsidian/core-plugins.json').read_text())
        enabled = 'sync' in plugins if isinstance(plugins, list) else plugins.get('sync') is True
        if not enabled:
            raise ValueError
    except (OSError, KeyError, ValueError, TypeError, AttributeError, StopIteration, RuntimeError):
        return dict(enabled=active, message='Open this vault in Obsidian and set up Sync first.')
    if not active:
        settings['syncVault'] = str(root)
        write_json('settings.json', settings)
    try:
        clients = json.loads(subprocess.run(['hyprctl', 'clients', '-j'], capture_output=True,
                                            check=True, timeout=2).stdout)
        if any(c.get('class', '').lower() in ('obsidian', 'md.obsidian.obsidian') for c in clients):
            message = ('Obsidian is open. Check sync progress there.' if entry.get('open')
                       else 'Open this vault in the running Obsidian app.')
        elif 0 <= time.time() - settings.get('syncStart', 0) < 30:
            message = 'Waiting for Obsidian to start.'
        else:
            # Only a validated local ID can enter the compositor command.
            command = 'obsidian obsidian://open?vault=' + key
            script = 'hl.exec_cmd("' + command + '", { workspace = "special:minimized silent" })'
            result = subprocess.run(['hyprctl', 'eval', script], capture_output=True, check=True, timeout=2)
            if result.stdout.strip() != b'ok':
                raise ValueError
            settings['syncStart'] = time.time()
            write_json('settings.json', settings)
            message = 'Requested Obsidian in the background. Check sync progress there.'
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError, TypeError):
        message = 'Could not start Obsidian automatically. Open this vault manually.'
    return dict(enabled=True, message=message)


def notes_dir():
    root = vault()
    if not root.is_dir() or not (root / '.obsidian').is_dir():
        raise NotebookError('vault', 'Open your Obsidian vault once, or choose its folder in Settings.')
    folder = root / 'Quick Notes'
    if folder.is_symlink():
        raise NotebookError('path', 'Quick Notes must be a directory inside the vault, not a link.')
    folder.mkdir(exist_ok=True)
    return folder

def note_path(name):
    if not isinstance(name, str) or Path(name).name != name or not name.endswith('.md') or name.startswith('.'):
        raise NotebookError('path', 'Invalid note name.')
    path = notes_dir() / name
    if path.is_symlink():
        raise NotebookError('path', 'Linked notes must be edited in Obsidian.')
    return path

def editor_text(raw):
    return raw.replace('\r\n', '\n').replace('\r', '\n')

def note_revision(raw):
    # Bind confirmations to this vault even when another vault is an exact copy.
    data = raw.encode('utf-8') if isinstance(raw, str) else raw
    return 'markdown-v4:' + hashlib.sha256(os.fsencode(vault()) + b'\0' + data).hexdigest()

@dataclass
class NoteParts:
    bom: str
    front: str
    leading: str
    heading: str
    title: str
    body: str
    newline: str

    def render(self, title, body):
        endings = re.findall(r'\r\n|\n|\r', self.body)
        if editor_text(body) == editor_text(self.body):
            body = self.body
        else:
            lines = editor_text(body).split('\n')
            if len(endings) != len(lines) - 1:
                endings = [(endings[0] if endings else self.newline)] * (len(lines) - 1)
            body = ''.join(line + ending for line, ending in zip(lines, endings)) + lines[-1]
        heading, leading = self.heading, ''
        if heading and body.startswith(self.leading):
            leading, body = self.leading, body[len(self.leading):]
        if heading and title != self.title:
            match = re.fullmatch(r'(#[ \t]+)([^\r\n]*)(\r\n|\n|\r|)', heading)
            heading = match[1] + title + match[3]
        elif not heading and title != self.title:
            leading = re.match(r'(?:[ \t]*(?:\r\n|\n|\r))*', body).group()
            body = body[len(leading):]
            heading = '# ' + title + self.newline
        if heading and not heading.endswith(('\n', '\r')) and body:
            heading += self.newline
        content = leading + heading + body
        separator = self.newline if self.front and not self.front.endswith(('\n', '\r')) and content else ''
        return self.bom + self.front + separator + content

def split_note(raw, name):
    bom = '\ufeff' if raw.startswith('\ufeff') else ''
    raw = raw[len(bom):]
    ending = re.search(r'\r\n|\n|\r', raw)
    newline = ending.group() if ending else '\n'
    front = ''
    lines = raw.splitlines(keepends=True)
    if lines and lines[0].rstrip('\r\n') == '---':
        for index, line in enumerate(lines[1:], 1):
            if line.rstrip('\r\n') == '---':
                front = ''.join(lines[:index + 1])
                raw = raw[len(front):]
                break
    leading = re.match(r'(?:[ \t]*(?:\r\n|\n|\r))*', raw).group()
    raw = raw[len(leading):]
    title = Path(name).stem
    heading = ''
    match = re.match(r'#[ \t]+([^\r\n]*)(?:\r\n|\n|\r|$)', raw)
    if match:
        heading, title, raw = match.group(), match[1].strip(), raw[match.end():]
    raw = leading + raw
    if not heading:
        leading = ''
    return NoteParts(bom, front, leading, heading, title, raw, newline)

def read_note(name):
    path = note_path(name)
    if path.stat().st_size > MAX_NOTE:
        raise NotebookError('size', 'This note is too large for the sidebar. Open it in Obsidian.')
    raw = path.read_bytes().decode('utf-8')
    parts = split_note(raw, name)
    return dict(id=name, title=parts.title, body=editor_text(parts.body), has_heading=bool(parts.heading),
                revision=note_revision(raw), modified=path.stat().st_mtime,
                url='obsidian://open?path=' + quote(str(path), safe=''))

def list_notes(query=''):
    items = []
    paths = sorted(notes_dir().glob('*.md'), key=lambda p: p.lstat().st_mtime, reverse=True)
    for path in paths[:1000]:
        if path.name.startswith(".") or path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_NOTE:
            continue
        try:
            note = read_note(path.name)
        except (UnicodeDecodeError, NotebookError):
            continue
        if query.casefold() not in (note['title'] + '\n' + note['body']).casefold():
            continue
        checks = re.findall(r'^\s*[-*] \[([ xX])\]', note['body'], re.M)
        items.append(dict(id=note['id'], title=note['title'], modified=note['modified'], revision=note['revision'],
                          preview=note['body'].strip()[:140], total=len(checks),
                          done=sum(c.lower() == 'x' for c in checks)))
    return items[:200]

def exchange(left, right):
    """Linux RENAME_EXCHANGE requires both names and retains the displaced inode."""
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(left), -100, os.fsencode(right), 2):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def matches(path, data):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            return stat.S_ISREG(os.fstat(fd).st_mode) and read_open_note(fd) == data
        finally:
            os.close(fd)
    except OSError:
        return False


def restore_conflict(path, staged, ours, new):
    # A second exchange could overwrite a later publication. Claim our name
    # without replacing anything, then put back whichever version we actually
    # claimed. A newer sync or deletion during rollback takes precedence.
    if not os.path.lexists(path) or not os.path.samestat(ours, path.lstat()):
        return
    held = path.with_name('.notebook-' + uuid.uuid4().hex)
    try:
        move_exclusive(path, held)
    except FileNotFoundError:
        return
    local = os.path.samestat(ours, held.lstat()) and matches(held, new)
    try:
        move_exclusive(staged if local else held, path)
    except FileExistsError:
        if not local:
            keep_conflict(held)
    finally:
        if local:
            # A writer can still be editing the inode we briefly published.
            rollback = STATE / 'rollback' / path.name
            rollback.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            retain_previous(path, held, rollback)


def keep_conflict(staged):
    # Preserve concurrent versions in the note list, never overwrite a file
    # or promote an unexpected link into a Markdown document.
    if stat.S_ISREG(staged.lstat().st_mode):
        visible = staged.with_name('Recovered note ' + uuid.uuid4().hex + '.md')
        install_exclusive(staged, visible)
        staged = visible
    raise NotebookError('conflict', f'The note changed again. Check Quick Notes/{staged.name} and save your draft as a copy.')


UNSUPPORTED_RENAME = {errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP}


def install_exclusive(source, target):
    """Use a hard link if a mounted vault only implements basic rename."""
    try:
        move_exclusive(source, target)
    except OSError as exc:
        if exc.errno not in UNSUPPORTED_RENAME:
            raise
        try:
            os.link(source, target, follow_symlinks=False)
        except OSError as link_error:
            if link_error.errno not in UNSUPPORTED_RENAME | {errno.EPERM}:
                raise
            raise NotebookError('filesystem', 'This vault cannot publish safely. Use a local vault or edit in Obsidian.') from None
        source.unlink()


def publish_mounted(path, staged, old, previous):
    # Hold the displaced inode, then publish only to an unoccupied name.
    # Filesystems without either no-replace rename or links fail before
    # the original is moved. Leave the recovery file if interrupted.
    held = path.with_name('.notebook-' + uuid.uuid4().hex)
    try:
        move_exclusive(path, held)
    except OSError as exc:
        if exc.errno not in UNSUPPORTED_RENAME:
            raise
        # Probe link support and reserve our own slot. Never link then
        # unlink a live name that Sync might have replaced meanwhile.
        try:
            os.link(staged, held)
        except OSError:
            raise NotebookError('filesystem', 'This vault cannot publish safely. Use a local vault or edit in Obsidian.') from None
        try:
            os.replace(path, held)
        except OSError:
            if os.path.samestat(held.lstat(), staged.lstat()):
                held.unlink()
            raise
    try:
        if not matches(held, old):
            raise NotebookError('conflict', 'This note changed during save. Save a copy or reload.')
        install_exclusive(staged, path)
    except BaseException:
        try:
            install_exclusive(held, path)
        except OSError:
            keep_conflict(held)
        raise
    retain_previous(path, held, previous)


def retain_previous(path, source, previous):
    # Keep one original inode, including writes through an outstanding
    # descriptor. Cross-mount copies cannot provide this guarantee.
    try:
        os.replace(source, previous)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        backup = f'.notebook-{previous.parent.name}-' + hashlib.sha256(os.fsencode(path.name)).hexdigest()
        os.replace(source, path.with_name(backup))


def publish_edit(path, original, content):
    # Obsidian does not share our advisory lock. Inspect the exact version
    # displaced by publication, including writes after the initial revision check.
    conflict = 'The note changed during save. Check the original and save your draft as a copy.'
    previous = STATE / 'previous' / path.name
    previous.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    old, new = original.encode(), content.encode()
    staged = path.with_name('.notebook-' + uuid.uuid4().hex)
    atomic(staged, content)
    ours = staged.stat()
    try:
        try:
            exchange(staged, path)
        except FileNotFoundError:
            raise NotebookError('conflict', conflict) from None
        except OSError as exc:
            if exc.errno not in UNSUPPORTED_RENAME:
                raise
            publish_mounted(path, staged, old, previous)
        else:
            if not matches(staged, old):
                restore_conflict(path, staged, ours, new)
                raise NotebookError('conflict', conflict)
            retain_previous(path, staged, previous)
        fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        if not matches(path, new):
            raise NotebookError('conflict', conflict)
    finally:
        if os.path.lexists(staged):
            if os.path.samestat(ours, staged.lstat()) and matches(staged, new):
                staged.unlink()
            else:
                keep_conflict(staged)


def draft_fields(request):
    return {k: request.get(k, '') for k in ('id', 'title', 'body', 'revision')}


def draft_saved(request):
    if request.get('op') not in ('new', 'save'):
        return False
    try:
        return read_json('draft.json', None) == draft_fields(request)
    except (OSError, ValueError):
        return False


def save_note(request, new=False):
    title = str(request.get('title', '')).strip()
    body = str(request.get('body', ''))
    write_json('draft.json', draft_fields(request))
    if '\n' in title or '\r' in title or len(title) > 180 or len(body.encode()) > MAX_NOTE - 2048:
        raise NotebookError('size', 'Use a single-line title up to 180 characters and a note smaller than 510 KiB.')
    day = datetime.now().date().isoformat()
    if new:
        name = datetime.now().strftime('Quick Note %Y-%m-%d %H%M%S-') + uuid.uuid4().hex[:8] + '.md'
        path = note_path(name)
        front = f'---\ncreated: {day}\nupdated: {day}\ntags: [inbox]\nstatus: draft\n---\n'
        content = front + '# ' + (title or 'Untitled note') + '\n' + body
    else:
        name = request.get('id', '')
        path = note_path(name)
        if not path.exists():
            raise NotebookError('conflict', 'This note was moved or removed elsewhere. Save your edit as a copy.')
        raw = path.read_bytes().decode('utf-8')
        if not str(request.get('revision', '')).startswith('markdown-v4:'):
            raise NotebookError('conflict', 'Notebook was updated. Your draft is safe; save a copy or reload the original before editing.')
        if note_revision(raw) != request.get('revision'):
            raise NotebookError('conflict', 'This note changed in Obsidian or Sync. Your draft is safe; save a copy or reload.')
        parts = split_note(raw, name)
        if title == parts.title and editor_text(body) == editor_text(parts.body):
            write_json('draft.json', {})
            return read_note(name)
        if title != parts.title:
            title = title or 'Untitled note'
        if parts.front:
            parts.front = re.sub(r'(?m)^updated:[^\r\n]*', 'updated: ' + day, parts.front)
        content = parts.render(title, body)
    if len(content.encode()) > MAX_NOTE:
        raise NotebookError('size', 'The complete Markdown file must fit within 512 KiB.')
    if new:
        atomic_write(path, content, replace=False, fsync_parent=True)
    else:
        publish_edit(path, raw, content)
    result = read_note(name)
    if result['revision'] != note_revision(content):
        raise NotebookError('conflict', 'This note changed during save. Save your draft as a copy.')
    write_json('draft.json', {})
    return result

def trash_home():
    base = os.environ.get('XDG_DATA_HOME', '')
    return (Path(base) if os.path.isabs(base) else HOME / '.local/share') / 'Trash'

def trash_dir(folder, device):
    """Freedesktop trash on the note's own filesystem, so the move is one rename."""
    top = folder
    while top.parent != top and top.parent.stat().st_dev == device:
        top = top.parent
    for root, base in ((trash_home(), None), (top / f'.Trash-{os.getuid()}', top)):
        try:
            for part in (root, root / 'files', root / 'info'):
                if part.is_symlink():
                    raise OSError('linked trash directory')
                part.mkdir(parents=True, exist_ok=True, mode=0o700)
                st = part.lstat()
                if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
                    raise OSError('unsafe trash directory')
            if (root / 'files').stat().st_dev == device and (root / 'info').stat().st_dev == device:
                return root, base
        except OSError:
            continue
    raise NotebookError('trash', 'Trash is not available for this vault. Nothing was deleted.')

def reserve_trash_name(root, name, original):
    """The exclusive .trashinfo file claims the name before anything moves."""
    stamp = datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
    for index in range(1000):
        candidate = name if not index else f'{name[:-3]}.{index}.md'
        info = root / 'info' / (candidate + '.trashinfo')
        if os.path.lexists(root / 'files' / candidate):
            continue
        try:
            fd = os.open(info, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(f'[Trash Info]\nPath={quote(original)}\nDeletionDate={stamp}\n')
            handle.flush()
            os.fsync(handle.fileno())
        return candidate, info
    raise NotebookError('trash', 'Trash has too many notes with this name. Nothing was deleted.')

def read_open_note(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    data = b''
    while len(data) <= MAX_NOTE:
        chunk = os.read(fd, MAX_NOTE + 1 - len(data))
        if not chunk:
            break
        data += chunk
    return data

def move_exclusive(source, target, *, src_dir_fd=-100, dst_dir_fd=-100):
    """Linux renameat2 with RENAME_NOREPLACE. No gap between the vault and Trash."""
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(src_dir_fd, os.fsencode(source), dst_dir_fd, os.fsencode(target), 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def trash_note(request):
    """Move one confirmed note to Trash. Nothing here unlinks or overwrites a note."""
    name = request.get('id', '')
    note_path(name)
    folder = notes_dir()
    revision = str(request.get('revision', ''))
    if not revision.startswith('markdown-v4:'):
        raise NotebookError('conflict', 'Notebook was updated. Reopen the note before deleting it.')
    draft = read_json('draft.json', {})
    if draft.get('id') == name and (draft.get('title') or draft.get('body')):
        raise NotebookError('draft', 'This note has an unsaved draft. Save a copy or reload the original before deleting it.')
    changed = 'This note changed in Obsidian or Sync. Nothing was deleted; review it before deleting.'
    directory = note = info = None
    moved_to_trash = False
    try:
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            note = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            raise NotebookError('missing', 'This note was already moved or removed elsewhere.') from None
        except OSError as exc:
            if exc.errno != errno.ELOOP:
                raise
            raise NotebookError('path', 'Linked notes must be managed in Obsidian.') from None
        seen = os.fstat(note)
        if not stat.S_ISREG(seen.st_mode):
            raise NotebookError('path', 'Only regular notes can be moved to Trash.')
        raw = read_open_note(note)
        if len(raw) > MAX_NOTE:
            raise NotebookError('size', 'This note is too large for the sidebar. Delete it in Obsidian.')
        if note_revision(raw) != revision:
            raise NotebookError('conflict', changed)
        root, base = trash_dir(folder, seen.st_dev)
        original = str(folder / name) if base is None else os.path.relpath(folder / name, base)
        candidate, info = reserve_trash_name(root, name, original)
        target = root / 'files' / candidate
        move_exclusive(name, target, src_dir_fd=directory)
        moved_to_trash = True
        moved = os.lstat(target)
        intact = (stat.S_ISREG(moved.st_mode) and (moved.st_dev, moved.st_ino) == (seen.st_dev, seen.st_ino)
                  and read_open_note(note) == raw)
        if not intact:
            # Sync won the race. Never replace a newer version during rollback.
            try:
                move_exclusive(target, name, dst_dir_fd=directory)
            except OSError:
                pass
            else:
                moved_to_trash = False
                raise NotebookError('conflict', changed)
        for path in (folder, root / 'files'):
            try:
                handle = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(handle)
                finally:
                    os.close(handle)
            except OSError:
                pass
        if not intact:
            raise NotebookError('conflict', 'This note changed while it was being moved. That version is now in Trash; restore it from there if you need it.')
        try:
            title = split_note(raw.decode('utf-8'), name).title
        except UnicodeDecodeError:
            title = Path(name).stem
        return dict(id=name, title=title, trash=str(target))
    except OSError:
        if moved_to_trash:
            raise NotebookError('trash', 'The note moved, but verification failed. Check Trash and the vault.') from None
        raise NotebookError('trash', 'Could not move the note to Trash. Nothing was deleted.') from None
    finally:
        if info is not None and not moved_to_trash:
            try:
                os.unlink(info)
            except OSError:
                pass
        for fd in (note, directory):
            if fd is not None:
                os.close(fd)

def calculate(expression):
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 256:
        raise NotebookError('calc', 'Enter a short arithmetic expression.')
    try:
        tree = ast.parse(expression.replace('×', '*').replace('÷', '/').replace('^', '**'), mode='eval')
        if len(list(ast.walk(tree))) > 80:
            raise ValueError()
        def evaluate(node, depth=0):
            if depth > 16:
                raise ValueError()
            ev = lambda n: evaluate(n, depth + 1)
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                value = Decimal(str(node.value))
            elif isinstance(node, ast.Name) and node.id in ('pi', 'e'):
                value = Decimal({'pi': '3.141592653589793238462643383279503', 'e': '2.718281828459045235360287471352662'}[node.id])
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = ev(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
            elif isinstance(node, ast.BinOp):
                a, b = ev(node.left), ev(node.right)
                if isinstance(node.op, ast.Add): value = a + b
                elif isinstance(node.op, ast.Sub): value = a - b
                elif isinstance(node.op, ast.Mult): value = a * b
                elif isinstance(node.op, ast.Div): value = a / b
                elif isinstance(node.op, ast.Mod): value = a % b
                elif isinstance(node.op, ast.Pow) and abs(b) <= 100: value = a ** b
                else: raise ValueError()
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords:
                a = ev(node.args[0])
                if node.func.id == 'sqrt': value = a.sqrt()
                elif node.func.id == 'abs': value = abs(a)
                else: raise ValueError()
            else:
                raise ValueError()
            if not value.is_finite() or abs(value) > Decimal('1e100'):
                raise ValueError()
            return value
        with localcontext() as ctx:
            ctx.prec = 28
            value = evaluate(tree.body)
            return format(value.normalize(), 'f')
    except Exception as exc:
        raise NotebookError('calc', 'Use numbers, + - * / % ^, parentheses, sqrt(), abs(), pi or e.') from exc

def jobs():
    return read_json('reminders.json', [])

def change_job(request):
    values = jobs()
    op = request['op']
    now = time.time()
    if op == 'add':
        if len([j for j in values if j['state'] != 'done']) >= 100:
            raise NotebookError('limit', 'Complete an existing reminder first (limit: 100).')
        kind = request.get('kind', 'reminder')
        if kind not in ('timer', 'reminder'):
            raise ValueError('Invalid reminder kind')
        label = str(request.get('label', '')).strip()[:180] or ('Timer' if kind == 'timer' else 'Reminder')
        duration = float(request.get('seconds', 0))
        due = now + duration if duration else datetime.fromisoformat(request['when']).timestamp()
        if not now < due <= now + 366 * 86400 or (kind == 'timer' and not 1 <= duration <= 86400):
            raise NotebookError('time', 'Choose a future time within a year; timers can run up to 24 hours.')
        values = [j for j in values if j['state'] != 'done'] + [j for j in values if j['state'] == 'done'][-30:]
        values.append(dict(id=uuid.uuid4().hex, label=label, kind=kind, due=due,
                           duration=duration, remaining=duration, state='running', created=now))
    else:
        job = next((j for j in values if j['id'] == request.get('id')), None)
        if not job:
            raise NotebookError('missing', 'This reminder no longer exists.')
        if op == 'done': job['state'] = 'done'
        elif op == 'snooze': job.update(due=now + 600, state='running')
        elif op == 'pause' and job['kind'] == 'timer' and job['state'] == 'running':
            job.update(remaining=max(1, job['due'] - now), state='paused')
        elif op == 'resume' and job['state'] == 'paused':
            job.update(due=now + job['remaining'], state='running')
        else:
            raise NotebookError('state', 'This action is not available for this reminder.')
    write_json('reminders.json', values)
    return values

def tick(notify=None, now=None):
    if not (STATE / 'reminders.json').exists():
        return
    now = time.time() if now is None else now
    if notify is None:
        def notify(job):
            oninix_notify.send('-a', 'OniNix Notebook', '-u', 'critical', '--',
                            'Timer finished' if job['kind'] == 'timer' else 'Reminder',
                            job['label'].replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'),
                           check=True, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with locked():
        values = jobs()
        for job in values:
            if job['state'] == 'running' and job['due'] <= now:
                notify(job)
                job['state'] = 'fired'
                write_json('reminders.json', values)

def handle(request):
    with locked():
        op = request.get('op')
        if op == 'status':
            return dict(vault=str(vault()), available=(vault() / '.obsidian').is_dir(), jobs=jobs(), draft=read_json('draft.json', {}))
        if op == 'sync': return sync_client(request)
        if op == 'vault':
            path = Path(str(request.get('path', ''))).expanduser().resolve()
            if not (path / '.obsidian').is_dir():
                raise NotebookError('vault', 'Choose an existing Obsidian vault folder.')
            if path != vault():
                write_json('settings.json', {'vault': str(path)})
            return dict(vault=str(path))
        if op == 'list': return list_notes(str(request.get('query', ''))[:200])
        if op in ('read', 'reload'):
            try:
                result = read_note(request.get('id', ''))
            except FileNotFoundError:
                raise NotebookError('missing', 'This note was moved or removed elsewhere. Save your edits as a copy.') from None
            if op == 'reload':
                write_json('draft.json', {})
            return result
        if op in ('save', 'new'): return save_note(request, new=op == 'new')
        if op == 'draft':
            draft = draft_fields(request)
            if request.get('unconfirmed') is True:
                draft['unconfirmed'] = True
            write_json('draft.json', draft)
            return {}
        if op == 'delete': return trash_note(request)
        if op == 'calculate': return calculate(request.get('expression', ''))
        if op in ('add', 'done', 'snooze', 'pause', 'resume'): return change_job(request)
        if op == 'copy':
            text = str(request.get('text', ''))[:8192]
            subprocess.run(['wl-copy'], input=text.encode(),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=True)
            return True
        raise NotebookError('request', 'Unknown notebook action.')
