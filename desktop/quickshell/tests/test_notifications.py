#!/usr/bin/env python3
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
BIN = ROOT / 'desktop/bin'
sys.path.insert(0, str(ROOT / 'desktop/lib'))
import oninix_notify
import oninix_store
from oninix_desktop import cli as desktop_cli
from oninix_desktop import common as desktop_common
from oninix_desktop import modes as desktop_modes

DAY = 86400

def note(app='Slack', summary='Hi', body='text', **extra):
    return dict({'app_name': app, 'summary': summary, 'body': body, 'urgency': 'normal'}, **extra)

class Private(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        (self.dir / 'run').mkdir(mode=0o700)
        self.ipc_log = self.dir / 'ipc.log'
        self.ipc_reply = self.dir / 'ipc.reply'
        stub = self.dir / 'ipc'
        stub.write_text('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "{log}"\n[ -r "{reply}" ] || exit 1\ncat "{reply}"\n'
                        .format(log=self.ipc_log, reply=self.ipc_reply))
        stub.chmod(0o700)
        env = patch.dict(os.environ, {'XDG_STATE_HOME': str(self.dir / 'state'), 'XDG_RUNTIME_DIR': str(self.dir / 'run'),
                                      'ONINIX_NOTIFY_IPC': str(stub), 'PYTHONDONTWRITEBYTECODE': '1'})
        env.start()
        self.addCleanup(env.stop)

    def serve_process(self, *, new_panel=False):
        stub_dir = self.dir / 'stub-bin'
        stub_dir.mkdir(exist_ok=True)
        busctl = stub_dir / 'busctl'
        busctl.write_text(f'#!{sys.executable}\n'
                          'import os, pathlib, sys\n'
                          'if sys.argv[-3] == "GetNameOwner":\n'
                          '    print(\'s ":1.61"\')\n'
                          'elif sys.argv[-3] == "GetConnectionUnixProcessID":\n'
                          '    state = pathlib.Path(os.environ["XDG_STATE_HOME"])\n'
                          '    stat = pathlib.Path(f"/proc/{os.getppid()}/stat").read_text()\n'
                          '    pid = stat.rsplit(")", 1)[1].split()[1]\n'
                          '    print("u", "1" if (state / "foreign-owner").exists() else pid)\n'
                          'else:\n'
                          '    sys.exit(1)\n')
        busctl.chmod(0o700)
        env = dict(os.environ, PATH=f'{stub_dir}:{os.environ["PATH"]}')
        argv = [sys.executable, str(BIN / 'oninix-store'), 'serve']
        if new_panel:
            argv = [sys.executable, '-c', 'import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))', *argv]
        return subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)

    def store(self):
        store = oninix_store.Store()
        self.addCleanup(store.close)
        return store

    def ipc_calls(self):
        return self.ipc_log.read_text().splitlines() if self.ipc_log.exists() else []

    def panel(self, reply):
        self.ipc_reply.write_text(reply)

class StoreTest(Private):
    def test_database_is_private_wal_and_versioned(self):
        store = self.store()
        path = oninix_store.default_path()
        self.assertEqual(path, self.dir / 'state/oninix/store/desktop.sqlite3')
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(store.db.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
        self.assertEqual(store.db.execute('PRAGMA foreign_keys').fetchone()[0], 1)
        self.assertEqual(store.db.execute('PRAGMA busy_timeout').fetchone()[0], oninix_store.BUSY_MS)
        self.assertEqual(store.db.execute('PRAGMA user_version').fetchone()[0], oninix_store.SCHEMA_VERSION)
        self.assertTrue(store.integrity())

    def test_migration_runs_once_and_keeps_rows_on_reopen(self):
        first = oninix_store.Store()
        epoch = first.begin_epoch('a')
        row = first.arrive(epoch, 1, note(), 'normal')
        identity = first.database_id()
        first.close()
        again = self.store()
        self.assertEqual(again.get(row['row'])['summary'], 'Hi')
        self.assertEqual(again.database_id(), identity)
        self.assertFalse(again.recreated)
        again.db.execute(f'PRAGMA user_version = {oninix_store.SCHEMA_VERSION + 1}')
        newer = self.store()
        self.assertEqual(newer.get(row['row'])['summary'], 'Hi')

    def test_v1_migration_does_not_invent_metadata_for_replaced_events(self):
        path = oninix_store.default_path()
        path.parent.mkdir(parents=True)
        db = sqlite3.connect(path)
        try:
            db.executescript(oninix_store.SCHEMA + """
                PRAGMA user_version = 1;
                INSERT INTO server_epoch VALUES (1, 'panel', 100);
                INSERT INTO notification (row_id, server_epoch, wire_id, app, urgency, summary, tier,
                                          created_at, updated_at, body_event)
                VALUES (1, 1, 7, 'App', 'normal', 'New title', 'important', 100, 200, 2);
                INSERT INTO notification_event (event_id, notification_id, kind, at)
                VALUES (1, 1, 'arrive', 100), (2, 1, 'replace', 200);
                INSERT INTO notification_body (event_id, body)
                VALUES (1, 'Old body'), (2, 'New body');
            """)
        finally:
            db.close()
        store = self.store()
        previous, current = store.events()
        self.assertEqual((previous['body'], previous['summary'], previous['metadata_available']),
                         ('Old body', None, False))
        self.assertEqual((current['body'], current['summary'], current['metadata_available']),
                         ('New body', 'New title', True))
        self.assertEqual(store.get(1)['received_ms'], 200_000)

    def test_replacement_keeps_the_row_and_every_arrival_event(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        first = store.arrive(epoch, 7, note(body='one', actions={'default': 'Open'}), 'normal', now=100)
        store.mark_seen()
        second = store.arrive(epoch, 7, note(summary='Hi again', body='two'), 'important', now=200)
        self.assertEqual(second['row'], first['row'])
        self.assertEqual((second['summary'], second['body'], second['tier'], second['time'], second['created']),
                         ('Hi again', 'two', 'important', 200, 100))
        self.assertFalse(second['seen'])
        self.assertEqual(second['actions'], {})
        self.assertEqual([(e['kind'], e['body'], e['id']) for e in store.events(after=0)],
                         [('arrive', 'one', 7), ('replace', 'two', 7)])
        self.assertEqual([(e['summary'], e['tier'], e['metadata_available']) for e in store.events()],
                         [('Hi', 'normal', True), ('Hi again', 'important', True)])

    def test_carried_notification_is_not_a_new_arrival(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        row = store.arrive(epoch, 3, note(received_ms=99_950), 'normal', now=100)
        same = store.arrive(epoch, 3, note(), 'normal', carried=True, now=500)
        self.assertEqual((same['row'], same['time'], same['received_ms']), (row['row'], 100, 99_950))
        self.assertEqual(len(store.events(after=0)), 1)
        late = store.arrive(epoch, 4, note(summary='Late'), 'normal', carried=True, now=600)
        self.assertEqual(late['summary'], 'Late')

    def test_hot_reload_carries_a_replacement_that_missed_the_flush(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        before = store.arrive(epoch, 3, note(summary='Old', received_ms=100_000), 'normal', now=100)
        payload = note(summary='New', actions={'open': 'Open'}, received_ms=200_000)
        after = store.arrive(epoch, 3, payload, 'normal', carried=True, now=201)
        same = store.arrive(epoch, 3, payload, 'normal', carried=True, now=250)
        self.assertEqual((after['row'], same['row']), (before['row'], before['row']))
        self.assertEqual(same['received_ms'], 200_000)
        self.assertEqual([(event['kind'], event['summary']) for event in store.events()],
                         [('arrive', 'Old'), ('replace', 'New')])
        payload['received_ms'] = 300_000
        renewed = store.arrive(epoch, 3, payload, 'normal', carried=True, now=301)
        self.assertEqual(renewed['received_ms'], 300_000)
        self.assertEqual(len(store.events()), 3)

    def test_hidden_tier_is_never_stored(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        self.assertIsNone(store.arrive(epoch, 1, note(app='Noise'), 'hidden'))
        self.assertEqual(store.db.execute('SELECT COUNT(*) FROM notification').fetchone()[0], 0)
        self.assertEqual(store.events(after=0), [])
        shown = store.arrive(epoch, 2, note(), 'normal')
        self.assertIsNone(store.arrive(epoch, 2, note(body='again'), 'hidden'))
        self.assertTrue(store.get(shown['row'])['hidden'])
        self.assertTrue(store.get(shown['row'])['closed'])
        self.assertTrue(store.get(shown['row'])['seen'])
        self.assertEqual(store.get(shown['row'])['body'], 'text')

    def test_history_is_closed_rows_newest_close_first_with_a_view_limit(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        for wire in range(1, 41):
            store.arrive(epoch, wire, note(summary=f'n{wire}'), 'normal', now=wire)
        self.assertEqual(store.history(), [])
        for wire in range(1, 36):
            self.assertTrue(store.close_notification(epoch, wire, 'expired', now=100 + wire))
        history = store.history()
        self.assertEqual(len(history), oninix_store.HISTORY_LIMIT)
        self.assertEqual([r['summary'] for r in history[:2]], ['n35', 'n34'])
        self.assertEqual({r['close_reason'] for r in history}, {'expired'})
        self.assertEqual(len(store.open_rows(epoch)), 5)
        self.assertFalse(store.close_notification(epoch, 1, 'dismissed'))   # closed already
        self.assertFalse(store.close_notification(epoch, 99, 'dismissed'))  # never seen
        self.assertEqual(store.last_closed()['summary'], 'n35')
        self.assertEqual(store.last_closed(exclude=[history[0]['row']])['summary'], 'n34')

    def test_seen_and_hidden_marks_are_on_rows_and_survive_a_new_server(self):
        store = self.store()
        old = store.begin_epoch('panel-1')
        kept = store.arrive(old, 1, note(summary='kept'), 'normal')
        gone = store.arrive(old, 2, note(summary='gone'), 'normal')
        live = store.arrive(old, 3, note(summary='was live', actions={'default': 'Open'}), 'normal')
        store.close_notification(old, 1, 'expired')
        store.close_notification(old, 2, 'dismissed')
        store.mark_seen()
        store.hide([gone['row']])
        new = store.begin_epoch('panel-2')
        self.assertNotEqual(new, old)
        fresh = store.arrive(new, 1, note(summary='fresh'), 'normal')
        self.assertNotEqual(fresh['row'], kept['row'])
        self.assertTrue(store.get(kept['row'])['seen'])
        self.assertTrue(store.get(gone['row'])['hidden'])
        dead = store.get(live['row'])
        self.assertEqual((dead['closed'], dead['close_reason']), (True, 'server-gone'))
        self.assertEqual([r['summary'] for r in store.open_rows(new)], ['fresh'])
        self.assertEqual({r['summary'] for r in store.history()}, {'kept', 'was live'})
        self.assertEqual(store.find(store.latest_epoch(), 1)['summary'], 'fresh')
        self.assertEqual(store.begin_epoch('panel-2'), new)

    def test_same_server_reconciles_rows_whose_close_was_missed(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        for wire in (1, 2, 3):
            store.arrive(epoch, wire, note(summary=str(wire)), 'normal')
        self.assertEqual(store.begin_epoch('a', live=[2]), epoch)
        self.assertEqual([r['wire'] for r in store.open_rows(epoch)], [2])
        self.assertEqual({r['close_reason'] for r in store.history()}, {'unknown'})

    def test_clear_hides_everything_but_later_arrivals_show(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        store.arrive(epoch, 1, note(), 'normal')
        store.close_notification(epoch, 1, 'expired')
        store.arrive(epoch, 2, note(), 'normal')
        store.hide_all()
        self.assertEqual((store.history(), store.open_rows(epoch)), ([], []))
        store.arrive(epoch, 3, note(summary='new'), 'normal')
        self.assertEqual([r['summary'] for r in store.open_rows(epoch)], ['new'])
        self.assertEqual(len(store.events(after=0)), 3)

    def test_do_not_disturb_is_stored_with_an_optional_end(self):
        store = self.store()
        self.assertEqual(store.modes()['do-not-disturb'], {'on': False, 'until': None, 'revision': 0})
        store.set_mode('do-not-disturb', True, until=1000, now=10)
        self.assertEqual(store.modes(now=999)['do-not-disturb'], {'on': True, 'until': 1000.0, 'revision': 1})
        self.assertFalse(store.modes(now=1000)['do-not-disturb']['on'])
        store.set_mode('do-not-disturb', True)
        self.assertEqual(self.store().modes()['do-not-disturb'], {'on': True, 'until': None, 'revision': 2})
        for name in ('gaming', 'fullscreen-quiet'):
            with self.assertRaises(ValueError):
                store.set_mode(name, True)
        self.assertEqual(store.change_seq('modes'), 2)

    def test_two_toggles_read_and_write_the_same_revision_transaction(self):
        store = self.store()
        barrier = threading.Barrier(2)

        def toggle():
            conn = oninix_store.Store(create=False)
            try:
                barrier.wait(timeout=3)
                return conn.set_mode('do-not-disturb', None)
            finally:
                conn.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: toggle(), range(2)))
        self.assertEqual(sorted((r['revision'], r['on']) for r in results), [(1, True), (2, False)])
        self.assertEqual(store.modes()['do-not-disturb']['revision'], 2)

    def test_cursor_reads_after_the_last_commit_and_never_moves_back(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        for wire in (1, 2, 3):
            store.arrive(epoch, wire, note(summary=str(wire), body=f'body {wire}'), 'normal')
        events = store.events('reader')
        self.assertEqual([e['body'] for e in events], ['body 1', 'body 2', 'body 3'])
        self.assertEqual(store.events('reader'), events)  # reading alone moves nothing
        store.commit('reader', events[1]['event'])
        self.assertEqual([e['summary'] for e in store.events('reader')], ['3'])
        store.commit('reader', events[0]['event'])
        self.assertEqual(store.cursor('reader'), events[1]['event'])
        self.assertEqual(len(store.events('other')), 3)
        self.assertEqual(len(store.events('reader', limit=0)), 0)

    def test_pruning_follows_the_feed_retention_and_spares_open_rows(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        now = 100 * DAY
        old = store.arrive(epoch, 1, note(summary='old'), 'normal', now=now - 22 * DAY)
        store.close_notification(epoch, 1, 'expired', now=now - 22 * DAY)
        waiting = store.arrive(epoch, 2, note(summary='still open'), 'critical', now=now - 30 * DAY)
        recent = store.arrive(epoch, 3, note(summary='recent'), 'normal', now=now - 20 * DAY)
        store.close_notification(epoch, 3, 'expired', now=now - 20 * DAY)
        self.assertEqual(oninix_store.KEEP_DAYS, 21)
        self.assertEqual(store.prune(now=now), 1)
        self.assertIsNone(store.get(old['row']))
        self.assertIsNotNone(store.get(waiting['row']))
        self.assertIsNotNone(store.get(recent['row']))
        self.assertEqual({e['summary'] for e in store.events(after=0)}, {'still open', 'recent'})
        self.assertEqual(store.db.execute('SELECT COUNT(*) FROM notification_body').fetchone()[0], 2)
        self.assertEqual(store.retention_gap('late-reader'), 1)
        store.commit('experienced-reader', 1)
        self.assertEqual(store.retention_gap('experienced-reader'), 0)
        self.assertTrue(store.integrity())

    def test_cli_write_gets_through_while_the_serve_child_holds_the_database(self):
        child = self.serve_process()
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.addCleanup(child.stdin.close)

        def ask(request):
            child.stdin.write(json.dumps(request) + '\n')
            child.stdin.flush()
            return json.loads(child.stdout.readline())
        key = ask({'id': 1, 'op': 'claim'})['key']
        self.assertTrue(ask({'id': 2, 'op': 'hello', 'key': key, 'live': []})['ready'])
        for wire in range(1, 30):
            self.assertTrue(ask({'id': wire + 2, 'op': 'arrive', 'operation': str(wire),
                                 'note': dict(note(), wire=wire)})['stored'])
            oninix_notify.set_mode('do-not-disturb', wire % 2 == 1)
        self.assertEqual(ask({'id': 99, 'op': 'modes'})['do-not-disturb'], True)
        self.assertEqual(len(self.store().open_rows(1)), 29)
        blocker = self.store()
        blocker.db.execute('BEGIN IMMEDIATE')
        with patch.object(oninix_store, 'BUSY_MS', 50), self.assertRaises(oninix_notify.Unavailable):
            oninix_notify.set_mode('do-not-disturb', False)
        blocker.db.execute('ROLLBACK')

    def test_readers_never_create_or_replace_the_database(self):
        path = oninix_store.default_path()
        self.assertEqual(oninix_notify.history(), [])
        self.assertEqual(oninix_notify.modes(), ['default'])
        check = [sys.executable, str(BIN / 'oninix-store'), 'check']
        self.assertEqual(subprocess.run(check, text=True, capture_output=True).stdout.strip(), 'missing')
        self.assertFalse(path.parent.exists())
        path.parent.mkdir(parents=True)
        garbled = b'this is not a database' * 100
        path.write_bytes(garbled)
        self.assertEqual(oninix_notify.history(), [])
        self.assertEqual(oninix_notify.modes(), ['default'])
        self.assertEqual(subprocess.run(check, text=True, capture_output=True).stdout.strip(), 'damaged')
        self.assertEqual(path.read_bytes(), garbled)
        self.assertEqual(list(path.parent.iterdir()), [path])
        path.unlink()
        path.parent.rmdir()
        path.parent.write_text('in the way')
        self.assertIsNone(oninix_notify.open_store())
        self.assertEqual(oninix_notify.history(), [])
        self.assertEqual(oninix_notify.modes(), ['default'])
        self.assertIsNone(oninix_notify.lookup('r1'))
        with self.assertRaises(oninix_notify.Unavailable):
            oninix_notify.set_mode('do-not-disturb', True)

    def test_readers_of_an_idle_store_do_not_create_wal_sidecars(self):
        store = self.store()
        path = store.path
        store.close()
        before = set(path.parent.iterdir())
        self.assertEqual(oninix_notify.history(), [])
        self.assertEqual(oninix_notify.modes(), ['default'])
        check = [sys.executable, str(BIN / 'oninix-store'), 'check']
        self.assertEqual(subprocess.run(check, text=True, capture_output=True).stdout.strip(), 'ok')
        self.assertEqual(set(path.parent.iterdir()), before)

    def test_idle_readers_share_an_immutable_lease(self):
        store = self.store()
        store.close()
        with patch.object(oninix_store, 'BUSY_MS', 50):
            first = oninix_store.Store(readonly=True)
            self.addCleanup(first.close)
            with ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(oninix_notify.mode_state).result(timeout=2)
            self.assertTrue(result['dndAvailable'])
            self.assertTrue(first.immutable)
            self.assertFalse(Path(f'{first.path}-wal').exists())

    def test_long_lived_wal_reader_does_not_block_a_writer(self):
        writer = self.store()
        self.assertTrue(Path(f'{writer.path}-wal').exists())
        reader = oninix_store.Store(readonly=True)
        self.addCleanup(reader.close)
        self.assertFalse(reader.immutable)
        reader.db.execute('BEGIN')
        self.assertFalse(reader.modes()['do-not-disturb']['on'])
        with patch.object(oninix_store, 'BUSY_MS', 50):
            oninix_notify.set_mode('do-not-disturb', True)
        self.assertFalse(reader.modes()['do-not-disturb']['on'])
        reader.db.execute('COMMIT')
        self.assertTrue(reader.modes()['do-not-disturb']['on'])

    def contend(self, task):
        blocked = threading.Event()
        flock = oninix_store.fcntl.flock

        def watch(*args):
            try:
                return flock(*args)
            except BlockingIOError:
                blocked.set()
                raise

        pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(pool.shutdown)
        patcher = patch.object(oninix_store.fcntl, 'flock', side_effect=watch)
        patcher.start()
        self.addCleanup(patcher.stop)
        future = pool.submit(task)
        self.assertTrue(blocked.wait(timeout=1))
        self.assertFalse(future.done())
        return future

    def test_cli_mode_write_waits_for_an_immutable_reader(self):
        self.store().close()
        reader = oninix_store.Store(readonly=True)
        self.addCleanup(reader.close)
        try:
            future = self.contend(lambda: oninix_notify.set_mode('do-not-disturb', True))
            self.assertFalse(reader.modes()['do-not-disturb']['on'])
        finally:
            reader.close()
        future.result(timeout=3)
        self.assertTrue(oninix_notify.mode_state()['do-not-disturb'])

    def test_startup_integrity_check_waits_for_cli_transaction(self):
        self.store().close()
        writer = oninix_store.Store(create=False)
        self.addCleanup(writer.close)

        def startup():
            panel = oninix_store.Store(check=True, recover=True)
            try:
                return panel.begin_epoch('panel'), panel.modes()['do-not-disturb']['on']
            finally:
                panel.close()

        with writer._transaction():
            future = self.contend(startup)
            writer.set_mode('do-not-disturb', True)
        self.assertEqual(future.result(timeout=3), (1, True))

    def test_cli_mode_write_waits_for_startup_integrity_check(self):
        self.store().close()
        entered, release = threading.Event(), threading.Event()
        checked = oninix_store.Store._checked_connection

        def verify(store, check):
            if check and store.create:
                entered.set()
                self.assertTrue(release.wait(timeout=3))
            return checked(store, check)

        def startup():
            panel = oninix_store.Store(check=True, recover=True)
            panel.close()

        with patch.object(oninix_store.Store, '_checked_connection', verify), ThreadPoolExecutor(max_workers=1) as pool:
            panel = pool.submit(startup)
            try:
                self.assertTrue(entered.wait(timeout=1))
                writer = self.contend(lambda: oninix_notify.set_mode('do-not-disturb', True))
            finally:
                release.set()
            panel.result(timeout=3)
            writer.result(timeout=3)
        self.assertTrue(oninix_notify.mode_state()['do-not-disturb'])

    def test_recovery_lease_contention_expires_without_replacing_database(self):
        self.store().close()
        reader = oninix_store.Store(readonly=True)
        self.addCleanup(reader.close)
        original = reader.path.stat().st_ino
        with patch.object(oninix_store, 'BUSY_MS', 50), self.assertRaises(BlockingIOError):
            oninix_store.Store(check=True, recover=True)
        self.assertEqual(reader.path.stat().st_ino, original)

    def test_transient_io_error_is_not_treated_as_corruption(self):
        path = self.store().path
        before = path.stat().st_ino
        error = sqlite3.OperationalError('I/O error')
        error.sqlite_errorcode = sqlite3.SQLITE_IOERR
        with patch.object(oninix_store.Store, '_connect', side_effect=error):
            with self.assertRaises(sqlite3.OperationalError):
                oninix_store.Store(path, check=True, recover=True)
        self.assertEqual(path.stat().st_ino, before)
        self.assertFalse(list(path.parent.glob('desktop.sqlite3.corrupt-*')))

class ServeTest(Private):

    def setUp(self):
        super().setUp()
        rules = self.dir / 'state/oninix/notification-rules.json'
        rules.parent.mkdir(parents=True)
        rules.write_text(json.dumps({'rules': [
            {'app': 'KDE Connect', 'summary': '', 'tier': 'quiet'},
            {'app': 'KDE Connect', 'summary': 'Finance', 'tier': 'important'},
            {'app': 'Noise', 'summary': '', 'tier': 'hidden'}]}))
        self.count = 0
        self.child = None

    def start(self, *, new_panel=False):
        self.child = self.serve_process(new_panel=new_panel)
        self.addCleanup(self.stop, self.child)

    def stop(self, child=None):
        child = child or self.child
        if not child.stdin.closed:
            child.stdin.close()
        child.wait(timeout=5)
        if not child.stdout.closed:
            child.stdout.close()

    def ask(self, op, **fields):
        self.count += 1
        if op in ('arrive', 'close', 'action', 'seen', 'hide', 'clear'):
            fields.setdefault('operation', f'test-{self.count}')
        self.child.stdin.write(json.dumps({'id': self.count, 'op': op, **fields}) + '\n')
        self.child.stdin.flush()
        reply = json.loads(self.child.stdout.readline())
        self.assertEqual(reply['id'], self.count)
        return reply

    def hello(self, *, live=()):
        claim = self.ask('claim')
        self.assertEqual(claim['owner'], ':1.61')
        reply = self.ask('hello', live=list(live), key=claim['key'])
        self.assertTrue(reply['ok'])
        return reply

    def test_arrivals_are_classified_by_the_rules_in_one_place(self):
        self.start()
        hello = self.hello()
        self.assertEqual((hello['epoch'], hello['history'], hello['unread']), (1, [], 0))
        self.assertEqual(hello['modes'], {'do-not-disturb': False, 'until': None, 'gaming': False,
                                           'revision': 0, 'gamingRevision': 0,
                                           'dndAvailable': True, 'gamingAvailable': True})
        tiers = {}
        for wire, (app, summary, urgency) in enumerate([
                ('Slack', 'Hi', 'normal'), ('KDE Connect', 'Telegram', 'normal'), ('KDE Connect', 'Finance', 'normal'),
                ('Noise', 'Buy', 'normal'), ('Noise', 'Fire', 'critical'), ('KDE Connect', 'Telegram', 'critical')], 1):
            reply = self.ask('arrive', note=dict(note(app, summary, urgency=urgency), wire=wire))
            self.assertTrue(reply['committed'])
            tiers[wire] = (reply['tier'], reply['stored'])
        self.assertEqual(tiers, {1: ('normal', True), 2: ('quiet', True), 3: ('important', True),
                                 4: ('hidden', False), 5: ('critical', True), 6: ('critical', True)})
        self.assertEqual(self.ask('snapshot')['unread'], 4)  # quiet waits without the dot
        self.ask('close', wire=2, reason='expired')
        self.ask('close', wire=1, reason='dismissed', hide=True)
        self.ask('action', wire=3, key='default')
        snapshot = self.ask('snapshot')
        self.assertEqual([(r['app_name'], r['tier']) for r in snapshot['history']], [('KDE Connect', 'quiet')])
        self.assertEqual(snapshot['rules'][1]['summary'], 'Finance')
        self.assertIsNone(self.ask('restore', exclude=[])['row'])
        self.ask('seen')
        self.assertEqual(self.ask('snapshot')['unread'], 0)
        (self.dir / 'state/oninix/notification-rules.json').write_text(json.dumps({'rules': []}))
        self.assertEqual(self.ask('classify', items=[{'wire': 3, 'app_name': 'KDE Connect', 'summary': 'Finance'},
                                                     {'wire': 5, 'app_name': 'Noise', 'urgency': 'critical'}])['tiers'],
                         {'3': 'normal', '5': 'critical'})
        self.assertEqual(self.ask('snapshot')['history'][0]['tier'], 'normal')
        restored = self.ask('restore', exclude=[])['row']
        self.assertEqual((restored['summary'], restored['tier']), ('Telegram', 'normal'))
        self.assertIsNone(self.ask('restore', exclude=[2])['row'])
        self.assertEqual(self.ask('nonsense').get('error'), 'request')

    def test_a_new_panel_closes_what_the_old_one_held_and_keeps_marks(self):
        self.start()
        self.hello()
        self.ask('arrive', note=dict(note(summary='prompt', actions={'yes': 'Yes'}), wire=1))
        self.ask('arrive', note=dict(note(summary='read'), wire=2))
        self.ask('close', wire=2, reason='expired')
        self.ask('seen')
        self.stop()
        self.start(new_panel=True)
        hello = self.hello()
        self.assertEqual(hello['epoch'], 2)
        self.assertEqual([(r['summary'], r['close_reason'], r['seen']) for r in hello['history']],
                         [('prompt', 'server-gone', True), ('read', 'expired', True)])
        self.assertEqual(hello['unread'], 0)
        reply = self.ask('arrive', note=dict(note(summary='new'), wire=1))
        self.assertEqual(reply['row'], 3)
        again = self.hello(live=[1])
        self.assertEqual((again['epoch'], again['unread']), (2, 1))
        self.assertEqual(self.ask('arrive', note=dict(note(summary='new'), wire=1), carried=True)['row'], 3)

    def test_transient_arrivals_never_persist_their_content(self):
        self.start()
        self.assertTrue(self.hello()['ready'])
        reply = self.ask('arrive', note=dict(note(summary='private', body='secret'), wire=1, transient=True))
        self.assertEqual((reply['committed'], reply['tier'], reply['row']), (True, 'normal', 0))
        store = self.store()
        self.assertIsNone(store.find(1, 1))
        self.assertEqual(store.events(), [])
        self.ask('arrive', note=dict(note(summary='public', body='first'), wire=2))
        self.ask('arrive', note=dict(note(summary='private replacement', body='secret'), wire=2, transient=True))
        self.assertEqual(store.open_rows(1), [])
        self.assertEqual(store.history(), [])
        self.assertEqual([event['body'] for event in store.events()], ['first'])
        self.ask('arrive', note=dict(note(summary='public again', body='second'), wire=2))
        self.assertEqual([r['summary'] for r in store.open_rows(1)], ['public again'])

    def test_arrival_is_still_classified_when_the_database_cannot_be_used(self):
        blocked = oninix_store.default_path().parent
        blocked.write_text('in the way')
        self.start()
        failed = self.hello()
        self.assertFalse(failed['ready'])
        self.assertFalse(failed['modes']['dndAvailable'])
        self.assertTrue(failed['modes']['gamingAvailable'])
        reply = self.ask('arrive', note=dict(note('KDE Connect', 'Finance'), wire=1))
        self.assertEqual((reply['tier'], reply['stored'], reply['row'], reply['committed']),
                         ('important', False, 0, False))
        self.assertEqual(self.ask('snapshot').get('error'), 'store')
        blocked.unlink()
        self.assertTrue(self.hello()['ready'])
        self.assertTrue(self.ask('arrive', note=dict(note(), wire=2))['stored'])

    def test_foreign_owner_cannot_open_or_reconcile_the_store(self):
        foreign = self.dir / 'state/foreign-owner'
        self.start()
        foreign.touch()
        self.assertEqual(self.ask('claim')['error'], 'owner')
        self.assertEqual(self.ask('hello', key='guessed', live=[])['error'], 'owner')
        self.assertFalse(oninix_store.default_path().exists())
        foreign.unlink()
        hello = self.hello()
        self.ask('arrive', note=dict(note(), wire=1))
        current = self.child
        self.start()
        self.assertFalse(self.hello()['ready'])
        self.stop()
        self.child = current
        self.assertEqual(self.ask('hello', key='guessed', live=[])['error'], 'owner')
        self.assertEqual(len(self.store().open_rows(hello['epoch'])), 1)

    def test_blocked_write_replays_once_after_database_and_pipe_reconnect(self):
        self.start()
        hello = self.hello()
        store = self.store()
        self.addCleanup(store.close)
        payload = dict(note('KDE Connect', 'Telegram', received_ms=900), wire=2)
        store.db.execute('BEGIN IMMEDIATE')
        try:
            broken = self.ask('arrive', note=payload, operation='arrive-pending')
            self.assertEqual((broken['tier'], broken['committed']), ('quiet', False))
        finally:
            store.db.execute('ROLLBACK')
        resumed = self.hello(live=[2])
        self.assertEqual((resumed['epoch'], resumed['database']), (hello['epoch'], hello['database']))
        saved = self.ask('arrive', note=payload, operation='arrive-pending')
        self.assertTrue(saved['committed'])
        self.assertEqual(saved['received_ms'], 900)
        self.stop()
        self.start()  # same parent process: the epoch survives a child failure
        self.assertEqual(self.hello(live=[2])['key'], hello['key'])
        replay = self.ask('arrive', note=payload, operation='arrive-pending')
        self.assertEqual(replay['row'], saved['row'])
        self.assertEqual(len(store.events()), 1)
        self.assertTrue(self.ask('close', wire=2, reason='dismissed', hide=True, operation='close')['committed'])
        self.assertTrue(self.ask('close', wire=2, reason='dismissed', hide=True, operation='close')['committed'])
        self.assertEqual(store.db.execute('SELECT COUNT(*) FROM notification_event').fetchone()[0], 2)
        self.assertEqual(self.ask('snapshot')['history'], [])

    def test_rule_change_filters_history_and_unread_and_hides_a_live_row(self):
        self.start()
        hello = self.hello()
        for wire in (1, 2):
            self.ask('arrive', note=dict(note('An App'), wire=wire))
        self.ask('close', wire=1, reason='expired')
        rules = self.dir / 'state/oninix/notification-rules.json'
        rules.write_text(json.dumps({'rules': [{'app': 'An App', 'summary': '', 'tier': 'hidden'}]}))
        classified = self.ask('classify', items=[dict(note('An App'), wire=2)])
        self.assertEqual(classified['tiers'], {'2': 'hidden'})
        self.assertEqual(classified['rules'][0]['app'], 'An App')
        snapshot = self.ask('snapshot')
        self.assertEqual((snapshot['history'], snapshot['unread']), ([], 0))
        self.assertIsNone(self.ask('restore')['row'])
        self.ask('close', wire=2, reason='expired', hide=True)
        row = self.store().find(hello['epoch'], 2)
        self.assertEqual((row['closed'], row['hidden'], row['seen']), (True, True, True))

    def test_authenticated_recovery_keeps_each_damaged_database(self):
        path = oninix_store.default_path()
        path.parent.mkdir(parents=True)
        identities = set()
        for content in (b'damaged first file', b'damaged second file'):
            path.write_bytes(content)
            self.start()
            hello = self.hello()
            self.assertTrue(hello['recreated'])
            identities.add(hello['database'])
            self.assertTrue(self.ask('arrive', note=dict(note(), wire=2))['stored'])
            self.stop()
        archives = {p.read_bytes() for p in path.parent.glob('desktop.sqlite3.corrupt-*')}
        self.assertEqual(archives, {b'damaged first file', b'damaged second file'})
        self.assertEqual(len(identities), 2)

    def test_unreadable_rules_do_not_store_unclassified_content(self):
        rules = self.dir / 'state/oninix/notification-rules.json'
        original = rules.read_text()
        rules.write_text('broken JSON')
        self.start()
        unknown = self.hello()
        self.assertFalse(unknown['ready'])
        self.assertIsNone(unknown['rules'])
        self.assertFalse(oninix_store.default_path().exists())
        payload = dict(note('Noise', body='do not write me'), wire=3)
        cold = self.ask('arrive', note=payload, operation='unknown-policy')
        self.assertIsNone(cold['tier'])
        self.assertFalse(cold['committed'])
        rules.write_text(original)
        self.assertTrue(self.hello()['ready'])
        rules.write_text('broken JSON again')
        cached = self.ask('arrive', note=payload, operation='unknown-policy')
        self.assertEqual(cached['tier'], 'hidden')
        self.assertFalse(cached['committed'])
        self.assertEqual(self.ask('snapshot')['error'], 'rules')
        self.assertFalse(self.hello()['ready'])
        self.assertEqual(self.store().events(), [])
        rules.write_text(original)
        committed = self.ask('arrive', note=payload, operation='unknown-policy')
        self.assertEqual((committed['tier'], committed['committed'], committed['stored']), ('hidden', True, False))
        self.assertEqual(self.store().events(), [])

class ControlTest(Private):

    def setUp(self):
        super().setUp()
        owner = patch.object(oninix_notify, 'notification_owner', return_value=':1.75')
        owner.start()
        self.addCleanup(owner.stop)

    def run_cli(self, *args):
        out = StringIO()
        with patch('sys.stderr', new=StringIO()) as err, patch('sys.stdout', new=out):
            code = oninix_notify.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_live_commands_fail_clearly_without_the_panel(self):
        for args in (['list'], ['dismiss', '5'], ['dismiss', '--all'], ['invoke', '5', 'default'], ['restore']):
            code, out, err = self.run_cli(*args)
            self.assertEqual((code, out), (3, ''), args)
            self.assertIn('The panel is not running', err)
        self.assertEqual(self.ipc_calls(), ['list', 'dismiss 5 keep :1.75', 'dismissAll keep', 'invoke 5 default :1.75', 'restore'])
        self.assertEqual(self.run_cli('frobnicate')[0], 2)

    def test_history_and_modes_answer_without_the_panel(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        store.arrive(epoch, 4, note(summary='Backup failed', urgency='critical'), 'critical')
        store.close_notification(epoch, 4, 'dismissed')
        code, out, _ = self.run_cli('history', '-j')
        rows = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual({k: rows[0][k] for k in ('id', 'row', 'app_name', 'summary', 'body', 'urgency', 'tier')},
                         {'id': 4, 'row': 1, 'app_name': 'Slack', 'summary': 'Backup failed', 'body': 'text',
                          'urgency': 'critical', 'tier': 'critical'})
        self.assertNotIn('wire', rows[0])
        self.assertEqual(self.run_cli('mode')[1], 'default\n')
        self.assertEqual(self.run_cli('mode', '-t', 'do-not-disturb')[0], 0)
        self.assertEqual(self.run_cli('mode', '-a', 'gaming')[0], 0)
        self.assertEqual(self.run_cli('mode')[1], 'default\ndo-not-disturb\ngaming\n')
        self.assertEqual(self.ipc_calls(), ['mode', 'mode'])
        self.assertTrue(self.store().modes()['do-not-disturb']['on'])
        self.assertEqual(json.loads((self.dir / 'run/oninix-desktop/notify-modes.json').read_text()),
                         {'gaming': True, 'revision': 1})
        self.run_cli('mode', '-r', 'gaming')
        self.run_cli('mode', '-t', 'do-not-disturb')
        self.assertEqual(self.run_cli('mode')[1], 'default\n')
        self.assertEqual(self.run_cli('mode', '-a', 'fullscreen-quiet')[0], 2)
        self.assertEqual(self.run_cli('mode', '-a', 'do-not-disturb', '--minutes', '30')[0], 0)
        self.assertGreater(self.store().modes()['do-not-disturb']['until'], 0)

    def test_dismiss_and_invoke_take_bus_ids(self):
        self.panel('ok\n')
        self.assertEqual(self.run_cli('dismiss', '-n', '42')[0], 0)   # makoctl's spelling still works
        self.assertEqual(self.run_cli('dismiss', ':1.23/42', '--no-history')[0], 0)
        self.assertEqual(self.run_cli('dismiss', '--all', '--no-history')[0], 0)
        self.assertEqual(self.run_cli('invoke', ':1.23/42', 'update')[0], 0)
        self.assertEqual(self.ipc_calls(), ['dismiss 42 keep :1.75', 'dismiss 42 drop :1.23',
                                           'dismissAll drop', 'invoke 42 update :1.23'])
        self.panel('gone\n')
        self.assertEqual(self.run_cli('dismiss', '42')[0], 0)
        self.assertEqual(self.run_cli('invoke', '42', 'update')[0], 1)
        self.panel('none\n')
        self.assertEqual(self.run_cli('restore')[0], 1)

    def test_lookup_prefers_the_live_notification_then_this_servers_history(self):
        store = self.store()
        old = store.begin_epoch('panel-1')
        store.arrive(old, 5, note(summary='old five'), 'normal')
        new = store.begin_epoch('panel-2')
        store.arrive(new, 5, note(summary='closed five'), 'normal')
        store.close_notification(new, 5, 'expired')
        self.assertEqual(oninix_notify.lookup('5')['summary'], 'closed five')   # panel down: its history
        self.assertEqual(oninix_notify.lookup('r1')['summary'], 'old five')
        self.assertIsNone(oninix_notify.lookup('r99'))
        self.assertIsNone(oninix_notify.lookup('5; rm'))
        self.panel(json.dumps([{'id': 9, 'wire': 5, 'row': 0, 'owner': ':1.23', 'app_name': 'Slack', 'summary': 'live five', 'body': 'b',
                                'urgency': 'normal', 'actions': {}, 'tier': 'normal'}]))
        found = oninix_notify.lookup('5')
        self.assertEqual((found['summary'], found['id']), ('live five', 5))
        self.assertEqual(oninix_notify.lookup(':1.23/5')['ref'], ':1.23/5')
        self.assertIsNone(oninix_notify.lookup(':1.19/5'))
        code, out, _ = self.run_cli('list', '-j')
        self.assertEqual((code, json.loads(out)[0]['id']), (0, 5))
        self.assertEqual(self.run_cli('get', 'r1')[1], '5\tSlack\told five\n')
        self.assertEqual(self.run_cli('get', '77')[0], 1)

    def test_hidden_history_cannot_be_read_by_explicit_store_ref(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        row = store.arrive(epoch, 8, note(), 'normal')
        store.close_notification(epoch, 8, 'expired', hide=True)
        self.assertIsNone(oninix_notify.lookup('8'))
        self.assertIsNone(oninix_notify.lookup(f"r{row['row']}"))

    def test_events_cli_is_a_cursor_for_one_consumer(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        store.arrive(epoch, 1, note(body='one'), 'normal')
        store.arrive(epoch, 2, note(body='two'), 'normal')
        events = [json.loads(line) for line in self.run_cli('events', '--consumer', 'reader')[1].splitlines()]
        self.assertEqual([e['body'] for e in events], ['one', 'two'])
        self.assertEqual(self.run_cli('events', '--consumer', 'reader', '--commit', str(events[0]['event']))[0], 0)
        self.assertEqual([json.loads(line)['body'] for line in self.run_cli('events', '--consumer', 'reader')[1].splitlines()], ['two'])

    def test_oninix_notify_runs_as_a_command(self):
        done = subprocess.run([sys.executable, str(BIN / 'oninix-notify'), 'mode'], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (0, 'default\n'))
        done = subprocess.run([sys.executable, str(BIN / 'oninix-notify'), 'list'], capture_output=True, text=True)
        self.assertEqual(done.returncode, 3)

    def test_desktop_modes_read_and_write_through_oninix_notify(self):
        self.store()
        self.assertEqual(desktop_modes.modes(), ['default'])
        desktop_modes.set_dnd(True)
        desktop_modes.update_notification_modes({'gaming': True, 'do-not-disturb': True})
        self.assertEqual(desktop_modes.modes(), ['default', 'do-not-disturb', 'gaming'])
        self.assertEqual(self.ipc_calls(), ['mode', 'mode'])
        desktop_modes.update_notification_modes({'gaming': False})
        desktop_cli.action('dnd', [])
        self.assertEqual(desktop_modes.modes(), ['default'])

    def test_game_mode_concurrent_toggles_preserve_each_change(self):
        with patch.object(oninix_notify, 'tell'), ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: oninix_notify.set_mode('gaming', None), range(12)))
        state = oninix_notify.mode_state()
        self.assertFalse(state['gaming'])
        self.assertEqual(state['gamingRevision'], 12)

    def test_control_center_dnd_toggle_does_not_read_then_write(self):
        self.store()
        with patch.object(desktop_modes, 'modes', side_effect=AssertionError('stale read')), \
                patch.object(oninix_notify, 'tell'), ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: desktop_cli.action('dnd', []), range(8)))
        state = oninix_notify.mode_state()
        self.assertFalse(state['do-not-disturb'])
        self.assertEqual(state['revision'], 8)

    def test_rule_change_is_saved_and_the_panel_told(self):
        desktop_cli.action('notification-rule', ['quiet', 'Slack', ''])
        saved = json.loads((self.dir / 'state/oninix/notification-rules.json').read_text())['rules']
        self.assertIn({'app': 'Slack', 'summary': '', 'tier': 'quiet'}, saved)
        self.assertEqual(self.ipc_calls(), ['reloadRules'])
        self.assertFalse((self.dir / 'state/oninix/notification-rules.conf').exists())

    def test_copy_code_is_sensitive_and_uses_stdin(self):
        store = self.store()
        epoch = store.begin_epoch('a')
        row = store.arrive(epoch, 9, note('KDE Connect', 'Finance', 'Your login code is 482913'), 'important')
        plain = store.arrive(epoch, 10, note(body='Lunch at 1230?'), 'normal')
        with patch.object(desktop_cli.subprocess, 'run') as run, \
                patch.object(oninix_notify, 'live', return_value=[
                    {'id': 9, 'owner': ':1.23', 'summary': 'Login code', 'body': '482913'}]):
            desktop_cli.action('notification-copy-code', [':1.23/9'])
            self.assertEqual(run.call_args.args[0], ['wl-copy', '--sensitive'])
            self.assertEqual(run.call_args.kwargs['input'], b'482913')
            self.assertNotIn('482913', row['body'])
            for reference in ('r%d' % row['row'], 'r%d' % plain['row'], '9', ':1.99/9', 'r404'):
                with self.assertRaises(ValueError):
                    desktop_cli.action('notification-copy-code', [reference])
            self.assertEqual(run.call_count, 1)
        with self.assertRaises(ValueError):
            desktop_cli.action('notification-copy-code', ['9;x'])

    def test_old_helper_commands_are_gone(self):
        with patch.object(desktop_common, 'run') as run:
            for command, args in (('popup-open', [':1.5', '3']), ('popup-dismiss', [':1.5', '3']), ('dismiss', ['3']),
                                  ('notification-open', ['3']), ('invoke', ['3', 'default']), ('clear', []),
                                  ('mark-seen', []), ('restore', []), ('dismiss-all', []),
                                  ('notification-fullscreen', ['11']), ('notification-render', [])):
                with self.assertRaises(ValueError, msg=command):
                    desktop_cli.action(command, args)
        run.assert_not_called()

    def test_no_script_calls_mako_any_more(self):
        offenders = []
        for folder in ('desktop/bin', 'desktop/lib', 'desktop/hypr', 'nix/modules', 'desktop/quickshell/bar'):
            for path in (ROOT / folder).rglob('*'):
                if not path.is_file() or '__pycache__' in path.parts:
                    continue
                try:
                    text = path.read_text()
                except UnicodeDecodeError:
                    continue
                if any(word in text for word in ("'makoctl'", '"makoctl"', 'exec makoctl', '; makoctl', 'pkgs.mako',
                                                 'oninix-mako', 'fr.emersion')):
                    offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [])
        self.assertFalse((ROOT / 'nix/pkgs/mako.nix').exists())
        self.assertFalse((ROOT / 'desktop/themes/templates/mako.tpl').exists())
        self.assertEqual(list((ROOT / 'desktop/themes').glob('*/out/mako.conf')), [])

if __name__ == '__main__':
    unittest.main()
