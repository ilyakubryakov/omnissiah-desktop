import datetime as dt
import fcntl
import json
import math
import os
from pathlib import Path
import selectors
import signal
import subprocess
import tempfile
import time
import urllib.request
import urllib.error

CACHE = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'oninix-briefing'

def read(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def cached(key, ttl, fetch, *, refresh=False):
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = CACHE / (key + '.json')
    with (CACHE / (key + '.lock')).open('a') as lock:
        os.chmod(lock.name, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = read(path)
        now = time.time()
        if 0 <= now - old.get('checkedAt', 0) < (5 if refresh else ttl):
            return old
        try:
            data = {**fetch(), 'updatedAt': now, 'stale': False, 'error': ''}
        except Exception as error:
            message = str(error) if isinstance(error, SummaryError) else 'Update unavailable'
            data = {**old, 'stale': True, 'error': message}
        data['checkedAt'] = now
        fd, tmp = tempfile.mkstemp(dir=CACHE, prefix=key + '.')
        try:
            with os.fdopen(fd, 'w') as out:
                json.dump(data, out, allow_nan=False)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return data

class SummaryError(Exception):
    pass

def number(value):
    return type(value) in (int, float) and math.isfinite(value)

def quota(key, label, used, minutes, reset):
    if not number(used) or used < 0:
        return None
    if isinstance(reset, str):
        try:
            reset = dt.datetime.fromisoformat(reset.replace('Z', '+00:00')).timestamp()
        except ValueError:
            reset = None
    return {'id': key, 'label': label, 'usedPercent': used,
            'windowMinutes': minutes if number(minutes) and minutes > 0 else None,
            'resetsAt': reset if number(reset) and reset > 0 else None}

def codex_response():
    try:
        proc = subprocess.Popen(['codex', 'app-server', '--listen', 'stdio://'],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    except FileNotFoundError:
        raise SummaryError('Codex CLI is not installed') from None
    def send(message):
        proc.stdin.write((json.dumps(message) + '\n').encode())
        proc.stdin.flush()
    try:
        send({'id': 1, 'method': 'initialize', 'params': {
            'clientInfo': {'name': 'oninix_panel', 'title': 'OniNix Panel', 'version': '1.0'}}})
        deadline, pending, total = time.monotonic() + 20, b'', 0
        with selectors.DefaultSelector() as events:
            events.register(proc.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                if not events.select(min(1, max(0, deadline - time.monotonic()))):
                    continue
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                pending += chunk
                total += len(chunk)
                if total > 4 * 1024 * 1024:
                    break
                while b'\n' in pending:
                    line, pending = pending.split(b'\n', 1)
                    data = json.loads(line)
                    if data.get('id') == 1:
                        if 'error' in data:
                            raise SummaryError('Codex client could not initialize')
                        send({'method': 'initialized', 'params': {}})
                        send({'id': 2, 'method': 'account/rateLimits/read', 'params': {}})
                    elif data.get('id') == 2:
                        if 'error' in data:
                            message = str(data['error']).lower()
                            if any(s in message for s in ('auth', 'login', 'logged', '401', 'chatgpt')):
                                raise SummaryError('Check Codex sign-in: codex login')
                            raise SummaryError('Codex limits unavailable')
                        return data['result']
        raise SummaryError('Codex limits request timed out')
    finally:
        proc.stdin.close()
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        proc.stdout.close()

def codex_usage():
    data = codex_response()
    buckets = data.get('rateLimitsByLimitId') or {'codex': data.get('rateLimits')}
    windows = []
    for key, bucket in sorted(buckets.items(), key=lambda pair: pair[0] != 'codex'):
        if not isinstance(bucket, dict):
            continue
        for slot in ('primary', 'secondary'):
            value = bucket.get(slot)
            if not isinstance(value, dict):
                continue
            row = quota(key + ':' + slot, bucket.get('limitName') or key,
                        value.get('usedPercent'), value.get('windowDurationMins'), value.get('resetsAt'))
            if row:
                windows.append(row)
    if not windows:
        raise SummaryError('No subscription limits returned by Codex')
    return {'windows': windows}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def claude_usage():
    directory = Path(os.environ.get('CLAUDE_CONFIG_DIR', Path.home() / '.claude'))
    auth = read(directory / '.credentials.json').get('claudeAiOauth', {})
    token = auth.get('accessToken')
    if not token:
        raise SummaryError('Sign in to Claude Code on this machine')
    if number(auth.get('expiresAt')) and auth['expiresAt'] <= time.time() * 1000:
        raise SummaryError('Open Claude Code to refresh sign-in')
    request = urllib.request.Request('https://api.anthropic.com/api/oauth/usage', headers={
        'Authorization': 'Bearer ' + token, 'anthropic-beta': 'oauth-2025-04-20',
        'User-Agent': 'OniNixPanel/1.0'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=12) as response:
            data = json.loads(response.read(1024 * 1024))
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise SummaryError('Open Claude Code to refresh sign-in') from None
        if error.code == 429:
            raise SummaryError('Claude usage endpoint is busy; retrying later') from None
        raise SummaryError('Claude limits unavailable') from None
    windows = []
    for key, label, minutes in [('five_hour', 'All models', 300), ('seven_day', 'All models', 10080),
                                ('seven_day_sonnet', 'Sonnet', 10080), ('seven_day_opus', 'Opus', 10080),
                                ('seven_day_oauth_apps', 'OAuth apps', 10080)]:
        value = data.get(key)
        if isinstance(value, dict):
            row = quota(key, label, value.get('utilization'), minutes, value.get('resets_at'))
            if row:
                windows.append(row)
    if not windows:
        raise SummaryError('No subscription limits returned by Claude')
    return {'windows': windows}
