"""Quick Notes deletion: recoverable, confined to the vault and safe against sync races."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'lib'))
import oninix_notebook as notebook


class NotebookDeleteTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.vault = root / 'vault'
        (self.vault / '.obsidian').mkdir(parents=True)
        self.state = root / 'state'
        self.trash = root / 'data' / 'Trash'
        self.patch = patch.multiple(notebook, STATE=self.state, DEFAULT_VAULT=self.vault)
        self.patch.start()
        # Trash stays in the fixture; the real one is never touched.
        self.environment = patch.dict(os.environ, XDG_DATA_HOME=str(root / 'data'))
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.patch.stop()
        self.temp.cleanup()

    def trashed(self):
        files = self.trash / 'files'
        return sorted(p.name for p in files.iterdir()) if files.is_dir() else []

    def test_failed_publication_keeps_previous_open_writer(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        path = notebook.note_path(note['id'])
        with path.open('a') as external:
            note = notebook.handle(dict(note, op='save', body='Local'))
            external.write('Late write')
        with patch.object(notebook, 'exchange', side_effect=OSError('IO')), self.assertRaises(OSError):
            notebook.handle(dict(note, op='save', body='Next'))
        self.assertTrue((self.state/'previous'/note['id']).read_text().endswith('Late write'))

    def test_rollback_retains_writer_and_draft_edits_do_not_publish(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        path = notebook.note_path(note['id'])
        exchange = notebook.exchange
        def race(staged, original):
            original.write_text('Remote')
            exchange(staged, original)
            external.append(original.open('a'))
        external = []
        with patch.object(notebook, 'exchange', race), self.assertRaises(notebook.NotebookError):
            notebook.handle(dict(note, op='save', body='Local'))
        with external[0] as writer:
            writer.write('Late write')
        self.assertTrue((self.state/'rollback'/note['id']).read_text().endswith('Late write'))
        notebook.handle(dict(note, op='draft', body='Still typing'))
        self.assertEqual(notebook.handle(dict(op='status'))['draft']['body'], 'Still typing')
        self.assertEqual(path.read_text(), 'Remote')

    def test_edit_observes_last_moment_sync_and_keeps_each_version(self):
        for change in ('overwrite', 'replace', 'delete'):
            with self.subTest(change=change):
                note = notebook.handle(dict(op='new', title='A', body='Initial'))
                path = notebook.note_path(note['id'])
                exchange = notebook.exchange
                def race(source, target):
                    if source.name.startswith('.notebook-') and not getattr(race, 'ran', False):
                        race.ran = True
                        if change == 'overwrite':
                            path.write_text('Remote')
                        elif change == 'replace':
                            notebook.atomic(path, 'Remote')
                        else:
                            path.unlink()
                    exchange(source, target)

                request = dict(note, op='save', body='Local')
                with patch.object(notebook, 'exchange', race), self.assertRaises(notebook.NotebookError) as caught:
                    notebook.handle(request)
                self.assertEqual(caught.exception.code, 'conflict')
                self.assertTrue(notebook.draft_saved(request))
                if change == 'delete':
                    self.assertFalse(path.exists())
                else:
                    self.assertEqual(path.read_text(), 'Remote')
                self.assertFalse(list(path.parent.glob('.notebook-*')))

    def test_competing_update_after_publication_keeps_remote_and_draft(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        path = notebook.note_path(note['id'])
        exchange = notebook.exchange
        def race(source, target):
            exchange(source, target)
            notebook.atomic(path, 'Remote')

        request = dict(note, op='save', body='Local')
        with patch.object(notebook, 'exchange', race), self.assertRaises(notebook.NotebookError):
            notebook.handle(request)
        self.assertEqual(path.read_text(), 'Remote')
        self.assertTrue(notebook.draft_saved(request))

    def test_second_sync_during_rollback_keeps_latest_at_original_path(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        path = notebook.note_path(note['id'])
        exchange, move = notebook.exchange, notebook.move_exclusive

        def first(source, target):
            notebook.atomic(path, 'Remote')
            exchange(source, target)

        def second(source, target):
            if source == path:
                notebook.atomic(path, 'Latest')
            move(source, target)

        with patch.object(notebook, 'exchange', first), patch.object(notebook, 'move_exclusive', second), \
                self.assertRaises(notebook.NotebookError):
            notebook.handle(dict(note, op='save', body='Local'))
        self.assertEqual(path.read_text(), 'Latest')
        self.assertEqual([p.read_text() for p in path.parent.glob('Recovered note *.md')], ['Remote'])
        self.assertEqual(notebook.handle(dict(op='status'))['draft']['body'], 'Local')

    def test_recovery_keeps_open_writer_even_on_another_mount(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        path = notebook.note_path(note['id'])
        replace = os.replace

        def cross_device(source, target):
            if Path(source).name.startswith('.notebook-') and Path(target).parent == self.state/'previous':
                raise OSError(notebook.errno.EXDEV, 'Another mount')
            replace(source, target)

        with path.open('a') as external, patch.object(os, 'replace', cross_device):
            notebook.handle(dict(note, op='save', body='Local'))
            external.write('Late write')
        backup, = path.parent.glob('.notebook-previous-*')
        self.assertTrue(backup.read_text().endswith('Late write'))
        self.assertTrue(path.read_text().endswith('Local'))

    def test_mount_without_exchange_can_save_or_detect_a_competing_edit(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        path = notebook.note_path(note['id'])
        unsupported = OSError(notebook.errno.EOPNOTSUPP, 'No exchange')
        with patch.object(notebook, 'exchange', side_effect=unsupported):
            note = notebook.handle(dict(note, op='save', body='Edit'))
            self.assertEqual(note['body'], 'Edit')
            move = notebook.move_exclusive

            def concurrent(source, target):
                if target == path and not path.exists():
                    path.write_text('Remote')
                move(source, target)

            with patch.object(notebook, 'move_exclusive', concurrent), self.assertRaises(notebook.NotebookError):
                notebook.handle(dict(note, op='save', body='Local'))
        self.assertEqual(path.read_text(), 'Remote')
        self.assertEqual(notebook.handle(dict(op='status'))['draft']['body'], 'Local')

    def test_same_note_in_other_vault_rejects_old_confirmation(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        first = notebook.note_path(note['id'])
        other = self.vault.parent / 'copy'
        (other/'.obsidian').mkdir(parents=True)
        notebook.handle(dict(op='vault', path=str(other)))
        second = notebook.note_path(note['id'])
        second.write_bytes(first.read_bytes())
        for op in ('delete', 'save'):
            with self.assertRaises(notebook.NotebookError) as error:
                notebook.handle(dict(note, op=op, body='Local'))
            self.assertEqual(error.exception.code, 'conflict')
            self.assertEqual(second.read_bytes(), first.read_bytes())

    def test_oversize_retains_draft_and_io_failure_does_not_claim_success(self):
        request = dict(op='new', title='A', body='x' * (520 * 1024))
        with self.assertRaises(notebook.NotebookError):
            notebook.handle(request)
        self.assertTrue(notebook.draft_saved(request))
        request['body'] = 'edited'
        with patch.object(notebook, 'write_json', side_effect=OSError('full')), self.assertRaises(OSError):
            notebook.handle(request)
        self.assertFalse(notebook.draft_saved(request))

    def test_unconfirmed_creation_survives_reconnect_without_replay(self):
        notebook.handle(dict(op='draft', title='A', body='Local', unconfirmed=True))
        self.assertTrue(notebook.handle(dict(op='status'))['draft']['unconfirmed'])
        self.assertEqual(notebook.handle(dict(op='list')), [])
        data = (Path(__file__).resolve().parents[1] / 'bar/NotebookData.qml').read_text()
        self.assertIn('unconfirmed ? uncertainSave : "Draft kept locally"', data)
        self.assertIn('unconfirmed = value.draft.unconfirmed === true', data)
        notebook.handle(dict(op='new', title='A', body='Local'))
        self.assertEqual(notebook.handle(dict(op='status'))['draft'], {})

    def test_reload_flushes_pending_conflict_edits_before_loading(self):
        data = (Path(__file__).resolve().parents[1] / 'bar/NotebookData.qml').read_text()
        reload = data.split('function reloadNote() {')[1].split('\n    }')[0]
        self.assertLess(reload.index('if (dirty && conflict) save(false)'), reload.index('loading = true'))
        self.assertIn('if (request.op === "reload" && dirty && request.generation !== generation) autosave.restart()', data)

    def test_reload_missing_keeps_draft(self):
        note = notebook.handle(dict(op='new', title='A', body='Initial'))
        notebook.note_path(note['id']).unlink()
        request = dict(note, op='save', body='Local')
        with self.assertRaises(notebook.NotebookError):
            notebook.handle(request)
        with self.assertRaises(notebook.NotebookError) as error:
            notebook.handle(dict(note, op='reload'))
        self.assertEqual(error.exception.code, 'missing')
        self.assertTrue(notebook.draft_saved(request))

    def test_sync_explains_missing_native_client(self):
        with patch.object(notebook.shutil, 'which', return_value=None):
            response = notebook.handle(dict(op='sync', enabled=True))
        self.assertFalse(response['enabled'])
        self.assertIn('native Obsidian', response['message'])

    def test_sync_off_by_default_and_bound_to_one_local_vault(self):
        with patch.dict(os.environ, XDG_CONFIG_HOME=str(self.state)), patch.object(notebook.subprocess, 'run') as run, patch.object(notebook.shutil, 'which', return_value='obsidian'):
            self.assertFalse(notebook.handle(dict(op='sync'))['enabled'])
            self.assertFalse(notebook.handle(dict(op='sync', enabled=True))['enabled'])
            run.assert_not_called()
            (self.state / 'obsidian').mkdir()
            key = 'abc1234567890123'
            registry = {key: {'path': str(self.vault), 'open': True}, 'other': {'path': '/tmp/other'}}
            (self.state / 'obsidian/obsidian.json').write_text(json.dumps({'vaults': registry}))
            (self.vault / '.obsidian/core-plugins.json').write_text('{"sync":true}')
            run.side_effect = [notebook.subprocess.CompletedProcess([], 0, stdout=value)
                               for value in (b'[]', b'ok', b'[]')]
            self.assertTrue(notebook.handle(dict(op='sync', enabled=True))['enabled'])
            self.assertIn('special:minimized silent', run.call_args.args[0][-1])
            self.assertIn('vault=' + key, run.call_args.args[0][-1])
            self.assertIn('Waiting', notebook.handle(dict(op='sync'))['message'])
            self.assertEqual(run.call_count, 3)
            run.reset_mock()
            run.side_effect = None
            run.return_value.stdout = b'[{"class":"md.obsidian.Obsidian"}]'
            self.assertTrue(notebook.handle(dict(op='sync'))['enabled'])
            self.assertEqual(run.call_count, 1)
            run.reset_mock()
            other = self.state / 'alternate'
            (other / '.obsidian').mkdir(parents=True)
            notebook.handle(dict(op='vault', path=str(other)))
            self.assertFalse(notebook.handle(dict(op='sync'))['enabled'])
            run.assert_not_called()

    def test_remote_removal_does_not_resurrect_a_note(self):
        note = notebook.handle(dict(op='new', title='Shared', body='First'))
        (notebook.notes_dir() / note['id']).unlink()
        with self.assertRaises(notebook.NotebookError) as err:
            notebook.handle(dict(op='read', id=note['id']))
        self.assertEqual(err.exception.code, 'missing')
        with self.assertRaises(notebook.NotebookError):
            notebook.handle(dict(note, op='save', body='Second'))
        self.assertEqual(notebook.read_json('draft.json', {})['body'], 'Second')
        self.assertFalse((notebook.notes_dir() / note['id']).exists())

    def test_delete_moves_the_note_to_trash_and_it_can_be_restored(self):
        note = notebook.handle(dict(op='new', title='Shopping', body='- [ ] milk'))
        keep = notebook.handle(dict(op='new', title='Keep', body='stays'))
        path = notebook.notes_dir() / note['id']
        original = path.read_bytes()
        listed = {n['id']: n for n in notebook.handle(dict(op='list'))}
        self.assertEqual(listed[note['id']]['revision'], note['revision'])
        result = notebook.handle(dict(op='delete', id=note['id'], revision=listed[note['id']]['revision']))
        self.assertEqual(result['title'], 'Shopping')
        self.assertFalse(path.exists())
        self.assertEqual([n['id'] for n in notebook.handle(dict(op='list'))], [keep['id']])
        self.assertEqual(self.trashed(), [note['id']])
        self.assertEqual(Path(result['trash']).read_bytes(), original)
        info = (self.trash / 'info' / (note['id'] + '.trashinfo')).read_text().splitlines()
        self.assertEqual(info[0], '[Trash Info]')
        self.assertEqual(unquote(info[1].removeprefix('Path=')), str(path))
        self.assertRegex(info[2], r'^DeletionDate=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$')
        self.assertEqual([p.name for p in self.trash.iterdir() if p.name.startswith('.notebook-')], [])
        Path(result['trash']).rename(path)
        self.assertEqual(notebook.handle(dict(op='read', id=note['id']))['revision'], note['revision'])

    def test_delete_refuses_a_note_that_changed_after_the_confirmation(self):
        note = notebook.handle(dict(op='new', title='A', body='old'))
        path = notebook.notes_dir() / note['id']
        path.write_text('from another device')
        for revision in (note['revision'], '', 'markdown-v2:' + note['revision'].split(':')[1]):
            with self.assertRaises(notebook.NotebookError) as caught:
                notebook.handle(dict(op='delete', id=note['id'], revision=revision))
            self.assertEqual(caught.exception.code, 'conflict')
        self.assertEqual(path.read_text(), 'from another device')
        self.assertEqual(self.trashed(), [])

    def test_delete_refuses_while_an_unsaved_draft_of_the_note_exists(self):
        note = notebook.handle(dict(op='new', title='A', body='old'))
        path = notebook.notes_dir() / note['id']
        path.write_text('from another device')
        with self.assertRaises(notebook.NotebookError):
            notebook.handle(dict(op='save', id=note['id'], revision=note['revision'], title='A', body='my edit'))
        fresh = notebook.handle(dict(op='read', id=note['id']))
        with self.assertRaises(notebook.NotebookError) as caught:
            notebook.handle(dict(op='delete', id=note['id'], revision=fresh['revision']))
        self.assertEqual(caught.exception.code, 'draft')
        self.assertTrue(path.exists())
        self.assertEqual(notebook.handle(dict(op='status'))['draft']['body'], 'my edit')
        fresh = notebook.handle(dict(op='reload', id=note['id']))
        notebook.handle(dict(op='delete', id=note['id'], revision=fresh['revision']))
        self.assertEqual(self.trashed(), [note['id']])

    def test_background_read_preserves_a_rejected_delete_message(self):
        data = (Path(__file__).resolve().parents[1] / 'bar/NotebookData.qml').read_text()
        self.assertIn('if (!request.background) error = ""', data)
        self.assertIn('id:note.id, background:true', data)
        self.assertIn('id:root.note.id, background:true', data)

    def test_move_cannot_replace_a_racing_trash_entry(self):
        note = notebook.handle(dict(op='new', title='A', body='text'))
        move = notebook.move_exclusive

        def collide(source, target, **kwargs):
            target.write_text('earlier copy')
            move(source, target, **kwargs)

        with patch.object(notebook, 'move_exclusive', collide), self.assertRaises(notebook.NotebookError):
            notebook.handle(dict(op='delete', id=note['id'], revision=note['revision']))
        self.assertEqual((self.trash / 'files' / note['id']).read_text(), 'earlier copy')
        self.assertEqual(notebook.handle(dict(op='read', id=note['id']))['revision'], note['revision'])

    def test_delete_stays_inside_quick_notes_and_never_follows_links(self):
        folder = notebook.notes_dir()
        outside = self.vault / 'outside.md'
        outside.write_text('untouched')
        revision = notebook.note_revision('untouched')
        (folder / 'link.md').symlink_to(outside)
        (folder / 'Folder.md').mkdir()
        (folder / '.hidden.md').write_text('untouched')
        for name in ('../outside.md', str(outside), 'link.md', 'Folder.md', '.hidden.md', 'note.txt', '', None, 'sub/x.md'):
            with self.subTest(name=name):
                with self.assertRaises(notebook.NotebookError) as caught:
                    notebook.handle(dict(op='delete', id=name, revision=revision))
                self.assertEqual(caught.exception.code, 'path')
        with self.assertRaises(notebook.NotebookError) as caught:
            notebook.handle(dict(op='delete', id='Gone.md', revision=revision))
        self.assertEqual(caught.exception.code, 'missing')
        self.assertEqual(outside.read_text(), 'untouched')
        self.assertTrue((folder / 'link.md').is_symlink())
        self.assertEqual(self.trashed(), [])
        note = notebook.handle(dict(op='new', title='A', body='text'))
        real = self.vault / 'Real Notes'
        folder.rename(real)
        folder.symlink_to(real)
        with self.assertRaises(notebook.NotebookError):
            notebook.handle(dict(op='delete', id=note['id'], revision=note['revision']))
        self.assertTrue((real / note['id']).exists())

    def test_delete_never_replaces_a_file_that_is_already_in_trash(self):
        first = notebook.handle(dict(op='new', title='First', body='one'))
        path = notebook.notes_dir() / first['id']
        notebook.handle(dict(op='delete', id=first['id'], revision=first['revision']))
        path.write_text('# Second\ntwo')
        second = notebook.handle(dict(op='read', id=first['id']))
        result = notebook.handle(dict(op='delete', id=first['id'], revision=second['revision']))
        stem = first['id'][:-3]
        self.assertEqual(self.trashed(), sorted([first['id'], stem + '.1.md']))
        self.assertIn('one', (self.trash / 'files' / first['id']).read_text())
        self.assertEqual(Path(result['trash']).read_text(), '# Second\ntwo')

    def test_delete_restores_a_version_that_sync_wrote_during_the_move(self):
        note = notebook.handle(dict(op='new', title='A', body='old'))
        path = notebook.notes_dir() / note['id']
        rename = os.rename
        move = notebook.move_exclusive

        def sync_wins(source, target, **kwargs):
            if "dst_dir_fd" in kwargs:
                return move(source, target, **kwargs)
            replacement = path.with_name('incoming.tmp')
            replacement.write_text('newer from sync')
            rename(replacement, path)
            return move(source, target, **kwargs)

        with patch.object(notebook, 'move_exclusive', sync_wins):
            with self.assertRaises(notebook.NotebookError) as caught:
                notebook.handle(dict(op='delete', id=note['id'], revision=note['revision']))
        self.assertEqual(caught.exception.code, 'conflict')
        self.assertEqual(path.read_text(), 'newer from sync')
        self.assertEqual(self.trashed(), [])
        self.assertEqual(list((self.trash / 'info').iterdir()), [])
        self.assertEqual([p.name for p in self.trash.iterdir() if p.name.startswith('.notebook-')], [])

    def test_delete_keeps_both_versions_when_the_name_is_taken_again(self):
        note = notebook.handle(dict(op='new', title='A', body='old'))
        path = notebook.notes_dir() / note['id']
        rename = os.rename
        move = notebook.move_exclusive

        def sync_wins_twice(source, target, **kwargs):
            if "dst_dir_fd" in kwargs:
                return move(source, target, **kwargs)
            replacement = path.with_name('incoming.tmp')
            replacement.write_text('newer from sync')
            rename(replacement, path)
            move(source, target, **kwargs)
            path.write_text('newest from sync')

        with patch.object(notebook, 'move_exclusive', sync_wins_twice):
            with self.assertRaisesRegex(notebook.NotebookError, 'now in Trash'):
                notebook.handle(dict(op='delete', id=note['id'], revision=note['revision']))
        self.assertEqual(path.read_text(), 'newest from sync')
        self.assertEqual((self.trash / 'files' / note['id']).read_text(), 'newer from sync')

    def test_delete_fails_closed_when_trash_or_the_move_is_unavailable(self):
        note = notebook.handle(dict(op='new', title='A', body='text'))
        request = dict(op='delete', id=note['id'], revision=note['revision'])
        unavailable = notebook.NotebookError('trash', 'Trash is not available for this vault. Nothing was deleted.')
        with patch.object(notebook, 'trash_dir', side_effect=unavailable):
            with self.assertRaisesRegex(notebook.NotebookError, 'Nothing was deleted'):
                notebook.handle(request)
        with patch.object(notebook, 'move_exclusive', side_effect=OSError(18, 'Invalid cross-device link')):
            with self.assertRaisesRegex(notebook.NotebookError, 'Nothing was deleted') as caught:
                notebook.handle(request)
        self.assertEqual(caught.exception.code, 'trash')
        self.assertEqual(notebook.handle(dict(op='read', id=note['id']))['revision'], note['revision'])
        self.assertEqual(self.trashed(), [])
        self.assertEqual(list((self.trash / 'info').iterdir()), [])
        with self.assertRaises(notebook.NotebookError):
            notebook.trash_dir(notebook.notes_dir(), -1)
        source = Path(notebook.__file__).read_text()
        body = source[source.index('def trash_note'):source.index('def calculate')]
        self.assertNotIn('unlink(name', body)
        self.assertNotIn('remove(', body)

    def test_delete_is_confirmed_in_the_panel_with_cancel_as_the_default(self):
        bar = Path(__file__).resolve().parents[1] / 'bar'
        surface = (bar / 'Notebook.qml').read_text()
        data = (bar / 'NotebookData.qml').read_text()
        self.assertIn('text: "Move this note to Trash?"', surface)
        self.assertIn('text: root.deleteTarget ? root.deleteTarget.title : ""', surface)
        self.assertIn('Qt.callLater(() => cancelDeleteButton.forceActiveFocus())', surface)
        self.assertIn('Keys.onEscapePressed: root.cancelDelete()', surface)
        self.assertIn('enabled: root.deleteTarget === null && !NotebookData.deleting', surface)
        self.assertEqual(surface.count('NotebookData.remove('), 1)
        self.assertIn('if (target) NotebookData.remove(target.id, target.revision)', surface)
        self.assertIn('if (!opened) { deleteTarget = null; conceal.restart() }', surface)
        self.assertEqual(surface.count('Accessible.name: "Move note to Trash"'), 2)
        self.assertIn('if (note.id === id && (dirty || conflict)) return', data)
        self.assertIn('if (saving || loading) return', data)
        self.assertIn('call({op:"delete", id:id, revision:revision || ""})', data)


if __name__ == '__main__':
    unittest.main()
