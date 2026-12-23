"""Paired desktop and approval protocol. No real network, sessions or authentication."""
from contextlib import nullcontext
import importlib.util
import signal
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / 'pkgs/trusted-devices'


def module(name):
    spec = importlib.util.spec_from_file_location(name, SOURCE / (name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


c = module('control')
a = module('approval')
STORE = '/nix/store/' + 'a' * 32 + '-nixos-system-alpha-27.05.abc'
ARGV = [a.REBUILD, 'switch', '--store-path', STORE]
NAME = 'approve-' + 'd' * 32 + '-abcdefgh'


class Devices(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(c, 'runtime', return_value=self.home))
        self.enterContext(patch.object(a, 'BOOT', self.home/'system'))
        (self.home/'system-1-link').symlink_to(self.home)
        (self.home/'system-2-link').symlink_to(self.home)
        a.BOOT.symlink_to('system-1-link')
        self.enterContext(patch.object(a, 'PROFILE', self.home))
        self.enterContext(patch.object(c, 'MANIFEST', self.home/'policy'))
        devices = {key: {'dns': key + '.example.test', 'nodeId': 'node-' + key, 'user': 'demo'}
                   for key in ('alpha', 'beta', 'gamma')}
        self.enterContext(patch.object(c, 'POLICY', dict(local='alpha', devices=devices, desktop=True, approvals=True)))
        c.MANIFEST.write_text(json.dumps(c.POLICY))
        self.enterContext(patch.object(c, 'REVISION', c.revision()))
        self.nodes = {key: dict(ID=device['nodeId'], DNSName=device['dns'] + '.', Online=True,
                                TailscaleIPs=[f'100.64.0.{i}']) for i, (key, device) in enumerate(devices.items(), 1)}

    def route(self, key='alpha'):
        others = {name: node for name, node in self.nodes.items() if name != key}
        c.POLICY['local'] = key
        return [json.dumps(dict(BackendState='Running', Self=self.nodes[key], Peer=others)),
                json.dumps([dict(dev='tailscale0', prefsrc=self.nodes[key]['TailscaleIPs'][0])])]


    def test_fragmented_reply_deadline_and_disconnect(self):
        for parts, times, expected in [([b'O', b'K'], [1, 2, 3], b'OK'),
                                       ([b'O', b'K'], [1, 2, 4], b''),
                                       ([b'O', b''], [1, 2], b''),
                                       ([b'O', TimeoutError()], [1, 2], b'')]:
            channel = Mock()
            channel.recv.side_effect = parts
            with patch.object(c, 'now', side_effect=times):
                self.assertEqual(a.receive(c, channel, 2, 4), expected)
            self.assertEqual([x.args[0] for x in channel.settimeout.call_args_list], [3, 2])

    def test_boot_generation_changes_before_ok_even_with_same_store_path(self):
        server, sender, channel = Mock(), Mock(), MagicMock()
        sender.poll.return_value = None
        server.accept.return_value = (channel, None)
        channel.recv.return_value = a.packet('beta', ARGV)

        def replace_generation(_):
            a.BOOT.unlink()
            a.BOOT.symlink_to('system-2-link')
            return b'H'

        sender.stdout.read.side_effect = replace_generation
        with patch.object(a.select, 'select', return_value=([sender.stdout], [], [])):
            result = a.handoff(c, server, sender, 'beta', ARGV, a.profiles(), c.now()+3)
        self.assertEqual(result, a.DENIED)
        channel.sendall.assert_not_called()

    def test_selection_changed_during_registration_never_launches_command(self):
        current = a.profiles()
        a.BOOT.unlink()
        a.BOOT.symlink_to('system-2-link')
        parent, channel = socket.socketpair()
        with parent, channel, patch.object(a.sp, 'Popen') as launch:
            launch.return_value.poll.return_value = None
            self.assertEqual(a.authenticate(c, ARGV, channel, current), a.DENIED)
            launch.assert_called_once()
            launch.return_value.terminate.assert_called_once()

    def test_offer_lost_after_h_requests_cancel_and_still_receives_status(self):
        server, sender, channel = Mock(), Mock(), MagicMock()
        server.accept.return_value = (channel, None)
        sender.poll.side_effect = [None, None, None, 255]
        sender.stdout.read.return_value = b'H'
        channel.recv.side_effect = [a.packet('beta', ARGV), bytes([42])]
        with patch.object(a.select, 'select', side_effect=[([sender.stdout], [], []), ([], [], []),
                                                           ([channel], [], [])]):
            self.assertEqual(a.handoff(c, server, sender, 'beta', ARGV, a.profiles(), c.now()+3), 42)
        channel.shutdown.assert_called_once_with(socket.SHUT_WR)
        channel.sendall.assert_called_once_with(b'OK')

    def test_independent_sender_cancels_stale_prompt_and_waits_for_status(self):
        server, sender, channel = Mock(), Mock(), MagicMock()
        server.accept.return_value = (channel, None)
        sender.poll.return_value = None
        sender.stdout.read.return_value = b'H'
        channel.recv.side_effect = [a.packet('beta', ARGV), bytes([a.DENIED])]

        def advance(_):
            a.BOOT.unlink()
            a.BOOT.symlink_to('system-2-link')

        channel.sendall.side_effect = advance
        with patch.object(a.select, 'select', side_effect=[([sender.stdout], [], []), ([], [], []),
                                                           ([channel], [], [])]):
            self.assertEqual(a.handoff(c, server, sender, 'beta', ARGV, a.profiles(), c.now()+3), a.DENIED)
        self.assertEqual([x.args[0] for x in sender.stdin.write.call_args_list], [b'H', b'X'])
        channel.shutdown.assert_called_once_with(socket.SHUT_WR)
        channel.sendall.assert_called_once_with(b'OK')

    def test_target_transition_and_conflicting_selection(self):
        original = a.profiles()
        target = Path(ARGV[3])
        with patch.object(a, 'profiles', return_value=(original[0], Path('new-link'), target)):
            self.assertFalse(a.selection_conflicts(original, ARGV))
        with patch.object(a, 'profiles', return_value=(target, Path('new-link'), target)):
            self.assertFalse(a.selection_conflicts(original, ARGV))
            self.assertTrue(a.selection_conflicts(original, [a.REBUILD, 'boot', *ARGV[2:]]))
        with patch.object(a, 'profiles', side_effect=FileNotFoundError):
            self.assertTrue(a.selection_conflicts(original, ARGV))

    def test_reviewer_revocation_while_terminal_open_closes_pty(self):
        def revoke(*_):
            c.MANIFEST.write_text('{}')
            return b'H'

        with patch.object(c, 'read', return_value='false'), patch.object(a.sp, 'Popen') as launch, \
                patch.object(a.select, 'select', return_value=([0], [], [])), \
                patch.object(a.os, 'read', side_effect=revoke), patch.object(a.os, 'write'):
            launch.return_value.poll.side_effect = [None, None, None, 0]
            with self.assertRaises(c.Refused):
                a.terminal(c, ['kitty'])
            launch.return_value.terminate.assert_called_once()

    def test_terminal_cancel_after_h_closes_pty(self):
        with patch.object(c, 'locked', return_value=False), patch.object(a.sp, 'Popen') as launch, \
                patch.object(a.select, 'select', return_value=([0], [], [])), \
                patch.object(a.os, 'read', side_effect=[b'H', b'X']), patch.object(a.os, 'write') as write:
            launch.return_value.poll.return_value = None
            self.assertEqual(a.terminal(c, ['kitty']), a.DENIED)
            write.assert_called_once_with(1, b'H')
            launch.return_value.terminate.assert_called_once()

    def test_new_confirmation_blocked_while_previous_command_still_waiting(self):
        channel = Mock()
        channel.recv.return_value = b'OK'
        with patch.object(c, 'authorize'), patch.object(c, 'route', return_value=('alpha', '', '')), \
                patch.object(a, 'validate'), patch.object(a.os, 'isatty', return_value=True), \
                patch.object(a.socket, 'socket', return_value=nullcontext(channel)), \
                patch.object(a, 'authenticate') as auth, patch.object(a.time, 'sleep'), \
                (self.home/'paired-activation.lock').open('a') as lock:
            a.fcntl.flock(lock, a.fcntl.LOCK_EX | a.fcntl.LOCK_NB)
            self.assertEqual(a.confirm(c, 'beta', NAME, ARGV), a.DENIED)
            auth.assert_not_called()
            channel.sendall.assert_called_with(bytes([a.DENIED]))

    def test_diagnostics_stay_on_tty_after_status_and_survive_hangup(self):
        for hangup in (False, True):
            channel, agent, command = Mock(), Mock(), Mock()
            channel.recv.return_value = b'OK'
            agent.poll.return_value = None
            command.poll.return_value = 4
            command.wait.return_value = 4
            outputs = []

            def launch(cmd, **kwargs):
                if cmd[0] == a.TTY_AGENT:
                    return agent
                output = kwargs['stdout']
                outputs.append(output)
                self.assertEqual(kwargs['stderr'], a.sp.STDOUT)
                self.assertEqual(os.fstat(output.fileno()).st_nlink, 0)
                output.write(b'old-output' + b'x' * 8192 + b'\n' * 30 + b'\x1b[31mfailed unit\x07\n')
                return command

            def display(fd, data):
                channel.sendall.assert_called_with(bytes([4]))
                self.assertEqual(fd, 1)
                self.assertIn(b'failed unit', data)
                self.assertNotIn(b'old-output', data)
                self.assertNotIn(b'\x1b', data)
                self.assertNotIn(b'\x07', data)
                if hangup:
                    raise OSError('terminal closed')
                return len(data)

            with patch.object(c, 'authorize'), patch.object(c, 'route', return_value=('alpha', '', '')), \
                    patch.object(a, 'validate'), patch.object(a.os, 'isatty', return_value=True), \
                    patch.object(a.socket, 'socket', return_value=nullcontext(channel)), \
                    patch.object(a.sp, 'Popen', side_effect=launch), patch.object(a.time, 'sleep'), \
                    patch.object(a.select, 'select', side_effect=lambda inputs, *_: (inputs[:-1], [], [])), \
                    patch.object(a.os, 'write', side_effect=display) as write:
                self.assertEqual(a.confirm(c, 'beta', NAME, ARGV), 4)
                write.assert_called_once()
            self.assertTrue(outputs[0].closed)
            self.assertEqual([x.args[0] for x in channel.sendall.call_args_list],
                             [a.packet('beta', ARGV), bytes([4])])

    def test_diagnostics_skip_redirected_terminal(self):
        with patch.object(a.os, 'isatty', return_value=False), patch.object(a.os, 'write') as write:
            a.show_diagnostics(None)
            write.assert_not_called()

    def test_interrupted_terminal_returns_status_and_never_kills_command(self):
        for sig, status in [(signal.SIGHUP, 0), (signal.SIGINT, 126), (signal.SIGTERM, 4)]:
            channel, agent, command = Mock(), Mock(), Mock()
            channel.recv.side_effect = [b'O', b'K']
            agent.poll.return_value = None
            command.wait.return_value = status
            previous = signal.getsignal(sig)

            def interrupt():
                signal.getsignal(sig)(sig, None)
                return None

            def ready(inputs, *_):
                return (inputs[:1] if len(inputs) == 2 else [], [], [])

            command.poll.side_effect = interrupt
            with patch.object(c, 'authorize'), patch.object(c, 'route', return_value=('alpha', '', '')), \
                    patch.object(a, 'validate'), patch.object(a.os, 'isatty', return_value=True), \
                    patch.object(a.socket, 'socket', return_value=nullcontext(channel)), \
                    patch.object(a.select, 'select', side_effect=ready), \
                    patch.object(a.sp, 'Popen', side_effect=[agent, command]) as launch:
                self.assertEqual(a.confirm(c, 'beta', NAME, ARGV), status)
            self.assertEqual(signal.getsignal(sig), previous)
            self.assertTrue(launch.call_args.kwargs['start_new_session'])
            agent.terminate.assert_called_once()
            command.terminate.assert_not_called()
            command.kill.assert_not_called()
            command.wait.assert_called_once()
            channel.sendall.assert_called_with(bytes([status]))

    def test_sigterm_during_send_closes_sender_and_removes_socket(self):
        sender = Mock()
        sender.poll.return_value = None
        previous = signal.getsignal(signal.SIGTERM)

        def interrupt(*_):
            self.assertEqual(len(list(self.home.glob('approve-*/reply'))), 1)
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

        with patch.object(a, 'validate'), patch.object(c, 'paired_ssh', return_value=('alpha', ['ssh'])), \
                patch.object(a, 'handoff', side_effect=interrupt), patch.object(a.sp, 'Popen', return_value=sender):
            self.assertEqual(a.main(c, ['send', 'beta', *ARGV]), a.DENIED)
        self.assertEqual(signal.getsignal(signal.SIGTERM), previous)
        self.assertFalse(list(self.home.glob('approve-*')))
        sender.terminate.assert_called_once()
        sender.stdin.close.assert_called_once()
        sender.stdout.close.assert_called_once()

    def test_bidirectional_and_third_device(self):
        for here, there in [('alpha', 'beta'), ('beta', 'alpha'), ('gamma', 'alpha')]:
            with patch.object(c, 'read', side_effect=self.route(here)):
                cmd = c.ssh(there, 'video', 'DP-1', 'open')
                self.assertEqual(cmd[-5:], ['request', 'video', here, 'DP-1', 'open'])
                self.assertIn('demo@' + self.nodes[there]['TailscaleIPs'][0], cmd)
                for option in ('StrictHostKeyChecking=yes', 'IdentitiesOnly=yes', 'IdentityAgent=none',
                               'ForwardAgent=no', 'GlobalKnownHostsFile=/dev/null', 'ClearAllForwardings=yes',
                               'UserKnownHostsFile=/etc/oninix/devices-hosts',
                               'HostKeyAlias=' + there + '.example.test'):
                    self.assertIn(option, cmd)

    def test_reject_changed_identity_offline_or_unknown_peer(self):
        for field, value in [('ID', 'other'), ('DNSName', 'other'), ('Online', False)]:
            with patch.dict(self.nodes['beta'], {field: value}), patch.object(c, 'read', side_effect=self.route()):
                with self.assertRaises(c.Refused):
                    c.route('beta')
        for peer in ('alpha', 'unknown'):
            with patch.object(c, 'read', side_effect=self.route()), self.assertRaises(c.Refused):
                c.route(peer)

    def test_revocation_interrupts_screen_checks_and_denies_stale_key(self):
        c.MANIFEST.write_text('{}')
        with self.assertRaises(c.Refused):
            c.locked()
        with self.assertRaises(c.Refused):
            c.receive('beta', 'old')

    def test_forced_key_rejects_bad_requests_and_wrong_node(self):
        with patch.object(c.os, 'isatty', return_value=False), patch.object(c.os, 'execvp') as launch:
            for cmd in ('bash -i beta', 'request video gamma DP-1 open', 'request video beta DP-1 locked',
                        'request video beta DP-1;id open', 'approval send beta', 'request inspect beta extra',
                        'approval confirm beta', 'request inspect beta'):
                with patch.dict(os.environ, SSH_ORIGINAL_COMMAND=cmd, SSH_CONNECTION='100.64.0.3 581 100.64.0.1 22'), \
                        patch.object(c, 'read', side_effect=self.route()), self.assertRaises(c.Refused):
                    c.receive('beta', c.REVISION)
            launch.assert_not_called()
            with patch.dict(os.environ, SSH_ORIGINAL_COMMAND='request share beta DP-1 open',
                            SSH_CONNECTION='100.64.0.2 581 100.64.0.1 22'), patch.object(c, 'read', side_effect=self.route()):
                c.receive('beta', c.REVISION)
            command = launch.call_args.args[1]
            self.assertIn('KillMode=control-group', command)
            self.assertIn('RuntimeDirectoryMode=0700', command)
            self.assertIn(f'RuntimeMaxSec={c.TTL + 10}', command)
            self.assertEqual(command[-7:], [c.ENTRY, 'serve', c.REVISION, 'share', 'beta', 'DP-1', 'open'])

    def test_independent_permissions(self):
        for key, command in [('desktop', 'request inspect beta'), ('approvals', 'approval offer beta')]:
            with patch.dict(c.POLICY, {key: False}), patch.dict(os.environ, SSH_ORIGINAL_COMMAND=command), \
                    patch.object(os, 'isatty', return_value=False), self.assertRaises(c.Refused):
                c.receive('beta', c.REVISION)

    def test_display_labels_only_and_hotplug_refusal(self):
        displays = [dict(name='HDMI-A-1', model='Monitor', width=1920, height=1080, focused=False),
                    dict(name='DP-1', model='Monitor', width=3840, height=2160, focused=True, serial='private')]
        with patch.object(c, 'locked', return_value=False), patch.object(c, 'read', return_value=json.dumps(displays)):
            result = c.inspect()
            self.assertEqual(result['outputs'], ['DP-1', 'HDMI-A-1'])
            self.assertNotIn('private', str(result))
        with patch.object(c, 'inspect', return_value=result), patch.object(c, 'read', return_value='[]'):
            for display, state in [('DP-2', 'open'), ('DP-1', 'locked'), ('DP-1', 'open')]:
                with self.assertRaises(c.Refused):
                    c.share('beta', display, state)

    def test_no_nested_control_even_across_directions(self):
        with c.exclusive(), self.assertRaises(c.Refused):
            with c.exclusive():
                self.fail('accepted nested session')

    def test_only_disposable_private_socket_no_clipboard(self):
        with patch.dict(os.environ, ONINIX_CONTROL_SERVER='wayvnc'), patch.object(Path, 'is_socket', return_value=True), \
                patch.object(c.sp, 'Popen') as launch:
            launch.return_value.poll.return_value = None
            _, path = c.start_server(self.home, 'DP-1', 'beta')
            args = launch.call_args.args[0]
            self.assertEqual(args[-2:], ['-u', str(path)])
            self.assertEqual(args[args.index('-C')+1], '/dev/null')
        package = (SOURCE/'default.nix').read_text()
        self.assertIn('if (false) client_init_data_control(self)', package)
        self.assertIn('if (false) nvnc_set_cut_text_fn', package)
        self.assertIn('let compositor_clipboard: Option<Clipboard> = None;', package)

    def test_only_exact_commands_for_prebuilt_system(self):
        a.validate('alpha', ARGV)
        a.validate('alpha', [a.REBUILD, 'boot', *ARGV[2:]])
        for cmd in (['/bin/true'], ['/bin/bash'], ARGV + ['--upgrade'], [a.REBUILD, 'test', *ARGV[2:]],
                    [*ARGV[:2], '--flake', STORE], ARGV[:-1] + [STORE + ';id'], ARGV[:-1] + [STORE + '/..']):
            with self.assertRaises(ValueError):
                a.validate('alpha', cmd)
        with self.assertRaises(ValueError):
            a.validate('beta', ARGV)
        for name in ['../approve-abcd1234', NAME + ';', NAME + '\n']:
            with self.assertRaises(ValueError):
                a.check_id(name)

    def test_expired_or_cancelled_sender_never_accepts(self):
        server, sender = Mock(), Mock()
        sender.poll.return_value = None
        self.assertEqual(a.handoff(c, server, sender, 'beta', ARGV, self.home, c.now()-1), a.DENIED)
        sender.poll.return_value = 126
        self.assertEqual(a.handoff(c, server, sender, 'beta', ARGV, self.home, c.now()+3), a.DENIED)
        server.accept.assert_not_called()

    def test_exact_handoff_rejects_substitution_and_replay(self):
        for callback, peer, status in [(ARGV, 'beta', 4), (ARGV, 'gamma', a.DENIED),
                                       (ARGV[:-1] + [STORE+'b'], 'beta', a.DENIED)]:
            with tempfile.TemporaryDirectory(dir=self.home) as directory, socket.socket(socket.AF_UNIX) as server, \
                    patch.object(a, 'PROFILE', self.home), patch.object(c, 'authorize'), patch.object(os, 'isatty', return_value=True), \
                    patch.object(a, 'validate'), patch.object(c, 'route', return_value=('alpha', '', '')), \
                    patch.object(a, 'authenticate', return_value=4) as auth, patch.object(a.time, 'sleep'), \
                    patch.object(a, 'check_id'):
                server.bind(directory+'/reply')
                server.listen(1)
                sender = Mock()
                sender.poll.return_value = None
                channel, review = socket.socketpair()
                with channel, review, channel.makefile('rb', buffering=0) as sender.stdout:
                    review.sendall(b'H')
                    codes = []
                    thread = threading.Thread(target=lambda: codes.append(
                        a.handoff(c, server, sender, peer, callback, a.profiles(), c.now()+2)))
                    thread.start()
                    args = ['confirm', 'beta', Path(directory).name, *ARGV]
                    self.assertEqual(a.main(c, args), status)
                    thread.join(3)
                    self.assertEqual(codes, [status])
                    self.assertEqual(a.main(c, args), a.DENIED)
                    self.assertEqual(auth.call_count, int(status == 4))

    def test_no_approval_when_locked_or_disconnected(self):
        with patch.object(c, 'locked', return_value=True):
            self.assertFalse(a.preview(c, 'alpha', ARGV))
        with patch.object(c, 'locked', return_value=False), patch.object(a.select, 'select', return_value=([0], [], [])):
            self.assertFalse(a.preview(c, 'alpha', ARGV))

    def test_disconnect_before_polkit_blocks_authentication(self):
        agent = Mock()
        agent.poll.return_value = None
        requester, channel = socket.socketpair()
        with channel, patch.object(a.sp, 'Popen', return_value=agent) as launch:
            requester.close()
            self.assertEqual(a.authenticate(c, ARGV, channel), a.DENIED)
            agent.terminate.assert_called_once()
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][0], a.TTY_AGENT)

    def test_terminal_ends_on_lock_or_expiry(self):
        for locked, elapsed in [(True, 1), (False, 901)]:
            with patch.object(c, 'locked', return_value=locked), patch.object(c, 'now', side_effect=[0, elapsed]), \
                    patch.object(a.sp, 'Popen') as launch:
                launch.return_value.poll.return_value = None
                self.assertEqual(a.terminal(c, ['kitty']), a.DENIED)
                launch.return_value.terminate.assert_called_once()

    def test_send_delivers_one_offer_and_closes_the_channel(self):
        with patch.object(a, 'validate') as validate, patch.object(a, 'PROFILE', self.home), \
                patch.object(c, 'read', side_effect=self.route()), patch.object(a.sp, 'Popen') as launch, \
                patch.object(a, 'handoff', return_value=a.DENIED) as handoff:
            self.assertEqual(a.main(c, ['send', 'beta', *ARGV]), a.DENIED)
        validate.assert_called_once_with('alpha', ARGV, local=True)
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args[0][-3:], ['approval', 'offer', 'alpha'])
        self.assertEqual(launch.call_args.kwargs['stderr'], a.sp.DEVNULL)
        sender = launch.return_value
        sender.stdin.write.assert_called_once()
        name, argv, protocol = json.loads(sender.stdin.write.call_args.args[0])
        a.check_id(name)
        self.assertEqual((argv, protocol), (ARGV, 'activation-v1'))
        sender.stdin.flush.assert_called_once()
        sender.stdin.close.assert_called_once()
        sender.stdout.close.assert_called_once()
        handoff.assert_called_once()

    def test_offer_enters_one_bounded_review_unit(self):
        with patch.object(c, 'authorize') as authorize, patch.object(os, 'execvp') as launch:
            a.offer(c, 'beta')
        authorize.assert_called_once_with('beta')
        cmd = launch.call_args.args[1]
        for option in ('--unit=oninix-build-review.service', 'RuntimeMaxSec=1020', 'TimeoutStopSec=24',
                       'KillMode=control-group', 'PartOf=graphical-session.target', 'LimitCORE=0'):
            self.assertIn(option, cmd)
        self.assertEqual(cmd[-5:], [c.ENTRY, 'serve', c.REVISION, 'review', 'beta'])

    def test_partial_approval_never_survives_revocation_or_deadline(self):
        with patch.object(a.select, 'select', return_value=([0], [], [])) as wait, \
                patch.object(a.os, 'read', return_value=b'['), patch.object(c, 'now', side_effect=[0, 1, 6]), \
                self.assertRaises(ValueError):
            a.offer_packet(c)
        wait.assert_called_once_with([0], [], [], .25)
        with patch.object(a.select, 'select', return_value=([], [], [])), \
                patch.object(c, 'require_current', side_effect=[None, c.Refused()]), self.assertRaises(c.Refused):
            a.offer_packet(c)

    def test_partial_or_trailing_approval_packet_fails_closed(self):
        for chunk in (b'{', b'[]\nx', b'[]\nH', b'x' * 2048, b''):
            with patch.object(a.select, 'select', return_value=([0], [], [])), \
                    patch.object(a.os, 'read', side_effect=[chunk, b'']), self.assertRaises(ValueError):
                a.offer_packet(c)

    def test_pinned_reverse_terminal_after_approval(self):
        for accept, locked, closed in [(False, False, False), (True, True, False), (True, False, True), (True, False, False)]:
            raw = json.dumps([NAME, ARGV, 'activation-v1']).encode() + b'\n'
            with patch.object(a, 'terminal', return_value=0) as terminal, patch.dict(os.environ, INVOCATION_ID='test'), \
                    patch.object(a.os, 'read', return_value=raw), patch.object(a, 'preview', return_value=accept), \
                    patch.object(c, 'locked', return_value=locked), patch.object(c, 'read', side_effect=self.route('beta')), \
                    patch.object(a.select, 'select', side_effect=[([0], [], []), ([0] if closed else [], [], [])]):
                code = a.main(c, ['review', 'alpha'])
                if not accept or locked or closed:
                    self.assertEqual(code, a.DENIED)
                    terminal.assert_not_called()
                    continue
                self.assertEqual(code, 0)
                cmd = terminal.call_args.args[1]
                self.assertEqual(cmd[0], 'kitty')
                self.assertIn('-tt', cmd)
                self.assertEqual(cmd[-8:], ['approval', 'confirm', 'beta', NAME, *ARGV])
                self.assertNotIn(a.PKEXEC, cmd)


if __name__ == '__main__':
    unittest.main()
