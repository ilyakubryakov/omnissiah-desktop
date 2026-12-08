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
        self.old = self.toplevel('old')
        self.new = self.toplevel('new')
        (self.root / 'system-7-link').symlink_to(self.old)
        self.profile = self.root / 'system'
        self.profile.symlink_to('system-7-link')
        self.current = self.root / 'current'
        self.current.symlink_to(self.old)
        self.flake = self.root / 'flake'
        self.flake.mkdir()
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        (self.flake / 'settings.nix').write_text('before')
        self.calls = []
        for owner, name, value in ((system, 'STORE', self.store), (system, 'PROFILE', self.profile),
                                   (system, 'CURRENT', self.current), (system, 'LOCK', self.root / 'run/system.lock'),
                                   (system, 'JOURNAL', self.root / 'state/journal.json'),
                                   (maintenance, 'SYSTEM_PROFILE', self.profile),
                                   (maintenance, 'WORK_DIR', self.root)):
            self.enterContext(patch.object(owner, name, value))
        self.enterContext(patch.object(os, 'geteuid', return_value=0))

    def toplevel(self, name):
        path = self.store / name
        (path / 'bin').mkdir(parents=True)
        (path / 'nixos-version').write_text('x')
        (path / 'bin/switch-to-configuration').write_text('#!/bin/sh\n')
        (path / 'bin/switch-to-configuration').chmod(0o755)
        return path

    def activate_to(self, target, fail=False):
        def activate(path):
            self.calls.append(('switch', Path(path).name))
            if fail:
                raise RuntimeError('activation failed')
            self.profile.unlink()
            self.profile.symlink_to(path)
            self.current.unlink()
            self.current.symlink_to(path)
        return activate


class ApplyTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.upstream = 'b' * 40
        self.enterContext(patch.object(maintenance, 'resolve_online', side_effect=self.resolve))
        self.enterContext(patch.object(maintenance.subprocess, 'run', side_effect=self.fake_run))
        self.enterContext(patch.object(maintenance, 'source_releases',
                                       return_value=release.parse(json.dumps(RELEASES))))
        self.enterContext(patch.object(maintenance, 'installed_releases',
                                       return_value=release.parse(json.dumps(RELEASES))[1:]))
        self.enterContext(patch.object(system, 'rebuild_switch', side_effect=self.switch))
        self.enterContext(patch.object(system, 'recover', wraps=system.recover))
        self.activator = self.activate_to(self.new)
        self.fail_switch = False

    def switch(self, path):
        self.assertTrue(system.JOURNAL.exists())
        self.calls.append(('switch', Path(path).name))
        written = json.loads((self.flake / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']
        self.calls.append(('lock', written))
        if self.fail_switch:
            raise subprocess.CalledProcessError(1, 'nixos-rebuild')
        self.profile.unlink()
        self.profile.symlink_to(path)
        self.current.unlink()
        self.current.symlink_to(path)

    def resolve(self, args, report=False):
        lock_file(Path(args[args.index('--output-lock-file') + 1]), self.upstream)
        return ''

    def fake_run(self, args, **options):
        if args[:2] == ['nix', 'build']:
            lock = Path(args[args.index('--reference-lock-file') + 1])
            self.calls.append(('build', json.loads(lock.read_text())['nodes']['oninix']['locked']['rev']))
            Path(args[args.index('--out-link') + 1]).symlink_to(self.new)
        return Mock(returncode=0)

    def apply(self, **options):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake, **options)
        return out.getvalue()

    def test_builds_the_revision_that_was_shown_and_confirmed(self):
        output = self.apply(expect='b' * 40, assume_yes=True)
        self.assertIn('OniNix 0.4 → 0.5', output)
        self.assertIn('Five.', output)
        self.assertEqual(self.calls, [('build', 'b' * 40), ('switch', 'new'), ('lock', 'b' * 40)])
        self.assertFalse(system.JOURNAL.exists())

    def test_journal_exists_before_the_lock_file_changes(self):
        seen = []
        original = system.write_entries

        def spy(entries, key):
            seen.append((key, system.JOURNAL.exists(), (self.flake / 'flake.lock').read_text()))
            original(entries, key)

        with patch.object(system, 'write_entries', side_effect=spy):
            self.apply(expect='b' * 40, assume_yes=True)
        self.assertTrue(seen[0][1])
        self.assertIn('a' * 40, seen[0][2])

    def test_moved_upstream_is_not_applied_silently(self):
        with self.assertRaisesRegex(RuntimeError, 'Run the update again'):
            self.apply(expect='c' * 40, assume_yes=True)
        self.assertEqual(self.calls, [])
        with patch('builtins.input', return_value='n') as ask, patch.object(maintenance.sys.stdin, 'isatty', return_value=True):
            output = self.apply(expect='c' * 40)
        self.assertIn('changed since the last check', output)
        ask.assert_called_once()
        self.assertEqual(self.calls, [])

    def test_confirmation_is_required(self):
        with self.assertRaisesRegex(RuntimeError, '--expect'):
            self.apply(assume_yes=True)
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=False), \
                self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.apply(expect='b' * 40)
        with patch('builtins.input', return_value='y'), patch.object(maintenance.sys.stdin, 'isatty', return_value=True):
            self.apply(expect='b' * 40)
        self.assertEqual(self.calls[0], ('build', 'b' * 40))

    def test_nothing_is_built_when_there_is_no_newer_release(self):
        self.upstream = 'a' * 40
        self.assertIn('already at the newest', self.apply())
        self.assertEqual(self.calls, [])

    def test_failed_switch_restores_the_lock_and_stays_recorded(self):
        self.fail_switch = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.apply(expect='b' * 40, assume_yes=True)
        self.assertIn('a' * 40, (self.flake / 'flake.lock').read_text())
        self.assertIn('failed', system.interrupted_text())
        self.assertEqual(system.read_journal()['previous'], str(self.old))

    def test_unfinished_update_is_offered_before_the_no_update_exit(self):
        system.begin_switch(self.new, 'oninix-maintenance',
                            [(self.flake / 'flake.lock', b'{"nodes":{}}', 0o644)])
        self.upstream = 'a' * 40
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='x') as ask, contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake)
        ask.assert_called_once()
        self.assertIn('interrupted', out.getvalue())
        self.assertNotIn('already at the newest', out.getvalue())
        self.assertTrue(system.JOURNAL.exists())

    def test_retry_replays_the_target_and_the_recorded_lock(self):
        lock_file(self.root / 'planned.lock', 'c' * 40)
        planned = (self.root / 'planned.lock').read_bytes()
        system.begin_switch(self.new, 'oninix-maintenance', [(self.flake / 'flake.lock', planned, 0o644)])
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='r'), contextlib.redirect_stdout(io.StringIO()):
            system.recover()
        self.assertEqual((self.flake / 'flake.lock').read_bytes(), planned)
        self.assertEqual(self.calls, [('switch', 'new'), ('lock', 'c' * 40)])
        self.assertFalse(system.JOURNAL.exists())

    def test_going_back_restores_the_lock_and_the_previous_generation(self):
        original = (self.flake / 'flake.lock').read_bytes()
        system.begin_switch(self.new, 'oninix-maintenance', [(self.flake / 'flake.lock', b'{"x": 1}', 0o644)])
        system.write_entries(system.read_journal()['files'], 'new')
        self.profile.unlink()
        self.profile.symlink_to(self.new)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='b'), contextlib.redirect_stdout(io.StringIO()):
            system.recover()
        self.assertEqual((self.flake / 'flake.lock').read_bytes(), original)
        self.assertEqual(self.calls, [('switch', 'old'), ('lock', 'a' * 40)])
        self.assertFalse(system.JOURNAL.exists())

    def test_maintenance_fails_fast_while_another_holder_has_the_lock(self):
        with system.Lock('oninix-spirit'):
            with self.assertRaises(system.Busy) as caught:
                self.apply(expect='b' * 40, assume_yes=True)
            self.assertIn('oninix-spirit', str(caught.exception))
            self.assertIn('process', str(caught.exception))
            self.assertIn('oninix-spirit', system.busy_message())
        self.assertIsNone(system.busy_message())
        self.assertEqual(self.calls, [])
        self.apply(expect='b' * 40, assume_yes=True)

    def test_lock_needs_root_and_is_private(self):
        with patch.object(os, 'geteuid', return_value=1000), self.assertRaises(RuntimeError):
            system.Lock('x').__enter__()
        with system.Lock('x'):
            self.assertEqual(stat.S_IMODE(system.LOCK.stat().st_mode), 0o600)

    def test_status_file_garbage_never_crashes_the_reader(self):
        status = system.status_path(system.LOCK)
        status.parent.mkdir(parents=True, exist_ok=True)
        for text in ('', 'not json', '[]', '{"who": 1}', '{"who": "a", "pid": "x", "since": 1}',
                     '{"who": "a", "pid": 1, "since": 1e999}', '{"who": "a", "pid": 99999999, "since": 1}',
                     '{"who":"' + 'a' * 10000 + '"}'):
            status.write_text(text)
            self.assertIsNone(system.read_status(system.LOCK), text)
            self.assertIsNone(system.busy_message())
        status.write_text(json.dumps({'who': 'a\x1b[31mb', 'pid': os.getpid(), 'since': 1e9}))
        self.assertNotIn('\x1b', system.busy_message())
        os.unlink(status)
        os.mkfifo(status)
        self.assertIsNone(system.read_status(system.LOCK))

    def test_status_is_removed_when_the_holder_leaves(self):
        with system.Lock('x'):
            self.assertTrue(system.status_path(system.LOCK).exists())
        self.assertFalse(system.status_path(system.LOCK).exists())


class JournalTests(SystemCase):
    def test_successful_switch_clears_the_record(self):
        seen = []
        system.switch_system(self.new, 'test', activate=lambda target: seen.append(system.read_journal()))
        self.assertEqual(seen[0]['who'], 'test')
        self.assertEqual(seen[0]['target'], str(self.new))
        self.assertEqual(seen[0]['previous'], str(self.old))
        self.assertEqual(seen[0]['previousGeneration'], 7)
        self.assertIsNone(system.read_journal())

    def test_target_must_be_a_system_in_the_store(self):
        elsewhere = self.root / 'elsewhere'
        elsewhere.mkdir()
        (self.store / 'plain').mkdir()
        for target in (elsewhere, self.store / 'plain', self.store / 'missing'):
            with self.assertRaises((RuntimeError, OSError)):
                system.switch_system(target, 'test', activate=lambda target: None)
        self.assertIsNone(system.read_journal())

    def test_failure_is_recorded_even_when_the_links_point_at_the_target(self):
        def fail(target):
            self.profile.unlink()
            self.profile.symlink_to(target)
            self.current.unlink()
            self.current.symlink_to(target)
            raise RuntimeError('boom')

        with self.assertRaises(RuntimeError):
            system.switch_system(self.new, 'test', activate=fail, rollback=False)
        text = system.interrupted_text()
        self.assertIn('boom', text)
        self.assertIn('generation 7', text)
        self.assertIn('oninix-maintenance recover', text)
        self.assertNotIn('switch-to-configuration', text)
        level, message = doctor.updates()
        self.assertEqual(level, 'warn')

    def test_rollback_after_a_failed_switch_goes_back_to_the_previous_system(self):
        def fail(target):
            self.calls.append(Path(target).name)
            self.profile.unlink()
            self.profile.symlink_to(target)
            if Path(target).name == 'new':
                raise RuntimeError('boom')

        with self.assertRaises(RuntimeError):
            system.switch_system(self.new, 'test', [(self.flake / 'settings.nix', b'after', 0o644)], activate=fail)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(self.calls, ['new', 'old'])
        self.assertIn('boom', system.interrupted_text())

    def test_new_switch_is_refused_until_the_unfinished_one_is_handled(self):
        system.begin_switch(self.new, 'test')
        with self.assertRaises(system.Unfinished):
            system.switch_system(self.new, 'again', activate=lambda target: None)

    def test_completed_record_without_error_is_not_reported(self):
        system.begin_switch(self.new, 'test')
        self.assertIn('interrupted', system.interrupted_text())
        for link in (self.profile, self.current):
            link.unlink()
            link.symlink_to(self.new)
        self.assertIsNone(system.interrupted_text())

    def test_corrupt_journal_is_ignored(self):
        system.JOURNAL.parent.mkdir(parents=True)
        for text in ('', '[]', '{"target": 3}', '{"target": "x", "files": 4}'):
            system.JOURNAL.write_text(text)
            self.assertIsNone(system.interrupted_text(), text)


class WorkerTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.settings = self.root / 'new-settings.nix'
        self.settings.write_text('after')

    def run_worker(self, expect=None, target=None):
        expect = expect or system.sha256(b'before')
        return system.main(['apply-settings', '--who', 'spirit', '--target', str(target or self.new),
                            '--settings-file', str(self.settings), '--flake', str(self.flake), '--expect-sha256', expect])

    def test_installs_settings_inside_the_lock_and_switches(self):
        holder = []

        def switch(target):
            holder.append(system.busy_message())
            self.profile.unlink()
            self.profile.symlink_to(target)
            self.current.unlink()
            self.current.symlink_to(target)

        with patch.object(system, 'rebuild_switch', side_effect=switch):
            self.assertEqual(self.run_worker(), 0)
        self.assertIn('spirit', holder[0])
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')
        self.assertIsNone(system.read_journal())

    def test_busy_lock_gives_a_distinct_exit_code(self):
        with system.Lock('oninix-maintenance'):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.run_worker(), system.BUSY_EXIT)
        self.assertIn('oninix-maintenance', err.getvalue())
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')

    def test_refuses_changed_settings_and_foreign_targets(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_worker(expect=system.sha256(b'other')), 1)
            self.assertEqual(self.run_worker(target=self.root), 1)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertIsNone(system.read_journal())

    def test_failed_activation_restores_settings(self):
        with patch.object(system, 'rebuild_switch', side_effect=subprocess.CalledProcessError(1, 'x')), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_worker(), 1)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertIsNotNone(system.interrupted_text())

    def test_spirit_uses_the_worker_and_reports_a_busy_system(self):
        with patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=system.BUSY_EXIT)) as run, \
                patch.object(spirit, 'STATE', self.root), patch.object(spirit, 'FLAKE', self.flake):
            with self.assertRaisesRegex(RuntimeError, 'Another system change'):
                spirit.apply_as_root(self.new, 'after', 'before')
            command = run.call_args.args[0]
        self.assertEqual(command[0], 'sudo')
        self.assertIn('apply-settings', command)
        self.assertIn(system.sha256(b'before'), command)
        with system.Lock('oninix-maintenance'):
            with patch.object(spirit.subprocess, 'run') as run, self.assertRaisesRegex(RuntimeError, 'oninix-maintenance'):
                spirit.apply_as_root(self.new, 'after', 'before')
            run.assert_not_called()


class LayerTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.layer = self.root / 'layerdir'
        self.layer.mkdir()
        self.built = self.root / 'built'
        self.built.mkdir()
        self.profile_paths = [str(self.built)]
        self.calls = []
        (self.layer / 'profile').symlink_to('profile-1-link')
        for owner, name, value in ((maintenance, 'LAYER_PROFILE', str(self.layer / 'profile')), (maintenance, 'FLAKE', self.flake)):
            self.enterContext(patch.object(owner, name, value))
        self.enterContext(patch.object(maintenance, 'resolve_online', side_effect=self.resolve))
        self.enterContext(patch.object(maintenance, 'source_releases', return_value=release.parse(json.dumps(RELEASES))))
        self.enterContext(patch.object(maintenance, 'installed_releases', return_value=release.parse(json.dumps(RELEASES))[1:]))
        self.enterContext(patch.object(maintenance.subprocess, 'run', side_effect=self.fake_run))
        self.enterContext(patch.object(maintenance, 'profile_layer_paths', side_effect=lambda: self.profile_paths))
        self.enterContext(patch.object(maintenance, 'WORK_DIR', self.root))
        self.edit_during_build = False

    def resolve(self, args, report=False):
        lock_file(Path(args[args.index('--output-lock-file') + 1]), 'b' * 40)
        return ''

    def fake_run(self, args, **options):
        self.calls.append(args[:3])
        if args[:2] == ['nix', 'build']:
            link = Path(args[args.index('--out-link') + 1])
            snapshot = Path(args[-1].split('#')[0].removeprefix('path:'))
            rev = json.loads((snapshot / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']
            self.assertIn('--no-update-lock-file', args)
            self.assertEqual(rev, 'b' * 40)
            link.symlink_to(self.built)
            if self.edit_during_build:
                (self.flake / 'flake.nix').write_text('changed')
        elif args[:3] == ['nix', 'profile', 'upgrade']:
            self.assertIn('--no-update-lock-file', args)
            Path(self.layer / 'profile').unlink()
            (self.layer / 'profile').symlink_to('profile-2-link')
        return Mock(returncode=0)

    def apply(self):
        with contextlib.redirect_stdout(io.StringIO()):
            maintenance.apply_layer(expect='b' * 40, assume_yes=True)

    def rev(self):
        return json.loads((self.flake / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']

    def test_builds_the_reviewed_lock_and_verifies_the_profile(self):
        (self.flake / 'flake.nix').write_text('original')
        self.apply()
        self.assertEqual(self.rev(), 'b' * 40)
        self.assertEqual([call[:2] for call in self.calls], [['nix', 'build'], ['nix', 'profile']])

    def test_profile_mismatch_rolls_back_and_restores_the_lock(self):
        self.profile_paths = ['/nix/store/other']
        with self.assertRaisesRegex(RuntimeError, 'does not match'):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual(self.calls[-1][:3], ['nix', 'profile', 'rollback'])

    def test_edit_during_the_build_is_refused_before_anything_changes(self):
        self.edit_during_build = True
        with self.assertRaisesRegex(RuntimeError, 'changed during the update'):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual([call[:2] for call in self.calls], [['nix', 'build']])

    def test_layer_lock_is_shared_and_fail_fast(self):
        with system.Lock('oninix-spirit', self.layer / 'lock'):
            with self.assertRaises(system.Busy):
                self.apply()
        self.assertEqual(self.calls, [])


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
            data = migrate.run(self.steps(), self.directory, log=lambda text: None)
        self.assertEqual((self.ran, data['schema']), ([], 0))

    def test_command_never_fails_the_unit_on_step_errors(self):
        tool = load('migrate')
        with patch.dict(os.environ, {'XDG_STATE_HOME': str(self.directory)}), \
                patch.object(tool.migrations, 'USER', [(1, 'bad', Mock(side_effect=RuntimeError('no')))]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tool.main(['user']), 0)
        self.assertEqual(migrate.load(self.directory / 'oninix')['failed']['id'], 1)


if __name__ == '__main__':
    unittest.main()
