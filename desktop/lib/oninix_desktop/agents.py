import time
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

from . import common
from oninix_agent_config import AGENTS, AGENT_NAMES, default_agent as default_agent, set_default as set_default
from oninix_agent_usage import CACHE, cached, claude_usage, codex_usage, number, read
from oninix_ollama import models

LOGIN = {
    'claude': ['claude', 'auth', 'login'],
    'codex': ['codex', 'login'],
    # agy has no standalone login subcommand; its first interactive run opens OAuth.
    'agy': ['agy'],
}

def _status(argv, timeout=15, merge=False):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, env=common.ENV)
    except (OSError, subprocess.SubprocessError):
        return None, ''
    return done.returncode, (done.stdout + ('\n' + done.stderr if merge else '')).strip()

def claude_account():
    row = {'id': 'claude', 'name': AGENT_NAMES['claude'], 'installed': bool(shutil.which('claude')),
           'signedIn': None, 'method': '', 'account': '', 'expires': '', 'source': 'claude auth status'}
    if not row['installed']:
        return row
    code, out = _status(['claude', 'auth', 'status'])
    try:
        data = json.loads(out) if out else {}
    except ValueError:
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get('loggedIn'), bool):
        return row
    if (code, data['loggedIn']) not in ((0, True), (0, False), (1, False)):
        return row
    row['signedIn'] = data['loggedIn']
    row['method'] = str(data.get('authMethod') or '')
    row['account'] = str(data.get('email') or '')
    row['expires'] = str(data.get('loginExpiresAt') or '')
    return row

def codex_account():
    row = {'id': 'codex', 'name': AGENT_NAMES['codex'], 'installed': bool(shutil.which('codex')),
           'signedIn': None, 'method': '', 'account': '', 'expires': '', 'source': 'codex login status'}
    if not row['installed']:
        return row
    code, out = _status(['codex', 'login', 'status'], merge=True)
    row['signedIn'], row['method'] = codex_state(code, out)
    return row

CODEX_EXACT = {
    (0, 'logged in using chatgpt'): (True, 'ChatGPT'),
    (0, 'logged in using access token'): (True, 'Access token'),
    (0, 'logged in using personal access token'): (True, 'Personal access token'),
    (0, 'logged in using workload identity'): (True, 'Workload identity'),
    (0, 'logged in using amazon bedrock api key'): (True, 'Amazon Bedrock'),
    (0, 'logged in using amazon bedrock aws access keys'): (True, 'Amazon Bedrock'),
    (1, 'not logged in'): (False, ''),
}
CODEX_KEYED = ((0, 'api key configured - '), (0, 'logged in using an api key - '))

def codex_state(code, out):
    if code is None:
        return None, ''
    for raw in out.splitlines():
        line = raw.strip().lower()
        if (code, line) in CODEX_EXACT:
            return CODEX_EXACT[(code, line)]
        if any(code == want and line.startswith(prefix) for want, prefix in CODEX_KEYED):
            return True, 'API key'
    return None, ''

def agy_account():
    row = {'id': 'agy', 'name': AGENT_NAMES['agy'], 'installed': bool(shutil.which('agy')),
           'signedIn': None, 'method': '', 'account': '', 'expires': '', 'source': 'antigravity config'}
    if not row['installed']:
        return row
    home = Path.home()
    xdg_config = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config')
    scope = xdg_config / 'antigravity' / 'credential-user-scope'
    file_creds = (home / '.gemini' / 'oauth_creds.json', home / '.gemini' / 'antigravity-cli' / 'antigravity-oauth-token')
    settings_path = home / '.gemini' / 'antigravity-cli' / 'settings.json'
    has_scope = scope.is_file() and scope.stat().st_size > 0
    has_file_oauth = any(path.is_file() for path in file_creds)
    api_key_mode = bool(os.environ.get('GEMINI_API_KEY')) and (not has_scope and not has_file_oauth)
    if os.environ.get('GEMINI_API_KEY') and settings_path.is_file():
        try:
            api_key_mode = json.loads(settings_path.read_text()).get('modelProvider') == 'gemini'
        except (OSError, ValueError, AttributeError):
            pass
    if has_scope or has_file_oauth:
        row['signedIn'] = True
        row['method'] = 'Google OAuth'
    elif api_key_mode:
        row['signedIn'] = True
        row['method'] = 'Gemini API key'
    else:
        row['signedIn'] = False
    return row

def accounts():
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(lambda probe: probe(), (claude_account, codex_account, agy_account)))
    return {'accounts': rows, 'default': default_agent() or '',
            'choices': [{'id': row['id'], 'name': row['name'], 'installed': row['installed']} for row in rows]}

INSTRUCTIONS = Path('/etc/oninix/agents/system.md')
CLAUDE_FILES = (Path('/etc/claude-code/CLAUDE.md'), Path('/etc/claude-code/.claude/skills/oninix-system-change/SKILL.md'))
CODEX_FILES = (Path('/etc/codex/config.toml'), Path('/etc/codex/skills/oninix-system-change/SKILL.md'))

def harness():
    explicit = os.environ.get('FLEETWRIGHT_CONFIG')
    config = Path(explicit).expanduser() if explicit else Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'fleetwright/config.toml'
    configured, invalid = None, False
    try:
        data = tomllib.loads(config.read_text())
        configured = data.get('vault_path')
        invalid = 'vault_path' in data and not (isinstance(configured, str) and configured)
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        invalid = True
    notes = configured if isinstance(configured, str) and configured and not invalid else '~/Vault'
    return {'installed': bool(shutil.which('fleet-search') and shutil.which('agent')),
            'references': INSTRUCTIONS.is_file(),
            'claude': all(path.is_file() for path in CLAUDE_FILES), 'codex': all(path.is_file() for path in CODEX_FILES),
            'notes': notes, 'notesExist': Path(notes).expanduser().is_dir(), 'configInvalid': invalid}

def meter(key, fetch, refresh):
    if not shutil.which(key):
        return None
    data = cached(key, 120, fetch, refresh=True) if refresh else read(CACHE / (key + '.json'))
    windows = data.get('windows', [])
    if not isinstance(windows, list):
        windows = []
    valid = [w for w in windows if isinstance(w, dict) and number(w.get('usedPercent'))
             and 0 <= w['usedPercent'] <= 100 and not str(w.get('id', '')).startswith('codex_')]
    def percent(minutes):
        return next((w['usedPercent'] for w in valid if w.get('windowMinutes') == minutes), None)
    if not valid:
        return None
    return {'agent': AGENT_NAMES[key], 'used': percent(300), 'week': percent(10080),
            'stale': data.get('stale') is not False or any(
                number(w.get('resetsAt')) and w['resetsAt'] <= time.time() for w in valid)}

def spending(refresh=False):
    with ThreadPoolExecutor(max_workers=3) as pool:
        claude = pool.submit(meter, 'claude', claude_usage, refresh)
        codex = pool.submit(meter, 'codex', codex_usage, refresh)
        ollama = pool.submit(models)
        budget = [row for result in (claude, codex) if (row := result.result()) is not None]
        installed = ollama.result()
    local = []
    if installed is not None or shutil.which('ollama'):
        listed = sorted({row['name'] for row in installed or [] if isinstance(row.get('name'), str) and row['name']})
        local.append({'node': 'Ollama', 'status': 'listed' if installed is not None else 'unavailable',
                      'listed': listed, 'checkedAt': int(time.time())})
    if refresh and not budget and not local and any(shutil.which(name) for name in AGENTS):
        return {'error': 'No subscription usage was returned'}
    return {'budget': budget, 'leastUsedFirst': [], 'local': local}

def terminal(title, command):
    subprocess.Popen(['oninix-app', 'kitty', '--class', 'oninix-agents', '--title', title,
                      '--directory', str(Path.home()), '--hold', *command], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def launch(agent):
    if agent not in AGENTS or not shutil.which(agent):
        raise ValueError('Agent is not installed')
    terminal(AGENT_NAMES[agent], [agent])

def login(agent):
    if agent not in LOGIN or not shutil.which(agent):
        raise ValueError('Agent is not installed')
    terminal(f'Sign in: {AGENT_NAMES[agent]}', LOGIN[agent])
