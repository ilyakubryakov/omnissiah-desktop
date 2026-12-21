import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'desktop/lib'))
import oninix_shelf as shelf

FAKES = {
    'omasnap': '[ "$1" = --file ] && [ -n "$FAKE_SWAPPY_SKIP" ] || cp "$2" "$ONINIX_SHELF_OUTPUT"',
    'hyprctl': 'echo "[{\\"activeWorkspace\\": {\\"id\\": ${FAKE_WS:-1}}}]"',
    'wl-copy': 'echo "$*" > "$FAKE_LOG/wl-copy.args"; cat > "$FAKE_LOG/wl-copy.data"',
    'notify-send': 'exit 0',
    'tesseract': 'echo "$*" > "$FAKE_LOG/tesseract.args"; printf "%s" "$FAKE_OCR"',
    'swappy': 'while [ $# -gt 0 ]; do case "$1" in -f) src=$2; shift;; -o) out=$2; shift;; esac; shift; done;'
              ' [ -n "$FAKE_SWAPPY_SKIP" ] || cp "$src" "$out"',
}

class ShelfCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.bin, self.log, self.src = base / 'bin', base / 'log', base / 'src'
        for d in (self.bin, self.log, self.src, base / 'run', base / 'home'):
            d.mkdir()
        for name, body in FAKES.items():
            path = self.bin / name
            path.write_text('#!/bin/sh\n' + body + '\n')
            path.chmod(0o755)
        self.home = base / 'home'
        env = patch.dict(os.environ, XDG_RUNTIME_DIR=str(base / 'run'), XDG_STATE_HOME=str(base / 'state'),
                         HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}",
                         FAKE_LOG=str(self.log), ONINIX_SHELF_NOTIFY='0')
        env.start()
        self.addCleanup(env.stop)

    def file(self, name, data=b'x'):
        path = self.src / name
        path.write_bytes(data)
        return path

    def items(self):
        return shelf.listing()['items']

class StorageTest(ShelfCase):
    def test_notification_treats_the_title_and_body_as_positional_arguments(self):
        with patch.dict(os.environ, ONINIX_SHELF_NOTIFY='1'), patch.object(shelf, 'QUIET', False), \
                patch.object(shelf.oninix_notify, 'send') as send:
            shelf.notify('--help', '-Document')
        self.assertEqual(send.call_args.args[-3:], ('--', '--help', '-Document'))

    def test_unique_paths_and_capacity_by_count(self):
        shot = self.file('Screenshot.png')
        first = shelf.add_paths([str(shot)], copy=True)[0]
        second = shelf.add_paths([str(shot)], copy=True)[0]
        self.assertNotEqual(first['path'], second['path'], 'same name, two items, two paths')
        for _ in range(shelf.VISIBLE_MAX):
            shelf.add_paths([str(shot)], copy=True)
        self.assertEqual(len(self.items()), shelf.VISIBLE_MAX)
        self.assertFalse(Path(first['path']).exists(), 'not handed out: the copy goes with its item')

    def test_handed_out_files_survive_eviction_and_remove_until_new_session(self):
        shot = self.file('a.png')
        row = shelf.add_paths([str(shot)], copy=True)[0]
        shelf.handed([row['id']])
        shelf.remove([row['id']])
        self.assertTrue(Path(row['path']).exists(), 'a handed-out path keeps working')
        (Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/session').unlink()
        shelf.listing()
        self.assertFalse(Path(row['path']).exists())

    def test_byte_cap_evicts_oldest_unpinned_copy(self):
        with patch.object(shelf, 'BYTES_MAX', 25):
            a = shelf.add_paths([str(self.file('a.bin', b'1' * 10))], copy=True)[0]
            b = shelf.add_paths([str(self.file('b.bin', b'2' * 10))], copy=True)[0]
            shelf.add_paths([str(self.file('c.bin', b'3' * 10))], copy=True)
            ids = [i['id'] for i in self.items()]
            self.assertNotIn(a['id'], ids)
            self.assertIn(b['id'], ids)

    def test_byte_cap_refuses_when_only_handed_out_files_fill_it(self):
        with patch.object(shelf, 'BYTES_MAX', 15):
            a = shelf.add_paths([str(self.file('a.bin', b'1' * 10))], copy=True)[0]
            shelf.handed([a['id']])
            shelf.remove([a['id']])
            with self.assertRaises(shelf.ShelfError):
                shelf.add_paths([str(self.file('b.bin', b'2' * 10))], copy=True)
            self.assertEqual(self.items(), [])

    def test_references_are_never_deleted_and_old_paths_resolve(self):
        doc = self.file('report.pdf')
        row = shelf.add_paths([str(doc)])[0]
        self.assertFalse(row['owned'])
        shelf.remove([str(doc)])
        self.assertTrue(doc.exists())

    def test_unpinned_expire_after_a_day_pinned_stay(self):
        a = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        b = shelf.add_paths([str(self.file('b.png'))], copy=True)[0]
        pinned = shelf.pin([b['id']])['pinned'][0]
        state = Path(os.environ['XDG_STATE_HOME']) / 'oninix/shelf'
        self.assertTrue(Path(pinned['path']).is_relative_to(state))
        self.assertEqual(oct(Path(pinned['path']).stat().st_mode & 0o777), '0o600')
        self.assertEqual(oct(state.stat().st_mode & 0o777), '0o700')
        self.assertFalse(Path(b['path']).exists(), 'not handed out: the tmpfs copy moved')
        with patch.object(shelf, 'now', return_value=time.time() + shelf.UNPINNED_TTL + 5):
            ids = [i['id'] for i in self.items()]
        self.assertEqual(ids, [b['id']])
        self.assertIsNone(pinned['expires'])

    def test_pins_survive_logout_unpinned_do_not(self):
        a = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        b = shelf.add_paths([str(self.file('b.png'))])[0]
        shelf.pin([a['id']])
        (Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/session').unlink()
        self.assertEqual([i['id'] for i in self.items()], [a['id']])
        shelf.unpin([a['id']])
        (Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/session').unlink()
        self.assertEqual(self.items(), [])
        self.assertTrue(Path(b['path']).exists())

    def test_clear_keeps_pins(self):
        a = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        shelf.add_paths([str(self.file('b.png'))], copy=True)
        shelf.pin([a['id']])
        shelf.remove(['*'])
        self.assertEqual([i['id'] for i in self.items()], [a['id']])

    def test_views_for_the_panel(self):
        shelf.add_paths([str(self.file('a.png'))], copy=True)
        run = Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf'
        old = json.loads((run / 'shelf.json').read_text())
        self.assertIsInstance(old, list)
        self.assertTrue(old[0]['path'].endswith('/a.png'))
        view = json.loads((run / 'view.json').read_text())
        self.assertEqual(view['capacity']['max_items'], shelf.VISIBLE_MAX)

    def test_clipboard_watcher_skips_shelf_files(self):
        row = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        self.assertEqual(shelf.add_clip(Path(row['path']).as_uri().encode()), [])
        doc = self.file('b c.pdf')
        self.assertEqual(shelf.add_clip(doc.as_uri().encode())[0]['origin'], 'clipboard')

    def test_migrates_the_old_runtime_list(self):
        run = Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf'
        run.mkdir(parents=True)
        old = self.file('old.pdf')
        (run / 'shelf.json').write_text(json.dumps([{'path': str(old), 'owned': False}]))
        self.assertEqual([i['path'] for i in self.items()], [str(old)])

class TextAndDropTest(ShelfCase):
    def test_text_tile_preview_and_copy(self):
        row = shelf.add_text(b'kubectl get pods -A\n', name='cmd')
        self.assertEqual((row['kind'], row['name'], row['sensitive']), ('text', 'cmd.txt', False))
        self.assertEqual(row['text'], 'kubectl get pods -A\n')
        shelf.copy([row['id']])
        self.assertEqual((self.log / 'wl-copy.data').read_bytes(), b'kubectl get pods -A\n')
        self.assertNotIn('--sensitive', (self.log / 'wl-copy.args').read_text())

    def test_secret_text_is_hidden_and_copied_sensitive(self):
        for secret in (b'password: hunter2hunter2', b'ghp_' + b'a1' * 20, b'Xk9#mP2qLz7wR4tY'):
            row = shelf.add_text(secret)
            self.assertTrue(row['sensitive'], secret)
            self.assertIsNone(row['preview'])
            self.assertIsNone(row['text'])
        shelf.copy([row['id']])
        self.assertIn('--sensitive', (self.log / 'wl-copy.args').read_text())
        with self.assertRaises(shelf.NeedsConfirm):
            shelf.pin([row['id']])
        shelf.pin([row['id']], confirm=True)

    def test_plain_words_are_not_secret(self):
        self.assertFalse(shelf.looks_secret('Meeting notes for Monday'))
        self.assertFalse(shelf.looks_secret('https://example.com/a/b?c=1'))

    def test_drop_uri_list_files_and_links(self):
        a = self.file('a b.png')
        data = '\r\n'.join(['# comment', a.as_uri(), 'https://example.com/page', 'mailto:x@y']).encode()
        rows = shelf.add_uri_list(data)
        self.assertEqual([r['kind'] for r in rows], ['image', 'text'])
        self.assertEqual(rows[0]['path'], str(a))
        self.assertEqual(rows[1]['text'], 'https://example.com/page\n')

    def test_drop_image_bytes_via_dispatch(self):
        result = shelf.dispatch(['add', '--data', 'image/png'], stdin=io.BytesIO(b'\x89PNG data'))
        row = result['added'][0]
        self.assertTrue(row['name'].endswith('.png'))
        self.assertEqual(Path(row['path']).read_bytes(), b'\x89PNG data')
        with self.assertRaises(shelf.ShelfError):
            shelf.dispatch(['add', '--data', 'application/zip'], stdin=io.BytesIO(b'PK'))

class NewActions(ShelfCase):
    def test_screenshot_bytes_and_collection_survive_pin(self):
        result = shelf.dispatch(['add', '--origin', 'screenshot', '--data', 'image/png'], stdin=io.BytesIO(b'pixels'))
        row = result['added'][0]
        self.assertEqual(row['origin'], 'screenshot')
        shelf.dispatch(['collect', '--name', 'Research', row['id']])
        pinned = self.items()[0]
        self.assertTrue(pinned['pinned'])
        self.assertEqual(pinned['collection'], 'Research')
        self.assertEqual(Path(pinned['path']).read_bytes(), b'pixels')
        shelf.unpin([row['id']])
        self.assertIsNone(self.items()[0]['collection'])

    def test_conversion_keeps_source_and_inherits_privacy(self):
        row = shelf.add_paths([str(self.file('Picture.png', b'original'))], copy=True, sensitive=True)[0]
        with patch('oninix_shelf_actions.generate', side_effect=lambda op, src, dest: dest.write_bytes(b'converted')):
            new = shelf.dispatch(['convert', row['id'], '--format', 'webp'])['item']
        self.assertEqual(new['sources'], [row['id']])
        self.assertTrue(new['sensitive'])
        self.assertEqual(Path(row['path']).read_bytes(), b'original')
        self.assertEqual(Path(new['path']).read_bytes(), b'converted')

class ExportTest(ShelfCase):

    def test_save_by_type_and_history(self):
        pic = shelf.add_paths([str(self.file('p.png'))], copy=True)[0]
        doc = shelf.add_paths([str(self.file('d.pdf'))], copy=True)[0]
        saved = {d['id']: d['path'] for d in shelf.save([pic['id'], doc['id']])['saved']}
        self.assertEqual(Path(saved[pic['id']]).parent, self.home / 'Pictures/Screenshots')
        self.assertEqual(Path(saved[doc['id']]).parent, self.home / 'Documents')
        again = shelf.save([pic['id']])['saved'][0]['path']
        self.assertTrue(again.endswith('p (2).png'))
        shelf.remove(['*'])
        past = {h['id']: h for h in shelf.history()['history']}
        self.assertEqual(past[pic['id']]['path'], again)
        self.assertEqual(past[pic['id']]['thumb'], again)
        self.assertEqual([h['id'] for h in shelf.search('p.png')['history']], [pic['id']])
        back = shelf.readd(pic['id'])[0]
        self.assertEqual(back['path'], again)

class StackTest(ShelfCase):
    def test_stack_members_and_actions(self):
        a = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        b = shelf.add_paths([str(self.file('b.log'))], copy=True)[0]
        made = shelf.stack([a['id'], b['id']], name='Bug 42')
        self.assertEqual((made['name'], made['count']), ('Bug 42', 2))
        self.assertEqual(made['uri_list'].count('\r\n'), 2)
        shelf.copy([made['id']])
        self.assertIn('text/uri-list', (self.log / 'wl-copy.args').read_text())
        shelf.pin([made['id']])
        self.assertTrue(shelf.listing()['stacks'][0]['pinned'])
        shelf.unstack(made['id'])
        self.assertEqual(shelf.listing()['stacks'], [])

class OcrEditTest(ShelfCase):
    def test_ocr_copies_and_adds_a_linked_tile(self):
        row = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        with patch.dict(os.environ, FAKE_OCR='Error 42\nat line 7'):
            result = shelf.ocr(row['id'], tile=True)
        self.assertEqual((self.log / 'wl-copy.data').read_text(), 'Error 42\nat line 7')
        self.assertIn('-l eng+rus', (self.log / 'tesseract.args').read_text())
        self.assertEqual(result['item']['parent'], row['id'])
        self.assertEqual(result['item']['origin'], 'ocr')
        self.assertNotIn('text', {k for k, v in result.items() if isinstance(v, str)})

    def test_ocr_needs_a_picture_and_text(self):
        doc = shelf.add_paths([str(self.file('a.pdf'))], copy=True)[0]
        with self.assertRaises(shelf.ShelfError):
            shelf.ocr(doc['id'])
        pic = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        with patch.dict(os.environ, FAKE_OCR=''):
            with self.assertRaises(shelf.ShelfError):
                shelf.ocr(pic['id'])

    def test_edit_makes_a_new_linked_copy(self):
        row = shelf.add_paths([str(self.file('Shot.png', b'pixels'))], copy=True)[0]
        new = shelf.edit(row['id'])['item']
        self.assertEqual((new['name'], new['parent'], new['origin']), ('Shot (edited).png', row['id'], 'edit'))
        self.assertNotEqual(new['path'], row['path'])
        self.assertEqual(Path(row['path']).read_bytes(), b'pixels', 'the original is untouched')
        with patch.dict(os.environ, FAKE_SWAPPY_SKIP='1'):
            self.assertIsNone(shelf.edit(row['id'])['item'])

class ShelfRegressionTest(ShelfCase):

    def test_adding_a_shelf_path_returns_the_existing_item(self):
        row = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        for copy in (False, True):
            again = shelf.add_paths([row['path']], copy=copy)[0]
            self.assertEqual(again['id'], row['id'])
        self.assertEqual(len(self.items()), 1)
        again = shelf.add_uri_list(Path(row['path']).as_uri().encode())[0]
        self.assertEqual(again['id'], row['id'])
        shelf.remove([row['id']])
        with self.assertRaises(shelf.ShelfError):
            shelf.add_paths([row['path']])

    def test_refused_add_deletes_nothing(self):
        with patch.object(shelf, 'BYTES_MAX', 25):
            a = shelf.add_paths([str(self.file('a.bin', b'1' * 10))], copy=True)[0]
            b = shelf.add_paths([str(self.file('b.bin', b'2' * 10))], copy=True)[0]
            shelf.handed([b['id']])
            shelf.remove([b['id']])
            with self.assertRaises(shelf.ShelfError):
                shelf.add_paths([str(self.file('c.bin', b'3' * 20))], copy=True)
            self.assertTrue(Path(a['path']).exists(), 'the evictable copy is still there')
            self.assertEqual([i['id'] for i in self.items()], [a['id']])
            items_dir = Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/items'
            self.assertEqual(len(list(items_dir.iterdir())), 2, 'no leftover folder from the refused copy')

    def test_parallel_saves_never_share_a_name(self):
        import threading
        row = shelf.add_paths([str(self.file('p.png', b'pic'))], copy=True)[0]
        folder = self.home / 'out'
        results = []
        threads = [threading.Thread(target=lambda: results.append(shelf.export_copy(row['path'], folder, 'p.png')))
                   for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len({str(p) for p in results}), 8)
        self.assertTrue(all(p.read_bytes() == b'pic' for p in results))

    def test_orphan_folders_are_swept(self):
        items_dir = Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/items'
        row = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        orphan, pending = items_dir / 'deadbeef', items_dir / 'pending-cafe'
        for folder in (orphan, pending):
            folder.mkdir()
            (folder / 'x.png').write_bytes(b'x')
        old = time.time() - shelf.ORPHAN_AGE - 60
        os.utime(orphan, (old, old)); os.utime(pending, (old, old))
        shelf.listing()
        self.assertFalse(orphan.exists())
        self.assertTrue(pending.exists(), 'an edit may still be open')
        self.assertTrue(Path(row['path']).exists())
        older = time.time() - shelf.PENDING_AGE - 60
        os.utime(pending, (older, older))
        shelf.listing()
        self.assertFalse(pending.exists())

    def test_search_query_from_stdin_and_masked_history(self):
        shelf.add_text(b'needle in text', name='plain')
        secret = shelf.add_text(b'password: hunter2hunter2', name='bank login')
        found = shelf.dispatch(['search', '--stdin'], stdin=io.BytesIO(b'needle'))
        self.assertEqual([r['name'] for r in found['items']], ['plain.txt'])
        names = {h['id']: h['name'] for h in shelf.history()['history']}
        self.assertEqual(names[secret['id']], 'Sensitive item')
        stored = (Path(os.environ['XDG_STATE_HOME']) / 'oninix/shelf/history.json').read_text()
        self.assertNotIn('bank login', stored)

class ShelfTransactionsTest(ShelfCase):

    def test_multi_add_is_one_transaction(self):
        with patch.object(shelf, 'BYTES_MAX', 25):
            a = shelf.add_paths([str(self.file('a.bin', b'1' * 10))], copy=True)[0]
            kept = shelf.add_paths([str(self.file('k.bin', b'2' * 10))], copy=True)[0]
            shelf.handed([kept['id']])
            shelf.remove([kept['id']])
            with self.assertRaises(shelf.ShelfError):
                shelf.add_paths([str(self.file('b.bin', b'3' * 5)), str(self.file('c.bin', b'4' * 20))], copy=True)
            self.assertTrue(Path(a['path']).exists(), 'nothing evicted for a refused batch')
            self.assertEqual([i['id'] for i in self.items()], [a['id']])
            items_dir = Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/items'
            self.assertEqual(sorted(p.name for p in items_dir.iterdir()), sorted([a['id'], kept['id']]))

    def test_failure_while_copying_leaves_no_pending_copies(self):
        a = self.file('a.bin')
        real = shelf._copy_in
        calls = []

        def flaky(shelf_, source, item_id, name=None):
            calls.append(source)
            if len(calls) == 2:
                raise OSError('disk')
            return real(shelf_, source, item_id, name)
        with patch.object(shelf, '_copy_in', flaky):
            with self.assertRaises(OSError):
                shelf.add_paths([str(a), str(self.file('b.bin'))], copy=True)
        items_dir = Path(os.environ['XDG_RUNTIME_DIR']) / 'oninix-desktop/shelf/items'
        self.assertEqual(list(items_dir.iterdir()), [])
        self.assertEqual(self.items(), [])

class QuietTest(ShelfCase):
    def test_quiet_silences_success_notices_too(self):
        row = shelf.add_paths([str(self.file('p.png'))], copy=True)[0]
        shown = []
        with patch.object(shelf.subprocess, 'run', wraps=shelf.subprocess.run) as spy, \
                patch.dict(os.environ, ONINIX_SHELF_NOTIFY='1', FAKE_OCR='text'):
            for command in (['save', row['id']], ['ocr', row['id']]):
                with patch('sys.stdout', io.StringIO()):
                    self.assertEqual(shelf.main(command + ['--quiet']), 0)
            shown = [c for c in spy.call_args_list if 'notify-send' in str(c.args[0][0])]
            self.assertEqual(shown, [])
            with patch('sys.stdout', io.StringIO()):
                shelf.main(['save', row['id']])
            shown = [c for c in spy.call_args_list if 'notify-send' in str(c.args[0][0])]
            self.assertEqual(len(shown), 1, 'without --quiet the notice stays')
            shelf.QUIET = False

class ShelfPrivacyTest(ShelfCase):

    def stub(self, name, body):
        path = self.bin / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def clipboard(self, text, types='text/plain\n', types_after=None):
        (self.log / 'types1').write_text(types)
        (self.log / 'types2').write_text(types if types_after is None else types_after)
        (self.log / 'clip').write_text(text)
        self.stub('wl-paste', 'case "$1" in --list-types) if [ -e "$FAKE_LOG/listed" ]; then '
                  'cat "$FAKE_LOG/types2"; else touch "$FAKE_LOG/listed"; cat "$FAKE_LOG/types1"; fi;; '
                  '*) echo read >> "$FAKE_LOG/reads"; cat "$FAKE_LOG/clip";; esac')

    def test_ocr_of_a_sensitive_picture_stays_sensitive(self):
        row = shelf.add_paths([str(self.file('a.png'))], copy=True, sensitive=True)[0]
        with patch.dict(os.environ, FAKE_OCR='meeting at noon'):
            result = shelf.ocr(row['id'], tile=True)
        self.assertIn('--sensitive', (self.log / 'wl-copy.args').read_text())
        self.assertTrue(result['sensitive'] and result['item']['sensitive'])
        self.assertIsNone(result['item']['preview'])

    def test_add_text_from_clipboard(self):
        self.clipboard('a note to keep')
        row = shelf.dispatch(['add-text', '--from-clipboard'])['added'][0]
        self.assertEqual(Path(row['path']).read_text(), 'a note to keep')
        self.assertEqual((row['origin'], row['sensitive']), ('clipboard', False))

    def test_add_text_from_clipboard_refuses_password_manager_copies(self):
        self.clipboard('hunter2', types='text/plain\nx-kde-passwordManagerHint\n')
        with self.assertRaises(shelf.ShelfError):
            shelf.dispatch(['add-text', '--from-clipboard'])
        self.assertFalse((self.log / 'reads').exists(), 'a hinted copy is never read')
        (self.log / 'listed').unlink()
        self.clipboard('swapped', types_after='text/plain\nx-kde-passwordManagerHint\n')
        with self.assertRaises(shelf.ShelfError):
            shelf.dispatch(['add-text', '--from-clipboard'])
        self.assertEqual(self.items(), [])

    def test_unpin_and_repin_never_leave_a_private_copy_in_items(self):
        row = shelf.add_paths([str(self.file('note.png', b'secret pixels'))], copy=True, sensitive=True)[0]
        pinned = shelf.pin([row['id']], confirm=True)['pinned'][0]
        self.assertTrue(Path(pinned['path']).is_relative_to(shelf.state_dir() / 'private'))
        shelf.unpin([row['id']])
        back = self.items()[0]
        self.assertTrue(Path(back['path']).is_relative_to(shelf.runtime_dir()), 'unpinned: back to tmpfs')
        self.assertFalse(Path(pinned['path']).exists(), 'no disk copy after unpin')
        again = shelf.pin([row['id']], confirm=True)['pinned'][0]
        self.assertTrue(Path(again['path']).is_relative_to(shelf.state_dir() / 'private'))
        on_disk = [p for p in (shelf.state_dir() / 'items').rglob('*') if p.is_file()]
        self.assertEqual(on_disk, [])
        self.assertEqual(Path(again['path']).read_bytes(), b'secret pixels')

    def test_old_private_pin_in_items_moves_and_orphans_go_at_once(self):
        plain = shelf.add_paths([str(self.file('a.png'))], copy=True)[0]
        pinned = shelf.pin([plain['id']])['pinned'][0]
        self.assertTrue(Path(pinned['path']).is_relative_to(shelf.state_dir() / 'items'))
        model = shelf.state_dir() / 'shelf.json'
        data = json.loads(model.read_text())
        data['items'][0]['sensitive'] = True
        model.write_text(json.dumps(data))
        orphan = shelf.state_dir() / 'items' / 'deadbeef'
        orphan.mkdir()
        (orphan / 'old.png').write_bytes(b'x')
        history = json.loads((shelf.state_dir() / 'history.json').read_text())
        history.append({'id': 'deadbeef', 'sensitive': True, 'saved_to': []})
        (shelf.state_dir() / 'history.json').write_text(json.dumps(history))
        row = self.items()[0]
        self.assertTrue(Path(row['path']).is_relative_to(shelf.state_dir() / 'private'))
        self.assertFalse(Path(pinned['path']).exists())
        self.assertFalse(orphan.exists())

    def test_passwords_starting_with_a_slash_or_tilde_are_secret(self):
        for secret in ('/Xk9#mPq2vL7zR', '~Xk9#mPq2vL7zR', '~/Ab#9xQ7pLm2', '/aB/Xk9#mPq2vL7zR'):
            self.assertTrue(shelf.looks_secret(secret), secret)
        for path in ('/opt/Projects/My-File_2.txt', '~/Downloads/Report-2026.pdf', str(self.src)):
            self.assertFalse(shelf.looks_secret(path), path)

    def test_export_never_shows_a_partial_file_under_its_name(self):
        row = shelf.add_paths([str(self.file('big.bin', b'1' * 4096))], copy=True)[0]
        folder = self.home / 'Documents'
        seen = []
        real = shelf.shutil.copyfileobj

        def spy(source, target):
            seen.extend(p.name for p in folder.iterdir())
            real(source, target)
        with patch.object(shelf.shutil, 'copyfileobj', spy):
            shelf.save([row['id']])
        self.assertTrue(seen and all(name.startswith('.') and name.endswith('.part') for name in seen), seen)
        self.assertEqual((folder / 'big.bin').read_bytes(), b'1' * 4096)

if __name__ == '__main__':
    unittest.main()
