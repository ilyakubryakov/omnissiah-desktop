import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time

from oninix_agents import AGENTS, default_launch_flags
from oninix_shelf import CREDENTIAL_MARKER, is_remote_path

KINDS = ('files', 'notes', 'agents', 'projects', 'shelf')
UNSAFE = {'.desktop', '.sh', '.bash', '.zsh', '.exe', '.appimage', '.run', '.cmd', '.bat', '.p12', '.pem', '.key', '.ovpn'}
WORDS = re.compile(r'[^\W_]+', re.UNICODE)

def tokens(text):
    return WORDS.findall(text.casefold().replace('\u0451', '\u0435'))

def rank(query, title, detail):
    words = tokens(query)
    if not words:
        return 45
    name = ' '.join(tokens(title))
    phrase = ' '.join(words)
    if name == phrase:
        return 0
    if name.startswith(phrase):
        return 5
    if phrase in name:
        return 11
    if all(w in name for w in words):
        return 15
    parts = tokens(detail) + name.split()
    if all(any(part.startswith(w) for part in parts) for w in words):
        return 24
    return None

def allowed(path):
    return (path.is_absolute() and not any(p.startswith('.') or p.casefold() in {'keys', 'backups', 'credentials'}
                                           for p in path.parts)
            and path.suffix.casefold() not in UNSAFE and not secret_name(path)
            and not CREDENTIAL_MARKER.search(str(path)))

def inside(path, base):
    return path.is_relative_to(base) and path.resolve() == path

def secret_name(path):
    return any(re.search(r'(?:^|[. _-])(?:tokens?|keys?|passw(?:or)?ds?|secret[s]?|credential[s]?|id_rsa|id_ed25519)(?:[. _-]|$)', part, re.I)
               or not part.isprintable() for part in path.parts)

def shelf():
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not runtime or not Path(runtime).is_absolute():
        return
    try:
        path = Path(runtime)/'oninix-desktop/shelf/view.json'
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > 1024 * 1024:
            return
        items = json.loads(path.read_text()).get('items', [])
        for item in items:
            if not isinstance(item, dict) or item.get('sensitive', True):
                continue
            if item.get('expires') and item['expires'] <= time.time():
                continue
            name, key = item.get('name'), item.get('id')
            if (isinstance(name, str) and isinstance(key, str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,79}', key)
                    and not CREDENTIAL_MARKER.search(name) and not secret_name(Path(name))):
                yield name, key
    except (OSError, ValueError, TypeError, AttributeError):
        return

def start_agent(launcher, directory, engine=None, fresh=False):
    if engine is None and shutil.which('agent') and shutil.which('fleet-search'):
        command = ['agent'] + (['--new'] if fresh else [])
    else:
        selected = engine or launcher.default_agent()
        if selected not in AGENTS or not shutil.which(selected):
            raise FileNotFoundError(selected or 'agent')
        command = [selected, *default_launch_flags(selected)]
    launcher.launch(['kitty', '--hold', '--directory', str(directory), *command])

class Session:
    def __init__(self, launcher):
        self.launcher = launcher
        self.serial = None
        self.rows = []
        self.inventory = {}

    def discover(self, kind):
        if kind == 'shelf':
            for name, key in shelf():
                yield name, 'Copy from Shelf', key, None
            return
        projects = kind in ('agents', 'projects')
        if projects:
            roots = [self.launcher.PROJECTS]
        elif kind == 'notes':
            from oninix_desktop.agents import harness
            roots = [Path(harness()['notes']).expanduser()]
        else:
            roots = [Path.home()/d for d in ('Documents', 'Downloads', 'Desktop')]
        for root in roots:
            if not root.is_absolute() or is_remote_path(root) or not root.is_dir():
                continue
            root = root.resolve()
            count = 0
            for folder, dirs, files in os.walk(root):
                relative = Path(folder).relative_to(root)
                dirs[:] = [d for d in dirs if not d.startswith('.') and d not in self.launcher.EXCLUDED
                           and allowed(Path(folder)/d) and not (Path(folder)/d).is_symlink()
                           and not is_remote_path(Path(folder)/d)]
                if projects and relative.parts and any((Path(folder)/m).exists() for m in ('.git', '.obsidian', 'AGENTS.md')):
                    dirs.clear()
                    continue
                for name in (dirs if projects else files)[:5000 - count]:
                    path = Path(folder)/name
                    if kind == 'notes' and path.suffix.casefold() != '.md':
                        continue
                    if allowed(path) and not path.is_symlink() and (projects or path.is_file()):
                        yield name, str(Path(root.name) / relative), path, root
                count += len(dirs) + len(files) + 1
                if count >= 5000:
                    break
                if len(relative.parts) >= (2 if projects else 6):
                    dirs.clear()

    def find(self, query, kind):
        candidates = {}
        def add(group, title, detail, value, base):
            if (group, value) in candidates or not isinstance(title, str) or not isinstance(detail, str):
                return
            score = rank(query, title, detail)
            if score is None:
                return
            if CREDENTIAL_MARKER.search(title + ' ' + detail):
                return
            candidates[group, value] = (score, group, title[:140], detail[:180], value, base)
        if not query and kind == 'all':
            return []
        for group in ('agents', 'projects', 'shelf', 'files', 'notes'):
            if kind not in ('all', group):
                continue
            if group == 'shelf' or group not in self.inventory:
                try:
                    self.inventory[group] = list(self.discover(group))
                except (OSError, ValueError):
                    continue
            for row in self.inventory[group]:
                add(group, *row)
        counts, result = {}, []
        for entry in sorted(candidates.values(), key=lambda row: row[0]):
            group = entry[1]
            if counts.get(group, 0) >= (10 if kind == 'all' else 60):
                continue
            result.append(entry)
            counts[group] = counts.get(group, 0) + 1
        return result

    def open(self, index, engine=None, fresh=False):
        if type(index) is not int or not 0 <= index < len(self.rows):
            raise ValueError()
        _, kind, _, _, value, base = self.rows[index]
        if (type(fresh) is not bool or engine is not None and engine not in AGENTS
                or kind != 'agents' and (engine is not None or fresh)):
            raise ValueError()
        if kind == 'shelf':
            if not any(key == value for _, key in shelf()):
                raise ValueError()
            subprocess.run(['oninix-shelf', 'copy', value], check=True, timeout=5,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        if is_remote_path(value) or value.is_symlink() or not inside(value, base) or not allowed(value):
            raise ValueError()
        if kind in ('agents', 'projects'):
            if not value.is_dir():
                raise ValueError()
            if kind == 'agents':
                start_agent(self.launcher, value, engine, fresh)
            else:
                self.launcher.launch(['folio', '--', str(value)])
        elif value.is_file():
            self.launcher.launch(['xdg-open', str(value)])
        else:
            raise ValueError()

    def dispatch(self, request):
        serial, op = request['serial'], request['op']
        if type(serial) is not int:
            raise ValueError()
        if op == 'query':
            self.serial, self.rows = None, []
            text, kind = request['text'].strip(), request['kind']
            if len(text) > 512 or kind not in (*KINDS, 'all') or CREDENTIAL_MARKER.search(text):
                return {'rows': [], 'serial': serial}
            self.rows = self.find(text, kind)
            self.serial = serial
            return {'serial': serial, 'rows': [
                dict(kind=row[1], title=row[2], detail=row[3], score=row[0], index=i, serial=serial)
                for i, row in enumerate(self.rows)]}
        if op == 'open' and serial == self.serial:
            try:
                self.open(request['index'], request.get('engine'), request.get('fresh', False))
            except FileNotFoundError as e:
                if request.get('engine') in AGENTS and e.args == (request['engine'],):
                    return {'error': True, 'missingAgent': True, 'serial': serial}
                raise
        else:
            raise ValueError()
        return {'done': True, 'serial': serial}

def packets(reply):
    rows = reply.get('rows', [])
    if len(rows) <= 8:
        yield reply
        return
    for pos in range(0, len(rows), 8):
        yield dict(serial=reply['serial'], rows=rows[pos:pos + 8], more=pos + 8 < len(rows))

def serve(launcher):
    def terminate(*_):
        raise SystemExit(143)
    signal.signal(signal.SIGTERM, terminate)
    session = Session(launcher)
    for line in sys.stdin:
        try:
            result = session.dispatch(json.loads(line))
        except Exception:
            result = {'error': True}
        try:
            for packet in packets(result):
                print(json.dumps(packet), flush=True)
        except BrokenPipeError:
            return
