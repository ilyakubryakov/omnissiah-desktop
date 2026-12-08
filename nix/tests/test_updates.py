import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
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
        self.assertEqual(releases[0]['version'], '0.4')
        self.assertIsNone(releases[0]['date'])
        self.assertTrue(releases[0]['notes'])
        self.assertEqual(releases[1]['version'], '0.3')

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


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.flake = self.root / 'flake'
        self.flake.mkdir()
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        self.generation = self.root / 'generation'
        self.generation.mkdir()
        self.profile = self.root / 'system'
        self.profile.symlink_to(self.generation)
        self.work = self.root / 'work'
        self.work.mkdir()
        self.calls = []
        self.upstream = 'b' * 40
        for owner, name, value in ((maintenance, 'WORK_DIR', self.work), (maintenance, 'SYSTEM_PROFILE', self.profile),
                                   (system, 'PROFILE', self.profile), (system, 'CURRENT', self.profile),
                                   (system, 'LOCK', self.root / 'lock'), (system, 'JOURNAL', self.root / 'state/journal.json')):
            self.enterContext(patch.object(owner, name, value))
        self.enterContext(patch.object(os, 'geteuid', return_value=0))
        self.enterContext(patch.object(maintenance, 'resolve_online', side_effect=self.resolve))
        self.enterContext(patch.object(maintenance.subprocess, 'run', side_effect=self.fake_run))
        self.enterContext(patch.object(maintenance, 'source_releases',
                                       return_value=release.parse(json.dumps(RELEASES))))
        self.enterContext(patch.object(maintenance, 'installed_releases',
                                       return_value=release.parse(json.dumps(RELEASES))[1:]))
        self.enterContext(patch.object(system.subprocess, 'run', side_effect=self.fake_run))

    def resolve(self, args, report=False):
        lock_file(Path(args[args.index('--output-lock-file') + 1]), self.upstream)
        return ''

    def fake_run(self, args, **options):
        if args[:2] == ['nix', 'build']:
            lock = Path(args[args.index('--reference-lock-file') + 1])
            built = json.loads(lock.read_text())['nodes']['oninix']['locked']['rev']
            self.calls.append(('build', built))
            Path(args[args.index('--out-link') + 1]).symlink_to(self.generation)
        elif args[:2] == ['nixos-rebuild', 'switch']:
            self.calls.append(('switch', args[-1]))
            self.assertTrue(system.JOURNAL.exists())
        return Mock(returncode=0)

    def apply(self, **options):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake, **options)
        return out.getvalue()

    def test_builds_the_revision_that_was_shown_and_confirmed(self):
        output = self.apply(expect='b' * 40, assume_yes=True)
        self.assertIn('OniNix 0.4 → 0.5', output)
        self.assertIn('Five.', output)
        self.assertEqual(self.calls[0], ('build', 'b' * 40))
        self.assertEqual(self.calls[1][0], 'switch')
        written = json.loads((self.flake / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']
        self.assertEqual(written, 'b' * 40)
        self.assertFalse(system.JOURNAL.exists())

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
        with patch('builtins.input', return_value='y'), patch.object(maintenance.sys.stdin, 'isatty', return_value=True):
            self.apply(expect='b' * 40)
        self.assertEqual(self.calls[0], ('build', 'b' * 40))
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=False), \
                self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.apply(expect='b' * 40)

    def test_nothing_is_built_when_there_is_no_newer_release(self):
        self.upstream = 'a' * 40
        self.assertIn('already at the newest', self.apply())
        self.assertEqual(self.calls, [])

    def test_maintenance_fails_fast_while_spirit_holds_the_lock(self):
        with system.Lock('oninix-spirit'):
            with self.assertRaises(system.Busy) as caught:
                self.apply(expect='b' * 40, assume_yes=True)
        self.assertIn('oninix-spirit', str(caught.exception))
        self.assertIn('process', str(caught.exception))
        self.assertEqual(self.calls, [])
        self.apply(expect='b' * 40, assume_yes=True)

    def test_spirit_fails_fast_while_maintenance_holds_the_lock(self):
        with system.Lock('oninix-maintenance'):
            with patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=0)), \
                    self.assertRaises(system.Busy) as caught:
                spirit.apply_system('before', 'after', self.generation, 'hash')
        self.assertIn('oninix-maintenance', str(caught.exception))

    def test_layer_path_uses_the_same_helper(self):
        with patch.object(maintenance, 'LAYER_PROFILE', str(self.root / 'layer')), \
                patch.object(maintenance, 'FLAKE', self.flake):
            with system.Lock('oninix-spirit', self.root / 'lock'):
                with self.assertRaises(system.Busy):
                    maintenance.apply_layer(expect='b' * 40, assume_yes=True)
            with contextlib.redirect_stdout(io.StringIO()):
                maintenance.apply_layer(expect='b' * 40, assume_yes=True)
        written = json.loads((self.flake / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']
        self.assertEqual(written, 'b' * 40)


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.old, self.new = self.root / 'old', self.root / 'new'
        self.old.mkdir()
        self.new.mkdir()
        (self.root / 'system-7-link').symlink_to(self.old)
        self.profile = self.root / 'system'
        self.profile.symlink_to('system-7-link')
        self.current = self.root / 'current'
        self.current.symlink_to(self.old)
        for name, value in (('PROFILE', self.profile), ('CURRENT', self.current),
                            ('JOURNAL', self.root / 'state/journal.json')):
            self.enterContext(patch.object(system, name, value))
        self.enterContext(patch.object(os, 'geteuid', return_value=0))

    def test_successful_switch_clears_the_record(self):
        seen = []
        system.switch_system(self.new, 'test', activate=lambda target: seen.append(system.read_journal()))
        self.assertEqual(seen[0]['who'], 'test')
        self.assertEqual(seen[0]['target'], str(self.new))
        self.assertEqual(seen[0]['previous'], str(self.old))
        self.assertEqual(seen[0]['previousGeneration'], 7)
        self.assertIsNone(system.read_journal())
        self.assertIsNone(system.interrupted_text())

    def test_failed_or_killed_switch_leaves_a_way_back(self):
        def fail(target):
            raise RuntimeError('boom')

        with self.assertRaises(RuntimeError):
            system.switch_system(self.new, 'test', activate=fail)
        text = system.interrupted_text()
        self.assertIn('interrupted', text)
        self.assertIn('boom', text)
        self.assertIn('generation 7', text)
        self.assertIn(f'{self.old}/bin/switch-to-configuration switch', text)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            system.switch_system(self.new, 'again', activate=lambda target: None)
        self.assertIn('interrupted', stderr.getvalue())
        self.assertIsNone(system.read_journal())

    def test_record_without_finish_is_reported_but_completed_switch_is_not(self):
        system.begin_switch(self.new, 'test')
        self.assertIn('interrupted', system.interrupted_text())
        self.profile.unlink()
        self.profile.symlink_to(self.new)
        self.current.unlink()
        self.current.symlink_to(self.new)
        self.assertIsNone(system.interrupted_text())

    def test_doctor_surfaces_the_interrupted_update(self):
        system.begin_switch(self.new, 'test')
        level, message = doctor.updates()
        self.assertEqual(level, 'warn')
        self.assertIn('generation 7', message)

    def test_command_line_switch_needs_the_lock(self):
        with patch.object(system, 'LOCK', self.root / 'lock'):
            (self.root / 'lock').touch()
            with self.assertRaisesRegex(SystemExit, 'lock'):
                system.main(['switch', '--who', 'x', str(self.new)])
            with system.Lock('x'), patch.object(system, 'switch_system') as switch:
                system.main(['switch', '--who', 'x', str(self.new)])
            switch.assert_called_once_with(self.new.resolve(), 'x')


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

    def test_command_never_fails_the_unit_on_step_errors(self):
        tool = load('migrate')
        with patch.dict(os.environ, {'XDG_STATE_HOME': str(self.directory)}), \
                patch.object(tool.migrations, 'USER', [(1, 'bad', Mock(side_effect=RuntimeError('no')))]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tool.main(['user']), 0)
        self.assertEqual(migrate.load(self.directory / 'oninix')['failed']['id'], 1)


if __name__ == '__main__':
    unittest.main()
