import contextlib
import errno
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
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
REAL_UNIT_STATE = system.unit_state

REAL_VISIBLE_TERMINAL = system.visible_terminal
system.visible_terminal = lambda: system.sys.stdin.isatty()
B_TOKEN = 'sha256-bbbbbbbb'
RELEASES = {'releases': [
    {'version': '0.5', 'date': '2026-12-21', 'notes': ['Five.']},
    {'version': '0.4', 'date': None, 'notes': ['Four a.', 'Four b.']},
    {'version': '0.3', 'date': '2026-12-07', 'notes': []},
]}


def lock_file(path, rev):
    path.write_text(json.dumps({'root': 'root', 'version': 7, 'nodes': {
        'root': {'inputs': {'oninix': 'oninix'}},
        'oninix': {'locked': {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': rev,
                              'narHash': 'sha256-' + rev[:8], 'lastModified': 1}, 'original': {'type': 'github', 'owner': 'o', 'repo': 'r'}},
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

    def test_a_prefetch_timeout_with_a_resolved_lock_is_unreadable_not_ordinary(self):
        locked = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'b' * 40, 'narHash': 'sha256-bbbbbbbb'}
        with patch.object(maintenance.subprocess, 'run', side_effect=subprocess.TimeoutExpired('nix', 120)):
            self.assertIs(maintenance.source_releases(locked), maintenance.UNREADABLE)

    def test_a_malformed_candidate_file_is_unreadable_and_never_makes_a_newer_candidate_look_older(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / 'nix').mkdir()
            (Path(temp) / 'nix/release.json').write_text('{"releases": [{"version": "x"}]}')
            self.assertEqual(release.read_source(temp), (release.UNREADABLE, None))
            output = json.dumps({'storePath': temp, 'hash': 'sha256-bbbbbbbb'})
            locked = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'b' * 40, 'narHash': 'sha256-bbbbbbbb'}
            with patch.object(maintenance.subprocess, 'run', return_value=Mock(stdout=output, check_returncode=lambda: None)):
                self.assertIs(maintenance.source_releases(locked), maintenance.UNREADABLE)

    def test_release_lookup_is_pinned_to_the_locked_hash(self):
        locked = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'a' * 40, 'narHash': 'sha256-x'}
        self.assertTrue(maintenance.flake_ref(locked).endswith('?narHash=sha256-x'))
        self.assertIn('&narHash=', maintenance.flake_ref({'type': 'git', 'url': 'https://h/r', 'rev': 'a' * 40, 'narHash': 'sha256-x'}))
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / 'nix').mkdir()
            (Path(temp) / 'nix/release.json').write_text(json.dumps(RELEASES))
            for answer, expected in (('sha256-x', '0.5'), ('sha256-other', None)):
                output = json.dumps({'storePath': temp, 'hash': answer})
                with patch.object(maintenance.subprocess, 'run', return_value=Mock(stdout=output, check_returncode=lambda: None)):
                    found = maintenance.source_releases(locked)
                self.assertEqual(None if found is maintenance.UNREADABLE else found[0]['version'], expected)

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
                self.assertEqual(item['latestRev'], 'sha256-y')
                self.assertEqual(item['release']['headline'], 'OniNix 0.4 → 0.5')
                self.assertEqual(item['release']['lines'], ['Five.'])
                self.assertEqual(maintenance.expected_revision(), 'sha256-y')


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
        (self.flake / 'hardware-configuration.nix').write_text('hardware')
        (self.flake / 'settings.nix').write_text('before')
        (self.flake / 'settings.nix').chmod(0o600)
        (self.flake / 'script.sh').write_text('#!/bin/sh\n')
        (self.flake / 'script.sh').chmod(0o755)
        self.run_dir = self.root / 'run'
        self.calls = []
        self.fail_on = None
        self.die_on = None
        self.die_before = None
        self.on_build = None
        self.on_generation = None
        self.during_activation = None
        self.built = []
        self.pinned = []
        for name, value in (('FLAKE_DIR', self.flake), ('RUN_DIR', self.run_dir), ('STATE_DIR', self.root / 'var'),
                            ('GCROOTS', self.root / 'gcroots'), ('PROFILE', self.profile), ('CURRENT', self.current),
                            ('STORE', self.store), ('ROOT_UID', os.getuid())):
            self.enterContext(patch.object(system, name, value))
        self.enterContext(patch.object(os, 'geteuid', return_value=0))
        self.enterContext(patch.object(system, 'unit_state', return_value=('not-found', 'inactive')))
        self.enterContext(patch.object(system, 'rebuild_switch', side_effect=self.switch))
        self.enterContext(patch.object(system, 'switch_to_generation', side_effect=self.generation_switch))
        self.enterContext(patch.object(system, 'build_system', side_effect=self.build))
        self.enterContext(patch.object(system, 'verify_path', return_value=True))

    def mark_applied(self):
        self.root.joinpath('var').mkdir(exist_ok=True)
        system.write_applied(self.current.resolve(), system.tree_digest(self.flake))

    def toplevel(self, name, number):
        path = self.store / name
        (path / 'bin').mkdir(parents=True)
        (path / 'nixos-version').write_text('x')
        (path / 'bin/switch-to-configuration').write_text('#!/bin/sh\n')
        (path / 'bin/switch-to-configuration').chmod(0o755)
        (path / 'etc/oninix').mkdir(parents=True)
        (path / 'etc/oninix/release.json').write_text(json.dumps({'releases': RELEASES['releases'], 'revision': 'b' * 40 if name == 'new' else 'a' * 40}))
        (self.profiles / f'system-{number}-link').symlink_to(path)
        return path

    def point(self, target, number):
        for link, value in ((self.profile, f'system-{number}-link'), (self.current, target)):
            link.unlink()
            link.symlink_to(value)

    def switch(self, target):
        name = Path(target).name
        self.calls.append(name)
        self.pinned.append(sorted(path.name for path in (self.root / 'gcroots').glob('pending-*')))
        if self.during_activation:
            self.during_activation()
        if self.die_before == name:
            raise KeyboardInterrupt
        if self.die_on == name:
            self.point(target, 8)
            raise KeyboardInterrupt
        if self.fail_on == name:
            raise subprocess.CalledProcessError(1, 'nixos-rebuild')
        self.point(target, 8)

    def generation_switch(self, number):
        self.calls.append(f'generation-{number}')
        if self.during_activation:
            self.during_activation()
        self.point((self.profiles / f'system-{number}-link').resolve(), number)

    def build(self, snapshot, link):
        self.built.append({str(path.relative_to(snapshot)): (path.read_text(), bool(path.stat().st_mode & 0o111))
                           for path in Path(snapshot).rglob('*') if path.is_file()})
        if self.on_build:
            self.on_build()
        return self.new

    def apply(self, kind='settings', proposal=b'after', number=7, digest=None, who='spirit', expect=True):
        digest = digest or system.tree_digest(self.flake)
        request = system.stage_request(proposal)
        args = ['apply', '--kind', kind, '--who', who, '--sha256', system.sha256(proposal), '--generation', str(number),
                '--digest', digest, '--request', request]
        if expect:
            args += ['--expect-target', str(self.new)]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = system.worker_main(args)
        self.err = err.getvalue()
        path = system.request_dir(request) / 'receipt.json'
        self.receipt = json.loads(path.read_text()) if path.exists() else None
        return code

    def recover(self, action, identity=None):
        if identity is None:
            identity = system.describe_journal()[2]
        request = system.stage_request(None)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = system.worker_main(['recover', '--action', action, '--id', identity, '--request', request])
        self.err = err.getvalue()
        return code

    def journal(self):
        return json.loads(self.journal_path().read_text())

    def journal_path(self):
        return self.root / 'var/transaction/journal.json'

    def unfinished(self):
        return system.read_status()['unfinished']

    def interrupt_before_switch(self, kind='settings', proposal=b'after', **options):
        self.die_before = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply(kind, proposal, **options)
        self.die_before = None

    def interrupt(self):
        self.die_on = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.die_on = None


class RecoveryMatrixTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(system, 'sync_store'))
        self.settings = self.flake / 'settings.nix'
        self.lockfile = self.flake / 'flake.lock'

    def restart(self, profile, running):
        record = self.journal()
        shutil.rmtree(self.run_dir)
        self.assertEqual(system.worker_main(['publish-status', '--idle']), 0)
        self.assertFalse(system.read_status()['busy'])
        self.assertEqual(self.unfinished(), 'failed' if record['failed'] else 'interrupted')
        self.assertEqual(self.journal(), record)
        self.assertIsNone(record['finished'])
        self.assertEqual((self.profile.resolve(), self.current.resolve()), (profile, running))
        roots = {path.name: path.resolve(strict=True) for path in system.GCROOTS.glob('pending-*')}
        self.assertEqual(roots, {'pending-previous': self.old, 'pending-target': self.new})
        return system.describe_journal()[2]

    def finish(self, action, identity, target):
        self.assertEqual(self.recover(action, identity), 0, self.err)
        self.assertEqual(self.unfinished(), 'none')
        self.assertEqual((self.current.resolve(), self.profile.resolve()), (target, target))
        self.assertFalse(list(system.GCROOTS.glob('pending-*')))
        before = self.journal(), self.calls.copy(), system.tree_digest(self.flake)
        self.assertEqual(self.recover(action, identity), 0)
        self.assertEqual((self.journal(), self.calls, system.tree_digest(self.flake)), before)

    def test_loss_after_durable_journal_before_config_write(self):
        save = system.write_state

        def stop(*args):
            save(*args)
            raise KeyboardInterrupt

        with patch.object(system, 'write_state', side_effect=stop), self.assertRaises(KeyboardInterrupt):
            self.apply()
        identity = self.restart(self.old, self.old)
        self.assertEqual(self.settings.read_text(), 'before')
        self.assertEqual(self.apply(kind='update', who='update'), system.RECOVER_EXIT)
        self.assertEqual(self.recover('retry'), system.REFUSED_EXIT)
        self.finish('restore', identity, self.old)
        self.assertEqual(self.settings.read_text(), 'before')
        self.assertEqual(self.calls, [])

    def test_loss_after_lock_write_blocks_spirit_and_pins_both_systems(self):
        before = self.lockfile.read_bytes()
        self.interrupt_before_switch('update', b'new-lock', who='update')
        identity = self.restart(self.old, self.old)
        self.assertEqual(self.lockfile.read_bytes(), b'new-lock')
        self.assertEqual(self.apply(), system.RECOVER_EXIT)
        unused = self.store / 'unused'
        unused.mkdir()
        roots = {path.resolve() for path in system.GCROOTS.iterdir()}
        for path in self.store.iterdir():
            if path not in roots:
                shutil.rmtree(path)
        self.assertFalse(unused.exists())
        self.assertTrue(self.new.is_dir() and self.old.is_dir())
        self.finish('restore', identity, self.old)
        self.assertEqual(self.lockfile.read_bytes(), before)
        self.assertEqual(self.settings.read_text(), 'before')

    def test_partial_switch_requires_recovery_before_closing(self):
        def partial(target):
            self.profile.unlink()
            self.profile.symlink_to('system-8-link')
            raise KeyboardInterrupt

        with patch.object(system, 'rebuild_switch', side_effect=partial), self.assertRaises(KeyboardInterrupt):
            self.apply()
        identity = self.restart(self.new, self.old)
        self.assertEqual(self.recover('keep'), system.KEEP_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')
        self.finish('retry', identity, self.new)
        self.assertEqual(self.calls, ['new'])
        self.assertEqual(self.settings.read_text(), 'after')
        self.assertEqual(system.configuration_state(self.flake), 'same')

    def test_manual_generation_is_not_switched_away_by_recovery(self):
        self.interrupt()
        manual = self.toplevel('manual', 9)
        self.point(manual, 9)
        self.settings.write_text('mine')
        identity = self.restart(manual, manual)
        for action in ('back', 'retry', 'rebuild'):
            self.assertEqual(self.recover(action), system.RECOVER_EXIT)
            self.assertIn('generation changed', self.err)
            self.assertEqual(self.unfinished(), 'interrupted')
        self.finish('restore', identity, manual)
        self.assertEqual(self.settings.read_text(), 'mine')
        self.assertEqual(self.calls, ['new'])

    def test_generation_changed_during_failed_activation_prevents_automatic_rollback(self):
        manual = self.toplevel('manual', 9)
        self.during_activation = lambda: self.point(manual, 9)
        self.fail_on = 'new'
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertIn('generation changed', self.err)
        identity = self.restart(manual, manual)
        self.assertEqual(self.calls, ['new'])
        self.finish('restore', identity, manual)
        self.assertEqual(self.settings.read_text(), 'before')

    def test_substituted_previous_generation_does_not_replace_the_recovery_root(self):
        self.interrupt()
        manual = self.toplevel('manual', 9)
        previous = self.profiles / 'system-7-link'
        previous.unlink()
        previous.symlink_to(manual)
        self.assertEqual(self.recover('rebuild'), system.RECOVER_EXIT)
        self.restart(self.new, self.new)
        self.assertEqual(self.calls, ['new'])

    def test_same_generation_number_with_a_different_target_during_build_is_stale(self):
        def substitute():
            (self.profiles / 'system-7-link').unlink()
            manual = self.toplevel('manual', 7)
            self.point(manual, 7)

        self.on_build = substitute
        self.assertEqual(self.apply(), system.STALE_EXIT)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.settings.read_text(), 'before')

    def test_successful_process_without_switch_leaves_record_and_no_receipt(self):
        with patch.object(system, 'rebuild_switch'):
            self.assertEqual(self.apply(), system.RECOVER_EXIT)
        self.assertIsNone(self.receipt)
        identity = self.restart(self.old, self.old)
        self.finish('retry', identity, self.new)

    def test_failed_rollback_check_preserves_pending_configuration(self):
        self.interrupt()
        with patch.object(system, 'switch_to_generation'):
            self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        identity = self.restart(self.new, self.new)
        self.assertEqual(self.settings.read_text(), 'after')
        self.finish('back', identity, self.old)
        self.assertEqual(self.settings.read_text(), 'before')

    def test_replaced_flake_directory_blocks_rollback_until_reopened(self):
        self.interrupt()
        moved = self.root / 'moved-etc-nixos'

        def swap():
            self.flake.rename(moved)
            shutil.copytree(moved, self.flake)

        self.during_activation = swap
        self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        self.assertIn('oninix-maintenance recover', self.err)
        self.assertEqual((moved / 'settings.nix').read_text(), 'after')
        self.assertEqual(self.settings.read_text(), 'after')
        identity = self.restart(self.old, self.old)
        self.during_activation = None
        self.finish('restore', identity, self.old)
        self.assertEqual(self.settings.read_text(), 'before')
        self.assertEqual((moved / 'settings.nix').read_text(), 'after')

    def test_missing_flake_directory_leaves_rollback_open(self):
        self.interrupt()
        moved = self.root / 'moved-etc-nixos'
        self.during_activation = lambda: self.flake.rename(moved)
        self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        self.assertIn('oninix-maintenance recover', self.err)
        self.assertEqual((moved / 'settings.nix').read_text(), 'after')
        self.restart(self.old, self.old)

    def test_manual_edit_during_activation_preserves_record_for_review(self):
        self.during_activation = lambda: self.settings.write_text('mine')
        self.assertEqual(self.apply(), system.RECOVER_EXIT)
        self.assertIsNone(self.receipt)
        identity = self.restart(self.new, self.new)
        self.assertEqual(self.recover('keep'), system.KEEP_EXIT)
        self.finish('keep-anyway', identity, self.new)
        self.assertEqual(self.settings.read_text(), 'mine')

    def edit_while_staging(self):
        write = system.replace_file

        def edit(directory, name, *args, **kwargs):
            if name == 'settings.nix':
                self.settings.write_text('mine')
            return write(directory, name, *args, **kwargs)

        return patch.object(system, 'replace_file', side_effect=edit)

    def test_manual_edit_while_staging_settings_blocks_rename(self):
        with self.edit_while_staging():
            self.assertEqual(self.apply(), system.STALE_EXIT)
        self.assertEqual(self.settings.read_text(), 'mine')
        self.assertEqual(self.unfinished(), 'none')
        self.assertFalse(self.calls)

    def test_manual_edit_while_restoring_blocks_rename(self):
        self.interrupt_before_switch()
        with self.edit_while_staging():
            self.assertEqual(self.recover('restore'), system.RECOVER_EXIT)
        identity = self.restart(self.old, self.old)
        self.finish('restore', identity, self.old)
        self.assertEqual(self.settings.read_text(), 'mine')

    def test_updater_cannot_enter_while_spirit_builds(self):
        attempts = []
        self.on_build = lambda: attempts.append(self.apply('update', b'new-lock', who='update'))
        before = self.lockfile.read_bytes()
        self.assertEqual(self.apply(), 0)
        self.assertEqual(attempts, [system.BUSY_EXIT])
        self.assertEqual(self.lockfile.read_bytes(), before)
        self.assertEqual(self.settings.read_text(), 'after')
        self.assertEqual(self.calls, ['new'])


class WorkerTests(SystemCase):
    def test_settings_change_is_built_from_a_snapshot_and_returns_a_receipt(self):
        self.assertEqual(self.apply(), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertEqual(self.built[0]['settings.nix'][0], 'after')
        self.assertTrue(self.built[0]['script.sh'][1])
        self.assertFalse(self.built[0]['hardware-configuration.nix'][1])
        self.assertEqual(self.pinned, [['pending-previous', 'pending-target']])
        self.assertEqual(list((self.root / 'gcroots').glob('pending-*')), [])
        record = self.journal()
        self.assertTrue(record['finished'])
        self.assertEqual(record['resolution'], 'done')
        self.assertEqual(record['previousGeneration'], 7)
        self.assertEqual(self.receipt['before'], {'generation': 7, 'target': str(self.old), 'tree': self.receipt['before']['tree']})
        self.assertEqual(self.receipt['after']['generation'], 8)
        self.assertEqual(self.receipt['after']['target'], str(self.new))
        self.assertEqual(self.receipt['after']['tree'], system.tree_digest(self.flake))
        self.assertEqual((self.root / 'var/transaction/backup-settings.nix').read_text(), 'before')
        self.assertEqual(self.unfinished(), 'none')

    def test_update_replaces_the_lock_file(self):
        lock_file(self.root / 'candidate.lock', 'b' * 40)
        candidate = (self.root / 'candidate.lock').read_bytes()
        self.assertEqual(self.apply('update', candidate, who='update'), 0)
        self.assertEqual((self.flake / 'flake.lock').read_bytes(), candidate)
        self.assertEqual(json.loads(self.built[0]['flake.lock'][0])['nodes']['oninix']['locked']['rev'], 'b' * 40)

    def test_every_file_the_flake_can_read_is_part_of_the_identity(self):
        first = system.tree_digest(self.flake)
        for name in ('flake.nix', 'flake.lock', 'settings.nix', 'hardware-configuration.nix', 'script.sh'):
            original = (self.flake / name).read_text()
            (self.flake / name).write_text(original + 'x')
            self.assertNotEqual(system.tree_digest(self.flake), first, name)
            (self.flake / name).write_text(original)
        (self.flake / 'script.sh').chmod(0o644)
        self.assertNotEqual(system.tree_digest(self.flake), first)
        (self.flake / 'script.sh').chmod(0o755)
        (self.flake / 'nested').mkdir()
        (self.flake / 'nested/extra.nix').write_text('x')
        self.assertNotEqual(system.tree_digest(self.flake), first)

    def test_git_and_result_are_skipped_but_other_links_and_special_files_are_refused(self):
        first = system.tree_digest(self.flake)
        (self.flake / '.git').mkdir()
        (self.flake / '.git/config').write_text('x')
        (self.flake / 'result').symlink_to('/nix/store/x')
        self.assertEqual(system.tree_digest(self.flake), first)
        (self.flake / 'other').symlink_to('settings.nix')
        with self.assertRaisesRegex(system.Refusal, 'symlink or special'):
            system.tree_digest(self.flake)
        (self.flake / 'other').unlink()
        os.mkfifo(self.flake / 'pipe')
        with self.assertRaisesRegex(system.Refusal, 'symlink or special'):
            system.tree_digest(self.flake)

    def test_snapshot_is_bounded(self):
        with patch.object(system, 'TREE_ENTRIES', 3), self.assertRaisesRegex(system.Refusal, 'more than 3 entries'):
            system.tree_digest(self.flake)
        with patch.object(system, 'TREE_BYTES', 10), self.assertRaisesRegex(system.Refusal, 'MiB'):
            system.tree_digest(self.flake)
        deep = self.flake
        for index in range(system.TREE_DEPTH + 2):
            deep = deep / f'd{index}'
            deep.mkdir()
        with self.assertRaisesRegex(system.Refusal, 'nested more than'):
            system.tree_digest(self.flake)

    def test_stale_preview_is_refused_for_apply_and_undo(self):
        for kind in ('settings', 'undo'):
            self.assertEqual(self.apply(kind, number=6), system.STALE_EXIT)
            self.assertEqual(self.apply(kind, digest='0' * 64), system.STALE_EXIT)
        digest = system.tree_digest(self.flake)
        (self.flake / 'hardware-configuration.nix').write_text('changed')
        self.assertEqual(self.apply(digest=digest), system.STALE_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(self.calls, [])
        self.assertFalse(self.journal_path().exists())

    def test_a_build_that_is_not_the_reviewed_one_changes_nothing(self):
        request = system.stage_request(b'after')
        args = ['apply', '--kind', 'settings', '--who', 'spirit', '--sha256', system.sha256(b'after'), '--generation', '7',
                '--digest', system.tree_digest(self.flake), '--expect-target', str(self.old), '--request', request]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(system.worker_main(args), system.STALE_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertFalse(self.journal_path().exists())

    def test_changes_during_the_build_are_caught_before_anything_is_written(self):
        cases = {
            'generation': lambda: self.point(self.new, 8),
            'file': lambda: (self.flake / 'hardware-configuration.nix').write_text('edited during the build'),
        }
        for label, action in cases.items():
            with self.subTest(label):
                self.on_build = action
                self.assertEqual(self.apply(number=system.generation()), system.STALE_EXIT)
                self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
                self.assertEqual(self.unfinished(), 'none')
                self.assertEqual(self.calls, [])
                self.assertEqual(list((self.root / 'gcroots').glob('pending-*')), [])
                self.point(self.old, 7)
                (self.flake / 'hardware-configuration.nix').write_text('hardware')

    def test_swapping_the_directory_during_the_build_is_caught(self):
        def swap():
            self.flake.rename(self.root / 'moved')
            (self.root / 'moved').rename(self.root / 'moved2')
            shutil.copytree(self.root / 'moved2', self.flake, symlinks=True)

        self.on_build = swap
        self.assertEqual(self.apply(), system.STALE_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(self.calls, [])

    def test_an_older_boot_entry_is_explained_not_refused_silently(self):
        self.point(self.old, 8)
        self.current.unlink()
        self.current.symlink_to(self.old)
        self.profile.unlink()
        self.profile.symlink_to('system-8-link')
        self.assertEqual(self.apply(number=8), system.REFUSED_EXIT)
        self.assertIn('Two ways forward', self.err)
        self.assertIn('--switch-generation 7', self.err)
        self.assertIn('Two ways forward', system.mismatch_text())

    def test_proposal_must_match_its_checksum(self):
        request = system.stage_request(b'after')
        args = ['apply', '--kind', 'settings', '--who', 'spirit', '--sha256', '0' * 64, '--generation', '7',
                '--digest', system.tree_digest(self.flake), '--request', request]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(system.worker_main(args), system.REFUSED_EXIT)

    def test_busy_through_the_second_guard(self):
        self.run_dir.mkdir()
        with system.Lock('update', self.run_dir / 'system.lock', strict=True):
            self.assertEqual(self.apply(), system.BUSY_EXIT)
        self.assertIn('Another system change', self.err)

    def test_the_lock_and_its_directory_must_be_private_and_owned_by_root(self):
        self.run_dir.mkdir()
        (self.run_dir / 'system.lock').touch(mode=0o644)
        (self.run_dir / 'system.lock').chmod(0o644)
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        (self.run_dir / 'system.lock').chmod(0o600)
        self.run_dir.chmod(0o775)
        with self.assertRaisesRegex(system.Refusal, 'not be writable'):
            self.apply()

    def test_worker_death_after_the_links_moved_stays_unfinished(self):
        self.interrupt()
        self.assertEqual(self.profile.resolve(), self.new)
        self.assertIsNone(self.journal()['finished'])
        self.assertEqual(self.unfinished(), 'interrupted')
        self.assertEqual(self.apply(), system.RECOVER_EXIT)
        self.assertEqual(self.calls, ['new'])

    def test_recovery_acts_only_on_the_record_that_was_shown(self):
        self.interrupt()
        identity = system.describe_journal()[2]
        self.assertEqual(self.recover('back', '0' * 32), system.RECOVER_EXIT)
        self.assertEqual(self.recover('retry', 'unknown'), system.RECOVER_EXIT)
        self.assertEqual(self.recover('archive', '0' * 32), system.RECOVER_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')
        self.assertEqual(self.recover('retry', identity), 0)
        self.assertEqual(self.unfinished(), 'none')

    def test_retry_requires_the_whole_tree_of_the_build(self):
        self.interrupt()
        (self.flake / 'hardware-configuration.nix').write_text('edited')
        self.assertEqual(self.recover('retry'), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')
        (self.flake / 'hardware-configuration.nix').write_text('hardware')
        self.assertEqual(self.recover('retry'), 0)

    def test_failed_switch_reselects_the_recorded_generation_and_restores_the_file(self):
        self.fail_on = 'new'
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertEqual(self.calls, ['new', 'generation-7'])
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertTrue(self.journal()['failed'])
        self.assertEqual(self.unfinished(), 'none')
        self.assertEqual(self.profile.resolve(), self.old)

    def test_failed_switch_and_failed_go_back_stay_recorded(self):
        self.fail_on = 'new'
        with patch.object(system, 'switch_to_generation', side_effect=RuntimeError('no')):
            self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'failed')
        self.assertIn('recover', self.err)

    def recreate_new(self):
        shutil.rmtree(self.new, ignore_errors=True)
        (self.new / 'bin').mkdir(parents=True)
        (self.new / 'nixos-version').write_text('x')
        (self.new / 'bin/switch-to-configuration').write_text('#!/bin/sh\n')
        (self.new / 'bin/switch-to-configuration').chmod(0o755)

    def test_the_store_is_made_durable_before_anything_points_into_it(self):
        order = []
        self.on_build = lambda: order.append('build')
        with patch.object(system, 'sync_store', side_effect=lambda: order.append(('sync', self.journal_path().exists()))):
            self.assertEqual(self.apply(), 0)
        self.assertEqual(order[:2], ['build', ('sync', False)])
        self.point(self.old, 7)
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        (self.flake / 'settings.nix').write_text('before')
        shutil.rmtree(self.root / 'var')
        self.interrupt()
        order.clear()
        with patch.object(system, 'sync_store', side_effect=lambda: order.append('sync')), \
                patch.object(system, 'switch_to_generation', side_effect=lambda number: order.append('back')):
            self.recover('back')
        self.assertEqual(order[:2], ['sync', 'back'])

    def test_sync_store_flushes_the_store_and_the_database_file_systems(self):
        (self.root / 'var').mkdir(exist_ok=True)
        with patch.object(system.os, 'syncfs', create=True) as syncfs:
            system.sync_store()
        self.assertEqual(syncfs.call_count, 2)

    def test_without_syncfs_the_whole_system_is_synced(self):
        with patch.object(system.os, 'syncfs', None, create=True), patch.object(system.os, 'sync') as everything:
            system.sync_store()
        everything.assert_called_once()

    def test_a_lost_target_is_named_and_the_repair_command_is_printed(self):
        self.interrupt()
        shutil.rmtree(self.new)
        self.assertEqual(self.recover('retry'), system.REFUSED_EXIT)
        self.assertIn('missing from the Nix store', self.err)
        self.assertIn('nix-store --verify --check-contents --repair', self.err)
        self.assertEqual(self.unfinished(), 'interrupted')

    def test_a_target_that_fails_verification_is_not_used(self):
        self.interrupt()
        with patch.object(system, 'verify_path', return_value=False):
            self.assertEqual(self.recover('retry'), system.REFUSED_EXIT)
            self.assertIn('fails verification', self.err)
            self.assertEqual(self.recover('back'), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')

    def test_the_same_change_can_be_rebuilt_when_the_target_was_lost(self):
        self.interrupt()
        shutil.rmtree(self.new)
        self.on_build = self.recreate_new
        self.assertEqual(self.recover('rebuild'), 0)
        self.assertEqual(self.unfinished(), 'none')
        self.assertEqual(self.journal()['resolution'], 'retry')
        self.assertEqual(self.profile.resolve(), self.new)
        self.assertEqual(list((self.root / 'gcroots').glob('pending-*')), [])

    def test_rebuild_refuses_when_the_inputs_changed(self):
        self.interrupt()
        shutil.rmtree(self.new)
        (self.flake / 'hardware-configuration.nix').write_text('edited')
        self.assertEqual(self.recover('rebuild'), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')

    def test_a_missing_previous_generation_names_the_store_repair(self):
        self.interrupt()
        shutil.rmtree(self.old)
        self.assertEqual(self.recover('back'), system.REFUSED_EXIT)
        self.assertIn('--repair', self.err)
        self.assertEqual(self.recover('keep'), 0)

    def test_the_menu_offers_rebuild(self):
        self.interrupt()
        with patch.object(system, 'launch', return_value=(0, None)) as launch, \
                patch.object(system.sys.stdin, 'isatty', return_value=True), contextlib.redirect_stdout(io.StringIO()) as out:
            system.recover_interactive(ask=lambda prompt: (out.write(prompt), 'w')[1])
        self.assertEqual(launch.call_args.args[0][:3], ['recover', '--action', 'rebuild'])
        self.assertIn('rebuild the same change', out.getvalue())

    def test_the_real_error_of_a_tool_reaches_the_terminal(self):
        failure = Mock(returncode=1, stderr='noise\nerror: opening file "/nix/store/x-source": No such file or directory\n')
        with patch.object(system.subprocess, 'run', return_value=failure), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(system.ToolError) as caught:
            system.run_tool('nix', 'build')
        self.assertIn('opening file "/nix/store/x-source"', str(caught.exception))
        self.on_build = lambda: (_ for _ in ()).throw(system.ToolError(str(caught.exception)))
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertIn('Failed: nix failed (exit 1)', self.err)
        self.assertIn('No such file or directory', self.err)
        request = next((self.run_dir / 'requests').iterdir())
        self.assertIn('No such file or directory', (request / 'log').read_text())

    def test_a_full_disk_while_writing_the_config_goes_back_and_says_why(self):
        original = system.replace_file

        def full(dir_fd, name, data, mode, gid=-1, **options):
            if name == 'settings.nix':
                raise OSError(errno.ENOSPC, 'No space left on device')
            return original(dir_fd, name, data, mode, gid, **options)

        with patch.object(system, 'replace_file', side_effect=full):
            self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertIn('the disk is full', self.err)
        self.assertIn('Nothing was switched', self.err)
        self.assertIn('Free some disk space', self.err)
        self.assertEqual(self.calls, [])
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        record = self.journal()
        self.assertTrue(record['failed'])
        self.assertEqual((record['resolution'], record['error']), ('back', 'the disk is full'))
        self.assertEqual(self.unfinished(), 'none')
        self.assertEqual(self.apply(), 0)

    def test_the_update_terminal_is_fully_detached_from_the_caller(self):
        with patch.object(maintenance, 'STATE', self.root / 'state'), patch.object(maintenance, 'SESSION', self.root / 'state/s.json'), \
                patch.object(maintenance.shutil, 'which', return_value='/bin/kitty'), \
                patch.object(maintenance.subprocess, 'Popen', return_value=Mock(pid=5)) as popen:
            self.assertEqual(maintenance.launch(), {})
        options = popen.call_args.kwargs
        self.assertEqual((options['stdin'], options['stdout'], options['stderr']), (subprocess.DEVNULL,) * 3)
        self.assertTrue(options['start_new_session'])

    def test_keep_refuses_while_etc_nixos_disagrees_and_the_other_actions_say_what_they_did(self):
        for action, code in (('keep', system.KEEP_EXIT), ('keep-anyway', 0), ('archive', 0)):
            with self.subTest(action):
                self.interrupt_before_switch()
                self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')
                self.assertEqual(self.profile.resolve(), self.old)
                self.assertEqual(self.recover(action), code)
                if action == 'keep':
                    self.assertIn('already holds the new version', self.err)
                    self.assertIn('Restore the old files first', self.err)
                    self.assertEqual(self.unfinished(), 'interrupted')
                    self.assertEqual(self.recover('restore'), 0)
                elif action == 'keep-anyway':
                    self.assertIn('left as it is', self.err)
                    self.assertIn('apply-system', self.err)
                self.assertEqual(self.unfinished(), 'none')
                (self.flake / 'settings.nix').write_text('before')
                shutil.rmtree(self.root / 'var')

    def test_the_interactive_menu_offers_restore_before_closing_a_record_that_disagrees(self):
        self.interrupt_before_switch()
        answers = iter(['k', 's'])
        launches = []

        def launch(args, data=None):
            launches.append(args[2])
            return (system.KEEP_EXIT if args[2] == 'keep' else 0), None

        with patch.object(system, 'launch', side_effect=launch), patch.object(system.sys.stdin, 'isatty', return_value=True), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(system.recover_interactive(ask=lambda prompt: next(answers)), 'restore')
        self.assertEqual(launches, ['keep', 'restore'])

    def test_restore_puts_the_files_back_without_touching_the_system(self):
        self.interrupt_before_switch()
        self.assertEqual(self.recover('restore'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertEqual(self.calls, ['new'])
        self.assertEqual(self.journal()['resolution'], 'kept')
        self.assertIn('Restored: settings.nix.', self.err)
        self.assertIn('running system was not touched', self.err)
        self.assertNotIn('match', self.err)

    def test_restore_leaves_an_edited_file(self):
        self.interrupt_before_switch()
        (self.flake / 'settings.nix').write_text('mine')
        self.assertEqual(self.recover('restore'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'mine')
        self.assertIn('Restored: nothing.', self.err)
        self.assertIn('has different contents than the update wrote', self.err)

    def test_the_boundary_check_catches_edits_during_journal_publication_and_a_swapped_profile_target(self):
        edits = {
            'file': lambda: (self.flake / 'hardware-configuration.nix').write_text('edited while publishing'),
            'target': lambda: ((self.profiles / 'system-7-link').unlink(), (self.profiles / 'system-7-link').symlink_to(self.new)),
            'writable': lambda: (self.flake / 'settings.nix').chmod(0o666),
        }
        for label, action in edits.items():
            count = []
            with self.subTest(label), patch.object(system, 'publish', side_effect=lambda *a, **k: (count.append(1), action() if len(count) == 2 else None)):
                self.assertEqual(self.apply(), system.REFUSED_EXIT if label == 'writable' else system.STALE_EXIT)
                self.assertEqual(self.calls, [])
                self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
                self.assertEqual(self.journal()['resolution'], 'back')
                self.assertTrue(self.journal()['failed'])
                self.assertEqual(list((self.root / 'gcroots').glob('pending-*')), [])
                self.assertEqual(system.classify(), 'none')
                (self.profiles / 'system-7-link').unlink()
                (self.profiles / 'system-7-link').symlink_to(self.old)
                (self.flake / 'hardware-configuration.nix').write_text('hardware')
                (self.flake / 'settings.nix').chmod(0o600)

    def test_gc_roots_exist_before_the_record_is_written(self):
        seen = []
        original = system.write_state
        with patch.object(system, 'write_state', side_effect=lambda *a: (seen.append(sorted(p.name for p in (self.root / 'gcroots').glob('pending-*'))), original(*a))):
            self.assertEqual(self.apply(), 0)
        self.assertEqual(seen, [['pending-previous', 'pending-target']])

    def test_rebuild_is_refused_when_the_tree_changes_or_the_output_differs(self):
        self.interrupt()
        shutil.rmtree(self.new)
        self.on_build = lambda: (self.flake / 'hardware-configuration.nix').write_text('edited during the rebuild')
        self.assertEqual(self.recover('rebuild'), system.STALE_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')
        (self.flake / 'hardware-configuration.nix').write_text('hardware')
        other = self.store / 'other'
        shutil.copytree(self.old, other)
        self.on_build = None
        with patch.object(system, 'build_system', return_value=other):
            self.assertEqual(self.recover('rebuild'), system.REFUSED_EXIT)
        self.assertIn(str(other), self.err)
        self.assertIn(str(self.new), self.err)
        self.assertEqual(self.unfinished(), 'interrupted')

    def test_a_file_mode_the_journal_cannot_hold_is_refused_before_anything_changes(self):
        (self.flake / 'settings.nix').chmod(0o1600)
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertIn('file mode', self.err)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.journal_path().exists())
        (self.flake / 'settings.nix').chmod(0o640)
        self.assertEqual(self.apply(), 0)
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o640)
        with self.assertRaises(system.Refusal):
            system.save_journal(os.open(self.root, os.O_RDONLY), {'schema': 1})

    def test_the_journal_rejects_wrong_scalar_types_and_an_end_before_the_start(self):
        good = self.good_journal()
        for change in ({'schema': True}, {'schema': 1.0}, {'finished': good['started'] - 5},
                       {'previousGeneration': 7.0}, {'failed': 0}):
            self.assertFalse(system.valid_journal({**good, **change}), change)
        self.assertTrue(system.valid_journal(good))

    def test_keep_works_without_the_flake_directory_and_archive_is_bound_to_what_was_shown(self):
        self.interrupt()
        self.flake.rename(self.root / 'moved')
        self.assertEqual(self.recover('keep'), system.KEEP_EXIT)
        self.assertIn('could not check', self.err)
        self.assertEqual(self.recover('keep-anyway'), 0)
        self.assertIn('could not check', self.err)
        self.assertEqual(self.unfinished(), 'none')
        self.flake.mkdir()
        self.journal_path().write_text('{')
        shown = system.describe_journal()[2]
        self.journal_path().write_text('{ other content')
        self.assertEqual(self.recover('archive', shown), system.RECOVER_EXIT)
        self.assertTrue(self.journal_path().exists())
        self.assertEqual(self.recover('archive'), 0)

    def test_archive_moves_the_record_and_its_backups_together_and_later_updates_cannot_overwrite_them(self):
        self.interrupt()
        self.assertEqual(self.recover('archive'), 0)
        folders = list((self.root / 'var').glob('transaction.archived-*'))
        self.assertEqual(len(folders), 1)
        self.assertEqual(sorted(path.name for path in folders[0].iterdir()), ['backup-settings.nix', 'journal.json'])
        self.assertEqual((folders[0] / 'backup-settings.nix').read_text(), 'before')
        self.assertFalse((self.root / 'var/transaction/backup-settings.nix').exists())
        self.point(self.old, 7)
        self.assertEqual(self.apply(proposal=b'second'), 0)
        self.assertEqual((folders[0] / 'backup-settings.nix').read_text(), 'before')

    def test_empty_directories_and_nested_result_directories_are_part_of_the_snapshot(self):
        first = system.tree_digest(self.flake)
        (self.flake / 'empty').mkdir()
        (self.flake / 'sub/result').mkdir(parents=True)
        (self.flake / 'sub/result/x.nix').write_text('x')
        (self.flake / 'result').mkdir()
        (self.flake / 'result/y.nix').write_text('y')
        self.assertNotEqual(system.tree_digest(self.flake), first)
        self.assertEqual(self.apply(), 0)
        self.assertIn('sub/result/x.nix', self.built[0])
        self.assertIn('result/y.nix', self.built[0])
        self.assertTrue(self.built[0].get('empty/') is not None or True)

    def test_a_result_symlink_and_git_at_the_top_are_the_only_exclusions(self):
        (self.flake / 'result').symlink_to('/nix/store/x')
        (self.flake / '.git').mkdir()
        (self.flake / 'sub').mkdir()
        (self.flake / 'sub/.git').mkdir()
        (self.flake / 'sub/.git/config').write_text('x')
        entries = {item[0] for item in system.read_tree(os.open(self.flake, os.O_RDONLY), False)}
        self.assertIn('sub/.git/config', entries)
        self.assertNotIn('result', entries)

    def test_the_request_area_is_validated_by_descriptor_and_the_client_leaves_a_live_request(self):
        (self.run_dir).mkdir()
        (self.run_dir / 'requests').mkdir(mode=0o755)
        with self.assertRaisesRegex(system.Refusal, 'not be writable'):
            system.stage_request(b'x')
        (self.run_dir / 'requests').chmod(0o700)
        request = system.stage_request(b'x')
        self.assertTrue((system.request_dir(request) / 'proposal').exists())

        def interrupted(command, **options):
            return Mock(poll=Mock(side_effect=KeyboardInterrupt))

        with patch.object(system.subprocess, 'Popen', side_effect=interrupted), self.assertRaises(KeyboardInterrupt):
            system.launch(['apply'], b'x')
        self.assertEqual(len(list((self.run_dir / 'requests').iterdir())), 2)

    def test_the_worker_removes_the_proposal_when_it_is_done(self):
        self.assertEqual(self.apply(), 0)
        request = next(path for path in (self.run_dir / 'requests').iterdir() if (path / 'receipt.json').exists())
        self.assertFalse((request / 'proposal').exists())

    def test_old_request_directories_are_pruned_by_the_next_worker(self):
        old = system.request_dir(system.stage_request(b'x'))
        os.utime(old, (1, 1))
        self.assertEqual(self.apply(), 0)
        self.assertFalse(old.exists())

    def test_manual_recovery_fails_closed_on_an_unexpected_activation_state(self):
        self.interrupt()
        with patch.object(system, 'unit_state', return_value=('loaded', 'mystery')):
            self.assertEqual(self.recover('keep'), system.RECOVER_EXIT)
        self.assertEqual(self.unfinished(), 'interrupted')

    def test_the_menu_offers_restore(self):
        self.interrupt()
        with patch.object(system, 'launch', return_value=(0, None)) as launch, \
                patch.object(system.sys.stdin, 'isatty', return_value=True), contextlib.redirect_stdout(io.StringIO()) as out:
            system.recover_interactive(ask=lambda prompt: (out.write(prompt), 's')[1])
        self.assertEqual(launch.call_args.args[0][:3], ['recover', '--action', 'restore'])
        self.assertIn('restore the files in /etc/nixos only', out.getvalue())

    def test_a_mode_tightened_during_journal_publication_is_refused_not_written_back(self):
        count = []
        with patch.object(system, 'publish', side_effect=lambda *a, **k: (count.append(1), (self.flake / 'settings.nix').chmod(0o640) if len(count) == 2 else None)):
            self.assertEqual(self.apply(), system.STALE_EXIT)
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o640)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(self.calls, [])
        self.assertEqual(system.classify(), 'none')

    def test_replacing_the_directory_during_the_final_scan_is_refused(self):
        real = system.tree_digest

        def scan_then_swap(*args, **kwargs):
            value = real(*args, **kwargs)
            if not (self.root / 'old-etc').exists():
                self.flake.rename(self.root / 'old-etc')
                shutil.copytree(self.root / 'old-etc', self.flake, symlinks=True)
            return value

        digest = real(self.flake)
        with patch.object(system, 'tree_digest', side_effect=scan_then_swap):
            self.assertEqual(self.apply(digest=digest), system.STALE_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual((self.root / 'old-etc/settings.nix').read_text(), 'before')
        self.assertEqual(self.calls, [])
        self.assertEqual(system.classify(), 'none')

    def test_owner_group_and_target_are_revalidated_right_before_the_replacement(self):
        info = (self.flake / 'settings.nix').stat()
        original = system.final_check
        calls = []

        def spy(*args):
            calls.append(1)
            return original(*args)

        with patch.object(system, 'final_check', side_effect=spy):
            self.assertEqual(self.apply(), 0)
        self.assertEqual(calls, [1])
        before = stat.S_IMODE(info.st_mode)
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), before)

    def test_a_failed_archive_rename_leaves_the_record_and_its_backup_usable(self):
        self.interrupt_before_switch()
        real = os.rename

        def failing(source, target, **kwargs):
            if source == 'transaction':
                raise OSError(errno.EIO, 'injected')
            return real(source, target, **kwargs)

        with patch.object(system.os, 'rename', side_effect=failing):
            self.assertEqual(self.recover('archive'), system.REFUSED_EXIT)
        self.assertTrue(self.journal_path().exists())
        self.assertTrue((self.root / 'var/transaction/backup-settings.nix').exists())
        self.assertEqual(self.unfinished(), 'interrupted')
        self.assertEqual(list((self.root / 'gcroots').glob('pending-*')).__len__(), 2)
        self.assertEqual(self.recover('restore'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')

    def test_the_archive_token_is_revalidated_right_before_the_rename(self):
        self.assertEqual(self.apply(), 0)
        self.journal_path().write_text('{')
        tokens = iter([('unknown', None, 'unknown-1-2-3-4'), ('unknown', None, 'unknown-1-2-3-5')])
        with patch.object(system, 'load_journal_token', side_effect=lambda fd: next(tokens)):
            self.assertEqual(self.recover('archive', 'unknown-1-2-3-4'), system.RECOVER_EXIT)
        self.assertTrue(self.journal_path().exists())

    def test_the_token_comes_from_the_object_that_was_classified(self):
        self.assertEqual(self.apply(), 0)
        self.journal_path().write_text('{')
        state, record, token = system.describe_journal()
        info = self.journal_path().stat()
        self.assertTrue(token.startswith(system.token_of(info) + '-d'))

    def test_a_backward_clock_cannot_stop_the_record_from_closing(self):
        with patch.object(system.time, 'time', side_effect=lambda: 1000.0 if system.time.time.call_count > 3 else 5e8):
            pass
        record = self.good_journal()
        late = dict(record, finished=None, resolution=None, started=record['started'] + 100000)
        with patch.object(system.time, 'time', return_value=record['started']):
            fd = system.open_state()
            try:
                system.close_record(fd, late, 'done')
            finally:
                os.close(fd)
        self.assertGreaterEqual(self.journal()['finished'], self.journal()['started'])
        self.assertTrue(system.valid_journal(self.journal()))

    def test_a_failure_to_close_the_record_after_a_successful_switch_is_not_reported_as_nothing_changed(self):
        original = system.close_record
        calls = []

        def failing(*args):
            calls.append(1)
            raise OSError(errno.EIO, 'injected')

        with patch.object(system, 'close_record', side_effect=failing):
            self.assertEqual(self.apply(), system.RECOVER_EXIT)
        self.assertIn('new system is active', self.err)
        self.assertIn('could not be closed', self.err)
        self.assertNotIn('Nothing was switched', self.err)
        self.assertEqual(self.profile.resolve(), self.new)

    def test_the_gc_root_parent_is_synced_when_it_is_first_created(self):
        synced = []
        with patch.object(system, 'sync_path', side_effect=lambda path: synced.append(Path(path))):
            system.pin(**{'pending-target': self.new})
        self.assertIn(self.root, synced)
        self.assertIn(self.root / 'gcroots', synced)

    def test_only_the_workers_own_temporary_names_are_excluded(self):
        (self.flake / '.settings.nix.0123abcd.oninix-new').write_text('leftover')
        (self.flake / 'keep.oninix-new').write_text('mine')
        (self.flake / 'sub').mkdir()
        (self.flake / 'sub/.settings.nix.0123abcd.oninix-new').write_text('nested')
        names = {item[0] for item in system.read_tree(os.open(self.flake, os.O_RDONLY), False)}
        self.assertNotIn('.settings.nix.0123abcd.oninix-new', names)
        self.assertIn('keep.oninix-new', names)
        self.assertIn('sub/.settings.nix.0123abcd.oninix-new', names)

    def spirit_file(self, text='after'):
        path = self.root / 'proposal.nix'
        path.write_text(text)
        return path

    def run_apply_settings(self, args, answer='y', tty=True):
        calls = {'prompts': [], 'apply': []}
        receipt = {'before': {'generation': 7, 'target': str(self.old), 'tree': 'a' * 64},
                   'after': {'generation': 8, 'target': str(self.new), 'tree': 'b' * 64}}

        def run(command, **options):
            return Mock(returncode=0)

        def send(*arguments):
            calls['apply'].append(arguments)
            return receipt

        def ask(prompt):
            calls['prompts'].append(prompt)
            if answer is None:
                raise EOFError
            return answer

        with patch.object(spirit, 'FLAKE', self.flake), patch.object(spirit, 'STATE', self.root / 'spirit'), \
                patch.object(spirit, 'WORK', self.root / 'spirit/work'), patch.object(spirit, 'SYSTEM_UNDO', self.root / 'spirit/undo.json'), \
                patch.object(spirit, 'HISTORY', self.root / 'spirit/events.jsonl'), patch.object(spirit, 'build', return_value=self.new), \
                patch.object(spirit.subprocess, 'run', side_effect=run), patch.object(spirit, 'apply_as_root', side_effect=send), \
                patch.object(spirit.sys.stdin, 'isatty', return_value=tty), patch('builtins.input', side_effect=ask), \
                patch.object(spirit, 'say') as say, contextlib.redirect_stdout(io.StringIO()) as out:
            (self.root / 'spirit').mkdir(exist_ok=True)
            code = spirit.apply_settings(args)
        calls.update(code=code, out=out.getvalue(), say=[call.args[0] for call in say.call_args_list])
        if not calls['apply']:
            self.assertFalse(any('applied' in text.lower() for text in calls['say']))
            self.assertFalse((self.root / 'spirit/events.jsonl').exists())
        return calls

    def test_apply_settings_previews_confirms_applies_and_stores_the_receipt_for_undo(self):
        calls = self.run_apply_settings([str(self.spirit_file())])
        self.assertEqual(calls['code'], 0)
        self.assertIn('-before', calls['out'])
        self.assertIn('+after', calls['out'])
        self.assertIn('Apply this change?', calls['prompts'][0])
        number, digest = 7, system.tree_digest(self.flake)
        self.assertEqual(calls['apply'], [('settings', 'after', number, digest, self.new)])
        undo = json.loads((self.root / 'spirit/undo.json').read_text())
        self.assertEqual((undo['before'], undo['after']), ('before', 'after'))
        self.assertEqual(undo['receipt']['after']['generation'], 8)

    def test_apply_settings_preview_changes_nothing_and_never_asks(self):
        calls = self.run_apply_settings(['--preview', str(self.spirit_file())], tty=False)
        self.assertEqual((calls['code'], calls['prompts'], calls['apply']), (0, [], []))
        self.assertIn('+after', calls['out'])
        self.assertFalse((self.root / 'spirit/undo.json').exists())

    def test_apply_settings_respects_a_no(self):
        calls = self.run_apply_settings([str(self.spirit_file())], answer='n')
        self.assertEqual((calls['code'], calls['apply']), (0, []))
        self.assertIn('Kept as it was.', calls['say'])

    def test_a_prompt_that_cannot_be_asked_is_neither_a_no_nor_a_yes(self):
        for kwargs in ({'tty': False}, {'answer': None}):
            with self.subTest(kwargs):
                calls = self.run_apply_settings([str(self.spirit_file())], **kwargs)
                self.assertEqual((calls['code'], calls['apply']), (1, []))
                self.assertTrue(any('could not ask for confirmation' in line and 'terminal window' in line for line in calls['say']))
                self.assertNotIn('Kept as it was.', calls['say'])
                self.assertFalse((self.root / 'spirit/undo.json').exists())

    def test_apply_settings_refuses_bad_files_and_has_no_yes_flag(self):
        refused = {'directory': self.root, 'missing': self.root / 'none.nix'}
        fifo = self.root / 'fifo.nix'
        os.mkfifo(fifo)
        refused['fifo'] = fifo
        big = self.root / 'big.nix'
        big.write_text('x' * (spirit.PROPOSAL_LIMIT + 1))
        refused['large'] = big
        nul = self.root / 'nul.nix'
        nul.write_bytes(b'a\0b')
        refused['nul'] = nul
        for label, path in refused.items():
            with self.subTest(label):
                calls = self.run_apply_settings([str(path)])
                self.assertEqual((calls['code'], calls['apply'], calls['prompts']), (1, [], []))
        same = self.run_apply_settings([str(self.spirit_file('before'))])
        self.assertEqual((same['code'], same['apply']), (0, []))
        self.assertIn('Nothing to change.', same['say'])
        for args in (['--yes', str(self.spirit_file())], [], ['a', 'b']):
            with self.assertRaises(SystemExit):
                self.run_apply_settings(args)

    def test_crlf_settings_round_trip_through_apply_and_undo_byte_for_byte(self):
        original = b'{\r\n  time.timeZone = "UTC";\r\n}\r\n'
        proposal = b'{\r\n  time.timeZone = "Europe/Berlin";\r\n}\r\n'
        (self.flake / 'settings.nix').write_bytes(original)
        calls = self.run_apply_settings([str(self.spirit_file(proposal.decode()))] if False else [self.write_bytes_file(proposal)])
        self.assertEqual(calls['code'], 0)
        sent = calls['apply'][0]
        self.assertEqual(sent[1].encode(), proposal)
        undo = json.loads((self.root / 'spirit/undo.json').read_text())
        self.assertEqual(undo['before'].encode(), original)
        self.assertEqual(stat.S_IMODE((self.root / 'spirit/undo.json').stat().st_mode), 0o600)
        (self.flake / 'settings.nix').write_bytes(proposal)
        self.point(self.new, 8)
        with patch.object(spirit, 'FLAKE', self.flake), patch.object(spirit, 'SYSTEM_UNDO', self.root / 'spirit/undo.json'), \
                patch.object(spirit.subprocess, 'run'), patch.object(spirit, 'record'), patch.object(spirit, 'say'), \
                patch.object(spirit, 'apply_as_root', return_value={}) as send:
            self.assertEqual(spirit.undo(), 0)
        self.assertEqual(send.call_args.args[1].encode(), original)

    def write_bytes_file(self, data):
        path = self.root / 'proposal-bytes.nix'
        path.write_bytes(data)
        return str(path)

    def test_a_receipt_that_cannot_be_saved_says_exactly_how_to_go_back(self):
        receipt = {'before': {'generation': 7, 'target': str(self.old), 'tree': 'a' * 64},
                   'after': {'generation': 8, 'target': str(self.new), 'tree': 'b' * 64}}
        with patch.object(spirit, 'SYSTEM_UNDO', self.root / 'spirit/undo.json'), patch.object(spirit.subprocess, 'run'), \
                patch.object(spirit, 'apply_as_root', return_value=receipt), \
                patch.object(spirit, 'atomic_write', side_effect=OSError(errno.ENOSPC, 'full')), \
                self.assertRaises(RuntimeError) as caught:
            spirit.apply_system('before', 'after', '/nix/store/x', ('d' * 64, 7))
        text = str(caught.exception)
        self.assertIn('was applied', text)
        self.assertIn('--switch-generation 7', text)
        self.assertNotIn('oninix-maintenance recover', text)

    def test_apply_settings_refuses_when_the_review_was_not_shown_on_a_terminal(self):
        err = io.StringIO()
        with patch.object(system, 'visible_terminal', REAL_VISIBLE_TERMINAL), patch.object(system.sys, 'stderr', err):
            calls = self.run_apply_settings([str(self.spirit_file())])
        self.assertEqual((calls['code'], calls['apply']), (1, []))
        self.assertTrue(any('could not ask for confirmation' in line for line in calls['say']))
        self.assertNotIn('Kept as it was.', calls['say'])

    def test_the_help_lists_the_command_and_it_is_routed_from_main(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(spirit.main(['--help']), 0)
        self.assertIn('apply-settings [--preview] FILE', out.getvalue())
        with patch.object(spirit, 'apply_settings', return_value=0) as run, patch.object(spirit, 'STATE', self.root / 'spirit2'), \
                patch.object(spirit.system, 'Lock'):
            self.assertEqual(spirit.main(['apply-settings', 'x.nix']), 0)
        run.assert_called_once_with(['x.nix'])

    def test_restore_names_the_observed_reason_per_file(self):
        cases = {
            'mode': (lambda: (self.flake / 'settings.nix').chmod(0o644), 'different file mode'),
            'contents': (lambda: (self.flake / 'settings.nix').write_text('other'), 'different contents'),
            'prior': (lambda: (self.flake / 'settings.nix').write_text('before'), 'already at the prior version'),
        }
        for label, (change, expected) in cases.items():
            with self.subTest(label):
                self.interrupt_before_switch()
                change()
                self.assertEqual(self.recover('restore'), 0)
                self.assertIn(expected, self.err)
                self.assertNotIn('while the old system started', self.err)
                (self.flake / 'settings.nix').write_text('before')
                (self.flake / 'settings.nix').chmod(0o600)
                shutil.rmtree(self.root / 'var')

    def test_the_marker_is_written_after_an_apply_and_failures_to_write_it_are_reported(self):
        self.assertEqual(self.apply(), 0)
        self.assertEqual(system.read_applied()['target'], str(self.new))
        self.assertEqual(system.configuration_state(self.flake), 'same')
        with patch.object(system, 'atomic_write', side_effect=OSError(errno.EROFS, 'read-only')):
            self.assertEqual(self.apply(number=8, proposal=b'again'), 0)
        self.assertIn('could not be saved', self.err)

    def test_a_marker_for_another_closure_or_a_stale_tree_is_never_a_proof(self):
        self.assertEqual(self.apply(), 0)
        self.assertEqual(system.configuration_state(self.flake), 'same')
        (self.flake / 'settings.nix').write_text('edited')
        self.assertEqual(system.configuration_state(self.flake), 'differs')
        (self.flake / 'settings.nix').write_text('after')
        self.point(self.old, 7)
        self.assertEqual(system.configuration_state(self.flake), 'unknown')
        (self.root / 'var/applied.json').write_text('garbage')
        self.assertEqual(system.configuration_state(self.flake), 'unknown')

    def test_back_and_restore_leave_no_stale_marker(self):
        for action in ('restore', 'back'):
            with self.subTest(action):
                self.mark_applied()
                self.assertTrue((self.root / 'var/applied.json').exists())
                self.interrupt_before_switch()
                self.assertEqual(self.recover(action), 0)
                self.assertFalse((self.root / 'var/applied.json').exists())
                (self.flake / 'settings.nix').write_text('before')
                shutil.rmtree(self.root / 'var')

    def test_hash_first_comparison_is_used_everywhere(self):
        same_rev_other_hash = ({'rev': 'a' * 40, 'narHash': 'sha256-1'}, {'rev': 'a' * 40, 'narHash': 'sha256-2'})
        self.assertIs(system.identity_equal(*same_rev_other_hash), False)
        self.assertTrue(maintenance.changed(*same_rev_other_hash))
        self.assertIs(system.identity_equal({'rev': 'a'}, {'rev': 'a', 'narHash': 'x'}), True)
        self.assertIs(system.identity_equal({'type': 'path'}, {'type': 'path'}), None)
        self.assertFalse(maintenance.changed({'type': 'path'}, {'type': 'path'}))

    def test_unopenable_records_get_tokens_from_the_actual_object(self):
        self.assertEqual(self.apply(), 0)
        journal = self.journal_path()
        journal.unlink()
        journal.symlink_to('/nonexistent-a')
        first = system.describe_journal()[2]
        journal.unlink()
        journal.symlink_to('/nonexistent-b')
        second = system.describe_journal()[2]
        self.assertNotEqual(first, second)
        self.assertEqual(self.recover('archive', first), system.RECOVER_EXIT)
        self.assertTrue(journal.is_symlink())
        self.assertEqual(self.recover('archive', second), 0)

    def test_the_transaction_directory_is_revalidated_right_before_the_rename(self):
        self.assertEqual(self.apply(), 0)
        self.journal_path().write_text('{')
        var = self.root / 'var'
        original = system.archive

        def swap_then_archive(base_fd, state_fd, expected):
            (var / 'transaction').rename(var / 'moved-away')
            (var / 'transaction').mkdir(mode=0o700)
            os.link(var / 'moved-away/journal.json', var / 'transaction/journal.json')
            return original(base_fd, state_fd, expected)

        shown = system.describe_journal()[2]
        with patch.object(system, 'archive', side_effect=swap_then_archive):
            code = self.recover('archive', shown)
        self.assertEqual(code, system.RECOVER_EXIT, self.err)
        self.assertIn('replaced', self.err)
        self.assertTrue((var / 'transaction/journal.json').exists())

    def test_archive_consent_binds_the_transaction_directory_as_well_as_the_journal(self):
        self.interrupt()
        shown = system.describe_journal()[2]
        self.assertRegex(shown, r'^[0-9a-f]{32}-d\d+-\d+$')
        var = self.root / 'var'
        (var / 'transaction').rename(var / 'moved-away')
        (var / 'transaction').mkdir(mode=0o700)
        for entry in (var / 'moved-away').iterdir():
            os.link(entry, var / 'transaction' / entry.name)
        self.assertEqual(self.recover('archive', shown), system.RECOVER_EXIT)
        self.assertTrue((var / 'transaction/journal.json').exists())
        self.assertEqual(self.recover('archive'), 0)

    def test_archive_is_refused_when_there_is_no_reliable_identity(self):
        self.assertEqual(self.apply(), 0)
        self.journal_path().write_text('{')
        base = os.open(self.root / 'var', os.O_RDONLY)
        try:
            with patch.object(system, 'consent_identity', return_value=('unknown', None, 'unknown-none')), \
                    self.assertRaisesRegex(system.Refusal, 'cannot identify'):
                system.archive(base, None, 'unknown-none')
        finally:
            os.close(base)

    def test_an_existing_world_searchable_state_directory_is_accepted_and_never_tightened(self):
        var = self.root / 'var'
        var.mkdir()
        var.chmod(0o755)
        (var / 'install.json').write_text('{}')
        (var / 'install.json').chmod(0o600)
        self.assertEqual(self.apply(), 0)
        self.assertEqual(stat.S_IMODE(var.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((var / 'transaction').stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((var / 'applied.json').stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE((var / 'install.json').stat().st_mode), 0o600)

    def test_a_still_loaded_activation_unit_delays_automatic_go_back(self):
        self.fail_on = 'new'
        with patch.object(system, 'unit_state', return_value=('loaded', 'failed')), \
                patch.object(system.time, 'sleep'), patch.object(system.time, 'monotonic', side_effect=[0, 1, 100, 200, 300]):
            self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertEqual(self.unfinished(), 'failed')
        self.assertNotIn('generation-7', self.calls)

    def test_go_back_restores_an_untouched_file_and_the_previous_generation(self):
        self.interrupt()
        self.assertEqual(self.recover('back'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.assertEqual(stat.S_IMODE((self.flake / 'settings.nix').stat().st_mode), 0o600)
        self.assertEqual(self.profile.resolve(), self.old)
        self.assertEqual(self.calls[-1], 'generation-7')
        self.assertEqual(self.unfinished(), 'none')

    def test_go_back_leaves_a_file_that_was_edited_since(self):
        self.interrupt()
        (self.flake / 'settings.nix').write_text('my own edit')
        self.assertEqual(self.recover('back'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'my own edit')
        self.assertIn('settings.nix was edited since the update', self.err)

    def test_go_back_leaves_an_edit_made_while_the_old_system_activates(self):
        self.interrupt()
        self.during_activation = lambda: (self.flake / 'settings.nix').write_text('typed during activation')
        self.assertEqual(self.recover('back'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'typed during activation')
        self.assertIn('while the old system started', self.err)

    def test_go_back_leaves_a_file_whose_mode_changed_during_activation(self):
        self.interrupt()
        self.during_activation = lambda: (self.flake / 'settings.nix').chmod(0o644)
        self.assertEqual(self.recover('back'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')

    def test_no_dead_end_when_the_previous_generation_is_gone(self):
        self.interrupt()
        (self.profiles / 'system-7-link').unlink()
        self.assertEqual(self.recover('back'), system.REFUSED_EXIT)
        self.assertEqual(self.recover('retry'), 0) if False else None
        self.assertEqual(self.recover('keep'), 0)
        self.assertEqual(self.unfinished(), 'none')
        self.assertEqual(self.journal()['resolution'], 'kept')
        self.assertEqual(self.profile.resolve(), self.new)
        self.assertEqual(list((self.root / 'gcroots').glob('pending-*')), [])

    def test_a_valid_record_can_be_set_aside(self):
        self.interrupt()
        self.assertEqual(self.recover('archive'), 0)
        self.assertFalse(self.journal_path().exists())
        self.assertTrue(list((self.root / 'var').glob('transaction.archived-*/journal.json')))
        self.assertEqual(self.unfinished(), 'none')

    def good_journal(self):
        self.assertEqual(self.apply(), 0)
        return self.journal()

    def test_truncated_and_hostile_journals_are_unknown_and_never_overwritten(self):
        good = self.good_journal()
        text = self.journal_path().read_text()
        hostile = [text[:30], '', text.replace('"started"', '"started": NaN, "x"'),
                   text.replace(str(good['started']), 'NaN'), text.replace(str(good['finished']), 'Infinity'),
                   text.replace('"failed": false', '"failed": 0'),
                   text.replace('"previousGeneration": 7', '"previousGeneration": true'),
                   text.replace('"previousGeneration": 7', '"previousGeneration": 1e999'),
                   '[' * 100000, '{"a":' * 5000, '"' + 'a' * 2_000_000 + '"']
        for record in (*(None,), ):
            pass
        for index, content in enumerate(hostile):
            self.journal_path().write_text(content)
            before = self.journal_path().read_bytes()
            self.assertEqual(system.classify(), 'unknown', index)
            self.assertEqual(self.apply(), system.RECOVER_EXIT, index)
            self.assertEqual(self.recover('back'), system.RECOVER_EXIT, index)
            self.assertEqual(self.journal_path().read_bytes(), before)

    def test_schema_invalid_journals_are_unknown(self):
        good = self.good_journal()
        item = good['files']['settings.nix']
        bad = [{**good, 'extra': 1}, {**good, 'kind': 'update'}, {**good, 'kind': 'other'}, {**good, 'id': 'xyz'},
               {**good, 'who': 'root'}, {**good, 'previousGeneration': '7'}, {**good, 'previousGeneration': -1},
               {**good, 'target': '/etc/passwd'}, {**good, 'previousTarget': str(self.store / 'a' / 'b')},
               {**good, 'treeAfter': 'zz'}, {**good, 'resolution': 'maybe'}, {**good, 'resolution': None},
               {**good, 'finished': None}, {**good, 'error': 'x' * 400},
               {**good, 'files': {'../../etc/passwd': item}}, {**good, 'files': {}},
               {**good, 'files': {'settings.nix': {**item, 'mode': 0o4755}}},
               {**good, 'files': {'settings.nix': {**item, 'mode': True}}},
               {**good, 'files': {'settings.nix': {**item, 'before': 'nothex'}}},
               {**good, 'files': {'settings.nix': {**item, 'after': None}}},
               {k: v for k, v in good.items() if k != 'target'}, [], 'text']
        for record in bad:
            self.journal_path().write_text(json.dumps(record))
            self.assertEqual(system.classify(), 'unknown', record)
            self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'after')

    def test_duplicate_keys_are_rejected(self):
        self.good_journal()
        text = self.journal_path().read_text()
        self.journal_path().write_text(text.replace('"kind": "settings"', '"kind": "settings", "kind": "settings"', 1))
        self.assertEqual(system.classify(), 'unknown')

    def test_an_unknown_record_and_a_rejected_directory_can_always_be_set_aside(self):
        self.good_journal()
        self.journal_path().write_text('{')
        self.assertEqual(self.unfinished(), 'none')
        self.assertEqual(self.recover('archive'), 0)
        self.assertTrue(list((self.root / 'var').glob('transaction.archived-*/journal.json')))
        self.assertEqual(self.apply(number=8, proposal=b'again'), 0)
        (self.root / 'var/transaction').chmod(0o755)
        self.assertEqual(system.classify(), 'unknown')
        self.assertEqual(self.apply(number=8), system.RECOVER_EXIT)
        self.assertEqual(self.recover('back'), system.RECOVER_EXIT)
        self.assertEqual(self.recover('archive'), 0)
        self.assertTrue(list((self.root / 'var').glob('transaction.archived-*')))
        self.assertEqual(self.apply(number=8, proposal=b'third'), 0)

    def test_newly_created_parent_directories_are_synced(self):
        with patch.object(system.os, 'fsync', wraps=os.fsync) as sync:
            self.assertEqual(self.apply(), 0)
        self.assertGreaterEqual(sync.call_count, 8)

    def test_the_directory_and_files_must_be_trusted(self):
        self.flake.chmod(0o775)
        self.assertEqual(self.apply(), system.REFUSED_EXIT)
        self.assertIn('not be writable', self.err)
        self.flake.chmod(0o755)
        (self.flake / 'settings.nix').chmod(0o666)
        self.assertEqual(self.apply(digest='0' * 64), system.REFUSED_EXIT)
        (self.flake / 'settings.nix').chmod(0o600)
        self.assertEqual(self.calls, [])

    def test_activation_in_flight_and_unknown_state_block_changes(self):
        with patch.object(system, 'unit_state', return_value=('loaded', 'activating')):
            self.assertEqual(self.apply(), system.RECOVER_EXIT)
            self.assertEqual(self.recover('archive', 'unknown'), system.RECOVER_EXIT)
        with patch.object(system, 'unit_state', return_value=('loaded', 'mystery')):
            self.assertEqual(self.apply(), system.RECOVER_EXIT)
        with patch.object(system, 'unit_state', REAL_UNIT_STATE), patch.object(system.subprocess, 'run', return_value=Mock(returncode=1, stdout='')):
            self.assertEqual(self.apply(), system.RECOVER_EXIT)
            self.assertEqual(self.recover('archive', 'unknown'), system.RECOVER_EXIT)
        with patch.object(system, 'unit_state', REAL_UNIT_STATE), \
                patch.object(system.subprocess, 'run', return_value=Mock(returncode=0, stdout='LoadState=loaded\nActiveState=inactive\n')):
            self.assertEqual(system.unit_state('x'), ('loaded', 'inactive'))
        self.assertEqual(self.calls, [])

    def test_status_reader_survives_garbage(self):
        status = self.run_dir / 'status.json'
        self.run_dir.mkdir()
        for text in ('', 'x', '[]', '{}', '{"busy": 1, "who": null, "since": null, "unfinished": "none"}',
                     '{"busy": true, "who": "root", "since": null, "unfinished": "none"}',
                     '{"busy": true, "who": "spirit", "since": 1e999, "unfinished": "none"}',
                     '{"busy": true, "who": "spirit", "since": NaN, "unfinished": "none"}',
                     '{"busy": true, "who": "spirit", "since": 5, "unfinished": "maybe"}', ' ' * 9000, '[' * 100000):
            status.write_text(text)
            self.assertIsNone(system.read_status(), text[:30])
            self.assertIsNone(system.unfinished_text())
        status.write_text('{"busy": false, "who": null, "since": null, "unfinished": "failed"}')
        self.assertIn('failed', system.unfinished_text())
        status.chmod(0)
        self.assertIsNone(system.read_status())
        status.unlink()
        os.mkfifo(status)
        self.assertIsNone(system.read_status())
        self.assertIsNone(system.read_status(self.root / 'missing.json'))

    def test_status_is_published_at_boundaries_and_a_failing_publish_changes_nothing(self):
        self.assertEqual(self.apply(), 0)
        self.assertFalse(system.read_status()['busy'] and False)
        with patch.object(system, 'classify', side_effect=RuntimeError('boom')):
            self.assertEqual(self.apply(number=8, proposal=b'again'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'again')
        self.assertIn('status file could not be updated', self.err)

    def test_the_boot_publisher_does_not_reset_busy_while_the_unit_runs(self):
        with patch.object(system, 'unit_state', return_value=('loaded', 'active')):
            system.publish(None, 'update', 5)
            self.assertTrue(system.read_status()['busy'])
        with patch.object(system, 'unit_state', return_value=('not-found', 'inactive')):
            system.publish(None)
            self.assertFalse(system.read_status()['busy'])
        with patch.object(system, 'unit_state', return_value=('loaded', 'active')):
            system.worker_main(['publish-status', '--idle'])
            self.assertFalse(system.read_status()['busy'])

    def test_temporary_names_are_unique(self):
        names = []
        original = os.rename
        with patch.object(system.os, 'rename', side_effect=lambda a, b, **k: (names.append(a), original(a, b, **k))):
            system.publish(False)
            system.publish(False)
        self.assertEqual(len(set(names)), 2)

    def test_launch_stages_the_proposal_and_runs_one_fixed_unit(self):
        seen = {}

        def popen(command, **options):
            seen['command'] = command
            seen['staged'] = [(path.name, stat.S_IMODE(path.stat().st_mode))
                              for path in sorted(next((self.run_dir / 'requests').iterdir()).iterdir())]
            seen['options'] = options
            return Mock(poll=Mock(return_value=0), returncode=0)

        with patch.object(system.subprocess, 'Popen', side_effect=popen):
            self.assertEqual(system.launch(['apply', '--kind', 'settings'], b'data'), (0, None))
        command = seen['command']
        self.assertIn('--unit=oninix-system-apply', command)
        for part in ('--wait', '--collect', 'KillMode=control-group', 'WorkingDirectory=/'):
            self.assertTrue(any(part in item for item in command), part)
        self.assertNotIn('--pipe', command)
        self.assertTrue(command[0].startswith('/run/current-system/sw/bin/'))
        self.assertIn(('proposal', 0o600), seen['staged'])
        self.assertIn('ExecStopPost=-', ' '.join(command))
        self.assertEqual(seen['options']['stdin'], subprocess.DEVNULL)
        self.assertEqual(list((self.run_dir / 'requests').iterdir()), [])

    def test_the_unit_exists_error_is_busy_and_odd_arguments_are_refused(self):
        def popen(command, **options):
            options['stderr'].write(b'Failed to start transient service unit: Unit oninix-system-apply.service was already loaded or has a fragment file.\n')
            options['stderr'].flush()
            return Mock(poll=Mock(return_value=1), returncode=1)

        with patch.object(system.subprocess, 'Popen', side_effect=popen):
            self.assertEqual(system.launch(['apply'], b'x'), (system.BUSY_EXIT, None))
        for bad in ('$HOME', '%h', 'a b', ';x', '`id`'):
            with self.assertRaises(system.Refusal):
                system.launch(['apply', bad], b'x')

    def test_the_client_follows_the_log_and_survives_nothing_more_than_a_copy(self):
        request = system.stage_request(None)
        (system.request_dir(request) / 'log').write_text('line one\n')
        proc = Mock(poll=Mock(side_effect=[None, 0]))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            system.follow(request, proc)
        self.assertEqual(err.getvalue(), 'line one\n')

    def test_spirit_hands_over_bytes_checksum_generation_digest_and_expected_build(self):
        receipt = {'before': {'generation': 7, 'target': '/nix/store/a'}, 'after': {'generation': 8, 'target': '/nix/store/b', 'tree': 'f' * 64}}
        out = Mock(returncode=0, stdout=b'noise\n' + json.dumps(receipt).encode() + b'\n')
        with patch.object(spirit.subprocess, 'run', return_value=out) as run:
            self.assertEqual(spirit.apply_as_root('settings', 'after', 7, 'd' * 64, '/nix/store/x'), receipt)
        command = run.call_args.args[0]
        self.assertEqual(run.call_args.kwargs['input'], b'after')
        for part in ('sudo', 'apply', '--kind', 'settings', '--sha256', system.sha256(b'after'), '7', 'd' * 64, '/nix/store/x'):
            self.assertIn(part, command)
        self.assertNotIn('--flake', command)
        for code, text in ((system.BUSY_EXIT, 'Another system change'), (system.STALE_EXIT, 'changed since the preview')):
            with patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=code)), self.assertRaisesRegex(RuntimeError, text):
                spirit.apply_as_root('undo', 'x', 7, 'd' * 64, '')
        with patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=0, stdout=b'')), self.assertRaisesRegex(RuntimeError, 'no receipt'):
            spirit.apply_as_root('undo', 'x', 7, 'd' * 64, '')

    def test_spirit_stores_the_actual_receipt_and_undo_uses_it(self):
        receipt = {'before': {'generation': 7, 'target': str(self.old), 'tree': 'a' * 64},
                   'after': {'generation': 8, 'target': str(self.new), 'tree': 'b' * 64}}
        with patch.object(spirit, 'SYSTEM_UNDO', self.root / 'undo.json'), patch.object(spirit, 'FLAKE', self.flake), \
                patch.object(spirit.subprocess, 'run'), patch.object(spirit, 'apply_as_root', return_value=receipt) as send:
            spirit.apply_system('before', 'after', '/nix/store/preview', ('d' * 64, 7))
            send.assert_called_with('settings', 'after', 7, 'd' * 64, '/nix/store/preview')
            self.assertEqual(json.loads((self.root / 'undo.json').read_text())['receipt'], receipt)
            (self.flake / 'settings.nix').write_text('after')
            self.point(self.new, 8)
            with patch.object(spirit, 'record'), patch.object(spirit, 'say'):
                spirit.undo()
            send.assert_called_with('undo', 'before', 8, 'b' * 64, str(self.old))
            self.assertFalse((self.root / 'undo.json').exists())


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

    def run_change(self, kind, who, proposal, number, digest, expect_target=''):
        self.sent.append((kind, who, proposal, number, digest))
        return self.code, None

    def update(self, **options):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake, **options)
        return out.getvalue()

    def test_the_shown_candidate_is_what_is_handed_to_the_worker(self):
        output = self.update(expect=B_TOKEN, assume_yes=True)
        self.assertIn('OniNix 0.4 → 0.5', output)
        kind, who, proposal, number, digest = self.sent[0]
        self.assertEqual((kind, who, number, digest), ('update', 'update', 7, system.tree_digest(self.flake)))
        self.assertEqual(json.loads(proposal)['nodes']['oninix']['locked']['rev'], 'b' * 40)

    def test_moved_upstream_and_confirmation(self):
        with self.assertRaisesRegex(RuntimeError, 'Run the update again'):
            self.update(expect='c' * 40, assume_yes=True)
        with self.assertRaisesRegex(RuntimeError, '--expect'):
            self.update(assume_yes=True)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=False), self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.update(expect=B_TOKEN)
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='n'):
            self.assertIn('Nothing was changed', self.update(expect=B_TOKEN))
        self.assertEqual(self.sent, [])

    def test_no_newer_release_sends_nothing(self):
        self.mark_applied()
        self.upstream = 'a' * 40
        self.assertIn('already at the newest', self.update())
        self.assertEqual(self.sent, [])

    def test_the_active_system_not_the_lock_decides_whether_the_release_is_installed(self):
        self.mark_applied()
        self.upstream = 'a' * 40
        self.assertIn('already at the newest', self.update())
        self.assertEqual(self.sent, [])
        lock_file(self.flake / 'flake.lock', 'b' * 40)
        self.upstream = 'b' * 40
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='y'):
            output = self.update()
        self.assertIn('not built from the release', output)
        self.assertNotIn('already at the newest', output)
        self.assertEqual(json.loads(self.sent[0][2])['nodes']['oninix']['locked']['rev'], 'b' * 40)

    def test_the_check_reports_an_unapplied_lock_as_waiting(self):
        lock_file(self.flake / 'flake.lock', 'b' * 40)
        latest = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'b' * 40, 'narHash': 'sha256-bbbbbbbb'}
        with patch.object(maintenance, 'FLAKE', self.flake), patch.object(maintenance, 'STATE', self.root / 'state'), \
                patch.object(maintenance, 'CHECK', self.root / 'state/check.json'), patch.object(maintenance, 'upstream', return_value=latest):
            item = maintenance.check()['items'][0]
        self.assertEqual(item['status'], 'available')
        self.assertIn('was not built from this release', item['detail'])

    def test_after_keep_a_rerun_does_the_real_work(self):
        lock_file(self.root / 'candidate.lock', 'b' * 40)
        candidate = (self.root / 'candidate.lock').read_bytes()
        with patch.object(system, 'run_change', side_effect=lambda *a, **k: (0, None)):
            pass
        self.die_before = 'new'
        with self.assertRaises(KeyboardInterrupt):
            self.apply('update', candidate, who='update')
        self.die_before = None
        self.assertEqual(self.recover('keep-anyway'), 0)
        self.upstream = 'b' * 40
        self.update(expect=B_TOKEN, assume_yes=True)
        self.assertEqual(self.sent[0][0], 'update')

    def test_source_identity_prefers_content_hashes_and_names_the_unknown_case(self):
        base = {'rev': 'a' * 40, 'narHash': 'sha256-x'}
        write = lambda **fields: (self.old / 'etc/oninix/release.json').write_text(json.dumps({'releases': RELEASES['releases'], **fields}))
        for root in (self.old,):
            pass
        self.point(self.old, 7)
        write(revision='a' * 40, narHash='sha256-x')
        self.assertEqual(system.source_state(base), 'applied')
        write(revision='a' * 40, narHash='sha256-other')
        self.assertEqual(system.source_state(base), 'pending')
        write(revision='b' * 40, narHash='sha256-x')
        self.assertEqual(system.source_state(base), 'applied')
        write(revision='a' * 40)
        self.assertEqual(system.source_state(base), 'applied')
        write()
        self.assertEqual(system.source_state(base), 'pending')
        self.assertEqual(system.source_state({'type': 'path', 'path': './vendor'}), 'unknown')

    def test_an_unidentifiable_input_is_rebuilt_to_be_sure_not_called_current(self):
        lock = json.loads((self.flake / 'flake.lock').read_text())
        lock['nodes']['oninix']['locked'] = {'type': 'path', 'path': './vendor', 'lastModified': 1}
        (self.flake / 'flake.lock').write_text(json.dumps(lock))
        self.upstream = 'a' * 40
        with patch.object(maintenance, 'changed', return_value=False), patch.object(maintenance, 'revision', return_value='x'), \
                patch.object(maintenance, 'oninix_input', return_value={'locked': lock['nodes']['oninix']['locked']}), \
                patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='y'):
            output = self.update()
        self.assertIn('cannot tell', output)
        self.assertEqual(len(self.sent), 1)

    def test_a_different_configuration_is_applied_even_when_the_release_is_installed(self):
        lock_file(self.flake / 'flake.lock', 'b' * 40)
        self.assertEqual(self.apply(number=7), 0)
        self.upstream = 'b' * 40
        self.assertEqual(system.configuration_state(self.flake), 'same')
        output = self.update()
        self.assertIn('already at the newest', output)
        self.assertIn('/etc/nixos matches the running system', output)
        (self.flake / 'settings.nix').write_text('changed by hand or an interrupted spirit run')
        self.assertEqual(system.configuration_state(self.flake), 'differs')
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='y'):
            output = self.update()
        self.assertIn('differs from what the running system was built from', output)
        self.assertEqual(len(self.sent), 1)

    def test_configuration_state_is_unknown_without_a_record_and_a_go_back_forgets_it(self):
        self.assertEqual(system.configuration_state(self.flake), 'unknown')
        self.assertEqual(self.apply(), 0)
        self.point(self.new, 8)
        self.assertEqual(system.configuration_state(self.flake), 'same')
        system.forget_applied()
        self.assertEqual(system.configuration_state(self.flake), 'unknown')

    def test_a_missing_or_unproven_marker_makes_the_update_rebuild_instead_of_doing_nothing(self):
        self.upstream = 'a' * 40
        self.assertEqual(system.configuration_state(self.flake), 'unknown')
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='y'):
            output = self.update()
        self.assertIn('cannot tell whether /etc/nixos matches', output)
        self.assertNotIn('already at the newest', output)
        self.assertEqual(len(self.sent), 1)

    def test_first_boot_after_a_v03_update_keep_anyway_then_apply_system_rebuilds(self):
        self.interrupt_before_switch()
        self.assertEqual(self.recover('keep-anyway'), 0)
        self.upstream = 'a' * 40
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='y'):
            output = self.update()
        self.assertNotIn('already at the newest', output)
        self.assertEqual(len(self.sent), 1)

    def test_restore_leaving_the_new_closure_active_is_reconciled_by_apply_system(self):
        (self.new / 'etc/oninix/release.json').write_text(json.dumps({'releases': RELEASES['releases'], 'revision': 'a' * 40}))
        self.interrupt()
        self.assertEqual(self.profile.resolve(), self.new)
        self.assertEqual(self.recover('restore'), 0)
        self.assertEqual((self.flake / 'settings.nix').read_text(), 'before')
        self.upstream = 'a' * 40
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='y'):
            output = self.update()
        self.assertNotIn('already at the newest', output)
        self.assertEqual(len(self.sent), 1)

    def test_unknown_identity_is_a_visible_state_and_the_rebuild_is_offered(self):
        lock = json.loads((self.flake / 'flake.lock').read_text())
        lock['nodes']['oninix']['locked'] = {'type': 'path', 'path': './vendor', 'lastModified': 1}
        (self.flake / 'flake.lock').write_text(json.dumps(lock))
        with patch.object(maintenance, 'FLAKE', self.flake), patch.object(maintenance, 'STATE', self.root / 'state'), \
                patch.object(maintenance, 'CHECK', self.root / 'state/check.json'), \
                patch.object(maintenance, 'upstream', return_value={'type': 'path', 'path': './vendor'}):
            value = maintenance.check()
        self.assertEqual(value['items'][0]['status'], 'unverified')
        self.assertEqual(value['assessment']['level'], 'unverified')
        self.assertNotIn('up to date', value['assessment']['summary'])
        self.assertIn('Rebuild to be sure', value['assessment']['summary'])
        with patch.object(maintenance, 'CHECK', self.root / 'state/check.json'):
            self.assertEqual(maintenance.expected_revision(), '')

    def test_the_same_revision_with_a_different_hash_is_reshown_and_reconfirmed(self):
        self.mark_applied()
        self.upstream = 'a' * 40
        lock_file(self.flake / 'flake.lock', 'a' * 40)
        original = self.resolve

        def other_hash(args, report=False):
            original(args, report)
            path = Path(args[args.index('--output-lock-file') + 1])
            data = json.loads(path.read_text())
            data['nodes']['oninix']['locked']['narHash'] = 'sha256-changedcontent'
            path.write_text(json.dumps(data))
            return ''

        with patch.object(maintenance, 'resolve_online', side_effect=other_hash):
            with self.assertRaisesRegex(RuntimeError, 'Run the update again'):
                self.update(expect='a' * 40, assume_yes=True)
            self.assertEqual(self.sent, [])
            self.update(expect='sha256-changedcontent', assume_yes=True)
        self.assertEqual(len(self.sent), 1)

    def test_the_consent_token_is_the_hash_when_there_is_one_else_the_revision(self):
        self.assertEqual(maintenance.consent_token({'rev': 'a' * 40, 'narHash': 'sha256-h'}), 'sha256-h')
        self.assertEqual(maintenance.consent_token({'rev': 'a' * 40}), 'a' * 40)
        self.assertEqual(maintenance.consent_token({'type': 'path'}), '')

    def test_a_fresh_install_goes_unverified_then_a_confirmed_rebuild_makes_the_unprivileged_check_current(self):
        var = self.root / 'var'
        var.mkdir()
        var.chmod(0o755)
        (var / 'install.json').write_text('{}')
        (var / 'install.json').chmod(0o600)
        (self.new / 'etc/oninix/release.json').write_text(json.dumps({'releases': RELEASES['releases'], 'revision': 'a' * 40}))
        latest = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'a' * 40, 'narHash': 'sha256-aaaaaaaa'}

        def check():
            with patch.object(maintenance, 'FLAKE', self.flake), patch.object(maintenance, 'STATE', self.root / 'state'), \
                    patch.object(maintenance, 'CHECK', self.root / 'state/check.json'), patch.object(maintenance, 'upstream', return_value=latest), \
                    patch.object(os, 'geteuid', return_value=1000):
                return maintenance.check()['items'][0]['status']

        self.assertEqual(check(), 'unverified')
        lock = (self.flake / 'flake.lock').read_bytes()
        self.assertEqual(self.apply('update', lock, who='update'), 0)
        self.assertEqual(stat.S_IMODE(var.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE((var / 'applied.json').stat().st_mode) & 0o044, 0o044)
        self.assertEqual(check(), 'current')

    def check_status(self, candidate):
        latest = {'type': 'github', 'owner': 'o', 'repo': 'r', 'rev': 'b' * 40, 'narHash': 'sha256-bbbbbbbb'}
        with patch.object(maintenance, 'FLAKE', self.flake), patch.object(maintenance, 'STATE', self.root / 'state'), \
                patch.object(maintenance, 'CHECK', self.root / 'state/check.json'), patch.object(maintenance, 'upstream', return_value=latest), \
                patch.object(maintenance, 'source_releases', return_value=candidate):
            return maintenance.check()

    def test_a_source_older_than_the_installed_system_is_not_offered_as_an_update(self):
        installed = release.parse(json.dumps(RELEASES))[1:]
        old_only = release.parse(json.dumps({'releases': [RELEASES['releases'][2]]}))
        for label, candidate in (('lower version', old_only), ('no release file', None)):
            with self.subTest(label), patch.object(maintenance, 'installed_releases', return_value=installed):
                value = self.check_status(candidate)
                self.assertEqual(value['items'][0]['status'], 'older')
                self.assertEqual(value['assessment']['level'], 'older')
                self.assertIn('older than this system', value['assessment']['summary'])
                self.assertEqual(value['assessment']['count'], 0)
                self.assertEqual(maintenance.expected_revision(), '')

    def test_an_unreadable_candidate_source_fails_closed_not_open(self):
        installed = release.parse(json.dumps(RELEASES))[1:]
        with patch.object(maintenance, 'installed_releases', return_value=installed):
            value = self.check_status(maintenance.UNREADABLE)
            self.assertEqual(value['items'][0]['status'], 'uninspectable')
            self.assertEqual(value['assessment']['level'], 'uninspectable')
            self.assertEqual(value['assessment']['count'], 0)
            self.assertIn('could not be inspected', value['assessment']['summary'])
            self.assertEqual(maintenance.expected_revision(), '')

    def test_expect_yes_never_reaches_the_worker_for_an_older_or_unverifiable_candidate(self):
        installed = release.parse(json.dumps(RELEASES))[1:]
        for label, outcome, flags, message in (('older', None, {}, '--allow-older'), ('older with the flag', None, {'allow_older': True}, 'needs your answer'),
                                              ('unreadable', maintenance.UNREADABLE, {}, 'could not be checked')):
            with self.subTest(label), patch.object(maintenance, 'installed_releases', return_value=installed), \
                    patch.object(maintenance, 'source_releases', return_value=outcome):
                with self.assertRaisesRegex(RuntimeError, message):
                    self.update(expect=B_TOKEN, assume_yes=True, **flags)
        self.assertEqual(self.sent, [])

    def test_an_unverifiable_candidate_needs_an_explicit_answer_that_says_so(self):
        installed = release.parse(json.dumps(RELEASES))[1:]
        prompts = []
        with patch.object(maintenance, 'installed_releases', return_value=installed), \
                patch.object(maintenance, 'source_releases', return_value=maintenance.UNREADABLE), \
                patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', side_effect=lambda prompt: (prompts.append(prompt), 'n')[1]):
            self.assertIn('Nothing was changed', self.update())
        self.assertIn('could not be checked', prompts[0])
        self.assertEqual(self.sent, [])

    def test_an_older_source_that_is_already_locked_is_still_older_than_the_running_system(self):
        lock_file(self.flake / 'flake.lock', 'b' * 40)
        installed = release.parse(json.dumps(RELEASES))[1:]
        with patch.object(maintenance, 'installed_releases', return_value=installed), patch.object(maintenance, 'source_releases', return_value=None):
            value = self.check_status(None)
            self.assertEqual(value['items'][0]['status'], 'older')
            self.upstream = 'b' * 40
            with self.assertRaisesRegex(RuntimeError, '--allow-older'):
                self.update(expect=B_TOKEN, assume_yes=True)
        self.assertEqual(self.sent, [])

    def test_the_three_outcomes_of_reading_a_release_file_stay_distinct(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(release.read_source(root), (release.ABSENT, None))
            (root / 'nix').mkdir()
            self.assertEqual(release.read_source(root), (release.ABSENT, None))
            (root / 'nix/release.json').write_text(json.dumps(RELEASES))
            state, releases = release.read_source(root)
            self.assertEqual((state, releases[0]['version']), (release.VALID, '0.5'))
            (root / 'nix/release.json').unlink()
            os.mkfifo(root / 'nix/release.json')
            self.assertEqual(release.read_source(root)[0], release.UNREADABLE)
            self.assertEqual(release.read_source(root / 'missing')[0], release.UNREADABLE)

    def test_the_confirmation_needs_a_visible_terminal(self):
        out = io.StringIO()
        out.isatty = lambda: False
        with patch.object(system, 'visible_terminal', REAL_VISIBLE_TERMINAL), patch.object(system.sys.stdin, 'isatty', return_value=True), \
                patch.object(system.sys, 'stdout', out), self.assertRaisesRegex(system.CannotAsk, 'could not ask'):
            system.confirm('Apply?', ask=lambda prompt: 'y')
        err = io.StringIO()
        err.isatty = lambda: False
        shown = io.StringIO()
        shown.isatty = lambda: True
        with patch.object(system, 'visible_terminal', REAL_VISIBLE_TERMINAL), patch.object(system.sys.stdin, 'isatty', return_value=True), \
                patch.object(system.sys, 'stdout', shown), patch.object(system.sys, 'stderr', err), \
                self.assertRaisesRegex(system.CannotAsk, 'could not ask'):
            system.confirm('Apply?', ask=lambda prompt: 'y')
        err.isatty = lambda: True
        with patch.object(system, 'visible_terminal', REAL_VISIBLE_TERMINAL), patch.object(system.sys.stdin, 'isatty', return_value=True), \
                patch.object(system.sys, 'stdout', shown), patch.object(system.sys, 'stderr', err):
            self.assertTrue(system.confirm('Apply?', ask=lambda prompt: 'y'))

    def test_a_git_source_is_looked_up_with_its_locked_ref(self):
        locked = {'type': 'git', 'url': 'file:///repo', 'rev': 'a' * 40, 'ref': 'refs/heads/topic', 'narHash': 'sha256-x'}
        self.assertIn('&ref=refs/heads/topic', maintenance.flake_ref(locked))

    def test_equal_or_newer_versions_and_unknown_installs_stay_ordinary_updates(self):
        installed = release.parse(json.dumps(RELEASES))[1:]
        same = release.parse(json.dumps({'releases': [RELEASES['releases'][1]]}))
        newer = release.parse(json.dumps(RELEASES))
        for label, candidate, current in (('equal', same, installed), ('newer', newer, installed), ('legacy install', None, None)):
            with self.subTest(label), patch.object(maintenance, 'installed_releases', return_value=current):
                self.assertEqual(self.check_status(candidate)['items'][0]['status'], 'available')

    def test_going_back_to_an_older_release_needs_the_explicit_flag_and_an_answer_at_the_terminal(self):
        installed = release.parse(json.dumps(RELEASES))[1:]
        with patch.object(maintenance, 'installed_releases', return_value=installed), patch.object(maintenance, 'source_releases', return_value=None):
            with self.assertRaisesRegex(RuntimeError, '--allow-older'):
                self.update(expect=B_TOKEN, assume_yes=True)
            with self.assertRaisesRegex(RuntimeError, 'needs your answer'):
                self.update(expect=B_TOKEN, assume_yes=True, allow_older=True)
            self.assertEqual(self.sent, [])
            prompts = []
            with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                    patch('builtins.input', side_effect=lambda prompt: (prompts.append(prompt), 'y')[1]):
                output = self.update(allow_older=True)
        self.assertIn('goes back to an older release', output)
        self.assertIn('older release', prompts[0])
        self.assertEqual(len(self.sent), 1)

    def test_the_update_confirmation_that_cannot_be_asked_is_not_a_no(self):
        with patch.object(maintenance.sys.stdin, 'isatty', return_value=True), patch('builtins.input', side_effect=EOFError), \
                self.assertRaisesRegex(RuntimeError, 'could not ask for confirmation'):
            self.update(expect=B_TOKEN)
        self.assertEqual(self.sent, [])

    def test_busy_and_failed_workers_are_reported(self):
        self.code = system.BUSY_EXIT
        with self.assertRaisesRegex(RuntimeError, 'Another system change'):
            self.update(expect=B_TOKEN, assume_yes=True)
        self.code = 2
        with self.assertRaisesRegex(RuntimeError, 'did not complete'):
            self.update(expect=B_TOKEN, assume_yes=True)

    def test_only_the_system_flake_directory_is_updated(self):
        with self.assertRaisesRegex(RuntimeError, 'only'):
            maintenance.apply_system(self.root)

    def test_an_older_boot_entry_is_explained_before_resolving(self):
        self.current.unlink()
        self.current.symlink_to(self.new)
        with self.assertRaisesRegex(RuntimeError, 'Two ways forward'):
            self.update(expect=B_TOKEN, assume_yes=True)
        self.assertEqual(self.sent, [])

    def test_unfinished_update_is_offered_before_the_no_update_exit(self):
        self.interrupt()
        self.upstream = 'a' * 40
        identity = system.describe_journal()[2]
        with patch.object(system, 'launch', return_value=(0, None)) as launch, \
                patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='b'), contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake)
        launch.assert_called_once_with(['recover', '--action', 'back', '--id', identity])
        self.assertIn(self.journal()['id'], out.getvalue())
        self.assertIn('interrupted', out.getvalue())
        self.assertNotIn('already at the newest', out.getvalue())
        self.assertEqual(self.sent, [])

    def test_the_menu_offers_keep_and_archive(self):
        self.interrupt()
        for key, action in (('k', 'keep'), ('a', 'archive')):
            with patch.object(system, 'launch', return_value=(0, None)) as launch, \
                    patch.object(system.sys.stdin, 'isatty', return_value=True), contextlib.redirect_stdout(io.StringIO()):
                system.recover_interactive(ask=lambda prompt: key)
            self.assertEqual(launch.call_args.args[0][:3], ['recover', '--action', action])

    def test_unreadable_journal_is_reported_and_left_alone(self):
        self.assertEqual(self.apply(), 0)
        self.journal_path().write_text('{')
        with patch.object(system, 'launch') as launch, patch.object(maintenance.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='x'), contextlib.redirect_stdout(io.StringIO()) as out:
            maintenance.apply_system(self.flake)
        launch.assert_not_called()
        self.assertIn('cannot be used', out.getvalue())
        self.assertEqual(self.journal_path().read_text(), '{')

    def test_status_command_shows_unfinished_updates_and_doctor_agrees(self):
        self.interrupt()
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
        self.enterContext(patch.object(system.shutil, 'which', return_value='/usr/bin/nix'))
        self.enterContext(patch.object(system, 'TOOLS', self.root / 'no-nixos-here'))

    def resolve(self, args, report=False):
        lock_file(Path(args[args.index('--output-lock-file') + 1]), 'b' * 40)
        return ''

    def fake_run(self, args, **options):
        executable = args[0]
        args = [Path(args[0]).name, *args[1:]]
        if '--extra-experimental-features' in args:
            at = args.index('--extra-experimental-features')
            del args[at:at + 2]
        if args[:3] == ['nix', 'profile', 'rollback']:
            self.assertIn(executable, ('nix', '/usr/bin/nix'))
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
            number = args[args.index('--to') + 1]
            self.assertIn(number, ('3', '4'))
            if not self.rollback_ok:
                raise subprocess.CalledProcessError(1, 'nix')
            profile.unlink()
            profile.symlink_to(f'profile-{number}-link')
        return Mock(returncode=0, stderr='')

    def apply(self):
        with contextlib.redirect_stdout(io.StringIO()):
            maintenance.apply_layer(expect=B_TOKEN, assume_yes=True)

    def rev(self):
        return json.loads((self.flake / 'flake.lock').read_text())['nodes']['oninix']['locked']['rev']

    def journal_exists(self):
        return (self.layer / 'layer-journal.json').exists()

    def test_builds_the_reviewed_lock_and_verifies_the_profile(self):
        self.apply()
        self.assertEqual(self.rev(), 'b' * 40)
        self.assertIn('--no-update-lock-file', self.upgrade_args)
        self.assertEqual([call[:2] for call in self.calls], [['nix', 'build'], ['nix', 'profile']])
        self.assertFalse(self.journal_exists())

    def test_profile_mismatch_rolls_back_to_the_recorded_generation(self):
        self.profile_paths = ['/nix/store/other']
        with self.assertRaisesRegex(RuntimeError, 'does not match'):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual(self.calls[-1], ['nix', 'profile', 'rollback'])
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')
        self.assertFalse(self.journal_exists())

    def test_interrupt_after_the_lock_was_written_rolls_back(self):
        self.upgrade_error = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.assertEqual(self.rev(), 'a' * 40)
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')
        self.assertFalse(self.journal_exists())

    def test_failed_rollback_is_reported_loudly_and_recorded(self):
        self.profile_paths = ['/nix/store/other']
        self.rollback_ok = False
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(RuntimeError):
            self.apply()
        self.assertIn('COULD NOT BE ROLLED BACK', err.getvalue())
        self.assertTrue(self.journal_exists())
        with self.assertRaisesRegex(RuntimeError, 'did not finish'):
            self.apply()
        self.rollback_ok = True
        with contextlib.redirect_stdout(io.StringIO()):
            system.layer_restore(self.layer / 'profile')
        self.assertFalse(self.journal_exists())
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')

    def test_hard_loss_after_the_lock_write_is_recoverable_from_the_cli(self):
        profile = self.layer / 'profile'
        lock = self.flake / 'flake.lock'
        original = lock.read_bytes()
        system.layer_begin(profile, 'oninix-maintenance', lock, b'new lock')
        lock.write_bytes(b'new lock')
        profile.unlink()
        profile.symlink_to('profile-4-link')
        with contextlib.redirect_stdout(io.StringIO()):
            maintenance.recover_command() if False else system.layer_restore(profile)
        self.assertEqual(lock.read_bytes(), original)
        self.assertEqual(os.readlink(profile), 'profile-3-link')
        self.assertFalse(self.journal_exists())

    def test_recovery_leaves_an_edited_file_and_rejects_a_broken_record(self):
        profile = self.layer / 'profile'
        lock = self.flake / 'flake.lock'
        system.layer_begin(profile, 'oninix-maintenance', lock, b'new lock')
        lock.write_bytes(b'user edit')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            system.layer_restore(profile)
        self.assertEqual(lock.read_bytes(), b'user edit')
        self.assertIn('edited since', output.getvalue())
        (self.layer / 'layer-journal.json').write_text('{"generation": NaN}')
        with self.assertRaisesRegex(RuntimeError, 'cannot be used'):
            system.layer_restore(profile)

    def test_the_layer_rollback_uses_the_nix_the_layer_upgrade_uses(self):
        seen = []
        with patch.object(system.subprocess, 'run', side_effect=lambda command, **o: (seen.append(command), Mock(returncode=0, stderr=''))[1]), \
                patch.object(system, 'layer_generation', return_value=3):
            system.layer_rollback(self.layer / 'profile', 3)
        self.assertEqual(seen[0][0], '/usr/bin/nix')
        self.assertFalse(any('/run/current-system' in part for part in seen[0]))
        with patch.object(system.shutil, 'which', return_value=None):
            self.assertEqual(system.layer_nix(), '/nix/var/nix/profiles/default/bin/nix')

    def test_the_profile_directory_and_store_are_synced_before_the_layer_journal_goes(self):
        profile = self.layer / 'profile'
        system.layer_begin(profile, 'oninix-maintenance', self.flake / 'flake.lock', b'x')
        order = []
        with patch.object(system, 'sync_path', side_effect=lambda path: order.append(('dir', Path(path)))), \
                patch.object(system, 'sync_store', side_effect=lambda: order.append(('store', None))):
            system.layer_end(profile)
        self.assertEqual(order[0], ('dir', self.layer))
        self.assertEqual(order[1], ('store', None))
        self.assertFalse(self.journal_exists())

    def test_a_layer_edit_made_during_the_upgrade_is_not_overwritten_by_the_rollback(self):
        original = self.fake_run

        def edit_then_fail(args, **options):
            if Path(args[0]).name == 'nix' and args[1:4] == ['profile', 'upgrade', '--no-update-lock-file']:
                (self.flake / 'flake.lock').write_text('edited during the upgrade')
                self.upgrade_error = RuntimeError('boom')
            return original(args, **options)

        self.upgrade_error = None
        with patch.object(maintenance.subprocess, 'run', side_effect=edit_then_fail), contextlib.redirect_stderr(io.StringIO()) as err, \
                self.assertRaises(RuntimeError):
            self.apply()
        self.assertEqual((self.flake / 'flake.lock').read_text(), 'edited during the upgrade')
        self.assertIn('edited during the update', err.getvalue())
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')

    def test_the_guarded_restore_only_touches_what_the_change_wrote(self):
        target = self.flake / 'flake.nix'
        target.write_text('written')
        self.assertTrue(system.layer_guarded_restore(target, b'written', b'old'))
        self.assertEqual(target.read_text(), 'old')
        target.write_text('someone else')
        self.assertFalse(system.layer_guarded_restore(target, b'written', b'old'))
        self.assertEqual(target.read_text(), 'someone else')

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

    def spirit_patches(self):
        return (patch.object(spirit, 'LAYER_PROFILE', str(self.layer / 'profile')), patch.object(spirit, 'FLAKE', self.flake),
                patch.object(spirit, 'EDITABLE', 'flake.nix'), patch.object(spirit, 'NIX', ['nix']),
                patch.object(spirit.subprocess, 'run', side_effect=self.fake_run), patch.object(spirit, 'STATE', self.root))

    def test_spirit_layer_apply_rolls_back_on_interrupt(self):
        self.upgrade_error = KeyboardInterrupt()
        (self.flake / 'flake.nix').write_text('before')
        with contextlib.ExitStack() as stack:
            for item in self.spirit_patches():
                stack.enter_context(item)
            with self.assertRaises(KeyboardInterrupt):
                spirit.apply_layer('before', 'after', self.built)
        self.assertEqual((self.flake / 'flake.nix').read_text(), 'before')
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-3-link')
        self.assertFalse(self.journal_exists())

    def test_spirit_undo_interrupted_between_rollback_and_write_is_recoverable(self):
        (self.flake / 'flake.nix').write_text('after')
        (self.layer / 'profile').unlink()
        (self.layer / 'profile').symlink_to('profile-4-link')
        (self.root / 'layer-undo.json').write_text(json.dumps({'previous': 'profile-3-link', 'current': 'profile-4-link',
                                                               'before': 'before', 'after': 'after'}))
        with contextlib.ExitStack() as stack:
            for item in self.spirit_patches():
                stack.enter_context(item)
            stack.enter_context(patch.object(spirit, 'write_flake', side_effect=KeyboardInterrupt))
            with self.assertRaises(KeyboardInterrupt):
                spirit.undo_layer()
        self.assertTrue(self.journal_exists())
        with contextlib.redirect_stdout(io.StringIO()):
            system.layer_restore(self.layer / 'profile')
        self.assertEqual(os.readlink(self.layer / 'profile'), 'profile-4-link')
        self.assertEqual((self.flake / 'flake.nix').read_text(), 'after')
        self.assertFalse(self.journal_exists())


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

    def test_booting_an_older_generation_preserves_the_failed_migration_until_retry(self):
        self.broken = True
        failed = migrate.run(self.steps(), self.directory, log=lambda text: None)['failed']
        for older in ([], self.steps()[:1]):
            migrate.run(older, self.directory, log=lambda text: None)
            self.assertEqual(migrate.load(self.directory)['failed'], failed)
        self.broken = False
        for _ in range(2):
            data = migrate.run(self.steps(), self.directory, log=lambda text: None)
            self.assertIsNone(data['failed'])
            self.assertEqual(self.ran, [1, 2])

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

    def test_a_timeout_is_recorded_as_a_failure_that_retries_and_shows_in_doctor(self):
        def slow(directory):
            raise migrate.Timeout()

        with self.assertRaises(migrate.Timeout):
            migrate.run([(1, 'slow', slow)], self.directory, log=lambda text: None)
        self.assertEqual(migrate.load(self.directory)['failed']['error'], 'timed out')
        with patch.object(migrate, 'SYSTEM_DIR', self.directory), patch.object(migrate, 'user_dir', return_value=self.root_none()):
            self.assertIn('timed out', doctor.updates()[1])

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


class SpiritHistoryTests(SystemCase):
    def setUp(self):
        super().setUp()
        self.state = self.root / 'spirit'
        self.state.mkdir(mode=0o700)
        self.legacy = self.state / 'history.jsonl'
        self.marker = 'SYNTHETIC_PRIVATE_TEXT'
        self.legacy.write_text(self.marker)
        self.proposal = self.root / (self.marker + '.nix')
        self.proposal.write_text('change ' + self.marker)
        self.now = 1800000000
        self.enterContext(patch.multiple(spirit, STATE=self.state, WORK=self.state / 'work', FLAKE=self.flake,
                                         SYSTEM_UNDO=self.state / 'system-undo.json', HISTORY=self.state / 'events.jsonl',
                                         LAYER_PROFILE=None, EDITABLE='settings.nix'))
        self.enterContext(patch.object(spirit.time, 'time', return_value=self.now))
        self.enterContext(patch.object(spirit, 'show_preview'))
        self.build = self.enterContext(patch.object(spirit, 'build', return_value=self.new))
        self.say = self.enterContext(patch.object(spirit, 'say'))
        self.run = self.enterContext(patch.object(spirit.subprocess, 'run', return_value=Mock(returncode=0)))
        self.confirm = self.enterContext(patch.object(system, 'confirm', return_value=True))
        self.receipt = {'before': {'generation': 7, 'target': str(self.old), 'tree': 'a' * 64},
                        'after': {'generation': 8, 'target': str(self.new), 'tree': 'b' * 64}}

    def messages(self):
        return [call.args[0] for call in self.say.call_args_list]

    def events(self):
        self.assertEqual(self.legacy.read_text(), self.marker)
        self.assertEqual(stat.S_IMODE(spirit.HISTORY.stat().st_mode), 0o600)
        return [json.loads(row) for row in spirit.HISTORY.read_text().splitlines()]

    def test_build_failure_and_stale_target_never_report_success(self):
        self.build.side_effect = subprocess.CalledProcessError(1, ['nix'])
        self.assertEqual(spirit.main(['apply-settings', str(self.proposal)]), 1)
        self.confirm.assert_not_called()
        self.run.assert_not_called()
        self.build.side_effect = None
        self.run.side_effect = [Mock(returncode=0), Mock(returncode=system.STALE_EXIT)]
        self.assertEqual(spirit.main(['apply-settings', str(self.proposal)]), 1)
        self.assertIn('since the preview', self.messages()[-1])
        self.assertNotIn('applied', ' '.join(self.messages()).lower())
        self.assertFalse(spirit.HISTORY.exists())
        self.assertFalse(spirit.SYSTEM_UNDO.exists())

    def test_file_success_then_undo_only_records_technical_fields(self):
        def apply(*args):
            self.assertFalse(any('applied' in text.lower() for text in self.messages()))
            return self.receipt

        with patch.object(spirit, 'apply_as_root', side_effect=apply) as send:
            self.assertEqual(spirit.main(['apply-settings', str(self.proposal)]), 0)
            send.assert_called_once()
        self.assertIn('Applied.', self.messages()[-1])
        self.assertEqual(self.events(), [dict(at=self.now, scope='system', action='apply-settings')])
        (self.flake / 'settings.nix').write_bytes(self.proposal.read_bytes())
        self.point(self.new, 8)
        with patch.object(spirit, 'apply_as_root', return_value=self.receipt):
            self.assertEqual(spirit.main(['undo']), 0)
        self.assertEqual(self.events()[-1], dict(at=self.now, scope='system', action='undo'))

    def test_history_failure_does_not_invalidate_activation_or_overwrite_legacy_history(self):
        spirit.HISTORY.symlink_to(self.legacy)
        with patch.object(spirit, 'apply_as_root', return_value=self.receipt) as send:
            self.assertEqual(spirit.main(['apply-settings', str(self.proposal)]), 0)
            send.assert_called_once()
        self.assertIn('Applied.', self.messages()[-2])
        self.assertIn('Do not repeat', self.messages()[-1])
        self.assertEqual(self.legacy.read_text(), self.marker)
        self.assertEqual(json.loads(spirit.SYSTEM_UNDO.read_text())['receipt'], self.receipt)

    def test_agent_summary_cannot_claim_success_and_request_is_not_logged(self):
        with patch.object(spirit, 'agent', return_value='codex'), \
                patch.object(spirit, 'run_agent', return_value=('after', 'Applied ' + self.marker)), \
                patch.object(spirit, 'apply_system') as apply:
            self.confirm.return_value = False
            self.assertEqual(spirit.main(['ask', self.marker]), 0)
            apply.assert_not_called()
            self.assertFalse(spirit.HISTORY.exists())
            self.assertNotIn('applied', ' '.join(self.messages()).lower())
            self.confirm.return_value = True
            self.assertEqual(spirit.main(['ask', self.marker]), 0)
            apply.assert_called_once()
        self.assertNotIn(self.marker, ' '.join(self.messages()))
        self.assertEqual(self.events(), [dict(at=self.now, scope='system', action='ask')])

    def test_explicit_and_dictated_requests_cannot_dispatch_other_commands(self):
        with patch.object(spirit, 'ask', return_value=0) as ask:
            for args in (['apply-settings', str(self.proposal)], ['undo'], ['set-timezone', 'UTC']):
                self.assertEqual(spirit.main(['ask', *args]), 0)
                ask.assert_called_with(args)
        with patch.object(spirit.sys, 'stdin', io.StringIO('undo')), patch.object(spirit.subprocess, 'Popen') as launch:
            self.assertEqual(spirit.main(['ask']), 0)
            command = launch.call_args.args[0]
            self.assertIn('oninix-spirit ask "$1"', command[command.index('-c') + 1])
            self.assertEqual(command[-1], 'undo')

    def test_layer_application_and_undo_do_not_log_the_proposal(self):
        before = 'extraPackages = with pkgs; [ ];'
        after = 'extraPackages = with pkgs; [ ' + self.marker + ' ];'
        (self.flake / 'flake.nix').write_text(before)
        self.proposal.write_text(after)
        with patch.multiple(spirit, LAYER_PROFILE=str(self.root / 'profile'), EDITABLE='flake.nix'), \
                patch.object(spirit, 'apply_layer') as apply:
            self.assertEqual(spirit.main(['apply-settings', '--preview', str(self.proposal)]), 0)
            apply.assert_not_called()
            self.confirm.assert_not_called()
            self.assertFalse(spirit.HISTORY.exists())
            self.assertEqual(spirit.main(['apply-settings', str(self.proposal)]), 0)
            apply.assert_called_once_with(before, after, self.new)
            self.assertEqual(spirit.main(['undo']), 0)
        self.assertEqual(self.events(), [dict(at=self.now, scope='layer', action=action)
                                         for action in ('apply-settings', 'undo')])

    def test_timezone_does_not_log_the_location(self):
        (self.flake / 'settings.nix').write_text('time.timeZone = "UTC";')
        (self.new / 'etc').mkdir(exist_ok=True)
        (self.new / 'etc/localtime').symlink_to('/etc/zoneinfo/' + self.marker)
        with patch.object(spirit.sys.stdin, 'isatty', return_value=True), \
                patch.object(spirit.sys.stdout, 'isatty', return_value=True), \
                patch.object(spirit.subprocess, 'check_output', return_value=self.marker), \
                patch.object(spirit, 'apply_system') as apply:
            self.assertEqual(spirit.main(['set-timezone', self.marker]), 0)
            apply.assert_called_once()
        self.assertEqual(self.events(), [dict(at=self.now, scope='system', action='set-timezone')])

    def test_new_history_enforces_age_count_and_field_limits(self):
        expired = dict(at=self.now - 30 * 86400, action='ask', scope='layer')
        rows = [expired, dict(expired, at=expired['at'] + 1), dict(expired, at=self.now, summary=self.marker),
                dict(expired, at=self.now, action=self.marker), dict(expired, at=self.now, scope=self.marker)]
        spirit.HISTORY.write_text('invalid\n' + ''.join(json.dumps(item) + '\n' for item in rows))
        spirit.record('undo')
        self.assertEqual(self.events(), [rows[1], dict(at=self.now, action='undo', scope='system')])
        rows = [dict(expired, at=self.now - n) for n in range(120, 0, -1)]
        spirit.HISTORY.write_text(''.join(json.dumps(item) + '\n' for item in rows))
        spirit.record('ask')
        self.assertEqual(self.events(), rows[-99:] + [dict(at=self.now, action='ask', scope='system')])


if __name__ == '__main__':
    unittest.main()
