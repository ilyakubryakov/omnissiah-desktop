from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
import urllib.parse

import oninix_agent_config

AGENTS = ('claude', 'codex', 'agy', 'opencode')
AGENT_NAMES = dict(zip(AGENTS, ('Claude', 'Codex', 'Antigravity', 'OpenCode')))
INSTRUCTION_FILES = ('CLAUDE.md', 'AGENTS.md', 'GEMINI.md')

def default_agent():
    return oninix_agent_config.default_agent() or 'claude'

def default_launch_flags(name):
    if os.environ.get('ONINIX_AGENT_AUTO') != '1':
        return []
    return list({
        'claude': ('--permission-mode', 'auto'),
        'codex': ('--ask-for-approval', 'on-request'),
        'agy': ('--mode', 'auto'),
        'opencode': (),
    }.get(name, ()))

def peer_agents(primary=None):
    primary = primary or default_agent()
    order = ('agy', 'codex', 'claude')
    return tuple(tool for tool in order if tool != primary)[:2]

def agy_conversations_db():
    return Path.home() / '.gemini/antigravity-cli/conversation_summaries.db'

def _parse_iso_epoch(text):
    if not text or not isinstance(text, str):
        return 0
    normalized = text.strip().replace(' ', 'T')
    if '.' in normalized:
        head, tail = normalized.split('.', 1)
        tz_pos = next((i for i, ch in enumerate(tail) if ch in '+-Z'), len(tail))
        frac, tz = tail[:tz_pos], tail[tz_pos:]
        normalized = f'{head}.{frac[:6]}{tz}'
    if normalized.endswith('Z'):
        normalized = normalized[:-1] + '+00:00'
    try:
        return int(datetime.fromisoformat(normalized).timestamp())
    except ValueError:
        return 0

def agy_conversations(directory=None, limit=12, db_path=None):
    path = Path(db_path) if db_path is not None else agy_conversations_db()
    if not path.is_file():
        return []
    target = os.path.realpath(directory) if directory is not None else None
    try:
        uri = path.resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True, timeout=0.5)
    except (OSError, sqlite3.Error):
        return []
    query = (
        'SELECT conversation_id, title, preview, step_count, last_modified_time, '
        'status, workspace_uris, last_user_input_step_index '
        'FROM conversation_summaries '
        "WHERE parent_conversation_id = '' AND nesting_depth = 0 AND killed = 0 "
        "AND (title != '' OR (last_user_input_step_index >= 0 AND step_count >= 10)) "
        'ORDER BY last_modified_time DESC'
    )
    try:
        rows = conn.execute(query).fetchall()
    except sqlite3.OperationalError:
        conn.close()
        try:
            conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0.5)
            rows = conn.execute(query).fetchall()
        except (OSError, sqlite3.Error):
            return []
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    results = []
    for cid, title, preview, steps, modified, status, raw_uris, last_input in rows:
        try:
            if not cid or not isinstance(cid, str):
                continue
            title = str(title or '').strip()
            preview = str(preview or '').strip()
            step_count = int(steps or 0)
            if not title and (not isinstance(last_input, int) or last_input < 0 or step_count < 10):
                continue
            parsed_uris = json.loads(raw_uris) if isinstance(raw_uris, str) and raw_uris else []
            workspaces = []
            for uri_item in parsed_uris if isinstance(parsed_uris, list) else []:
                if isinstance(uri_item, str) and uri_item.startswith('file://'):
                    parsed = urllib.parse.urlsplit(uri_item)
                    workspaces.append(os.path.realpath(urllib.parse.unquote(parsed.path)))
            if target is not None and target not in workspaces:
                continue
            clean_status = str(status or '').removeprefix('CASCADE_RUN_STATUS_').lower()
            results.append({
                'id': cid,
                'title': title or preview[:80] or cid[:8],
                'status': clean_status,
                'steps': step_count,
                'updated': _parse_iso_epoch(modified),
                'workspaces': workspaces,
            })
        except (TypeError, ValueError):
            continue
        if len(results) >= limit:
            break
    return results

def interactive_prompt(name, text):
    if name == 'agy':
        return ['--prompt-interactive', text]
    if name == 'opencode':
        return ['--prompt', text]
    return ['--', text]

def extra_agent_mode(tool, args):
    admin = {
        'opencode': {'acp', 'agent', 'api', 'attach', 'auth', 'completion', 'debug', 'help', 'install',
                     'machine', 'mcp', 'models', 'pair', 'plugin', 'plugins', 'reload', 'serve',
                     'service', 'session', 'stats', 'uninstall', 'update', 'upgrade', 'web'},
        'agy': {'acp', 'agent', 'agents', 'api', 'changelog', 'completion', 'debug', 'help', 'install',
                'mcp', 'mic-serve', 'models', 'plugin', 'plugins', 'remote-control', 'update', 'upgrade'},
    }[tool]
    with_value = {
        'opencode': {'--server', '--log-level', '-m', '--model', '-s', '--session', '--prompt', '--agent',
                     '--hostname', '--port'},
        'agy': {'--add-dir', '--agent', '--conversation', '--effort', '-i', '--prompt-interactive',
                '--input-format', '--json-schema', '--log-file', '--mode', '--model', '--output-format',
                '--print-timeout', '--project', '--settings'},
    }[tool]
    mode, first_positional = 'interactive', True
    tokens = iter(args)
    for arg in tokens:
        opt, equals, value = arg.partition('=')
        if opt == '--':
            break
        if opt in {'--help', '-h', '--version', '-v', '--completions', '--wizard'}:
            return 'admin'
        if tool == 'agy' and opt in {'-p', '--print', '--prompt'}:
            value = value if equals else next(tokens, '')
            mode = 'admin' if value.strip() == '/usage' else 'headless'
        elif tool == 'agy' and opt == '--input-format':
            value = value if equals else next(tokens, '')
            if value.strip() == 'stream-json':
                mode = 'headless'
        elif opt in with_value and not equals:
            next(tokens, None)
        elif not arg.startswith('-') and first_positional:
            first_positional = False
            if arg in admin:
                return 'admin'
            if tool == 'opencode' and arg == 'run':
                mode = 'headless'
    return mode
