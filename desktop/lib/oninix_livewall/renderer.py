import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time

from . import config as wall_config
from . import frames as wall_frames
from . import gpu as wall_gpu
from . import library as wall_library
from . import session as wall_session
from . import state as wall_state

def web_sandbox(read_only, writable=()):
    runtime = os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    argv = ['bwrap', '--ro-bind', '/', '/', '--dev-bind', '/dev', '/dev', '--tmpfs', '/dev/shm',
            '--proc', '/proc', '--unshare-pid', '--unshare-net', '--tmpfs', '/tmp',
            '--tmpfs', str(wall_state.HOME), '--tmpfs', runtime]
    wayland = os.environ.get('WAYLAND_DISPLAY')
    if wayland:
        argv += ['--bind', f'{runtime}/{wayland}', f'{runtime}/{wayland}']
    if Path('/tmp/.X11-unix').is_dir():
        argv += ['--ro-bind', '/tmp/.X11-unix', '/tmp/.X11-unix']
    if os.environ.get('XAUTHORITY') and Path(os.environ['XAUTHORITY']).is_file():
        argv += ['--ro-bind', os.environ['XAUTHORITY'], os.environ['XAUTHORITY']]
    for path in read_only:
        argv += ['--ro-bind', str(path), str(path)]
    for path in writable:
        argv += ['--bind', str(path), str(path)]
    return argv + ['--unsetenv', 'DBUS_SESSION_BUS_ADDRESS', '--die-with-parent', '--', 'dbus-run-session', '--']

def group_alive(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False

class Renderer:
    def __init__(self, item, output, placement=None, properties=(), frame=None, layer='background'):
        self.item, self.output = item, output
        self.layer = layer
        self.frame = frame
        self.size = wall_frames.output_size(output)
        self.properties = list(properties)
        self.placement = placement or dict(wall_config.DEFAULT_PLACEMENT)
        self.proc = None
        self.paused = False
        self.unloaded = False
        self.started_at = 0.0
        self.surface_at = 0.0
        self.ran, self.settled = 0.0, False
        self.paused_at = 0.0
        self.frame_play = 0.0
        self.ipc = wall_state.RUNTIME / 'mpv.sock'

    def start(self):
        kind = self.item['type']
        if wall_gpu.llm_active(max_age=1.0):
            raise wall_state.NoVram('The local LLM is using the GPU')
        if wall_session.game_mode():
            raise wall_state.Deferred('Game mode began')
        if kind != 'video':
            if not wall_gpu.vram_allows_start(fresh=self.layer == 'overlay'):
                raise wall_state.NoVram('Waiting for GPU memory')
            if wall_session.game_mode() or wall_session.screen_locked():
                raise wall_state.Deferred('Game mode or lock began')
        self.waiting_vram = False
        place = wall_config.effective(self.placement)
        if kind == 'video':
            self.ipc.parent.mkdir(parents=True, exist_ok=True)
            self.ipc.unlink(missing_ok=True)
            options = (f'really-quiet no-audio loop-file=inf hwdec=auto-safe input-ipc-server={self.ipc} '
                       f'load-unsafe-playlists=no demuxer=lavf '
                       f'demuxer-lavf-o=protocol_whitelist=[file],format_whitelist=[{wall_state.VIDEO_FORMATS}] '
                       f'panscan={1.0 if place["fit"] == "fill" else 0.0} '
                       f'video-align-x={place["x"] * 2 - 1:.3f} video-align-y={place["y"] * 2 - 1:.3f}')
            argv = ['mpvpaper', '-l', 'background', '-o', options, self.output, self.item['file']]
        else:
            app = wall_library.app_dir()
            if not app:
                raise wall_state.Fail('Wallpaper Engine is not installed in Steam')
            argv = ['linux-wallpaperengine', '--layer', self.layer, '--silent', '--no-fullscreen-pause', '--fps', '30',
                    '--assets-dir', str(app / 'assets'), '--screen-root', self.output,
                    '--scaling', place['fit'], *self.properties, '--bg', self.item['path']]
            wall_state.CACHE.mkdir(parents=True, exist_ok=True)
            if self.frame and not wall_frames.frame_ready(self.frame) and not wall_frames.frame_failed(self.frame):
                self.frame.unlink(missing_ok=True)
                argv[1:1] = ['--screenshot', str(self.frame), '--screenshot-delay', '60']
            if kind == 'web':
                argv = web_sandbox([app / 'assets', self.item['path']], [wall_state.CACHE]) + argv
            else:
                argv = ['dbus-run-session', '--'] + argv
        env = dict(os.environ, ONINIX_ALIGN_X=f'{place["x"]:.3f}', ONINIX_ALIGN_Y=f'{place["y"]:.3f}')
        self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True, env=env)
        self.paused = False
        self.unloaded = False
        self.started_at = time.monotonic()
        self.ran = 0.0
        self.settled = False
        self.surface_at = time.time()

    def mpv(self, *command):
        try:
            with socket.socket(socket.AF_UNIX) as conn:
                conn.settimeout(2)
                conn.connect(str(self.ipc))
                conn.sendall(json.dumps({'command': list(command)}).encode() + b'\n')
                reply = b''
                while not reply.endswith(b'\n'):
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    reply += chunk
        except OSError:
            return False
        for line in reply.decode(errors='replace').splitlines():
            try:
                answer = json.loads(line)
            except ValueError:
                continue
            if 'error' in answer and 'event' not in answer:
                return answer['error'] == 'success'
        return False

    def restart(self):
        self.stop()
        try:
            self.start()
        except wall_state.NoVram:
            self.yield_gpu()
        except wall_state.Deferred:
            self.stop()
            self.unloaded, self.paused = True, True

    def yield_gpu(self):
        self.stop()
        self.unloaded, self.paused, self.waiting_vram = True, True, True

    def configure(self, placement, properties):
        properties = list(properties)
        if placement == self.placement and properties == self.properties:
            return
        if self.item['type'] != 'video':
            frame = wall_frames.frame_path(self.item, self.output, placement, properties)
            if frame != self.frame:
                self.frame_play = 0.0
            self.frame = frame
        if self.unloaded:
            self.placement, self.properties = placement, properties
            return
        if self.item['type'] == 'video' and properties == self.properties and self.alive():
            place = wall_config.effective(placement)
            if all([self.mpv('set_property', 'panscan', 1.0 if place['fit'] == 'fill' else 0.0),
                    self.mpv('set_property', 'video-align-x', place['x'] * 2 - 1),
                    self.mpv('set_property', 'video-align-y', place['y'] * 2 - 1)]):
                self.placement = placement
            return
        self.placement, self.properties = placement, properties
        self.restart()

    def alive(self):
        return self.unloaded or (self.proc is not None and self.proc.poll() is None)

    def pause(self, value):
        if not self.alive():
            return False
        if value == self.paused:
            return True
        if self.item['type'] == 'video' and not self.unloaded:
            if not self.mpv('set_property', 'pause', value):
                return False
        elif self.item['type'] == 'web':
            if value:
                self.stop()
                self.unloaded = True
            else:
                try:
                    self.start()
                except wall_state.Deferred as why:
                    self.waiting_vram = isinstance(why, wall_state.NoVram)
                    return False
        elif not value and self.unloaded:
            try:
                self.start()
            except wall_state.Deferred as why:
                self.waiting_vram = isinstance(why, wall_state.NoVram)
                return False
        else:
            try:
                os.killpg(self.proc.pid, signal.SIGSTOP if value else signal.SIGCONT)
            except ProcessLookupError:
                return False
        self.paused = value
        self.paused_at = time.monotonic() if value else 0.0
        return True

    def unload(self):
        if self.item['type'] == 'video' or self.unloaded:
            return
        self.stop()
        self.unloaded, self.paused = True, True

    def stop(self):
        self.unloaded = False
        if self.proc is None:
            return
        if self.proc.poll() is None and self.item['type'] == 'web':
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
                self.proc.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
        elif self.proc.poll() is None or group_alive(self.proc.pid):
            try:
                os.killpg(self.proc.pid, signal.SIGCONT)
                os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            deadline = time.monotonic() + 5
            while group_alive(self.proc.pid) and time.monotonic() < deadline:
                self.proc.poll()
                time.sleep(0.1)
            if group_alive(self.proc.pid):
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                deadline = time.monotonic() + 1
                while group_alive(self.proc.pid) and time.monotonic() < deadline:
                    self.proc.poll()
                    time.sleep(0.05)
            self.proc.poll()
        self.proc = None
