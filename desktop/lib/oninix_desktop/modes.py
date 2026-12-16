from .common import save
from .common import runtime
from .common import run
from .common import read_json
import fcntl
import json
import time
import subprocess
import oninix_gaming as gaming
import oninix_notify
import oninix_shell as shell

def modes():
    return oninix_notify.modes()

def update_notification_modes(changes):
    current = modes()
    for name, enabled in changes.items():
        if enabled != (name in current):
            oninix_notify.set_mode(name, enabled)

def nightlight_state():
    status = json.loads(run(['oninix-theme-schedule', '--status']))
    return {'nightlight': status['nightlight'],
            'nightlight_override': status.get('nightlight_override'),
            'nightlight_scheduled': status.get('nightlight_scheduled', status['nightlight'])}

def nightlight():
    return nightlight_state()['nightlight']

def apply_nightlight(enabled, override, scheduled=None):
    if scheduled is None:
        scheduled = enabled and override is None
    run(['oninix-theme-schedule', '--nightlight', 'on' if scheduled else 'off'])
    if override is not None:
        run(['oninix-theme-schedule', '--nightlight-override', str(override)])

def set_dnd(value):
    update_notification_modes({'do-not-disturb': value})

def audio_defaults():
    objects = json.loads(run(['pw-dump']))
    configured = {'sink': None, 'source': None}
    available = {'sink': set(), 'source': set()}
    for obj in objects:
        props = obj.get('info', {}).get('props', {})
        for kind in available:
            if props.get('media.class') == 'Audio/' + ('Sink' if kind == 'sink' else 'Source'):
                available[kind].add(props.get('node.name'))
        if obj.get('type') == 'PipeWire:Interface:Metadata' and obj.get('props', {}).get('metadata.name') == 'default':
            for entry in obj.get('metadata', []):
                for kind in configured:
                    if entry.get('subject') == 0 and entry.get('key') == 'default.configured.audio.' + kind:
                        value = entry.get('value', {})
                        if isinstance(value, str):
                            value = json.loads(value)
                        configured[kind] = value.get('name')
    return configured, available

def set_audio_default(kind, name):
    command = ['pw-metadata', '-n', 'default']
    key = 'default.configured.audio.' + kind
    if name is None:
        run(command + ['-d', '0', key])
    else:
        run(command + ['0', key, json.dumps({'name': name}), 'Spa:String:JSON'])

def profile(name, expect=None, auto=None, *, game_prompt=False):
    if name not in {'normal', 'work', 'call', 'game', 'music'}:
        raise ValueError('Unknown desktop mode')
    path = runtime() / 'mode.json'
    with (runtime() / 'mode.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = read_json(path, {})
        if expect is not None and not expect(old):
            return False
        if game_prompt:
            entering = name == 'game'
            if (old.get('name') == 'game') == entering or games_running() is not entering:
                return False
        audio, available = audio_defaults()
        light = nightlight_state()
        current = {'dnd': 'do-not-disturb' in modes(), **light,
                   **{'audio_' + k: v for k, v in audio.items()}}
        base = {**current, **old.get('base', {})}
        applied = old.get('applied', {})
        for key, value in current.items():
            if key in applied and value != applied[key]:
                base[key] = value
        if 'nightlight' in old.get('base', {}) and 'nightlight_scheduled' not in old['base']:
            base['nightlight_scheduled'] = base['nightlight'] if base['nightlight_override'] is None else light['nightlight_scheduled']
        target = base.copy()
        game_state = old.get('gaming', {})
        if name != 'normal':
            target['dnd'] = name != 'work'
            if name == 'game':
                target.update(nightlight=False, nightlight_override=None, nightlight_scheduled=False)
            devices = read_json(shell.state() / 'oninix/work-mode-devices.json', {}).get(name, {})
            for kind in ('sink', 'source'):
                device = devices.get(kind)
                if device:
                    if device not in available[kind]:
                        raise ValueError('The selected ' + kind + ' is disconnected. Choose an available device in Work modes.')
                    target['audio_' + kind] = device
        light_applied = False
        try:
            for kind in ('sink', 'source'):
                if target['audio_' + kind] != current['audio_' + kind]:
                    set_audio_default(kind, target['audio_' + kind])
            set_dnd(target['dnd'])
            if any(target[key] != light[key] for key in light):
                light_applied = True
                apply_nightlight(target['nightlight'], target['nightlight_override'], target['nightlight_scheduled'])
            if name == 'music':
                run(['oninix-audio', 'music', 'on'])
            elif old.get('name') == 'music':
                run(['oninix-audio', 'music', 'off'])
            if name == 'game' and old.get('name') != 'game':
                update_notification_modes({'gaming': True})
                game_state = gaming.enter()
            elif old.get('name') == 'game' and name != 'game':
                update_notification_modes({'gaming': False})
                gaming.leave(game_state)
        except Exception:
            rollback = [lambda: set_dnd(current['dnd'])]
            rollback.extend(lambda k=k: set_audio_default(k, current['audio_' + k]) for k in ('sink', 'source'))
            if light_applied:
                rollback.append(lambda: apply_nightlight(light['nightlight'], light['nightlight_override'], light['nightlight_scheduled']))
            if name == 'music' and old.get('name') != 'music':
                rollback.append(lambda: run(['oninix-audio', 'music', 'off']))
            elif old.get('name') == 'music' and name != 'music':
                rollback.append(lambda: run(['oninix-audio', 'music', 'on']))
            if name == 'game' and old.get('name') != 'game':
                rollback.append(lambda: update_notification_modes({'gaming': False}))
            elif old.get('name') == 'game' and name != 'game':
                rollback.append(lambda: update_notification_modes({'gaming': True}))
            for restore in rollback:
                try:
                    restore()
                except Exception:
                    pass
            raise
        if name == 'normal':
            path.unlink(missing_ok=True)
        else:
            state = {'name': name, 'base': base, 'applied': target, 'gaming': game_state if name == 'game' else {},
                     'since': (old.get('since') if old.get('name') == name else None) or time.time()}
            if name == 'game' and auto:
                state['auto'] = auto
            save(path, state)
        if old.get('name', 'normal') != name:
            previous = old.get('name', 'normal').capitalize()
            try:
                run(['logger', '-t', 'oninix-mode', f'{name.capitalize()} mode on (was {previous})'])
            except (OSError, subprocess.SubprocessError):
                pass
    return True

GAME_QUIET_SECONDS = 5
GAME_OFFER_SECONDS = 60

def games_running():
    for running in (True, False):
        guard = 'assert(require("gaming").has_games() == ' + str(running).lower() + ')'
        try:
            if run(['hyprctl', 'eval', guard], timeout=2).strip() == b'ok':
                return running
        except (OSError, subprocess.SubprocessError):
            pass
    return None

def mode_session(state):
    return state.get('name', 'normal'), state.get('since')

def game_started():
    root = runtime()
    with (root / 'mode.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        current = mode_session(read_json(root / 'mode.json', {}))
    name = current[0]
    if name == 'game':
        return
    if name == 'call':
        with (root / 'game-offer.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            game_offer('game', session=current)
        return
    auto = {'from': name, 'at': time.time()}
    if not profile('game', expect=lambda old: mode_session(old) == current
                   and games_running() is True, auto=auto):
        return
    try:
        run(oninix_notify.argv('--app-name=Game mode', '--icon=input-gaming', '--', 'Game mode on',
             f'Turned on for the game. {name.capitalize()} mode comes back when it closes.'))
    except (OSError, subprocess.SubprocessError):
        pass
    game_closed()

def auto_of(state):
    if state.get('name') != 'game':
        return None
    auto = state.get('auto')
    if not isinstance(auto, dict):
        auto = {'from': state.get('auto_from')}
    return auto if auto.get('from') in ('normal', 'work', 'call', 'music') else None

def game_closed():
    path = runtime() / 'mode.json'
    if read_json(path, {}).get('name') != 'game':
        return
    with (path.parent / 'game-closed.lock').open('a') as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            active = wait_for_game_quiet(path)
            fcntl.flock(lock, fcntl.LOCK_UN)
            if not active or games_running() is True:
                return

def wait_for_game_quiet(path):
    quiet_since, previous = None, None
    while True:
        state = read_json(path, {})
        if state.get('name') != 'game':
            return False
        session, auto = mode_session(state), auto_of(state)
        current = (session, auto)
        running = games_running()
        if running is True:
            return True
        if running is None or current != previous:
            quiet_since = None
        previous = current
        if running is False:
            now = time.monotonic()
            if quiet_since is None:
                quiet_since = now
            if now - quiet_since >= GAME_QUIET_SECONDS:
                if auto is None:
                    game_offer('normal', session=session)
                    return False
                if profile(auto['from'], expect=lambda old: (mode_session(old), auto_of(old)) == current
                           and games_running() is False):
                    return False
                quiet_since = None
        time.sleep(1)

def game_offer(target, *, session=None):
    entering = target == 'game'
    state = read_json(runtime() / 'mode.json', {})
    if (state.get('name') == 'game') == entering or auto_of(state):
        return
    expected = mode_session(state)
    if session is not None and expected != session:
        return
    if entering:
        action, title = 'Enable Game mode', 'Game started'
        body = 'Click to enable Game mode and free resources by pausing local AI and selected apps.'
    else:
        action, title = 'Return to Normal', 'Game closed'
        body = 'Click to return to Normal and restore paused apps and services.'
    urgency = 'critical' if entering and session is not None else 'normal'
    expire_ms = -1 if entering and session is not None else 15000
    try:
        chosen = oninix_notify.wait_action(
            title, body, app='Game mode', icon='input-gaming', urgency=urgency,
            expire_ms=expire_ms, actions={'default': action}, timeout=GAME_OFFER_SECONDS)
    except oninix_notify.Unavailable:
        return
    if chosen == 'default':
        if profile(target, expect=lambda old: mode_session(old) == expected and auto_of(old) is None,
                   game_prompt=True) and entering and session is not None:
            game_closed()
