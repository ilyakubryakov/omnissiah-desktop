import collections
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

OLLAMA = 'http://127.0.0.1:11434'
SAMPLE_S = 2.0
IDLE_S = 6.0
EVICT_SAMPLES = 3
RECOVER_SAMPLES = 3
EVICT_COOLDOWN_S = 60.0
RESTART_SETTLE_S = 3.0
DEFAULT_RESERVE_MIB = 1536
CONFIG_PATH = Path.home() / '.config/oninix/vram-guard.json'
PANEL_ERROR = re.compile(r'Failed to create graphics context|Failed to create RHI|eglSwapBuffers failed with 0x3003')

DEFAULTS = {'evict_below_mib': 600, 'evict_now_below_mib': 300, 'recover_above_mib': 1536,
            'restarts_per_window': 2, 'window_s': 600, 'enabled': True}

Sample = collections.namedtuple('Sample', 'gpu_status free_mib model_loaded panel_error_seen locked')

def parse_config(text):
    cfg = dict(DEFAULTS)
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError('top level is not an object')
        for key, default in DEFAULTS.items():
            if key not in data:
                continue
            value = data[key]
            if isinstance(default, bool):
                if not isinstance(value, bool):
                    raise ValueError(f'{key} must be true or false')
            elif not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f'{key} must be a positive integer')
            cfg[key] = value
        if cfg['evict_now_below_mib'] > cfg['evict_below_mib']:
            raise ValueError('evict_now_below_mib exceeds evict_below_mib')
    except (ValueError, TypeError) as exc:
        return dict(DEFAULTS), str(exc)
    return cfg, None

def load_config(path=CONFIG_PATH):
    try:
        text = Path(path).read_text()
    except FileNotFoundError:
        return dict(DEFAULTS), None
    except (OSError, ValueError) as exc:
        return dict(DEFAULTS), str(exc)
    return parse_config(text)

def new_state():
    return {'low': 0, 'roomy': 0, 'last_evict': None, 'damaged': False, 'restarts': [],
            'blocked_told': False}

def step(state, sample, now, cfg):
    actions = []
    if not cfg['enabled']:
        return actions
    if sample.panel_error_seen and not state['damaged']:
        state['damaged'] = True
        actions.append(('log', 'panel graphics errors seen: panel marked damaged'))
    if sample.gpu_status != 'ok' or sample.free_mib is None:
        state['low'] = state['roomy'] = 0
        return actions
    free = sample.free_mib

    state['low'] = state['low'] + 1 if free < cfg['evict_below_mib'] else 0
    state['roomy'] = state['roomy'] + 1 if free >= cfg['recover_above_mib'] else 0

    if sample.model_loaded and (free < cfg['evict_now_below_mib'] or state['low'] >= EVICT_SAMPLES):
        last = state['last_evict']
        if last is None or now - last >= EVICT_COOLDOWN_S:
            state['last_evict'] = now
            state['low'] = 0
            actions.append(('evict', free))
            actions.append(('notify', 'normal', 'Local model unloaded',
                            f'{free} MiB VRAM was left for the desktop.'))

    if state['damaged'] and state['roomy'] >= RECOVER_SAMPLES and not sample.locked:
        state['restarts'] = [t for t in state['restarts'] if now - t < cfg['window_s']]
        if len(state['restarts']) < cfg['restarts_per_window']:
            state['restarts'].append(now)
            state['damaged'] = False
            state['roomy'] = 0
            state['blocked_told'] = False
            actions.append(('restart_panel',))
        elif not state['blocked_told']:
            state['blocked_told'] = True
            actions.append(('notify', 'critical', 'Panel surfaces lost',
                            'Panel surfaces lost; restart blocked by rate limit'))
    return actions

def can_load(need_mib, reserve_mib, gpu_status, free_mib, model_loaded, game_mode):
    if game_mode:
        return 1, 'Game mode is on'
    if model_loaded:
        return 0, 'a model is already loaded'
    if gpu_status != 'ok' or free_mib is None:
        return 2, 'free VRAM unknown'
    if free_mib >= need_mib + reserve_mib:
        return 0, f'{free_mib} MiB free'
    return 1, f'{free_mib} MiB free, need {need_mib} + {reserve_mib} MiB reserve'

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def _http(url, data=None, timeout=0.5):
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'} if data else {})
    with _OPENER.open(req, timeout=timeout) as resp:
        return resp.read()

def ollama_models():
    names = []
    try:
        for model in json.loads(_http(OLLAMA + '/api/ps')).get('models') or []:
            if model.get('size_vram', 0) > 0 and isinstance(model.get('name'), str):
                names.append(model['name'])
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        pass
    return names

def ollama_model():
    names = ollama_models()
    return names[0] if names else None

def model_loaded():
    return bool(ollama_models())

def unload_models():
    names = ollama_models()
    if not names:
        return 'no loaded ollama models'
    done = []
    for name in names:
        try:
            _http(OLLAMA + '/api/generate', json.dumps({'model': name, 'keep_alive': 0}).encode(), timeout=3)
            done.append(f'ollama:{name}')
        except (OSError, http.client.HTTPException) as exc:
            done.append(f'ollama:{name} failed: {exc}')
    return ', '.join(done)

def _runtime_file(name):
    runtime = os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'
    return Path(runtime) / 'oninix-desktop' / name

def is_locked():
    try:
        return _runtime_file('locked').read_text().strip() == '1'
    except OSError:
        return False

def game_mode_on():
    try:
        return json.loads(_runtime_file('mode.json').read_text()).get('name') == 'game'
    except (OSError, ValueError, AttributeError):
        return False

def log(text):
    print(f'oninix-vram-guard: {text}', file=sys.stderr, flush=True)

def notify(urgency, title, body):
    try:
        subprocess.run(['notify-send', f'--urgency={urgency}', '--app-name=VRAM guard', '--', title, body],
                       timeout=5, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f'notification failed: {exc}')

class JournalWatcher(threading.Thread):

    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.latest_error_at = None

    def take(self, not_before):
        with self.lock:
            latest, self.latest_error_at = self.latest_error_at, None
        return latest is not None and latest >= not_before

    def record(self, line):
        try:
            entry = json.loads(line)
            if not PANEL_ERROR.search(entry['MESSAGE']):
                return
            when = int(entry['__MONOTONIC_TIMESTAMP']) / 1_000_000
        except (KeyError, TypeError, ValueError):
            return
        with self.lock:
            if self.latest_error_at is None or when > self.latest_error_at:
                self.latest_error_at = when

    def run(self):
        since = 'now'
        while True:
            try:
                proc = subprocess.Popen(['journalctl', '--user', '-b', '-u', 'oninix-panel.service', '-f',
                                         '-o', 'json', '--output-fields=MESSAGE', '--since', since],
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        stdin=subprocess.DEVNULL, text=True, errors='replace')
                for line in proc.stdout:
                    self.record(line)
                proc.wait()
            except OSError as exc:
                log(f'journalctl unavailable: {exc}')
            since = f'@{int(time.time()) - 1}'
            time.sleep(5)

def execute(action):
    kind = action[0]
    if kind == 'log':
        log(action[1])
    elif kind == 'evict':
        log(f'free VRAM {action[1]} MiB with a model loaded: unloading ({unload_models()})')
    elif kind == 'notify':
        notify(*action[1:])

def restart_panel():
    log('restarting oninix-panel.service')
    try:
        sibling = Path(__file__).resolve().parents[1] / 'bin/oninix-panel-restart'
        restart = str(sibling) if sibling.is_file() else (shutil.which('oninix-panel-restart') or 'oninix-panel-restart')
        done = subprocess.run([restart], timeout=60,
                              check=False, stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        log(f'panel restart failed: {exc}')
        return False
    if not done:
        log('panel restart was refused by systemd')
    return done

def panel_pid():
    try:
        out = subprocess.run(['systemctl', '--user', 'show', '-p', 'MainPID', '--value', 'oninix-panel.service'],
                             capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout.strip()
        return int(out) if out.isdecimal() else 0
    except (OSError, subprocess.SubprocessError):
        return 0

def _relevant_gpu_uuids():
    uuids = set()
    try:
        out = subprocess.run(['nvidia-smi', '--query-compute-apps=gpu_uuid,process_name', '--format=csv,noheader'],
                             capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return uuids
    if out.returncode != 0:
        return uuids
    for line in out.stdout.splitlines():
        parts = [p.strip() for p in line.split(',', 1)]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            continue
        exe = parts[1].split()[0]
        proc = Path(exe).name.lower()
        if 'ollama' in proc:
            uuids.add(parts[0])
    return uuids

def gpu_measure():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=uuid,memory.total,memory.free', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=3)
    except FileNotFoundError:
        return 'none', None
    except (OSError, subprocess.SubprocessError):
        return 'unknown', None
    if out.returncode != 0:
        return 'unknown', None
    gpus = {}
    for line in out.stdout.splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split(',')]
        if len(parts) != 3 or not parts[0]:
            return 'unknown', None
        try:
            _total, free = int(parts[1]), int(parts[2])
        except ValueError:
            return 'unknown', None
        gpus[parts[0]] = free
    if not gpus:
        return 'unknown', None
    if len(gpus) > 1:
        relevant = _relevant_gpu_uuids() & set(gpus)
        if relevant:
            return 'ok', min(gpus[u] for u in relevant)
    return 'ok', min(gpus.values())

def run_daemon():
    watcher = JournalWatcher()
    watcher.start()
    cfg, problem = load_config()
    if problem:
        log(f'invalid {CONFIG_PATH}: {problem}; using defaults')
    state, loaded_at, last_problem = new_state(), time.monotonic(), problem
    damaged_pid = 0
    errors_since = 0.0
    log('started')
    while True:
        now = time.monotonic()
        if now - loaded_at >= 30:
            loaded_at = now
            cfg, problem = load_config()
            if problem and problem != last_problem:
                log(f'invalid {CONFIG_PATH}: {problem}; using defaults')
            last_problem = problem
        error = watcher.take(errors_since)
        if error and not state['damaged']:
            damaged_pid = panel_pid()
        elif state['damaged'] and damaged_pid:
            current = panel_pid()
            if current and current != damaged_pid:
                state['damaged'], damaged_pid = False, 0
                log('the damaged panel was replaced: nothing to restart')
        idle = True
        if cfg['enabled']:
            loaded = model_loaded()
            if loaded or error or state['damaged']:
                idle = False
                status, free = gpu_measure()
                sample = Sample(status, free, loaded and status == 'ok', error, is_locked())
            else:
                sample = Sample('unknown', None, False, False, False)
            for action in step(state, sample, now, cfg):
                if action[0] != 'restart_panel':
                    execute(action)
                    continue
                if now < state.get('retry_after', 0):
                    if state['restarts'] and state['restarts'][-1] == now:
                        state['restarts'].pop()
                    state['damaged'] = True
                    continue
                restarted = restart_panel()
                errors_since = time.monotonic() + RESTART_SETTLE_S
                if restarted:
                    damaged_pid = 0
                    state.pop('retry_after', None)
                    notify('normal', 'Panel restarted', 'Its surfaces were lost when the GPU ran out of memory.')
                else:
                    if state['restarts'] and state['restarts'][-1] == now:
                        state['restarts'].pop()
                    state['damaged'] = True
                    state['retry_after'] = time.monotonic() + 10
        time.sleep(IDLE_S if idle else SAMPLE_S)

USAGE = 'usage: oninix-vram-guard [run | can-load <MiB> [--reserve MiB]]'

def main(argv):
    if argv and argv[0] == 'can-load':
        args = argv[1:]
        reserve = DEFAULT_RESERVE_MIB
        try:
            if '--reserve' in args:
                i = args.index('--reserve')
                reserve = int(args[i + 1])
                del args[i:i + 2]
            need = int(args[0])
        except (IndexError, ValueError):
            print(USAGE, file=sys.stderr)
            return 2
        status, free = gpu_measure()
        code, why = can_load(need, reserve, status, free, model_loaded(), game_mode_on())
        print(why, file=sys.stderr)
        return code
    if argv and argv[0] not in ('run', 'daemon'):
        print(USAGE, file=sys.stderr)
        return 2
    run_daemon()
    return 0
