import contextlib
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / 'desktop'
sys.path.insert(0, str(DESKTOP / 'lib'))

import oninix_migrate as migrate
import oninix_migrations as migrations
import oninix_release as release
import oninix_system as system


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(DESKTOP / 'bin' / f'oninix-{name}'))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


maintenance, spirit, doctor = (load(name) for name in ('maintenance', 'spirit', 'doctor'))

RELEASES = {'releases': [
    {'version': '0.5', 'date': '2026-12-21', 'notes': ['Five.']},
    {'version': '0.4', 'date': None, 'notes': ['Four a.', 'Four b.']},
    {'version': '0.3', 'date': '2026-12-07', 'notes': []},
]}


def lock_file(path, rev):
    path.write_text(json.dumps({'root': 'root', 'version': 7, 'nodes': {
        'root': {'inputs': {'oninix': 'oninix'}},
        'oninix': {'locked': {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': rev,
                              'narHash': 'sha256-x', 'lastModified': 1}, 'original': {'type': 'github', 'owner': 'o', 'repo': 'r'}},
    }}))


class ReleaseTests(unittest.TestCase):
    def test_repository_release_file(self):
        releases = release.load(ROOT / 'nix/release.json')
        self.assertIsNotNone(releases)
        keys = [release.version_key(item['version']) for item in releases]
        self.assertEqual(keys, sorted(keys, reverse=True))
        self.assertTrue(releases[0]['notes'])
        self.assertIn('0.3', [item['version'] for item in releases])
        for item in releases:
            self.assertTrue(item['date'] is None or re.fullmatch(r'\d{4}-\d{2}-\d{2}', item['date']))

    def test_source_reader_is_bounded_and_does_not_follow_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'nix').mkdir()
            target = root / 'real.json'
            target.write_text(json.dumps(RELEASES))
            (root / 'nix/release.json').symlink_to(target)
            self.assertIsNone(release.load_source(root))
            (root / 'nix/release.json').unlink()
            os.mkfifo(root / 'nix/release.json')
            self.assertIsNone(release.load_source(root))
            (root / 'nix/release.json').unlink()
            (root / 'nix/release.json').write_text(' ' * (release.MAX_FILE + 1))
            self.assertIsNone(release.load_source(root))
            (root / 'nix/release.json').write_text(json.dumps(RELEASES))
            self.assertEqual(release.load_source(root)[0]['version'], '0.5')
            (root / 'nix').rename(root / 'elsewhere')
            (root / 'nix').symlink_to(root / 'elsewhere')
            self.assertIsNone(release.load_source(root))

    def test_installed_file_may_be_a_symlink_but_not_a_fifo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'real.json').write_text(json.dumps(RELEASES))
            (root / 'link.json').symlink_to(root / 'real.json')
            self.assertEqual(release.load(root / 'link.json')[0]['version'], '0.5')
            os.mkfifo(root / 'fifo.json')
            self.assertIsNone(release.load(root / 'fifo.json'))

    def test_release_lookup_is_pinned_to_the_locked_hash(self):
        locked = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'a' * 40, 'narHash': 'sha256-x'}
        self.assertTrue(maintenance.flake_ref(locked).endswith('?narHash=sha256-x'))
        self.assertIn('&narHash=', maintenance.flake_ref({'type': 'git', 'url': 'https://h/r', 'rev': 'a' * 40, 'narHash': 'sha256-x'}))
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / 'nix').mkdir()
            (Path(temp) / 'nix/release.json').write_text(json.dumps(RELEASES))
            for answer, expected in (('sha256-x', '0.5'), ('sha256-other', None)):
                output = json.dumps({'path': temp, 'locked': {'narHash': answer}})
                with patch.object(maintenance.subprocess, 'run', return_value=Mock(stdout=output, check_returncode=lambda: None)):
                    found = maintenance.source_releases(locked)
                self.assertEqual(found and found[0]['version'], expected)

    def test_missing_or_broken_file_gives_none(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertIsNone(release.load(root / 'none.json'))
            self.assertIsNone(release.load_source(root))
            for text in ('', '[]', '{"releases": []}', '{"releases": [{"version": "x"}]}',
                         '{"releases": [{"version": "0.3"}, {"version": "0.4"}]}'):
                (root / 'bad.json').write_text(text)
                self.assertIsNone(release.load(root / 'bad.json'), text)

    def test_notes_are_cleaned_and_limited(self):
        text = json.dumps({'releases': [{'version': '1.0', 'notes': ['a\x1b[31m red\n', '', 'x' * 500] + ['n'] * 30}]})
        notes = release.parse(text)[0]['notes']
        self.assertNotIn('\x1b', notes[0])
        self.assertLessEqual(len(notes), release.MAX_NOTES)
        self.assertLessEqual(max(map(len, notes)), release.MAX_LINE)

    def test_lines_since_installed_version(self):
        releases = release.parse(json.dumps(RELEASES))
        self.assertEqual(release.lines_since(releases, '0.4'), ['Five.'])
        self.assertEqual(release.lines_since(releases, '0.3'), ['0.5: Five.', '0.4: Four a.', '0.4: Four b.'])
        self.assertEqual(release.lines_since(releases, None), ['Five.'])
        self.assertEqual(release.lines_since(None, '0.3'), [])

    def test_headline_for_known_and_old_installs(self):
        self.assertEqual(release.headline('0.3', '0.4'), 'OniNix 0.3 → 0.4')
        self.assertEqual(release.headline(None, '0.4'), 'OniNix 0.3 or earlier → 0.4')
        self.assertEqual(release.headline('0.4', '0.4', 'a' * 40, 'b' * 40), 'OniNix 0.4 · aaaaaaa → bbbbbbb')
        self.assertEqual(release.headline(None, None, '', 'c' * 40), 'OniNix 0.3 or earlier → ccccccc')

    def test_describe_release_for_old_install_without_notes_file(self):
        locked, latest = {'rev': 'a' * 40}, {'rev': 'b' * 40}
        candidate = release.parse(json.dumps(RELEASES))
        with patch.object(maintenance, 'installed_releases', return_value=None), \
                patch.object(maintenance, 'source_releases', return_value=candidate):
            info = maintenance.describe_release(locked, latest, True)
        self.assertEqual(info['headline'], 'OniNix 0.3 or earlier → 0.5')
        self.assertIsNone(info['installed'])
        with patch.object(maintenance, 'installed_releases', return_value=None), \
                patch.object(maintenance, 'source_releases', return_value=None):
            info = maintenance.describe_release(locked, latest, True)
        self.assertEqual(info['headline'], 'OniNix 0.3 or earlier → bbbbbbb')
        self.assertEqual(info['lines'], [])
        with patch.object(maintenance, 'installed_releases', return_value=candidate):
            self.assertEqual(maintenance.describe_release(locked, locked, False)['headline'], 'OniNix 0.5')


class CheckTests(unittest.TestCase):
    def test_check_item_carries_release_and_candidate_revision(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            lock_file(root / 'flake.lock', 'a' * 40)
            latest = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'b' * 40, 'narHash': 'sha256-y'}
            candidate = release.parse(json.dumps(RELEASES))
            with patch.object(maintenance, 'FLAKE', root), patch.object(maintenance, 'STATE', root / 'state'), \
                    patch.object(maintenance, 'CHECK', root / 'state/check.json'), \
                    patch.object(maintenance, 'upstream', return_value=latest), \
                    patch.object(maintenance, 'installed_releases', return_value=candidate[1:]), \
                    patch.object(maintenance, 'source_releases', return_value=candidate):
                value = maintenance.check()
                item = value['items'][0]
                self.assertEqual(item['status'], 'available')
                self.assertEqual(item['latestRev'], 'b' * 40)
                self.assertEqual(item['release']['headline'], 'OniNix 0.4 → 0.5')
                self.assertEqual(item['release']['lines'], ['Five.'])
                self.assertEqual(maintenance.expected_revision(), 'b' * 40)


class SystemCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = self.root / 'store'
        self.store.mkdir()
        self.profiles = self.root / 'profiles'
        self.profiles.mkdir()
        self.old = self.toplevel('old', 7)
        self.new = self.toplevel('new', 8)
        self.profile = self.profiles / 'system'
        self.profile.symlink_to('system-7-link')
        self.current = self.root / 'current'
        self.current.symlink_to(self.old)
        self.flake = self.root / 'etc-nixos'
        self.flake.mkdir()
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        (self.flake / 'flake.nix').write_text('flake')
        (self.flake / 'settings.nix').write_text('before')
        (self.flake / 'settings.nix').chmod(0o600)
        self.run_dir = self.root / 'run'
        self.calls = []
        self.fail_on = None
        self.die_on = None
        self.built = []
        for name, value in (('FLAKE_DIR', self.flake), ('RUN_DIR', self.run_dir), ('STATE_DIR', self.root / 'var'),
                            ('PROFILE', self.profile), ('CURRENT', self.current), ('STORE', self.store),
                            ('ROOT_UID', os.getuid())):
            self.enterContext(patch.object(system, name, value))
        self.enterContext(patch.object(os, 'geteuid', return_value=0))
        self.enterContext(patch.object(system, 'activation_running', return_value=False))
        self.enterContext(patch.object(system, 'rebuild_switch', side_effect=self.switch))
        self.enterContext(patch.object(system, 'build_system', side_effect=self.build))

    def toplevel(self, name, number):
        path = self.store / name
        (path / 'bin').mkdir(parents=True)
        (path / 'nixos-version').write_text('x')
        (path / 'bin/switch-to-configuration').write_text('#!/bin/sh\n')
        (path / 'bin/switch-to-configuration').chmod(0o755)
        (self.profiles / f'system-{number}-link').symlink_to(path)
        return path

    def point(self, target, number):
        for link, value in ((self.profile, f'system-{number}-link'), (self.current, target)):
            link.unlink()
            link.symlink_to(value)

    def switch(self, target):
        name = Path(target).name
        self.calls.append(name)
        if self.die_on == name:
            self.point(target, 8 if name == 'new' else 7)
            raise KeyboardInterrupt
        if self.fail_on == name:
            raise subprocess.CalledProcessError(1, 'nixos-rebuild')
        self.point(target, 8 if name == 'new' else 7)

    def build(self, snapshot):
        self.built.append({name: (Path(snapshot) / name).read_text() for name in ('flake.lock', 'settings.nix')})
        return self.new

    def apply(self, kind='settings', proposal=b'after', number=7, digest=None, who='spirit'):
        digest = digest or system.flake_digest(self.flake)
        args = ['apply', '--kind', kind, '--who', who, '--sha256', system.sha256(proposal),
                '--generation', str(number), '--digest', digest]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = system.worker_main(args, io.BytesIO(proposal))
        self.err = err.getvalue()
        return code

    def recover(self, action):
        with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()) as out:
            code = system.worker_main(['recover', '--action', action])
        self.err, self.out = err.getvalue(), out.getvalue()
        return code

    def journal(self):
        return json.loads((self.root / 'var/transaction/journal.json').read_text())

    def journal_path(self):
        return self.root / 'var/transaction/journal.json'

    def unfinished(self):
        return system.read_status()['unfinished']


class WorkerTests(SystemCase):
    def test_settings_change_is_built_from_a_snapshot_and_recorded(self):
        self.assertEqual(self.apply(), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertEqual(self.built[0]['settings.nix'], 'after')
        self.assertEqual(self.calls, ['new'])
        record = self.journal()
        self.assertTrue(record['finished'])
        self.assertEqual(record['previousGeneration'], 7)
        self.assertEqual(record['files']['settings.nix']['before'], system.sha256(b'before'))
        self.assertEqual((self.root / 'var/transaction/backup-settings.nix').read_text(), 'before')
        self.assertEqual(self.unfinished(), 'none')
        self.assertFalse(system.read_status()['busy'])

    def test_update_replaces_the_lock_file(self):
        lock_file(self.root / 'candidate.lock', 'b' * 40)
        candidate = (self.root / 'candidate.lock').read_bytes()
        self.assertEqual(self.apply('update', candidate, who='update'), 0)
        self.assertEqual((self.flake / 'flake.lock').read_bytes(), candidate)
        self.assertEqual(json.loads(self.built[0]['flake.lock'])['nodes']['oninix']['locked']['rev'], 'b' * 40)

    def test_stale_preview_is_refused_for_apply_and_undo(self):
        for kind in ('settings', 'undo'):
            self.assertEqual(self.apply(kind, number=6), system.STALE_EXIT)
            self.assertEqual(self.apply(kind, digest='0' * 64), system.STALE_EXIT)
        digest = system.flake_digest(self.flake)
        (self.flake / 'flake.lock').write_text('changed by the update')
        self.assertEqual(self.apply(digest=digest), system.STALE_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(self.calls, [])
        self.assertFalse(self.journal_path().exists())

    def test_proposal_must_match_its_checksum(self):
        args = ['apply', '--kind', 'settings', '--who', 'spirit', '--sha256', '0' * 64, '--generation', '7',
                '--digest', system.flake_digest(self.flake)]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(system.worker_main(args, io.BytesIO(b'after')), system.REFUSED_EXIT)

    def test_busy_through_the_second_guard_and_the_unit_name(self):
        self.run_dir.mkdir()
        with system.Lock('update', self.run_dir / 'system.lock'):
            self.assertEqual(self.apply(), system.BUSY_EXIT)
        self.assertIn('Another system change', self.err)
        with patch.object(system.subprocess, 'run', return_value=Mock(returncode=1)), \
                patch.object(system, 'unit_active', return_value=True):
            self.assertEqual(system.launch(['apply']), system.BUSY_EXIT)
        with patch.object(system.subprocess, 'run', return_value=Mock(returncode=1)), \
                patch.object(system, 'unit_active', return_value=False):
            self.assertEqual(system.launch(['apply']), 1)

    def test_launch_runs_one_fixed_unit_with_a_clean_environment(self):
        with patch.object(system.subprocess, 'run', return_value=Mock(returncode=0)) as run:
            system.launch(['apply', 'x'], b'data')
        command = run.call_args.args[0]
        self.assertIn('--unit=oninix-system-apply', command)
        for part in ('--wait', '--collect', '--pipe', 'WorkingDirectory=/'):
            self.assertIn(part, command)
        self.assertTrue(any(part.startswith('Environment=PATH=') for part in command))
        self.assertEqual(run.call_args.kwargs['input'], b'data')

    def test_worker_death_after_the_links_moved_stays_unfinished(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.assertEqual(self.profile.resolve(), self.new)
        self.assertIsNone(self.journal()['finished'])
        self.assertEqual(self.unfinished(), 'interrupted')
        self.assertIn('recover', system.unfinished_text())
        self.die_on = None
        self.assertEqual(self.apply(), system.RECOVER_EXIT)
        self.assertEqual(self.calls, ['new'])
        self.assertEqual(self.recover('retry'), 0)
        self.assertEqual(self.unfinished(), 'none')

    def test_failed_switch_goes_back_and_restores_the_file(self):
        self.fail_on = 'new'
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertEqual(self.calls, ['new', 'old'])
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertTrue(self.journal()['failed'])
        self.assertEqual(self.unfinished(), 'none')

    def test_failed_switch_and_failed_go_back_stay_recorded(self):
        self.fail_on = 'new'
        with patch.object(system, 'go_back', side_effect=RuntimeError('no')):
            self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'failed')
        self.assertIn('recover', self.err)

    def test_go_back_restores_an_untouched_file_and_the_previous_generation(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.die_on = None
        self.assertEqual(self.recover('back'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertEqual(self.profile.resolve(), self.old)
        self.assertEqual(self.unfinished(), 'none')

    def test_go_back_leaves_a_file_that_was_edited_since(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.die_on = None
        (self.flake / 'settings.nix').write_text('my own edit')
        self.assertEqual(self.recover('back'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'my own edit')
        self.assertIn('settings.nix was edited since the update', self.out)
        self.assertEqual(self.profile.resolve(), self.old)

    def test_retry_needs_the_reviewed_file(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.die_on = None
        (self.flake / 'settings.nix').write_text('edited')
        self.assertEqual(self.recover('retry'), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')

    def test_truncated_journal_is_unknown_and_never_overwritten(self):
        self.assertEqual(self.apply(), 0)
        path = self.journal_path()
        path.write_text(path.read_text()[:30])
        before = path.read_bytes()
        self.assertEqual(system.classify(), 'unknown')
        self.assertEqual(self.apply(), system.RECOVER_EXIT)
        self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        self.assertEqual(self.recover('retry'), system.RECOVER_EXIT)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.unfinished(), 'unknown')
        self.assertIn('cannot be read', system.unfinished_text())
        self.assertEqual(self.recover('discard'), 0)
        self.assertFalse(path.exists())
        self.assertTrue(list(path.parent.glob('journal.json.unreadable-*')))
        self.assertEqual(self.apply(proposal=b'again', number=8), 0)

    def test_schema_invalid_journals_are_unknown_and_touch_nothing(self):
        self.assertEqual(self.apply(), 0)
        good = self.journal()
        bad = [{**good, 'extra': 1}, {**good, 'kind': 'other'}, {**good, 'previousGeneration': '7'},
               {**good, 'files': {'../../etc/passwd': good['files']['settings.nix']}},
               {**good, 'files': {}}, {**good, 'finished': 'x'},
               {k: v for k, v in good.items() if k != 'target'}, [], 'text']
        for record in bad:
            self.journal_path().write_text(json.dumps(record))
            self.assertEqual(system.classify(), 'unknown', record)
            self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')

    def test_state_directory_must_be_private(self):
        self.assertEqual(self.apply(), 0)
        (self.root / 'var/transaction').chmod(0o755)
        self.assertEqual(system.classify(), 'unknown')
        self.assertEqual(self.apply(), system.REFUSED_EXIT)

    def test_flake_directory_and_files_must_be_trusted(self):
        (self.flake).chmod(0o775)
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertIn('not be writable', self.err)
        self.flake.chmod(0o755)
        (self.flake / 'settings.nix').chmod(0o666)
        self.assertEqual(self.apply(digest='0' * 64), system.REFUSED_EXIT)
        (self.flake / 'settings.nix').chmod(0o600)
        real = self.root / 'real.nix'
        real.write_text('x')
        (self.flake / 'settings.nix').unlink()
        (self.flake / 'settings.nix').symlink_to(real)
        self.assertEqual(self.apply(digest='0' * 64), system.REFUSED_EXIT)
        self.assertEqual(self.calls, [])

    def test_activation_in_flight_blocks_a_new_change_and_recovery(self):
        with patch.object(system, 'activation_running', return_value=True):
            self.assertEqual(self.apply(), system.RECOVER_EXIT)
            self.assertEqual(self.recover('back'), system.RECOVER_EXIT)

    def test_status_reader_survives_garbage(self):
        status = self.run_dir / 'status.json'
        self.run_dir.mkdir()
        for text in ('', 'x', '[]', '{}', '{"busy": 1, "who": null, "since": null, "unfinished": "none"}',
                     '{"busy": true, "who": "root", "since": null, "unfinished": "none"}',
                     '{"busy": true, "who": "spirit", "since": 1e999, "unfinished": "none"}',
                     '{"busy": true, "who": "spirit", "since": 5, "unfinished": "maybe"}', ' ' * 9000):
            status.write_text(text)
            self.assertIsNone(system.read_status(), text)
            self.assertIsNone(system.unfinished_text())
        status.write_text('{"busy": false, "who": null, "since": null, "unfinished": "failed"}')
        self.assertIn('failed', system.unfinished_text())
        status.chmod(0)
        self.assertIsNone(system.read_status())
        status.unlink()
        os.mkfifo(status)
        self.assertIsNone(system.read_status())
        self.assertIsNone(system.read_status(self.root / 'missing.json'))

    def test_spirit_hands_over_bytes_checksum_generation_and_digest(self):
        with patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=0)) as run:
            spirit.apply_as_root('settings', 'after', 7, 'd' * 64)
        command = run.call_args.args[0]
        self.assertEqual(run.call_args.kwargs['input'], b'after')
        for part in ('sudo', 'apply', '--kind', 'settings', '--sha256', system.sha256(b'after'), '7', 'd' * 64):
            self.assertIn(part, command)
        self.assertNotIn('--flake', command)
        for code, text in ((system.BUSY_EXIT, 'Another system change'), (system.STALE_EXIT, 'changed since the preview')):
            with patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=code)), \
                    self.assertRaisesRegex(RuntimeError, text):
                spirit.apply_as_root('undo', 'x', 7, 'd' * 64)

    def test_digest_changes_with_any_tracked_file(self):
        first = system.flake_digest(self.flake)
        for name in ('flake.nix', 'flake.lock', 'settings.nix'):
            original = (self.flake / name).read_text()
            (self.flake / name).write_text(original + 'x')
            self.assertNotEqual(system.flake_digest(self.flake), first)
            (self.flake / name).write_text(original)
        self.assertEqual(system.flake_digest(self.flake), first)


class MaintenanceTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.upstream = 'b' * 40
        self.sent = []
        self.enterContext(patch.object(maintenance, 'WORK_DIR', self.root))
        self.enterContext(patch.object(maintenance, 'resolve_online', side_effect=self.resolve))
        self.enterContext(patch.object(maintenance, 'source_releases', return_value=release.parse(json.dumps(RELEASES))))
        self.enterContext(patch.object(maintenance, 'installed_releases',
                                       return_value=release.parse(json.dumps(RELEASES))[1:]))
        self.enterContext(patch.object(system, 'run_change', side_effect=self.run_change))
        self.code = 0

    def resolve(self, args, report=False):
        lock_file(Path(args[args.index('--output-lock-file') + 1]), self.upstream)
        return ''

    def run_change(self, kind, who, proposal, number, digest):
        self.sent.append((kind, who, proposal, number, digest))
        return self.code

    def update(self, **options):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake, **options)
        return out.getvalue()

    def test_the_shown_candidate_is_what_is_handed_to_the_worker(self):
        output = self.update(expect='b' * 40, assume_yes=True)
        self.assertIn('OniNix 0.4 → 0.5', output)
        kind, who, proposal, number, digest = self.sent[0]
        self.assertEqual((kind, who, number, digest), ('update', 'update', 7, system.flake_digest(self.flake)))
        self.assertEqual(json.loads(proposal)['nodes']['oninix']['locked']['rev'], 'b' * 40)

    def test_moved_upstream_and_confirmation(self):
        with self.assertRaisesRegex(RuntimeError, 'Run the update again'):
            self.update(expect='c' * 40, assume_yes=True)
        with self.assertRaisesRegex(RuntimeError, '--expect'):
            self.update(assume_yes=True)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=False), self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.update(expect='b' * 40)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='n'):
            self.assertIn('Nothing was changed', self.update(expect='b' * 40))
        self.assertEqual(self.sent, [])

    def test_no_newer_release_sends_nothing(self):
        self.upstream = 'a' * 40
        self.assertIn('already at the newest', self.update())
        self.assertEqual(self.sent, [])

    def test_busy_and_failed_workers_are_reported(self):
        self.code = system.BUSY_EXIT
        with self.assertRaisesRegex(RuntimeError, 'Another system change'):
            self.update(expect='b' * 40, assume_yes=True)
        self.code = 2
        with self.assertRaisesRegex(RuntimeError, 'did not complete'):
            self.update(expect='b' * 40, assume_yes=True)

    def test_only_the_system_flake_directory_is_updated(self):
        with self.assertRaisesRegex(RuntimeError, 'only'):
            maintenance.apply_system(self.root)

    def test_unfinished_update_is_offered_before_the_no_update_exit(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.upstream = 'a' * 40
        with patch.object(system, 'launch', return_value=0) as launch, \
                patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='b'), contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake)
        launch.assert_called_once_with(['recover', '--action', 'back'])
        self.assertIn('interrupted', out.getvalue())
        self.assertNotIn('already at the newest', out.getvalue())
        self.assertEqual(self.sent, [])

    def test_unreadable_journal_is_reported_and_left_alone(self):
        self.assertEqual(self.apply(), 0)
        self.journal_path().write_text('{')
        with patch.object(system, 'launch') as launch, patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='x'), contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake)
        launch.assert_not_called()
        self.assertIn('cannot be read', out.getvalue())
        self.assertEqual(self.journal_path().read_text(), '{')

    def test_status_command_shows_unfinished_updates_and_doctor_agrees(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        status = maintenance.status()
        self.assertEqual(status['unfinished'], 'interrupted')
        self.assertIn('recover', status['unfinishedText'])
        level, message = doctor.updates()
        self.assertEqual(level, 'warn')
        self.assertIn('interrupted', message)


class LayerTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.layer = self.root / 'layerdir'
        self.layer.mkdir()
        self.built = self.root / 'built'
        self.built.mkdir()
        self.profile_paths = [str(self.built)]
        self.calls = []
        self.upgrade_error = None
        self.rollback_ok = True
        self.edit_during_build = False
        (self.layer / 'profile-3-link').mkdir()
        (self.layer / 'profile').symlink_to('profile-3-link')
        for owner, name, value in ((maintenance, 'LAYER_PROFILE', str(self.layer / 'profile')), (maintenance, 'FLAKE', self.flake)):
            self.enterContext(patch.object(owner, name, value))
        self.enterContext(patch.object(maintenance, 'resolve_online', side_effect=self.resolve))
        self.enterContext(patch.object(maintenance, 'source_releases', return_value=release.parse(json.dumps(RELEASES))))
        self.enterContext(patch.object(maintenance, 'installed_releases', return_value=release.parse(json.dumps(RELEASES))[1:]))
        self.enterContext(patch.object(maintenance.subprocess, 'run', side_effect=self.fake_run))
        self.enterContext(patch.object(system.subprocess, 'run', side_effect=self.fake_run))
        self.enterContext(patch.object(maintenance, 'profile_layer_paths', side_effect=lambda: self.profile_paths))

    def resolve(self, args, report=False):
        lock_file(Path(args[args.index('--output-lock-file') + 1]), 'b' * 40)
        return ''

    def fake_run(self, args, **options):
        self.calls.append(args[:3])
        profile = self.layer / 'profile'
        if args[:2] == ['nix', 'build']:
            link = Path(args[args.index('--out-link') + 1])
            snapshot = Path(args[-1].split('#')[0].removeprefix('path:'))
            self.assertIn('--no-update-lock-file', args)
            self.assertEqual(json.loads((snapshot / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev'], 'b' * 40)
            link.symlink_to(self.built)
            if self.edit_during_build:
                (self.flake / 'flake.nix').write_text('changed')
        elif args[:3] == ['nix', 'profile', 'upgrade']:
            self.upgrade_args = args
            profile.unlink()
            profile.symlink_to('profile-4-link')
            if self.upgrade_error:
                raise self.upgrade_error
        elif args[:3] == ['nix', 'profile', 'rollback']:
            self.assertEqual(args[args.index('--to') + 1], '3')
            if not self.rollback_ok:
                raise subprocess.CalledProcessError(1, 'nix')
            profile.unlink()
            profile.symlink_to('profile-3-link')
        return Mock(returncode=0)

    def apply(self):
        with contextlib.redirect_stdout(io.StringIO()):
            maintenance.apply_layer(expect='b' * 40, assume_yes=True)

    def rev(self):
        return json.loads((self.flake / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']

    def test_builds_the_reviewed_lock_and_verifies_the_profile(self):
        self.apply()
        self.assertEqual(self.rev(), 'b' * 40)
        self.assertIn('--no-update-lock-file', self.upgrade_args)
        self.assertEqual([call[:2] for call in self.calls], [['nix', 'build'], ['nix', 'profile']])

    def test_profile_mismatch_rolls_back_to_the_recorded_generation(self):
        self.profile_paths = ['/nix/store/other']
        with self.assertRaisesRegex(RuntimeError, 'does not match'):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual(self.calls[-1], ['nix', 'profile', 'rollback'])
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')

    def test_interrupt_after_the_lock_was_written_rolls_back(self):
        self.upgrade_error = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')

    def test_failed_rollback_is_reported_loudly(self):
        self.profile_paths = ['/nix/store/other']
        self.rollback_ok = False
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(RuntimeError):
            self.apply()
        self.assertIn('COULD NOT BE ROLLED BACK', err.getvalue())
        self.assertIn('--to 3', err.getvalue())

    def test_edit_during_the_build_is_refused_before_anything_changes(self):
        self.edit_during_build = True
        with self.assertRaisesRegex(RuntimeError, 'changed during the update'):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual([call[:2] for call in self.calls], [['nix', 'build']])

    def test_layer_lock_is_shared_with_the_machine_spirit(self):
        with system.Lock('oninix-spirit', self.layer / 'lock'):
            with self.assertRaises(system.Busy) as caught:
                self.apply()
        self.assertIn('oninix-spirit', str(caught.exception))
        self.assertEqual(self.calls, [])

    def test_spirit_layer_apply_rolls_back_on_interrupt(self):
        self.upgrade_error = KeyboardInterrupt()
        (self.flake / 'flake.nix').write_text('before')
        with patch.object(spirit, 'LAYER_PROFILE', str(self.layer / 'profile')), patch.object(spirit, 'FLAKE', self.flake), \
                patch.object(spirit, 'EDITABLE', 'flake.nix'), patch.object(spirit, 'NIX', ['nix']), \
                patch.object(spirit.subprocess, 'run', side_effect=self.fake_run), \
                patch.object(spirit, 'STATE', self.root), self.assertRaises(KeyboardInterrupt):
            spirit.apply_layer('before', 'after', self.built)
        self.assertEqual((self.flake / 'flake.nix').read_text(), 'before')
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'state'
        self.ran = []
        self.broken = False

    def steps(self):
        def one(directory):
            self.ran.append(1)
            (directory / 'one').write_text('x')

        def two(directory):
            if self.broken:
                raise RuntimeError('cannot do two')
            self.ran.append(2)

        return [(1, 'first', one), (2, 'second', two)]

    def test_steps_run_once_in_order_and_are_recorded(self):
        data = migrate.run(self.steps(), self.directory, log=lambda text: None)
        self.assertEqual(self.ran, [1, 2])
        self.assertEqual(data['schema'], 2)
        self.assertEqual([entry['id'] for entry in data['done']], [1, 2])
        migrate.run(self.steps(), self.directory, log=lambda text: None)
        self.assertEqual(self.ran, [1, 2])
        self.assertEqual(migrate.load(self.directory)['schema'], 2)

    def test_failure_is_recorded_stops_later_steps_and_is_retried(self):
        self.broken = True
        logged = []
        data = migrate.run(self.steps(), self.directory, log=logged.append)
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['failed']['id'], 2)
        self.assertIn('cannot do two', logged[-1])
        with patch.object(migrate, 'SYSTEM_DIR', self.directory), patch.object(migrate, 'user_dir', return_value=self.root_none()):
            self.assertEqual(migrate.failures()[0][0], 'system')
            level, message = doctor.updates()
        self.assertEqual(level, 'warn')
        self.assertIn('migration 2 (second) failed', message)
        self.broken = False
        data = migrate.run(self.steps(), self.directory, log=lambda text: None)
        self.assertEqual(self.ran, [1, 2])
        self.assertIsNone(data['failed'])
        self.assertEqual(data['schema'], 2)

    def root_none(self):
        return self.directory.parent / 'none'

    def test_new_steps_after_an_older_schema_still_run(self):
        migrate.run(self.steps()[:1], self.directory, log=lambda text: None)
        self.ran.clear()
        migrate.run(self.steps(), self.directory, log=lambda text: None)
        self.assertEqual(self.ran, [2])

    def test_disordered_steps_are_rejected_and_shipped_steps_are_valid(self):
        first, second = self.steps()
        with self.assertRaises(ValueError):
            migrate.validate([second, first])
        with self.assertRaises(ValueError):
            migrate.validate([first, (1, 'again', first[2])])
        migrate.validate(migrations.SYSTEM)
        migrate.validate(migrations.USER)

    def test_crash_between_mutation_and_checkpoint_reruns_the_step(self):
        runs = []

        def step(directory):
            runs.append(1)
            (directory / 'marker').write_text('done')

        with patch.object(migrate, 'save', side_effect=OSError('crash')), self.assertRaises(OSError):
            migrate.run([(1, 'one', step)], self.directory, log=lambda text: None)
        self.assertEqual(migrate.load(self.directory)['schema'], 0)
        data = migrate.run([(1, 'one', step)], self.directory, log=lambda text: None)
        self.assertEqual((runs, data['schema']), ([1, 1], 1))

    def test_checkpoint_and_its_directory_are_synced(self):
        with patch.object(migrate, 'write_json') as write:
            migrate.save(self.directory, {'schema': 1})
        self.assertTrue(write.call_args.kwargs['fsync'])
        self.assertTrue(write.call_args.kwargs['fsync_parent'])

    def test_a_run_that_is_already_active_is_skipped(self):
        self.directory.mkdir(parents=True)
        with (self.directory / 'migrate.lock').open('a') as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            with self.assertRaises(migrate.Skipped):
                migrate.run(self.steps(), self.directory, log=lambda text: None)
        self.assertEqual(self.ran, [])

    def test_skipped_run_exits_with_a_distinct_code_so_the_unit_retries(self):
        tool = load('migrate')
        (self.directory / 'oninix').mkdir(parents=True)
        with patch.dict(os.environ, {'XDG_STATE_HOME': str(self.directory)}), \
                (self.directory / 'oninix/migrate.lock').open('a') as held, contextlib.redirect_stderr(io.StringIO()):
            fcntl.flock(held, fcntl.LOCK_EX)
            with patch.object(tool.migrations, 'USER', self.steps()), self.assertRaises(migrate.Skipped):
                tool.main(['user'])

    def test_a_step_that_ignores_sigterm_is_killed(self):
        script = self.directory.parent / 'stuck.py'
        script.write_text('import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)\n')
        started = time.monotonic()
        result = subprocess.run(['timeout', '-k', '1', '1', sys.executable, str(script)], timeout=30)
        self.assertIn(result.returncode, (137, -9))
        self.assertLess(time.monotonic() - started, 15)

    def test_command_never_fails_the_unit_on_step_errors(self):
        tool = load('migrate')
        with patch.dict(os.environ, {'XDG_STATE_HOME': str(self.directory)}), \
                patch.object(tool.migrations, 'USER', [(1, 'bad', Mock(side_effect=RuntimeError('no')))]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tool.main(['user']), 0)
        self.assertEqual(migrate.load(self.directory / 'oninix')['failed']['id'], 1)


if __name__ == '__main__':
    unittest.main()
