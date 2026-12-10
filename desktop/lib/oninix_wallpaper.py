import contextlib
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile

THEMES = Path(__file__).resolve().parents[1] / 'themes'

def directory():
    return Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}') / 'oninix-desktop'

def state_file():
    return directory() / 'wallpaper.json'

def surface_marker(output):
    return directory() / f'wallpaper-surface.{output}'

def _valid(path):
    return isinstance(path, str) and path.startswith('/') and '\0' not in path

def read():
    try:
        saved = json.loads(state_file().read_text())
    except (OSError, ValueError):
        saved = None
    saved = saved if isinstance(saved, dict) else {}
    default = saved.get('default')
    outputs = saved.get('outputs')
    return {'default': default if _valid(default) else None,
            'outputs': {name: path for name, path in (outputs if isinstance(outputs, dict) else {}).items()
                        if isinstance(name, str) and _valid(path)}}

@contextlib.contextmanager
def _locked():
    directory().mkdir(parents=True, exist_ok=True)
    with open(directory() / 'wallpaper.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield

def _stamp(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0

def _write(state):
    outputs = {name: path for name, path in sorted(state['outputs'].items()) if path != state['default']}
    paths = sorted({path for path in [state['default'], *outputs.values()] if path})
    payload = {'default': state['default'], 'outputs': outputs, 'stamps': {path: _stamp(path) for path in paths}}
    fd, name = tempfile.mkstemp(prefix='.wallpaper-', dir=directory())
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(payload, stream, ensure_ascii=False)
            stream.write('\n')
        os.replace(name, state_file())
    finally:
        with contextlib.suppress(OSError):
            os.unlink(name)

def set(path, output=None):
    path = str(path)
    if not _valid(path):
        raise ValueError('The wallpaper needs an absolute path')
    with _locked():
        state = read()
        if output is None:
            state['default'] = path
        else:
            state['outputs'][output] = path
        _write(state)

def clear(output, expected=None):
    with _locked():
        state = read()
        if expected is not None and state['outputs'].get(output) != str(expected):
            return
        if state['outputs'].pop(output, None) is not None:
            _write(state)

def shown(output=None):
    state = read()
    return state['outputs'].get(output) or state['default']

def surface_stamp(output):
    try:
        return surface_marker(output).stat().st_mtime
    except OSError:
        return None

def _wallpapers_module():
    if str(THEMES) not in sys.path:
        sys.path.insert(0, str(THEMES))
    import wallpapers
    return wallpapers

def current(config, palette):
    wallpapers = _wallpapers_module()
    chosen = wallpapers.effective(config, palette)
    if chosen:
        return chosen
    image = 'Mechanicus_light.png' if wallpapers.palette_mode(palette) == 'light' else 'Mechanicus_Dark.png'
    return str(THEMES / 'wallpapers' / image)

def apply(path, output=None):
    set(path, output)
    if output is None:
        link = Path.home() / '.cache/hyprlock-wall'
        link.parent.mkdir(parents=True, exist_ok=True)
        temporary = link.with_name('.hyprlock-wall-' + str(os.getpid()))
        try:
            temporary.symlink_to(path)
            temporary.replace(link)
        except OSError:
            pass
        finally:
            temporary.unlink(missing_ok=True)

def main():
    if len(sys.argv) in {2, 3} and sys.argv[1] == 'shown':
        print(shown(sys.argv[2] if len(sys.argv) == 3 else None) or '')
        return
    if len(sys.argv) in {3, 4} and sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
        return
    if len(sys.argv) < 3:
        raise ValueError('Usage: oninix_wallpaper.py shown [OUTPUT] | apply PATH [OUTPUT] | path|config|directory|mode|set PALETTE ...')
    wallpapers = _wallpapers_module()
    command, palette, *args = sys.argv[1:]
    config = wallpapers.read_config(palette)
    if command == 'path':
        print(current(config, palette))
        return
    if command == 'config':
        print(json.dumps(dict(config, current=current(config, palette))))
        return
    if command == 'directory' and len(args) == 1:
        config['directory'] = str(wallpapers.local_path(args[0], directory=True))
    elif command == 'mode' and len(args) == 1 and args[0] in {'shared', 'variant'}:
        previous = wallpapers.effective(config, palette)
        config['mode'] = args[0]
        config['shared'] = config['shared'] if wallpapers.existing(config['shared']) else previous
        if args[0] == 'variant':
            for slot in ('light', 'dark'):
                if not wallpapers.existing(config[slot]):
                    config[slot] = config['shared']
    elif command == 'set' and len(args) == 2:
        slot = 'shared' if args[0] == 'shared' else wallpapers.palette_mode(args[0])
        path = wallpapers.local_path(args[1])
        config[slot] = str(path)
        if not config['directory']:
            config['directory'] = str(path.parent)
    else:
        raise ValueError('Unknown wallpaper setting')
    wallpapers.save(config)
    print(json.dumps({'ok': True}))

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        print(json.dumps({'error': str(error)}))
        sys.exit(1)
