"""One local, in-memory command palette session. Only JSON lines on stdio."""
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
from urllib.parse import quote

from oninix_agents import AGENTS
import oninix_palette_sources as sources
from oninix_palette_sources import UNSAFE, secret_name, sensitive
from oninix_shelf import is_remote_path

KINDS = ('files', 'notes', 'agents', 'projects', 'shelf', 'actions')
CONFIRM = {
    'ai-stop': 'Stop Ollama and end its running jobs?',
    'panel-restart': 'Restart the desktop panel?',
}
TOOL_LABELS = {
    'code': 'VS Code',
    'emacs': 'Emacs',
    'emacsclient': 'Emacs',
    'kitty': 'Terminal (kitty)',
    'folio': 'Folio',
    'xdg-open': 'File opener (xdg-open)',
    'oninix-shelf': 'Shelf',
}
WORDS = re.compile(r'[^\W_]+', re.UNICODE)


def tokens(text):
    return WORDS.findall(text.casefold().replace('\u0451', 'е'))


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
            and not sensitive(str(path)))


def inside(path, base):
    try:
        return path.is_relative_to(base) and path.resolve() == path and path.resolve().is_relative_to(base.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def valid_note(path, base):
    try:
        return (path.suffix.lower() == '.md' and not path.is_symlink() and path.is_file()
                and path.resolve() == base.resolve() / path.relative_to(base))
    except (OSError, RuntimeError, ValueError):
        return False


def cached_rows(cache, kind, base):
    path = cache / (kind + '.json')
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > 16 * 1024 * 1024:
            return
        rows = json.loads(path.read_bytes())
        if not isinstance(rows, list):
            return
        for row in rows[:20000]:
            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ('path', 'detail')):
                continue
            value = Path(row['path'])
            if value != base and value.is_relative_to(base) and allowed(value):
                yield value, row['detail']
    except (OSError, ValueError):
        return


def notes_roots():
    try:
        from oninix_desktop.agents import harness
        configured = harness().get('notes')
    except Exception:
        configured = None
    if not isinstance(configured, str) or not configured:
        return []
    return [Path(configured).expanduser()]


def _resolve_tool(launcher, name):
    resolver = getattr(launcher, 'resolve_executable', None)
    if callable(resolver):
        return resolver(name)
    return shutil.which(name)


def start_agent(launcher, directory, engine=None, fresh=False):
    """Compatibility helper for starting an agent in a project directory."""
    if hasattr(launcher, 'open_agent_in'):
        launcher.open_agent_in(directory, 10 if fresh else 1, engine=engine)
        return
    selected = engine or (launcher.default_agent() if hasattr(launcher, 'default_agent') else None)
    if selected not in AGENTS or not _resolve_tool(launcher, selected):
        raise FileNotFoundError(selected or 'agent')
    kitty = _resolve_tool(launcher, 'kitty')
    if not kitty:
        raise FileNotFoundError('kitty')
    from oninix_agents import default_launch_flags
    launcher.launch([kitty, '--hold', '--directory', str(directory), selected, *default_launch_flags(selected)])


class Session:
    def __init__(self, launcher):
        self.launcher = launcher
        self.serial = None
        self.rows = []
        self.inventory = {}
        self.counts = {}
        self.awaiting = {}
        self.warming = False
        self.options = None
        self.confirmation = None

    def discover(self, kind):
        if kind == 'agents':
            if hasattr(self.launcher, 'agent_list') and hasattr(self.launcher, 'agent_directory'):
                for title, relative, description in self.launcher.agent_list():
                    if self.launcher.agent_directory(relative):
                        yield title, description + ' · ' + relative, relative, None
            return
        if kind == 'shelf':
            yield from sources.shelf()
            return
        if kind in ('actions', 'quick'):
            if hasattr(self.launcher, 'workstation_actions'):
                for key, (title, _, _) in self.launcher.workstation_actions(probe=kind == 'actions').items():
                    yield title, 'OniNix action', key, None
            return
        if kind == 'projects':
            base = self.launcher.PROJECTS
            cache = getattr(self.launcher, 'CACHE', None)
            rows = list(cached_rows(cache, 'projects', base)) if cache else []
            location = (cache / 'projects.json') if cache else None
            if not rows and location is not None and not is_remote_path(base) and base.is_dir() and not location.exists():
                self.awaiting[kind] = location
                if not self.warming and hasattr(self.launcher, 'warm_cache'):
                    self.warming = True
                    with contextlib.suppress(OSError):
                        self.launcher.warm_cache()
            is_worktree = getattr(self.launcher, 'is_task_worktree', lambda _n: False)
            for path, detail in rows:
                if any(is_worktree(part) for part in path.relative_to(base).parts):
                    continue
                yield path.name, detail, path, base
            if not base.is_absolute() or is_remote_path(base) or not base.is_dir():
                return
            root = base.resolve()
            excluded = getattr(self.launcher, 'EXCLUDED', set())
            count = 0
            for folder, dirs, _ in os.walk(root):
                relative = Path(folder).relative_to(root)
                dirs[:] = [d for d in dirs if not d.startswith('.') and d not in excluded
                           and not is_worktree(d)
                           and allowed(Path(folder) / d) and not is_remote_path(Path(folder) / d)
                           and not (Path(folder) / d).is_symlink()]
                if relative.parts and any((Path(folder) / m).exists() for m in ('.git', '.obsidian', 'AGENTS.md', 'CLAUDE.md', 'GEMINI.md')):
                    dirs.clear()
                    continue
                for name in dirs[:5000 - count]:
                    path = Path(folder) / name
                    if allowed(path) and not path.is_symlink():
                        yield name, str(Path(root.name) / relative), path, root
                count += len(dirs) + 1
                if count >= 5000:
                    break
                if len(relative.parts) >= 2:
                    dirs.clear()
            return
        roots = notes_roots() if kind == 'notes' else [Path.home() / d for d in ('Documents', 'Downloads', 'Desktop')]
        if kind == 'files' and getattr(self.launcher, 'PROJECTS', None) not in (None, *roots):
            roots.append(self.launcher.PROJECTS)
        is_worktree = getattr(self.launcher, 'is_task_worktree', lambda _n: False)
        excluded = getattr(self.launcher, 'EXCLUDED', set())
        for root in roots:
            if not root.is_absolute() or is_remote_path(root) or not root.is_dir():
                continue
            root = root.resolve()
            count = 0
            for folder, dirs, files in os.walk(root):
                relative = Path(folder).relative_to(root)
                dirs[:] = [d for d in dirs if not d.startswith('.') and d not in excluded and not is_worktree(d)
                           and allowed(Path(folder) / d) and not is_remote_path(Path(folder) / d)
                           and not (Path(folder) / d).is_symlink()]
                for name in files[:5000 - count]:
                    path = Path(folder) / name
                    if kind == 'notes' and path.suffix.casefold() != '.md':
                        continue
                    if allowed(path) and not path.is_symlink() and path.is_file():
                        title = path.stem if kind == 'notes' else name
                        yield title, str(Path(root.name) / relative), path, root
                count += len(dirs) + len(files) + 1
                if count >= 5000:
                    break
                if len(relative.parts) >= 6:
                    dirs.clear()

    def find(self, query, kind):
        candidates = {}

        def add(group, title, detail, value, base):
            if (group, value) in candidates or not isinstance(title, str) or not isinstance(detail, str):
                return
            score = rank(query, title, detail)
            if score is None:
                return
            if sensitive(title + ' ' + detail):
                return
            candidates[group, value] = (score, group, title[:140], detail[:180], value, base)

        if not query and kind == 'all':
            return []
        self.counts.clear()
        if kind in ('agents', 'all') and hasattr(self.launcher, 'live_agents'):
            try:
                for title, detail, relative, entry in self.launcher.live_agents():
                    # Preserve the exact identity in this worker, never in the request.
                    if sensitive(title):
                        title = 'Running session'
                    self.counts[relative] = self.counts.get(relative, 0) + 1
                    add('agents', title, detail, (relative, entry), None)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        for group in ('agents', 'projects', 'shelf', 'files', 'notes', 'actions'):
            if kind not in ('all', group):
                continue
            key = 'quick' if group == 'actions' and kind == 'all' else group
            if key in self.awaiting and self.awaiting[key].exists():
                self.awaiting.pop(key)
                self.inventory.pop(key, None)
            if group == 'shelf' or key not in self.inventory:
                try:
                    self.inventory[key] = list(self.discover(key))
                except (OSError, ValueError, subprocess.SubprocessError):
                    # An unavailable provider must not hide other local results.
                    continue
            for row in self.inventory[key]:
                add(group, *row)
        counts, result = {}, []
        for entry in sorted(candidates.values(), key=lambda row: row[0]):
            group = entry[1]
            if counts.get(group, 0) >= (9 if kind == 'all' else 500):
                continue
            result.append(entry)
            counts[group] = counts.get(group, 0) + 1
        return result

    def describe(self, i, row):
        score, kind, title, detail, value, _ = row
        result = dict(kind=kind, title=title, detail=detail, score=score, index=i, serial=self.serial)
        if kind == 'agents' and isinstance(value, tuple):
            entry = value[1]
            result.update(live=True, attached=entry.attached, stopping=entry.stop_pending, engine=entry.tool)
            # Keep full match text in the worker, display a short overview.
            parts = detail.split(' · ')
            result['detail'] = ' · '.join([entry.name, *parts[:2], *parts[3:4]])[:180]
        elif kind == 'agents':
            result['detail'] = detail.rsplit(' · ', 1)[0]
            result['count'] = self.counts.get(value, 0)
            result['icon'] = 'folder-code'
        elif kind == 'shelf':
            result['history'] = value.startswith(sources.HISTORY)
        return result

    def agy_picker(self, directory):
        options = [row for row in self.launcher.resume_options(directory)
                   if not sensitive(row[0])]
        self.options = (directory, [row[2] for row in options])
        return {'options': [dict(title=name, detail=detail) for name, detail, _ in options]}

    def launch_tool(self, name, *args):
        tool = _resolve_tool(self.launcher, name)
        if not tool:
            raise FileNotFoundError(name)
        self.launcher.launch([tool, *args])

    def open(self, request):
        index = request['index']
        if type(index) is not int or not 0 <= index < len(self.rows):
            raise ValueError()
        _, kind, _, _, value, base = self.rows[index]
        action, engine, fresh = request.get('action'), request.get('engine'), request.get('fresh', False)
        if (type(fresh) is not bool or engine is not None and engine not in AGENTS
                or kind not in ('agents', 'projects') and engine is not None
                or fresh and (kind != 'agents' or action is not None)):
            raise ValueError()
        if kind == 'agents':
            relative, live = value if isinstance(value, tuple) else (value, None)
            directory = self.launcher.agent_directory(relative)
            if not directory:
                raise ValueError()
            if live and action == 'end':
                text = (f'Force close {live.name}? Its running work will stop.'
                        if live.stop_pending else f'Ask {live.name} to exit?')
                return self.confirm(index, text, lambda: self.launcher.run_session(relative, live, 'end'))
            if live and not fresh and action is None:
                self.launcher.run_session(relative, live, 'attach')
            elif action == 'code':
                self.launcher.open_agent_in(directory, 15)
            elif action == 'resume':
                tool = engine or (live.tool if live else self.launcher.default_agent())
                if not tool:
                    raise FileNotFoundError('agent')
                if tool == 'agy':
                    return self.agy_picker(directory)
                self.launcher.resume_in_directory(directory, tool)
            elif action is None:
                tool = engine or (live.tool if live else None)
                self.launcher.open_agent_in(directory, 10 if fresh else 1, **({'engine': tool} if tool else {}))
            else:
                raise ValueError()
        elif kind == 'shelf':
            sources.open_shelf(value, action, resolve=lambda name: _resolve_tool(self.launcher, name))
        elif kind == 'actions':
            if action is not None:
                raise ValueError()
            if value in CONFIRM:
                return self.confirm(index, CONFIRM[value], lambda: self.launcher.run_action(value))
            self.launcher.run_action(value)
        else:
            if kind != 'projects' and action is not None and not (kind == 'files' and action == 'reveal'):
                raise ValueError()
            if is_remote_path(value) or value.is_symlink() or not inside(value, base) or not allowed(value):
                raise ValueError()
            if kind == 'notes':
                if not valid_note(value, base):
                    raise ValueError()
                if _resolve_tool(self.launcher, 'obsidian'):
                    rel = value.relative_to(base)
                    if rel.suffix.lower() == '.md':
                        rel = rel.with_suffix('')
                    self.launch_tool('xdg-open', f'obsidian://open?vault={quote(base.name)}&file={quote(str(rel), safe="")}')
                else:
                    self.launch_tool('xdg-open', str(value))
            elif kind == 'projects':
                if not value.is_dir():
                    raise ValueError()
                if action == 'resume':
                    chosen = engine or self.launcher.default_agent()
                    if not chosen:
                        raise FileNotFoundError('agent')
                    if chosen == 'agy':
                        return self.agy_picker(value)
                    engine = chosen
                self.launcher.open_project(value, action or 'folder', engine=engine)
            elif action == 'reveal':
                if not value.is_file():
                    raise ValueError()
                folio = _resolve_tool(self.launcher, 'folio')
                if folio:
                    self.launcher.launch([folio, '--', str(value.parent)])
                else:
                    self.launch_tool('xdg-open', str(value.parent))
            elif value.is_file():
                self.launch_tool('xdg-open', str(value))
            else:
                raise ValueError()

    def confirm(self, index, text, perform):
        self.confirmation = (index, perform)
        return {'confirm': text}

    def dispatch(self, request):
        serial, op = request['serial'], request['op']
        if type(serial) is not int:
            raise ValueError()
        confirmation, self.confirmation = self.confirmation, None
        options, self.options = self.options, None
        if op == 'query':
            self.serial, self.rows = None, []
            text, kind = request['text'].strip(), request['kind']
            if len(text) > 512 or kind not in (*KINDS, 'all') or sensitive(text):
                return {'rows': [], 'serial': serial}
            if request.get('refresh') is True:
                self.inventory.clear()
            self.rows = self.find(text, kind)
            self.serial = serial
            reply = {'serial': serial, 'rows': [self.describe(i, row) for i, row in enumerate(self.rows)]}
            caps_fn = getattr(self.launcher, 'capabilities', None)
            if callable(caps_fn):
                caps = caps_fn()
                if isinstance(caps, dict):
                    reply['capabilities'] = caps
            return reply
        if op == 'confirm' and serial == self.serial and confirmation:
            if type(request['index']) is not int or request['index'] != confirmation[0]:
                raise ValueError()
            confirmation[1]()
        elif op in ('open', 'resume') and serial == self.serial:
            try:
                if op == 'resume':
                    index = request.get('index')
                    if not options or type(index) is not int or not 0 <= index < len(options[1]):
                        raise ValueError()
                    self.launcher.resume_agy(options[0], options[1][index])
                else:
                    extra = self.open(request)
                    if extra:
                        return dict(extra, serial=serial)
            except FileNotFoundError as error:
                missing = Path(error.filename).name if error.filename else str(error)
                if missing in AGENTS or missing == 'agent':
                    return {'error': True, 'missingAgent': True, 'serial': serial}
                if missing in TOOL_LABELS:
                    return {'error': True, 'missingTool': TOOL_LABELS[missing], 'serial': serial}
                raise
        else:
            raise ValueError()
        return {'done': True, 'serial': serial}


def packets(reply):
    # Keep every JSON line below 32 KiB even for escaped non-BMP names.
    # Return complete small replies unchanged. No partial model reaches QML.
    rows = reply.get('rows', [])
    if len(rows) <= 8:
        yield reply
        return
    caps = reply.get('capabilities')
    for pos in range(0, len(rows), 8):
        more = pos + 8 < len(rows)
        packet = dict(serial=reply['serial'], rows=rows[pos:pos + 8], more=more)
        if not more and isinstance(caps, dict):
            packet['capabilities'] = caps
        yield packet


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
