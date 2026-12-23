"""One owner-driven desktop session between explicitly paired Tailscale nodes."""
import contextlib
import fcntl
import hashlib
import ipaddress
import pwd
import json
import os
from pathlib import Path
import re
import resource
import select
import signal
import socket
import subprocess as sp
import sys
import tempfile
import threading
import time

MANIFEST = Path('/etc/oninix/devices.json')
ENTRY = '/run/current-system/sw/bin/oninix-devices'
UNIT = 'oninix-desktop-share.service'
POLICY = {}
REVISION = ''


def revision():
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()


def require_current():
    if revision() != REVISION:
        raise Refused('Pairing changed. Connect again.')


def load():
    global POLICY, REVISION
    REVISION = revision()
    POLICY = json.loads(MANIFEST.read_bytes())
    require_current()
    if (socket.gethostname() != POLICY['local']
            or pwd.getpwuid(os.getuid()).pw_name != POLICY['devices'][POLICY['local']]['user']):
        raise Refused('Use the enrolled desktop account.')


OUTPUT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,48}')
TTL = 300
HEARTBEAT = 4


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


STOP = 'Super+Ctrl+Esc'
DEVNULL = sp.DEVNULL


class Refused(Exception):
    pass


def read(*args, timeout=4):
    return sp.check_output(args, timeout=timeout, stdin=DEVNULL, stderr=DEVNULL, text=True).strip()


def identity(node):
    for key, item in POLICY['devices'].items():
        if node['ID'] == item['nodeId'] and node['DNSName'].rstrip('.') == item['dns']:
            return key
    return None


def route(peer):
    require_current()
    status = json.loads(read('tailscale', 'status', '--json'))
    me = status['Self']
    local = identity(me)
    if status['BackendState'] != 'Running' or local != POLICY['local'] or peer == local or peer not in POLICY['devices']:
        raise Refused('This device is not paired or Tailscale is offline.')
    others = [p for p in status['Peer'].values() if identity(p) == peer]
    if len(others) != 1 or others[0].get('Online') is not True:
        raise Refused('The paired device is offline or its identity changed.')
    src, dst = [str(ipaddress.IPv4Address(node['TailscaleIPs'][0])) for node in (me, others[0])]
    path = json.loads(read('ip', '-j', 'route', 'get', dst))[0]
    if path.get('dev') != 'tailscale0' or path.get('prefsrc') != src:
        raise Refused('No direct route through Tailscale.')
    return local, src, dst


def paired_ssh(peer, tty=False):
    local, src, dst = route(peer)
    return local, ['ssh', '-F', '/dev/null', '-tt' if tty else '-T', '-e', 'none', '-4', '-b', src,
            '-i', str(Path.home()/'.ssh/oninix-devices'),
            '-o', 'PreferredAuthentications=publickey',
            '-o', 'IdentitiesOnly=yes', '-o', 'IdentityAgent=none', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
            '-o', 'UserKnownHostsFile=/etc/oninix/devices-hosts',
            '-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'HostKeyAlgorithms=ssh-ed25519',
            '-o', 'HostKeyAlias=' + POLICY['devices'][peer]['dns'], '-o', 'ConnectTimeout=6',
            '-o', 'ServerAliveInterval=4', '-o', 'ServerAliveCountMax=2',
            '-o', 'ClearAllForwardings=yes', '-o', 'ForwardAgent=no',
            POLICY['devices'][peer]['user'] + '@' + dst]


def ssh(peer, *args):
    local, command = paired_ssh(peer)
    # No shell fragments from peers, agent, shared SSH masters or first-use trust.
    if args != ('inspect',) and not (len(args) == 3 and args[0] in ('share', 'video')
            and OUTPUT.fullmatch(args[1]) and args[2] == 'open'):
        raise Refused('Invalid desktop request.')
    return command + ['request', args[0], local, *args[1:]]


def authorize(peer):
    _, here, there = route(peer)
    fields = os.environ.get('SSH_CONNECTION', '').split()
    if len(fields) != 4 or fields[0] != there or fields[2] != here:
        raise Refused('Paired SSH session required.')


def locked():
    require_current()
    state = read('hyprctl', 'locked', timeout=1)
    if state not in ('true', 'false'):
        raise Refused('Cannot verify the screen lock.')
    return state == 'true'


def inspect():
    state = 'locked' if locked() else 'open'
    monitors = json.loads(read('hyprctl', '-j', 'monitors'))
    # Never include serial numbers or a screenshot in the preview.
    labels = {}
    for m in sorted(monitors, key=lambda m: not m['focused']):
        if OUTPUT.fullmatch(m['name']):
            model = ' '.join(m.get('model', '').split())[:32]
            labels[m['name']] = f"{model} {m['width']}×{m['height']}".strip()
    if not labels:
        raise Refused('No display is available.')
    return dict(state=state, outputs=list(labels), labels=labels)


def runtime():
    path = Path(os.environ['XDG_RUNTIME_DIR'])
    if path != Path('/run/user') / str(os.getuid()) or path.stat().st_mode & 0o077:
        raise Refused('Private runtime directory required.')
    return path


@contextlib.contextmanager
def exclusive():
    # The same lock covers inbound and outbound, including local re-entry.
    with (runtime() / 'oninix-desktop-control.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused('Another remote desktop session is active.') from None
        yield


def request(peer, op, *args):
    authorize(peer)
    cmd = ['systemd-run', '--user', '--pipe', '--wait', '--collect', '--quiet',
           '-p', 'PartOf=graphical-session.target', '-p', 'LimitCORE=0',
           '-p', 'TimeoutStopSec=24', '-p', 'KillMode=control-group']
    if op == 'inspect' and not args:
        cmd += ['-p', 'RuntimeMaxSec=10']
    elif (op in ('share', 'video') and len(args) == 2 and OUTPUT.fullmatch(args[0])
          and args[1] == 'open'):
        cmd += ['--unit=' + UNIT, '-p', f'RuntimeMaxSec={TTL + 10}',
                '-p', 'RuntimeDirectory=oninix-desktop-share', '-p', 'RuntimeDirectoryMode=0700']
    else:
        raise Refused('Invalid operation.')
    os.execvp(cmd[0], cmd + [ENTRY, 'serve', REVISION, op, peer, *args])


def toolkit(server=False):
    import gi
    gi.require_version('Gtk', '3.0')
    if server:
        gi.require_version('GtkLayerShell', '0.1')
        from gi.repository import GtkLayerShell as extension
    else:
        gi.require_version('GtkVnc', '2.0')
        from gi.repository import GtkVnc as extension
    from gi.repository import Gtk, GLib
    return Gtk, GLib, extension


def terminate(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=1)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


def start_server(directory, output, label):
    path = directory/'screen'
    server = sp.Popen([os.environ['ONINIX_CONTROL_SERVER'], '-C', '/dev/null', '-R', '-e',
                       '-f', '25', '-o', output, '-n', label, '-S', str(directory/'ctl'),
                       '-u', str(path)], stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)
    try:
        for _ in range(80):
            if server.poll() is not None:
                break
            if path.is_socket():
                return server, path
            time.sleep(.025)
        raise Refused('Screen sharing is unavailable.')
    except BaseException:
        terminate(server)
        raise


def session_directory():
    return runtime() / 'oninix-desktop-share'


def write_all(fd, data):
    while data:
        data = data[os.write(fd, data):]


def exact(fd, length):
    data = bytearray()
    while len(data) < length:
        chunk = os.read(fd, length - len(data))
        if not chunk:
            raise EOFError
        data.extend(chunk)
    return data


def pump(function, *args):
    def run():
        try:
            function(*args)
        except (OSError, EOFError):
            pass
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    return worker


def send_input(stream, fd):
    # Frame only the client-to-server direction. An empty frame is a liveness
    # signal, never an input event. No sshd policy changes or second connection.
    # SSH owns the write side of this descriptor and may change O_NONBLOCK.
    # Wait for readability without changing flags on its output stream.
    while True:
        if select.select([stream], [], [], HEARTBEAT)[0]:
            try:
                data = stream.recv(32768, socket.MSG_DONTWAIT)
            except BlockingIOError:
                continue
            if not data:
                return
        else:
            data = b''
        write_all(fd, len(data).to_bytes(2, 'big') + data)


def close_link(proc, stream, forwarder):
    terminate(proc)
    with contextlib.suppress(OSError):
        stream.shutdown(socket.SHUT_RDWR)
    forwarder.join(timeout=1)
    proc.stdin.close()


def receive_input(fd, stream, heartbeat):
    while True:
        data = exact(fd, int.from_bytes(exact(fd, 2), 'big'))
        if data:
            stream.sendall(data)
        heartbeat[0] = now()


def send_picture(stream, fd):
    while data := stream.recv(131072):
        write_all(fd, data)


def share(peer, output, expected, video=False):
    label = peer
    current = inspect()
    if output not in current['outputs'] or current['state'] != expected:
        raise Refused('The display or screen lock changed.')
    if expected != 'open':
        raise Refused('Unlock the display locally first.')
    binds = json.loads(read('hyprctl', '-j', 'binds'))
    if not any(item.get('modmask') == 68 and item.get('key', '').lower() == 'escape'
               and item.get('description') == 'stop sharing this desktop' for item in binds):
        raise Refused('Sign in again to enable the emergency shortcut.')
    Gtk, GLib, layer = toolkit(True)
    if not layer.is_supported():
        raise Refused('A visible sharing indicator is required.')
    from gi.repository import Gdk
    screen = Gdk.Display.get_default()
    indicators = []
    for index in range(screen.get_n_monitors()):
        win = Gtk.Window()
        layer.init_for_window(win)
        layer.set_monitor(win, screen.get_monitor(index))
        layer.set_namespace(win, 'oninix-desktop-sharing')
        layer.set_layer(win, layer.Layer.OVERLAY)
        layer.set_anchor(win, layer.Edge.TOP, True)
        layer.set_keyboard_mode(win, layer.KeyboardMode.NONE)
        stop = Gtk.Button(label=f'Sharing with {label}    Stop · {STOP}')
        stop.get_style_context().add_class('destructive-action')
        stop.connect('clicked', lambda *_: Gtk.main_quit())
        win.add(stop)
        win.connect('destroy', lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
        indicators.append((win, stop))
    if not indicators:
        raise Refused('No indicator surface.')
    screen.connect('monitor-removed', lambda *_: Gtk.main_quit())
    screen.connect('monitor-added', lambda *_: Gtk.main_quit())
    stopping = False

    def stop_requested():
        nonlocal stopping
        stopping = True
        if Gtk.main_level():
            Gtk.main_quit()
        return True

    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, stop_requested)
    deadline = now() + TTL
    procs, workers = [], []
    heartbeat = [now()]
    with exclusive(), socket.socket(socket.AF_UNIX) as stream, tempfile.TemporaryDirectory(dir=session_directory(), prefix='s-') as name:
        def update():
            nonlocal stream
            left = int(deadline - now())
            try:
                now_locked = locked()
                if (stopping or left <= 0 or any(p.poll() is not None for p in procs)
                        or now_locked or any(not w.get_mapped() for w, _ in indicators)
                        or any(not t.is_alive() for t in workers) or now() - heartbeat[0] > HEARTBEAT * 3):
                    Gtk.main_quit()
                    return False
                for _, stop in indicators:
                    stop.set_label(f'Sharing with {label}   {left//60}:{left%60:02}    Stop · {STOP}')
                if not procs:
                    display = inspect()
                    if display['state'] != 'open' or output not in display['outputs']:
                        raise Refused('The display changed.')
                    if video:
                        # Keep the encoded video on the SSH stdout pipe. Only
                        # the small input stream needs heartbeat processing.
                        stream, other = socket.socketpair()
                        with other:
                            procs.append(sp.Popen(gliff_command(output), stdin=other, stderr=DEVNULL))
                    else:
                        server, path = start_server(Path(name), output, label)
                        procs.append(server)
                        stream.connect(str(path))
                        path.unlink(missing_ok=True)
                        workers.append(pump(send_picture, stream, 1))
                    heartbeat[0] = now()
                    workers.append(pump(receive_input, 0, stream, heartbeat))
                return True
            except Exception:
                Gtk.main_quit()
                return False
        try:
            for window, _ in indicators:
                window.show_all()
            # Wake the physical output only after the owner selected Connect.
            read('hyprctl', 'eval', 'hl.dispatch(hl.dsp.dpms({ action = "on" }))')
            GLib.timeout_add(350, update)
            Gtk.main()
        finally:
            for proc in reversed(procs):
                terminate(proc)
            stream.close()


@contextlib.contextmanager
def cancel_on_stop(GLib, cancel):
    # Exit the native event loop first. SystemExit inside a GTK callback
    # cannot reliably unwind the Python blocks that close the SSH session.
    previous = signal.getsignal(signal.SIGTERM)
    stopped = False

    def stop():
        nonlocal stopped
        stopped = True
        cancel()
        return True

    source = GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, stop)
    try:
        yield
    finally:
        GLib.source_remove(source)
        signal.signal(signal.SIGTERM, previous)
    if stopped:
        raise SystemExit(1)


def choose(Gtk, title, description, choices, button, *, glib):
    dialog = Gtk.Dialog(title=title)
    dialog.set_default_size(420, 160)
    dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
    dialog.add_button(button, Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    box = dialog.get_content_area()
    box.set_border_width(18)
    box.set_spacing(12)
    box.add(Gtk.Label(label=description, xalign=0))
    menu = Gtk.ComboBoxText()
    for key, name in choices:
        menu.append(key, name)
    menu.set_active(0)
    def watch():
        try:
            if not locked():
                return True
        except Exception:
            pass
        dialog.response(Gtk.ResponseType.CANCEL)
        return True
    timer = glib.timeout_add(350, watch)
    box.add(menu)
    dialog.show_all()
    try:
        with cancel_on_stop(glib, lambda: dialog.response(Gtk.ResponseType.CANCEL)):
            response = dialog.run()
        if response == Gtk.ResponseType.OK:
            return menu.get_active_id()
    finally:
        glib.source_remove(timer)
        dialog.destroy()


def viewer(peer, output, state):
    Gtk, GLib, Vnc = toolkit()
    label = peer
    display = Vnc.Display()
    display.set_scaling(True)
    display.set_keep_aspect_ratio(True)
    display.set_allow_resize(False)
    display.set_force_size(False)
    display.set_clipboard_sync(Vnc.DisplayClipboardSync.NONE)
    display.set_keyboard_grab(False)
    display.set_pointer_grab(False)
    win = Gtk.Window(title='Remote desktop · ' + label)
    win.set_default_size(1100, 720)
    bar = Gtk.HeaderBar(show_close_button=True, title=label + ' · ' + output)
    bar.set_subtitle('Connecting over Tailscale and SSH…')
    end = Gtk.Button(label='Disconnect')
    end.connect('clicked', lambda *_: Gtk.main_quit())
    bar.pack_end(end)
    win.set_titlebar(bar)
    win.add(display)
    win.connect('destroy', lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
    deadline = now() + TTL
    started = False

    def initialized(*_):
        nonlocal started
        started = True
        display.grab_focus()

    def update():
        left = int(deadline - now())
        try:
            if left <= 0 or proc.poll() is not None or not forwarder.is_alive() or locked() or (not started and left < TTL - 24):
                Gtk.main_quit()
                return False
            if started:
                bar.set_subtitle(f'Remote input · Clipboard off · {left//60}:{left%60:02} left')
            return True
        except Exception:
            Gtk.main_quit()
            return False

    display.connect('vnc-initialized', initialized)
    display.connect('vnc-disconnected', lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
    display.connect('vnc-auth-credential', lambda *_: Gtk.main_quit())
    with exclusive():
        command = ssh(peer, 'share', output, state)
        if locked():
            raise Refused('Unlock this device first.')
        with contextlib.ExitStack() as stack:
            local, child = socket.socketpair()
            stack.enter_context(local)
            stack.enter_context(child)
            proc = sp.Popen(command, stdin=sp.PIPE, stdout=child, stderr=DEVNULL)
            forwarder = pump(send_input, child, proc.stdin.fileno())
            try:
                win.show_all()
                if not display.open_fd(local.detach()):
                    raise Refused('Cannot open the remote display.')
                GLib.timeout_add(350, update)
                with cancel_on_stop(GLib, Gtk.main_quit):
                    Gtk.main()
            finally:
                display.close()
                close_link(proc, child, forwarder)
                win.destroy()
    if not started:
        raise Refused('No remote picture. Check the display, lock state and active sessions.')


def gliff_command(output):
    return [os.environ['ONINIX_GLIFF_SERVER'], '--stdio', '--output', output,
            '--video', 'gpu', '--low-bandwidth', '--bitrate', '18000000']


def video_disconnected(proc, link, started):
    # The adapter can close before the Gliff window has finished exiting.
    # Give a normal close priority over an early-connection warning.
    try:
        if proc.wait(timeout=.4) == 0:
            return
    except sp.TimeoutExpired:
        try:
            if link.wait(timeout=.4) == 0 and now() - started >= 8:
                return
        except sp.TimeoutExpired:
            pass
    raise Refused('Gliff connection failed. Try Compatibility mode.')


def video_viewer(peer, output, state):
    command = ssh(peer, 'video', output, state)
    with exclusive(), tempfile.TemporaryDirectory(dir=runtime(), prefix='viewer-') as name:
        path = Path(name)/'channel'
        # An empty history prevents auto-opening other machines. The adapter
        # only accepts this exact endpoint, and the listener closes on accept.
        env = dict(os.environ, XDG_CONFIG_HOME=name, XDG_STATE_HOME=name, XDG_CACHE_HOME=name,
                   PATH=os.environ['ONINIX_GLIFF_ADAPTER'], CONTROL_PIPE=str(path),
                   CONTROL_PEER=peer, CONTROL_OUTPUT=output)
        deadline = now() + TTL
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(path))
            listener.listen(1)
            listener.settimeout(.3)
            proc = sp.Popen([os.environ['ONINIX_GLIFF_VIEWER'], '--no-clipboard', '--video', 'gpu',
                             '--server-bin', 'paired-display', '--output', output, peer],
                            env=env, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)
            try:
                while True:
                    if proc.poll() is not None or now() > deadline - TTL + 15 or locked():
                        raise Refused('Gliff could not start. Try Compatibility mode.')
                    try:
                        channel, _ = listener.accept()
                        break
                    except TimeoutError:
                        pass
                listener.close()
                path.unlink()
                with channel:
                    if locked():
                        return
                    link = sp.Popen(command, stdin=sp.PIPE, stdout=channel, stderr=DEVNULL)
                    started = now()
                    forwarder = pump(send_input, channel, link.stdin.fileno())
                    try:
                        while now() < deadline and not locked():
                            if proc.poll() is not None:
                                if proc.returncode:
                                    raise Refused('Gliff exited unexpectedly. Try Compatibility mode.')
                                return
                            if link.poll() is not None or not forwarder.is_alive():
                                video_disconnected(proc, link, started)
                                return
                            time.sleep(.35)
                    finally:
                        close_link(link, channel, forwarder)
            finally:
                terminate(proc)


def connect(peer):
    Gtk, GLib, _ = toolkit()
    if locked():
        raise Refused('Unlock this device first.')
    if not peer:
        me = POLICY['local']
        peer = choose(Gtk, 'Remote desktop', 'Choose a paired device',
                      [(key, key) for key in POLICY['devices'] if key != me], 'Continue', glib=GLib)
    if not peer:
        return
    info = json.loads(read(*ssh(peer, 'inspect'), timeout=12))
    state = info['state']
    if state != 'open':
        raise Refused('Unlock the target locally. Hardware-only authentication stays there.')
    locked_warning = 'The screen stays visible in the room. Locking either device stops sharing.'
    labels = info.get('labels', {})
    choice = choose(Gtk, 'Control ' + peer,
                    locked_warning + '\nLive screen and input for 5 minutes. Clipboard sharing is off.',
                    [(mode + '/' + o, ' · '.join(filter(None, (o, labels.get(o), title))))
                     for mode, title in [('video', 'Gliff · H.264'), ('vnc', 'Compatibility · VNC')]
                     for o in info['outputs'] if OUTPUT.fullmatch(o)], 'Connect', glib=GLib)
    if choice:
        mode, output = choice.split('/')
        if mode == 'video':
            video_viewer(peer, output, state)
        else:
            viewer(peer, output, state)


def receive(peer, binding):
    # This is the only command accepted by enrolled SSH keys. Never send
    # SSH_ORIGINAL_COMMAND to a shell or accept arbitrary local subcommands.
    if binding != REVISION or peer == POLICY['local'] or peer not in POLICY['devices']:
        raise Refused('Unpaired device.')
    args = os.environ.get('SSH_ORIGINAL_COMMAND', '').split()
    if len(args) < 3 or args[2] != peer or (os.isatty(0) != (args[:2] == ['approval', 'confirm'])):
        raise Refused('Invalid paired request.')
    if args[0] == 'request' and POLICY['desktop']:
        return request(peer, args[1], *args[3:])
    if args[:2] in (['approval', 'offer'], ['approval', 'confirm']) and POLICY['approvals']:
        return approval_main(args[1:])
    raise Refused('Operation not enabled.')


def approval_main(args):
    sys.path.insert(0, str(Path(__file__).parent))
    import approval
    return approval.main(sys.modules[__name__], args)


def main(args):
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if args == ['stop']:
        return sp.call(['systemctl', '--user', 'stop', UNIT], stderr=DEVNULL)
    load()
    if len(args) == 3 and args[0] == 'receive':
        return receive(*args[1:])
    if args and args[0] == 'activate' and POLICY['approvals'] and len(args) == 4:
        return approval_main(['send', args[1], '/run/current-system/sw/bin/nixos-rebuild',
                              args[2], '--store-path', args[3]])
    if len(args) >= 4 and args[:2] == ['serve', REVISION] and os.getenv('INVOCATION_ID'):
        op, peer, *rest = args[2:]
        if peer not in POLICY['devices'] or peer == POLICY['local']:
            raise Refused('Unexpected device.')
        if POLICY['approvals'] and op == 'review' and not rest:
            return approval_main(['review', peer])
        if POLICY['desktop'] and op == 'inspect' and not rest:
            print(json.dumps(inspect()), flush=True)
            return 0
        if POLICY['desktop'] and op in ('share', 'video') and len(rest) == 2:
            share(peer, *rest, video=op == 'video')
            return 0
    if POLICY['desktop'] and not args:
        # Unwind the viewer's cleanup blocks when its user unit is stopped.
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
        try:
            connect(None)
        except Exception as error:
            message = str(error) if isinstance(error, Refused) else 'Check Tailscale, SSH trust and the remote session.'
            sp.run(['notify-send', '--', 'Remote desktop', message], timeout=3)
            return 1
    else:
        raise Refused('Select a paired device.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        sys.exit('Remote desktop unavailable.')
