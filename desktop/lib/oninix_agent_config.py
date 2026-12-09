import fcntl
import os
from pathlib import Path
import shutil

from oninix_files import read_json, write_json

AGENT_NAMES = {'claude': 'Claude Code', 'codex': 'Codex', 'agy': 'Antigravity'}
AGENTS = tuple(AGENT_NAMES)

def config_path():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'oninix/spirit.json'

def default_agent():
    config = read_json(config_path(), {}, value_type=dict)
    wanted = config.get('agent')
    if not wanted:
        desktop = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'theme/desktop.conf'
        try:
            wanted = next((line[6:] for line in desktop.read_text().splitlines() if line.startswith('agent=')), None)
        except OSError:
            pass
    return next((name for name in (wanted, *AGENTS) if name in AGENTS and shutil.which(name)), None)

def set_default(name):
    if name not in AGENTS:
        raise ValueError('Unknown agent')
    path = config_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        config = read_json(path, {}, value_type=dict)
        write_json(path, {**config, 'agent': name}, newline=True)
