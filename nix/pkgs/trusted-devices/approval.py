"""One reviewed activation over paired SSH. Only Polkit receives terminal input."""
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import subprocess as sp
import sys
import tempfile
import time

REBUILD = '/run/current-system/sw/bin/nixos-rebuild'
PKEXEC = '/run/wrappers/bin/pkexec'
TTY_AGENT = '/run/current-system/sw/bin/pkttyagent'
PROFILE = Path('/run/current-system')
LIMIT = 120
DENIED = 126


def validate(origin, argv, local=False):
    """The same closed grammar is checked on both hosts before any SSH command."""
    host = origin
    if not isinstance(argv, list) or not all(isinstance(arg, str) for arg in argv):
        raise ValueError
    if local and socket.gethostname() != host:
        raise ValueError
    if (len(argv) != 4 or argv[0] != REBUILD or argv[1] not in ('boot', 'switch')
            or argv[2] != '--store-path' or not re.fullmatch(
                r'/nix/store/[0-9a-z]{32}-nixos-system-' + re.escape(host) + r'-[0-9]+[.][0-9]+[a-zA-Z0-9.+_-]*', argv[3])):
        raise ValueError
    if local:
        path = Path(argv[3])
        if (path.resolve(strict=True) != path or not (path/'bin/switch-to-configuration').is_file()
                or (path/'etc/hostname').read_text().strip() != host):
            raise ValueError


def packet(peer, argv):
    return json.dumps([peer, argv], separators=(',', ':')).encode() + b'\n'


def handoff(c, listener, sender, peer, argv, profile, deadline):
    listener.settimeout(.25)
    while c.now() < deadline and sender.poll() is None:
        c.require_current()
        try:
            channel, _ = listener.accept()
        except TimeoutError:
            continue
        listener.close()
        with channel:
            channel.settimeout(4)
            expected = packet(peer, argv)
            if (channel.recv(len(expected), socket.MSG_WAITALL) != expected
                    or c.now() >= deadline or sender.poll() is not None
                    or PROFILE.resolve(strict=True) != profile):
                return DENIED
            # Transfer disconnect handling to the callback before Polkit can
            # start. Never let a late EOF kill an already running activation.
            sender.stdin.write(b'H')
            sender.stdin.flush()
            if (not select.select([sender.stdout], [], [], 2)[0] or sender.stdout.read(1) != b'H'
                    or c.now() >= deadline or sender.poll() is not None
                    or PROFILE.resolve(strict=True) != profile):
                return DENIED
            c.require_current()
            channel.sendall(b'OK')
            # The final status travels locally. If the SSH terminal goes away
            # the NixOS activation unit may already have started independently.
            channel.settimeout(900)
            try:
                result = channel.recv(1)
            except OSError:
                result = b''
            if not result:
                print('Activation status unknown. Check the target before retrying.', file=sys.stderr)
                return 125
            return result[0]
    return DENIED


def send(c, peer, argv):
    origin, ssh = c.paired_ssh(peer)
    validate(origin, argv, local=True)
    profile = PROFILE.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='approve-' + secrets.token_hex(16) + '-', dir=c.runtime()) as directory, \
            socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(Path(directory)/'reply'))
        listener.listen(1)
        message = json.dumps([Path(directory).name, argv, 'activation-v1']).encode() + b'\n'
        sender = sp.Popen(ssh + ['approval', 'offer', origin], stdin=sp.PIPE,
                          stdout=sp.PIPE, stderr=sp.DEVNULL)
        try:
            sender.stdin.write(message)
            sender.stdin.flush()
            return handoff(c, listener, sender, peer, argv, profile, c.now() + LIMIT)
        finally:
            c.terminate(sender)
            sender.stdin.close()
            sender.stdout.close()


def offer(c, origin):
    c.authorize(origin)
    # Enter the recipient's desktop session, without importing SSH environment.
    cmd = ['systemd-run', '--user', '--pipe', '--wait', '--collect', '--quiet',
           '--unit=oninix-build-review.service', '-p', 'PartOf=graphical-session.target',
           '-p', 'RuntimeMaxSec=1020', '-p', 'TimeoutStopSec=24', '-p', 'KillMode=control-group',
           '-p', 'LimitCORE=0', c.ENTRY, 'serve', c.REVISION, 'review', origin]
    os.execvp(cmd[0], cmd)


def check_id(name):
    if not re.fullmatch(r'approve-[a-f0-9]{32}-[a-z0-9_]{8}', name):
        raise ValueError


def preview(c, origin, argv):
    if c.locked() or select.select([0], [], [], 0)[0]:
        return False
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, GLib
    dialog = Gtk.Dialog(title='Review system activation')
    dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
    dialog.add_button('Open Polkit terminal', Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    box = dialog.get_content_area()
    box.set_border_width(20)
    box.set_spacing(12)
    peer = c.POLICY['devices'][origin]
    when = 'at the next boot' if argv[1] == 'boot' else 'now'
    for text in (origin + ' · ' + peer['user'] + '@' + peer['dns'],
                 'Activate this system ' + when + '?', ' '.join(argv),
                 'Only authenticate in the separate terminal on this paired host.'):
        label = Gtk.Label(label=text, xalign=0)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
        label.set_max_width_chars(60)
        box.add(label)
    deadline = c.now() + 95

    def watch():
        try:
            c.require_current()
            if c.now() < deadline and not c.locked() and not select.select([0], [], [], 0)[0]:
                return True
        except Exception:
            pass
        dialog.response(Gtk.ResponseType.CANCEL)
        return True

    source = GLib.timeout_add(250, watch)
    try:
        dialog.show_all()
        return dialog.run() == Gtk.ResponseType.OK and c.now() < deadline
    finally:
        GLib.source_remove(source)
        dialog.destroy()


def terminal(c, cmd):
    proc = sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    try:
        deadline = c.now() + 900
        handed_off = False
        while proc.poll() is None:
            if c.now() >= deadline or c.locked():
                return DENIED
            if handed_off:
                time.sleep(.5)
            elif select.select([0], [], [], .25)[0]:
                if os.read(0, 1) != b'H':
                    return DENIED
                os.write(1, b'H')
                handed_off = True
        return proc.returncode
    finally:
        c.terminate(proc)


def offer_packet(c):
    # A peer must finish the frame within the deadline, even after the first
    # byte. Reject trailing data before starting any review dialog.
    deadline = c.now() + 6
    frame = bytearray()
    while len(frame) < 2048:
        c.require_current()
        left = deadline - c.now()
        if left <= 0:
            break
        if not select.select([0], [], [], min(.25, left))[0]:
            continue
        chunk = os.read(0, 2048 - len(frame))
        if not chunk:
            break
        frame.extend(chunk)
        if b'\n' in frame:
            if frame.endswith(b'\n') and frame.count(b'\n') == 1 and c.now() < deadline:
                c.require_current()
                return json.loads(frame)
            break
    raise ValueError


def review(c, origin):
    if not os.getenv('INVOCATION_ID'):
        return DENIED
    name, argv, protocol = offer_packet(c)
    if protocol != 'activation-v1':
        return DENIED
    check_id(name)
    validate(origin, argv)
    # A remote desktop must not operate an approval dialog or its terminal.
    with c.exclusive():
        if not preview(c, origin, argv):
            return DENIED
        local, ssh = c.paired_ssh(origin, tty=True)
        if c.locked() or select.select([0], [], [], 0)[0]:
            return DENIED
        # The second SSH process owns a separate PTY. No terminal bytes go
        # through the original agent, its tmux server or the preview process.
        cmd = ['kitty', '--config', 'NONE', '--title', 'Polkit · ' + origin,
               '--class', 'oninix-build-approval', '--', *ssh,
               'approval', 'confirm', local, name, *argv]
        return terminal(c, cmd)


def authenticate(c, argv, channel):
    # Register as the unprivileged parent that pkexec checks. Polkit 128's
    # built-in agent can lose the session with a socket-activated PAM helper.
    # Both processes have the same parent. Only the text agent gets the TTY
    # as stdin. The pipe carries no data and closes on agent registration.
    read_fd, ready_fd = os.pipe()
    with os.fdopen(read_fd, 'rb') as ready:
        try:
            agent = sp.Popen([TTY_AGENT, '--notify-fd', str(ready_fd)], pass_fds=(ready_fd,))
        finally:
            os.close(ready_fd)
        try:
            if (select.select([ready, channel], [], [], 6)[0] != [ready] or ready.read(1)
                    or agent.poll() is not None or select.select([channel], [], [], 0)[0]):
                return DENIED
            c.require_current()
            command = sp.Popen([PKEXEC, '--disable-internal-agent', *argv], stdin=sp.DEVNULL)
            # If the requester disappears, dismiss only the text agent. The
            # command may already be running with authentication completed.
            while command.poll() is None and not select.select([channel], [], [], .25)[0]:
                try:
                    c.require_current()
                except (OSError, c.Refused):
                    break
        finally:
            c.terminate(agent)
        return command.wait()


def confirm(c, peer, name, argv):
    c.authorize(peer)
    origin = c.route(peer)[0]
    check_id(name)
    validate(origin, argv, local=True)
    if not os.isatty(0) or not os.isatty(1):
        return DENIED
    with socket.socket(socket.AF_UNIX) as channel:
        channel.settimeout(4)
        channel.connect(str(c.runtime()/name/'reply'))
        channel.sendall(packet(peer, argv))
        if channel.recv(2) != b'OK':
            return DENIED
        print('Administrator request on ' + origin, ' '.join(argv), sep='\n', flush=True)
        code = authenticate(c, argv, channel)
        if code < 0:
            code = 125
        try:
            channel.sendall(bytes([code]))
        except OSError:
            print('The requester disconnected. Check the target before retrying.', file=sys.stderr)
        print('Completed.' if code == 0 else f'Command exited with status {code}.', flush=True)
        time.sleep(2)
        return code


def main(c, args):
    try:
        op, peer, *rest = args
        if peer not in c.POLICY['devices'] or peer == c.POLICY['local']:
            raise ValueError
        if op == 'send':
            with c.exclusive():
                return send(c, peer, rest)
        if op == 'offer' and not rest:
            offer(c, peer)
        if op == 'review' and not rest:
            return review(c, peer)
        if op == 'confirm' and rest:
            return confirm(c, peer, rest[0], rest[1:])
    except (OSError, KeyError, ValueError, TypeError, sp.SubprocessError, c.Refused):
        pass
    print('Remote approval unavailable. Check the paired devices and prebuilt system.', file=sys.stderr)
    return DENIED
