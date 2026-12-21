import subprocess

from . import config as wall_config
from . import library as wall_library
from . import state as wall_state
from . import session as wall_session
from . import workshop as wall_workshop
from oninix_files import read_json

def status():
    config = wall_config.read_config()
    live = read_json(wall_state.STATUS, {})
    item = wall_library.find_item(config['item']) if config['item'] else None
    if item:
        item['broken'] = item['id'] in config['broken']
        item['placement'] = wall_config.placement_of(config, item['id'])
        item['properties'] = wall_config.item_properties(item, config)
    running = daemon_running()
    state = live.get('state', 'stopped') if running else 'stopped'
    error = live.get('error', '') if running else ('' if config['mode'] == 'static' else 'The live wallpaper service is not running')
    return {
        'mode': config['mode'], 'item': item,
        'paused': config.get('paused', False), 'battery': config.get('battery', 'play'),
        'state': state if config['mode'] == 'live' else 'stopped',
        'reason': live.get('reason', '') if running and config['mode'] == 'live' else '',
        'error': error, 'output': live.get('output') or main_output(),
        'assets': wall_library.app_dir() is not None, 'key': bool(wall_workshop.api_key(quiet=True)),
        'workshop_dir': str(wall_library.workshop_dirs()[0]) if wall_library.workshop_dirs() else '',
    }

def daemon_running():
    return subprocess.run(['systemctl', '--user', 'is-active', '--quiet', 'oninix-livewall.service']).returncode == 0

def first_output():
    try:
        monitors = wall_session.hypr('monitors')
        return monitors[0]['name'] if monitors else ''
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return ''

def main_output():
    try:
        out = subprocess.run(['oninix-display', 'output', 'main'], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or first_output()
    except (OSError, subprocess.SubprocessError):
        return first_output()
