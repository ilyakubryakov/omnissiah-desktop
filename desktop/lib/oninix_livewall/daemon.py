from pathlib import Path
import select
import signal
import subprocess
import sys
import time

from . import config as wall_config
from . import frames as wall_frames
from . import gpu as wall_gpu
from . import library as wall_library
from . import overlay as wall_overlay
from . import renderer as wall_renderer
from . import session as wall_session
from . import state as wall_state
from . import status as wall_status

STILL_FAILED = {}
CAPTURE_TRIED = {}
CAPTURE_WINDOW = 60.0

CAPTURE_RETRY = 600.0

START_GRACE = 1.0
LONG_PAUSE = 300.0
START_LIMIT = 15.0
WINDOW_REASONS = {'covered', 'maximized', 'fullscreen'}

def in_grace(renderer, output):
    if renderer.settled:
        return False
    if renderer.ran < START_GRACE:
        return True
    mapped = renderer.proc is not None and wall_session.renderer_mapped(output, renderer.proc.pid)
    frame_done = renderer.frame is None or wall_frames.frame_ready(renderer.frame) or wall_frames.frame_failed(renderer.frame)
    if mapped and frame_done:
        renderer.settled = True
    elif renderer.ran >= START_LIMIT:
        renderer.settled = True
        missing = ' and '.join(x for x, ok in (('layer', mapped), ('frame', frame_done)) if not ok)
        print(f'start grace ended after {START_LIMIT:.0f} s of play without its {missing}', flush=True)
    return not renderer.settled

OUTPUT_EVENTS = {b'configreloaded', b'monitoradded', b'monitoraddedv2',
                 b'monitorremoved', b'monitorremovedv2'}
WINDOW_EVENTS = {b'workspace', b'workspacev2', b'fullscreen', b'openwindow',
                 b'closewindow', b'movewindow', b'movewindowv2', b'changefloatingmode',
                 b'activewindow', b'activewindowv2', b'activespecial', b'activespecialv2',
                 b'moveworkspace', b'moveworkspacev2', b'pin', b'focusedmon'}

def event_types(buffer, data):
    *lines, tail = (buffer + data).split(b'\n')
    return {line.partition(b'>>')[0] for line in lines}, tail

def file_stamp(path):
    try:
        info = path.stat()
        return info.st_ino, info.st_mtime_ns
    except OSError:
        return None

def selection_stamp():
    try:
        info = wall_state.CONFIG.stat()
        return getattr(info, 'st_ino', 0), getattr(info, 'st_mtime_ns', info.st_mtime)
    except OSError:
        return None

def wallpaper_stamp():
    theme = wall_state.STATE_DIR / 'theme'
    return tuple(file_stamp(p) for p in (theme / 'name', theme / 'current', theme / 'wallpapers.json',
                                        theme / 'wallpapers', wall_state.HOME / '.cache/hyprlock-wall'))

def output_stamp():
    return tuple(file_stamp(p) for p in (wall_state.STATE_DIR / 'oninix/monitors.conf',
                                        Path('/etc/oninix/monitors.conf'),
                                        wall_state.HOME / '.config/oninix/monitors.conf'))

def daemon():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    underlays = {}
    try:
        _daemon_loop(underlays=underlays)
    finally:
        try:
            for renderer in (wall_overlay.CAPTURE_RENDERER[0], CURRENT_RENDERER[0]):
                if renderer:
                    renderer.stop()
        finally:
            for output, paths in underlays.items():
                for path in paths:
                    wall_frames.forget_image(output, path)

CURRENT_RENDERER = [None]

def _daemon_loop(ticks=None, *, underlays=None):
    while not wall_session.session_env():
        time.sleep(2)
    events, renderer, item = None, None, None
    chosen = None
    output = wall_status.main_output()
    if underlays is None:
        underlays = {}
    monitor_stamp, events_buffer = output_stamp(), b''
    underlay = None
    underlay_path = None
    failures, failed_at, reason, refresh, verify_tick = 0, 0.0, '', True, 0
    waiting_vram = False
    chosen_at = time.monotonic()
    active_choice = None
    last_tick = time.monotonic()
    last_mode = None
    last_status = None
    static_due = 0.0

    def stop_renderer():
        nonlocal renderer
        if renderer:
            renderer.stop()
            renderer = None
            CURRENT_RENDERER[0] = None

    static_seen = [None, None]
    static_failed = None

    def show_image(path):
        if chosen is not None and selection_stamp() != chosen[2]:
            return False
        previous = underlays.get(output, ())
        underlays[output] = (*previous, path)
        if not wall_frames.show_image(output, path):
            underlays[output] = previous
            return False
        underlays[output] = (path,)
        return True

    def show_static():
        nonlocal underlay, underlay_path, static_failed
        stamp = wallpaper_stamp()
        now = time.monotonic()
        if stamp != static_seen[0]:
            if static_failed and stamp == static_failed[0] and now < static_failed[1]:
                return
            path = wall_frames.static_wallpaper()
            if not path:
                static_failed = (wallpaper_stamp(), time.monotonic() + 30)
                return
            static_failed = None
            static_seen[:] = [wallpaper_stamp(), path]
        path = static_seen[1]
        if (underlay != 'static' or underlay_path != path) and show_image(path):
            underlay, underlay_path = 'static', path

    def show_still(item, placement, properties):
        nonlocal underlay, underlay_path
        if item['type'] == 'video':
            key = (item['id'], output, tuple(sorted(placement.items())))
            failed = STILL_FAILED.get(key)
            if failed and time.monotonic() - failed < 300:
                path = None
            else:
                path = wall_frames.still_frame(item, output, placement)
                if path is None:
                    STILL_FAILED[key] = time.monotonic()
        else:
            path = wall_frames.frame_path(item, output, placement, properties)
            path = path if wall_frames.frame_ready(path) else None
        if path is None:
            show_static()
        elif underlay != ('still', str(path)) and show_image(path):
            underlay, underlay_path = ('still', str(path)), str(path)
            wall_frames.prune_cache({path})

    last_idle_window_check = -1e9
    previous_hold = ''
    poster_key = None
    while ticks is None or ticks > 0:
        if ticks is not None:
            ticks -= 1
        topology, seen = False, set()
        if events is None:
            try:
                events = wall_session.hypr_events()
                events_buffer = b''
                topology = True
            except (OSError, KeyError):
                events = None
        delay = max(0.0, static_due - time.monotonic()) if last_mode == 'static' else 1.0
        readable = events and select.select([events], [], [], delay)[0]
        if readable:
            try:
                data = events.recv(65536)
                if not data:
                    raise OSError
                seen, events_buffer = event_types(events_buffer, data)
            except BlockingIOError:
                pass
            except OSError:
                events.close()
                events = None
                wall_session.session_env()
        elif not events:
            time.sleep(delay)
        if last_mode == 'static' and readable and events and not topology and not seen & OUTPUT_EVENTS:
            if time.monotonic() < static_due:
                continue
        monitors_changed = output_stamp()
        topology |= bool(seen & OUTPUT_EVENTS) or monitors_changed != monitor_stamp
        monitor_stamp = monitors_changed
        window_event = last_mode != 'static' and bool(seen & WINDOW_EVENTS)
        if window_event and (renderer is None or renderer.paused or renderer.unloaded):
            now_win = time.monotonic()
            if now_win - last_idle_window_check < 2.0:
                window_event = False
            else:
                last_idle_window_check = now_win
        refresh |= topology or window_event
        if topology:
            new_output = wall_status.main_output()
            if new_output != output:
                stop_renderer()
                for path in underlays.get(output, ()):
                    wall_frames.forget_image(output, path)
                output, underlay = new_output, None
        if renderer and (topology or verify_tick == 29):
            size = wall_frames.output_size(output, fresh=True)
            if size and renderer.size is None:
                renderer.size = size
            if size and renderer.item['type'] != 'video' and renderer.frame is None:
                stop_renderer()
                underlay = None
            elif size and size != renderer.size:
                stop_renderer()
                underlay = None
        verify_tick = (verify_tick + 1) % 30
        if (underlay and (topology or (last_mode != 'static' and verify_tick == 0)
                          or (underlay == 'static' and static_seen[0] != wallpaper_stamp()))
                and wall_frames.image_shown(output) not in {underlay_path, None}):
            underlay = None
        stamp = selection_stamp()
        config = wall_config.read_config()
        if selection_stamp() != stamp:
            continue
        if chosen != (config['mode'], config['item'], stamp):
            chosen = (config['mode'], config['item'], stamp)
            refresh = True
            if (config['mode'], config['item']) != active_choice:
                active_choice = (config['mode'], config['item'])
                chosen_at = time.monotonic()
            fresh = wall_library.find_item(config['item']) if config['mode'] == 'live' and config['item'] else None
            if selection_stamp() != stamp:
                chosen = None
                continue
            if renderer and (not fresh or fresh['id'] != renderer.item['id']):
                stop_renderer()
            item, failures = fresh, 0
        state, error = 'stopped', ''
        hold = 'manual' if config.get('paused') else ''
        battery_mode = config.get('battery', 'play')
        if config['mode'] == 'live' and battery_mode != 'play' and wall_session.on_battery():
            if battery_mode == 'poster':
                hold = 'poster'
            elif not hold:
                hold = 'battery'
        if hold != previous_hold:
            refresh = True
            if reason in ('manual', 'battery', 'poster'):
                reason = ''
            previous_hold = hold
        if not hold or topology or config['mode'] != 'live':
            poster_key = None
        if config['mode'] != last_mode:
            static_seen[0] = None
            static_failed = None
            last_mode = config['mode']
        if config['mode'] != 'live':
            stop_renderer()
            show_static()
            reason = ''
            static_due = time.monotonic() + 5.0
        elif not item:
            stop_renderer()
            show_static()
            state, error, reason = 'error', 'The selected wallpaper is not installed', ''
        elif not item['supported']:
            stop_renderer()
            show_static()
            state, error, reason = 'error', item['reason'], ''
        elif wall_session.game_mode():
            stop_renderer()
            show_still(item, wall_config.placement_of(config, item['id']), wall_config.property_args(item, config))
            state, reason, waiting_vram = 'unloaded', 'game', False
        elif hold == 'poster' or (hold and renderer is None):
            stop_renderer()
            key = (chosen, output)
            if poster_key != key or not underlay or verify_tick == 0:
                show_still(item, wall_config.placement_of(config, item['id']), wall_config.property_args(item, config))
                poster_key = key
            state, reason, waiting_vram = ('unloaded' if hold == 'poster' else 'paused'), hold, False
        else:
            placement = wall_config.placement_of(config, item['id'])
            deferred_start = False
            if renderer and not renderer.alive():
                stop_renderer()
                if item['type'] == 'video' or wall_gpu.vram_allows_start(fresh=True):
                    failures += 1
                    failed_at = time.monotonic()
                else:
                    waiting_vram = True
                    wall_gpu.vram_strike()
            if failures >= 3 and time.monotonic() - failed_at > 300:
                failures = 0
            if renderer and not renderer.unloaded and wall_gpu.llm_active():
                renderer.yield_gpu()
                print(f'yielded the GPU to the local LLM on {output}, item {item["id"]}', flush=True)
                show_still(item, renderer.placement, renderer.properties)
            if renderer and renderer.item['type'] != 'video' and not renderer.unloaded:
                status, free = wall_gpu.gpu_free_mb()
                if status == 'ok' and free < wall_gpu.GPU_PRESSURE_MB:
                    renderer.yield_gpu()
                    wall_gpu.vram_strike()
                    print(f'yielded the GPU ({free} MiB free) on {output}, item {item["id"]}', flush=True)
                    show_still(item, renderer.placement, renderer.properties)
            properties = wall_config.property_args(item, config)
            if (renderer and not renderer.unloaded and not renderer.paused and not reason
                    and wall_frames.surface_recreated(output, renderer.surface_at)):
                print(f'wallpaper surface recreated: restarting the renderer on {output}', flush=True)
                stop_renderer()
            if renderer is None and failures < 3:
                show_still(item, placement, properties)
                if selection_stamp() != stamp:
                    continue
                if not wall_session.game_mode():
                    try:
                        frame = None if item['type'] == 'video' else wall_frames.frame_path(item, output, placement, properties)
                        renderer = wall_renderer.Renderer(item, output, placement, properties, frame)
                        CURRENT_RENDERER[0] = renderer
                        renderer.start()
                        refresh = True
                        waiting_vram = False
                    except wall_state.Deferred as why:
                        renderer, waiting_vram = None, isinstance(why, wall_state.NoVram)
                        deferred_start = True
                        CURRENT_RENDERER[0] = None
                    except (wall_state.Fail, OSError) as failure:
                        renderer, error, failures, failed_at = None, str(failure), 3, time.monotonic()
                        waiting_vram = False
            if reason == 'game':
                reason, refresh = '', True
            if refresh or verify_tick % 5 == 0 or (deferred_start and not waiting_vram):
                if wall_session.screen_locked():
                    reason = 'locked'
                else:
                    try:
                        reason = wall_session.pause_reason(wall_session.hypr('monitors', 'all'), wall_session.hypr('clients'), output)
                    except (OSError, ValueError, subprocess.SubprocessError):
                        pass
            if hold and reason not in ('locked', 'dpms'):
                reason = hold
            if renderer:
                renderer.configure(placement, properties)
                if renderer.unloaded:
                    show_still(item, renderer.placement, renderer.properties)
                now = time.monotonic()
                if not renderer.paused and not renderer.unloaded:
                    renderer.ran += min(now - last_tick, 2.0)
                    if (renderer.frame is not None and not wall_frames.frame_ready(renderer.frame)
                            and not wall_frames.frame_failed(renderer.frame)):
                        renderer.frame_play += min(now - last_tick, 2.0)
                last_tick = now
                wants_frame = (renderer.unloaded and reason in WINDOW_REASONS and renderer.item['type'] == 'scene'
                               and renderer.frame is not None and not wall_frames.frame_ready(renderer.frame)
                               and not wall_frames.frame_failed(renderer.frame) and renderer.frame_play < START_LIMIT)
                applied, recaptured = False, False
                try:
                    if (renderer.unloaded and (not reason or wants_frame)) and wall_session.game_mode():
                        pass
                    elif wants_frame:
                        renderer.pause(False)
                    elif reason in WINDOW_REASONS and not renderer.unloaded and in_grace(renderer, output):
                        renderer.pause(False)
                    else:
                        applied = renderer.pause(bool(reason))
                except (wall_state.Fail, OSError) as failure:
                    stop_renderer()
                    error, failures, failed_at = str(failure), 3, time.monotonic()
                    waiting_vram = False
                if (renderer and renderer.frame is not None and renderer.frame.exists()
                        and time.monotonic() - chosen_at < CAPTURE_WINDOW):
                    wall_frames.frame_ready(renderer.frame)
                if (renderer and not renderer.unloaded and renderer.item['type'] in {'scene', 'web'}
                        and renderer.frame is not None and wall_frames.frame_failed(renderer.frame)
                        and time.monotonic() - CAPTURE_TRIED.get(renderer.frame.name, -CAPTURE_RETRY) >= CAPTURE_RETRY
                        and time.monotonic() - chosen_at < CAPTURE_WINDOW
                        and renderer.ran >= START_GRACE and not hold and reason not in {'locked', 'dpms'}
                        and not wall_session.game_mode() and not wall_session.screen_locked()):
                    want = (config['mode'], config['item'])

                    def cancelled():
                        now = wall_config.read_config()
                        return (selection_stamp() != stamp or wall_session.game_mode() or wall_session.screen_locked()
                                or (now['mode'], now['item']) != want
                                or wall_gpu.llm_active()
                                or wall_session.pause_reason(wall_session.hypr('monitors', 'all'), [], output) == 'dpms')
                    result = wall_overlay.overlay_capture(renderer.item, output, renderer.placement, renderer.properties,
                                             renderer.frame, cancelled)
                    if result == 'failed':
                        CAPTURE_TRIED[renderer.frame.name] = time.monotonic()
                    if result == 'saved':
                        print('frame captured from the screen', flush=True)
                        stop_renderer()
                        underlay = None
                        recaptured = True
                if renderer and (applied and reason and renderer.item['type'] == 'scene' and not renderer.unloaded
                                 and renderer.paused_at and time.monotonic() - renderer.paused_at > LONG_PAUSE):
                    renderer.unload()
                    print(f'unloaded after {LONG_PAUSE:.0f} s paused ({reason})', flush=True)
                    show_still(item, renderer.placement, renderer.properties)
                if renderer is None:
                    state = 'starting' if recaptured else 'error'
                elif getattr(renderer, 'waiting_vram', False) and renderer.unloaded:
                    state = 'paused' if reason else 'waiting'
                elif applied and reason:
                    state = 'paused'
                elif applied and not renderer.settled and renderer.ran < START_LIMIT and not wall_session.renderer_mapped(output, renderer.proc.pid if renderer.proc else -1):
                    state = 'starting'
                else:
                    state = 'playing' if applied else 'starting'
            elif wall_session.game_mode():
                state, reason = 'unloaded', 'game'
            elif waiting_vram:
                state = 'paused' if reason else 'waiting'
            elif deferred_start:
                state = 'paused' if reason else 'starting'
            else:
                show_static()
                state, error = 'error', error or 'The renderer keeps crashing'
        refresh = (state == 'starting'
                   or (renderer is not None or state in {'paused', 'waiting'})
                   and wall_session.screen_locked() != (reason == 'locked'))
        shown = 'gpu' if state == 'waiting' else reason
        current = {'state': state, 'reason': shown if state in {'paused', 'unloaded', 'waiting'} else '', 'error': error, 'output': output}
        if selection_stamp() != stamp:
            continue
        if current != last_status:
            wall_config.write_json(wall_state.STATUS, current)
            detail = f' ({current["reason"]})' if current['reason'] else ''
            detail += f': {current["error"]}' if current['error'] else ''
            print(f'{current["state"]}{detail} on {output}' + (f', item {item["id"]}' if item else ''), flush=True)
            last_status = current
