import os
from pathlib import Path
import shutil
import subprocess
import time

from . import frames as wall_frames
from . import renderer as wall_renderer
from . import session as wall_session
from . import state as wall_state

def overlay_layers(output):
    try:
        levels = (wall_session.hypr('layers').get(output) or {}).get('levels') or {}
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None
    return sorted((str(s.get('namespace')), int(s.get('pid', 0))) for s in levels.get('3') or [])

def overlay_capture(item, output, placement, properties, target, cancelled):
    capture = wall_renderer.Renderer(item, output, placement, properties, frame=None, layer='overlay')
    CAPTURE_RENDERER[0] = capture
    raw = wall_state.RUNTIME / ('.capture-' + target.name)
    staged = CAPTURE_STAGING / ('.capture-' + target.name)
    deadline = time.monotonic() + CAPTURE_LIMIT

    def left():
        return max(0.5, deadline - time.monotonic())

    def stop_now():
        try:
            return bool(cancelled())
        except Exception:
            return True

    def only_ours(layers):
        try:
            return bool(layers) and all(ns in wall_session.LAYER_NAMES and os.getpgid(pid) == group for ns, pid in layers)
        except OSError:
            return False
    try:
        capture.start()
        group = capture.proc.pid
        while not wall_session.renderer_mapped(output, group):
            if stop_now():
                return 'cancelled'
            if time.monotonic() > deadline:
                return 'failed'
            time.sleep(0.25)
        settle = time.monotonic() + 3
        while time.monotonic() < settle:
            if stop_now():
                return 'cancelled'
            time.sleep(0.25)
        before = overlay_layers(output)
        if not only_ours(before) or wall_session.screen_locked(fresh=True) or not capture.alive():
            return 'failed'
        wall_state.RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
        if subprocess.run(['grim', '-o', output, '-t', 'png', '-l', '1', str(raw)],
                          capture_output=True, timeout=left()).returncode != 0:
            return 'failed'
        if overlay_layers(output) != before or wall_session.screen_locked(fresh=True) or not capture.alive():
            return 'failed'
        if stop_now():
            return 'cancelled'
        if wall_frames.is_flat(raw, timeout=left()) is not False or time.monotonic() > deadline:
            return 'failed'
        CAPTURE_STAGING.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copyfile(raw, staged)
        old = time.time() - 60
        os.utime(staged, (old, old))
        if stop_now():
            return 'cancelled'
        wall_state.CACHE.mkdir(parents=True, exist_ok=True)
        os.replace(staged, target)
        target.with_suffix('.flat').unlink(missing_ok=True)
        target.with_suffix('.captured').touch()
        return 'saved'
    except wall_state.Deferred:
        return 'cancelled'
    except (wall_state.Fail, OSError, subprocess.SubprocessError):
        return 'failed'
    finally:
        try:
            raw.unlink(missing_ok=True)
            staged.unlink(missing_ok=True)
        finally:
            capture.stop()
            CAPTURE_RENDERER[0] = None

CAPTURE_LIMIT = 15.0
CAPTURE_STAGING = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache'))) / 'oninix/livewall-capture'

CAPTURE_RENDERER = [None]
