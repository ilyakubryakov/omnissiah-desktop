import json
import os
from pathlib import Path
import socket
import subprocess
import time

import oninix_hypr

from . import state as wall_state

def session_env():
    if os.environ.get('HYPRLAND_INSTANCE_SIGNATURE') and os.environ.get('WAYLAND_DISPLAY'):
        return True
    out = subprocess.run(['systemctl', '--user', 'show-environment'], capture_output=True, text=True)
    for line in out.stdout.splitlines():
        key, _, value = line.partition('=')
        if key in {'HYPRLAND_INSTANCE_SIGNATURE', 'WAYLAND_DISPLAY', 'DISPLAY', 'XAUTHORITY'} and value and not os.environ.get(key):
            os.environ[key] = value
    return bool(os.environ.get('HYPRLAND_INSTANCE_SIGNATURE') and os.environ.get('WAYLAND_DISPLAY'))

def hypr(*args):
    out = oninix_hypr.run('-j', *args, capture_output=True, text=True, timeout=5)
    return json.loads(out.stdout or 'null')

COVERED = 0.9

def work_area(monitor):
    scale = float(monitor.get('scale') or 1)
    width, height = monitor.get('width', 0) / scale, monitor.get('height', 0) / scale
    if int(monitor.get('transform') or 0) % 2:
        width, height = height, width
    left, top, right, bottom = (list(monitor.get('reserved') or []) + [0, 0, 0, 0])[:4]
    x, y = monitor.get('x', 0), monitor.get('y', 0)
    return x + left, y + top, x + width - right, y + height - bottom

def covered_share(area, rects):
    ax1, ay1, ax2, ay2 = area
    if ax2 <= ax1 or ay2 <= ay1:
        return 0.0
    clipped = [(max(x1, ax1), max(y1, ay1), min(x2, ax2), min(y2, ay2)) for x1, y1, x2, y2 in rects]
    clipped = [r for r in clipped if r[2] > r[0] and r[3] > r[1]]
    xs = sorted({v for r in clipped for v in (r[0], r[2])})
    hidden = 0.0
    for left, right in zip(xs, xs[1:]):
        spans = sorted((r[1], r[3]) for r in clipped if r[0] <= left and r[2] >= right)
        height, top, bottom = 0.0, None, None
        for y1, y2 in spans:
            if bottom is None or y1 > bottom:
                height += (bottom - top) if bottom is not None else 0
                top, bottom = y1, y2
            else:
                bottom = max(bottom, y2)
        height += (bottom - top) if bottom is not None else 0
        hidden += (right - left) * height
    return hidden / ((ax2 - ax1) * (ay2 - ay1))

def pause_reason(monitors, clients, output):
    monitor = next((m for m in monitors or [] if m.get('name') == output), None)
    if not monitor:
        return 'dpms'
    if not monitor.get('dpmsStatus', True):
        return 'dpms'
    visible = {(monitor.get('activeWorkspace') or {}).get('name'), (monitor.get('specialWorkspace') or {}).get('name')} - {None, ''}
    reason, rects = '', []
    for client in clients or []:
        if client.get('monitor') != monitor.get('id') or not client.get('mapped', True) or client.get('hidden'):
            continue
        if (client.get('workspace') or {}).get('name') not in visible:
            continue
        state = int(client.get('fullscreen') or 0)
        if state & 2:
            return 'fullscreen'
        if state & 1:
            reason = 'maximized'
        (x, y), (w, h) = client.get('at') or (0, 0), client.get('size') or (0, 0)
        rects.append((x, y, x + w, y + h))
    if not reason and rects and covered_share(work_area(monitor), rects) >= COVERED:
        reason = 'covered'
    return reason

LAYER_NAMES = {'mpvpaper', 'linux-wallpaperengine'}

def renderer_mapped(output, group):
    try:
        layers = hypr('layers')
        levels = (layers.get(output) or {}).get('levels') or {}
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None
    for level in levels.values():
        for surface in level or []:
            if surface.get('namespace') not in LAYER_NAMES:
                continue
            try:
                if os.getpgid(int(surface.get('pid', 0))) == group:
                    return True
            except (OSError, ValueError, TypeError):
                continue
    return False

def game_mode():
    try:
        return json.loads(wall_state.MODE_FILE.read_text()).get('name') == 'game'
    except (OSError, ValueError, AttributeError):
        return False

_POWER_SEEN = [-1e9, False]

def on_battery():
    now = time.monotonic()
    if now - _POWER_SEEN[0] >= 2.0:
        try:
            from oninix_power import Paths, read_sysfs
            battery = read_sysfs(Paths())
        except (ImportError, OSError, ValueError):
            battery = None
        _POWER_SEEN[:] = [now, bool(battery and battery.get('on_battery'))]
    return _POWER_SEEN[1]

_LOCK_SEEN = [0.0, False]

def screen_locked(fresh=False):
    now = time.monotonic()
    if not fresh and now - _LOCK_SEEN[0] < 3:
        return _LOCK_SEEN[1]
    _LOCK_SEEN[:] = [now, _hyprlock_running()]
    return _LOCK_SEEN[1]

def _hyprlock_running():
    try:
        entries = os.scandir('/proc')
    except OSError:
        return False
    with entries:
        for entry in entries:
            if entry.name.isdigit():
                try:
                    with open(f'/proc/{entry.name}/comm', 'rb') as comm:
                        if comm.read().strip() == b'hyprlock':
                            return True
                except OSError:
                    continue
    return False

def hypr_events():
    path = Path(os.environ.get('XDG_RUNTIME_DIR', '')) / 'hypr' / os.environ['HYPRLAND_INSTANCE_SIGNATURE'] / '.socket2.sock'
    conn = socket.socket(socket.AF_UNIX)
    conn.connect(str(path))
    conn.setblocking(False)
    return conn
