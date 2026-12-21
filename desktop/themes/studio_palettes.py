from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import tomllib

THEMES = Path(__file__).resolve().parent
BASE = {'dark': 'graphite', 'light': 'kanagawa-lotus'}
ID = re.compile(r'studio-(dark|light)-([a-f0-9]{16})')
HEX = re.compile(r'#[0-9a-fA-F]{6}')
ROLES = {'background', 'foreground', 'accent', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan'}
MAX_BYTES = 8192

def directory():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'oninix/palettes'

@contextmanager
def apply_lock(state=None):
    if state is None:
        state = Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')/'theme'
    state.mkdir(parents=True, exist_ok=True)
    with (state/'apply.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield state

def rgb(code):
    return tuple(int(code[i:i+2], 16) / 255 for i in (1, 3, 5))

def lum(code):
    def linear(c):
        return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    return sum(k * linear(c) for k, c in zip((.2126, .7152, .0722), rgb(code)))

def contrast(a, b):
    x, y = sorted([lum(a), lum(b)])
    return (y + .05) / (x + .05)

def validate(colors, mode):
    if (set(colors) != ROLES or not all(isinstance(c, str) and HEX.fullmatch(c) for c in colors.values())
            or mode not in BASE or (lum(colors['background']) > .179) != (mode == 'light')):
        raise ValueError('Check the palette colors and Light or Dark mode')
    if any(contrast(colors['background'], v) < 4.5 for k, v in colors.items() if k != 'background'):
        raise ValueError('Saving requires all foreground colors to reach 4.5:1')

def title(value):
    if not isinstance(value, str) or not re.fullmatch(r'[\w .()-]{0,28}', value):
        raise ValueError('Use up to 28 letters, numbers, spaces or . - _ ( ) in the theme name')
    return value.strip()

def load(name):
    match = ID.fullmatch(name)
    if not match:
        raise ValueError('Invalid local theme ID')
    mode, digest = match.groups()
    path = directory() / f'{mode}-{digest}.toml'
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError('Expected a local theme file')
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest()[:16] != digest:
        raise ValueError('Local theme was modified')
    text = data.decode('utf-8')
    label = title(text.split('\n', 1)[0][10:]) if text.startswith('# Studio: ') else ''
    try:
        colors = tomllib.loads(text)
    except RecursionError:
        raise ValueError('Invalid local theme') from None
    base = tomllib.loads((THEMES / BASE[mode] / 'colors.toml').read_text())
    if (colors.get('mode') != mode or not ROLES.issubset(colors)
            or any(not isinstance(v, str) or not HEX.fullmatch(v) for k, v in colors.items() if k != 'mode')):
        raise ValueError('Invalid local theme')
    validate({key: colors[key] for key in ROLES}, mode)
    base.update({key: colors[key] for key in base.keys() & colors.keys()})
    return label or 'Studio ' + digest[:6].upper(), base

def catalog():
    for path in sorted(directory().glob('*.toml')):
        name = 'studio-' + path.stem
        if not ID.fullmatch(name):
            continue
        try:
            label, colors = load(name)
        except (OSError, ValueError):
            continue
        yield name, label, colors

if __name__ == '__main__':
    for name, _, _ in catalog():
        print('=>' if name == sys.argv[1] else '  ', name)
