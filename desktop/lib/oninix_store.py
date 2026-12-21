import contextlib
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid
import re

KEEP_DAYS = 21
HISTORY_LIMIT = 30
BUSY_MS = 2000
SCHEMA_VERSION = 3
PERSISTED_MODES = ('do-not-disturb',)
CLOSE_REASONS = ('expired', 'dismissed', 'closed', 'server-gone', 'superseded', 'unknown')
_OTP = re.compile(r'\b(?:verif|one.time|login|sign.in|authentic|security|patvirtin|prisijung)|\b(?:kodas|otp|2fa|mfa|auth)\b|(?:^|[^\u0430-\u044f])(?:\u043a\u043e\u0434(?:\u0430|\u043e\u043c|\u044b)?(?:$|[^\u0430-\u044f])|\u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434|\u0432\u0445\u043e\u0434(?:\u0430|\u0443|\u043e\u043c)?(?:$|[^\u0430-\u044f]))|(?<!vs )(?<!claude )\bcode\b(?!\s+review\b)', re.I)
_OTP_NUMBER = re.compile(r'(?<!\d)(?:\d{3}[ -]\d{3}|\d{4,8})(?!\d)')

def verification_code(text):
    if not _OTP.search(text):
        return ''
    text = re.sub(r'\+\d(?:[\d -]*\d)?', ' ', text)
    numbers = {n.replace(' ', '').replace('-', '') for n in re.findall(r'\b(?:\d{3}[ -]\d{3}|\d{4,8})\b', text)}
    return numbers.pop() if len(numbers) == 1 else ''

def _object(raw):
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (TypeError, ValueError):
        return None

def logged_action_key(key):
    return 'default' if key == 'default' else '<action>'

def redact_sensitive(value):
    text = str(value)
    if not _OTP.search(text):
        return text
    return _OTP_NUMBER.sub('[REDACTED]', text)

def protected(summary, body):
    if _OTP.search(summary + ' ' + body):
        return tuple(_OTP_NUMBER.sub('[REDACTED]', field) for field in (summary, body))
    return summary, body

def protected_actions(actions, summary, body):
    if not isinstance(actions, dict):
        return {}
    context = summary + ' ' + body
    if '[REDACTED]' in context:
        return {}
    for key, label in actions.items():
        if not isinstance(label, str):
            return {}
        text = context + ' ' + key + ' ' + label
        if _OTP.search(text) and _OTP_NUMBER.search(text):
            return {}
    return {key: redact_sensitive(label) for key, label in actions.items()}

SCHEMA = """
CREATE TABLE server_epoch (
    epoch INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL UNIQUE,
    started_at REAL NOT NULL
);
CREATE TABLE notification (
    row_id INTEGER PRIMARY KEY AUTOINCREMENT,
    server_epoch INTEGER NOT NULL REFERENCES server_epoch(epoch),
    wire_id INTEGER NOT NULL,
    app TEXT NOT NULL,
    desktop_entry TEXT NOT NULL DEFAULT '',
    app_icon TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    urgency TEXT NOT NULL,
    summary TEXT NOT NULL,
    tier TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    closed_at REAL,
    close_reason TEXT,
    seen INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0,
    body_event INTEGER,
    UNIQUE (server_epoch, wire_id)
);
CREATE INDEX notification_created ON notification (created_at DESC, row_id DESC);
CREATE INDEX notification_unread ON notification (row_id) WHERE seen = 0 AND hidden = 0;
CREATE INDEX notification_open ON notification (server_epoch) WHERE closed_at IS NULL;
CREATE INDEX notification_closed ON notification (closed_at DESC, row_id DESC) WHERE hidden = 0;
CREATE TABLE notification_event (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id INTEGER NOT NULL REFERENCES notification(row_id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    at REAL NOT NULL,
    attrs TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX notification_event_row ON notification_event (notification_id, event_id);
CREATE INDEX notification_event_kind ON notification_event (kind, event_id);
CREATE TABLE notification_body (
    event_id INTEGER PRIMARY KEY REFERENCES notification_event(event_id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    actions TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE notification_mode (
    name TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL,
    until REAL,
    revision INTEGER NOT NULL,
    changed_at REAL NOT NULL
);
CREATE TABLE consumer_cursor (
    consumer TEXT PRIMARY KEY,
    event_id INTEGER NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE change_seq (
    domain TEXT PRIMARY KEY,
    seq INTEGER NOT NULL
);
"""
MIGRATIONS = {
    1: SCHEMA,
    2: """
        ALTER TABLE notification ADD COLUMN received_ms INTEGER;
        CREATE TABLE server_operation (
            server_epoch INTEGER NOT NULL REFERENCES server_epoch(epoch) ON DELETE CASCADE,
            operation TEXT NOT NULL,
            kind TEXT NOT NULL,
            reply TEXT NOT NULL,
            at REAL NOT NULL,
            PRIMARY KEY (server_epoch, operation)
        );
        CREATE INDEX server_operation_at ON server_operation (at);
        UPDATE notification_event AS e
        SET attrs = json_set(attrs, '$.app', n.app, '$.entry', n.desktop_entry,
                             '$.summary', n.summary, '$.urgency', n.urgency, '$.tier', n.tier)
        FROM notification AS n WHERE e.event_id = n.body_event;
    """,
    3: """
        CREATE TABLE database_identity (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            key TEXT NOT NULL
        );
        INSERT INTO database_identity VALUES (1, lower(hex(randomblob(16))));
    """,
}

ROW_COLUMNS = """n.row_id, n.server_epoch, n.wire_id, n.app, n.summary, n.urgency, n.category,
    n.desktop_entry, n.app_icon, n.tier, n.created_at, n.updated_at, n.closed_at, n.close_reason,
    n.seen, n.hidden, n.received_ms, b.body, b.actions"""
ROW_FROM = 'notification n LEFT JOIN notification_body b ON b.event_id = n.body_event'

def default_path():
    state = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    return state / 'oninix/store/desktop.sqlite3'

def _row(record):
    try:
        actions = json.loads(record['actions'] or '{}')
    except ValueError:
        actions = {}
    summary, body = protected(record['summary'], record['body'] or '')
    actions = protected_actions(actions, summary, body)
    return {
        'row': record['row_id'], 'epoch': record['server_epoch'], 'wire': record['wire_id'],
        'app_name': record['app'], 'summary': summary, 'body': body,
        'urgency': record['urgency'], 'actions': actions if isinstance(actions, dict) else {},
        'category': record['category'], 'desktop_entry': record['desktop_entry'],
        'app_icon': record['app_icon'], 'tier': record['tier'],
        'time': int(record['updated_at']), 'created': int(record['created_at']),
        'received_ms': record['received_ms'] or int(record['updated_at'] * 1000),
        'closed': record['closed_at'] is not None, 'close_reason': record['close_reason'] or '',
        'seen': bool(record['seen']), 'hidden': bool(record['hidden']),
    }

class Store:

    def __init__(self, path=None, check=False, *, readonly=False, create=True, recover=False):
        self.path = (Path(path) if path else default_path()).absolute()
        self.db = None
        self.recreated = False
        self.readonly = readonly
        self.reader_lease = None
        self.immutable = False
        self.create = create and not readonly
        self.recover = recover and self.create
        self._open(check)

    def _connect(self):
        previous = os.umask(0o077) if self.create else None
        try:
            if self.create:
                os.chmod(self.path.parent, 0o700)
            mode = 'ro' if self.readonly else 'rwc' if self.create else 'rw'
            immutable = '&immutable=1' if self.immutable else ''
            db = sqlite3.connect(f'{self.path.as_uri()}?mode={mode}{immutable}', uri=True,
                                 timeout=BUSY_MS / 1000, isolation_level=None)
        finally:
            if previous is not None:
                os.umask(previous)
        db.row_factory = sqlite3.Row
        try:
            db.execute(f'PRAGMA busy_timeout = {BUSY_MS}')
            if self.create:
                db.execute('PRAGMA journal_mode = WAL')
            if not self.readonly:
                db.execute('PRAGMA synchronous = FULL')
            db.execute('PRAGMA foreign_keys = ON')
        except BaseException:
            db.close()
            raise
        return db

    @contextlib.contextmanager
    def _file_lock(self, exclusive=False):
        lock = self.path.with_name(self.path.name + '.recovery.lock')
        flags = (os.O_CREAT | os.O_RDWR) if not self.readonly else os.O_RDONLY
        descriptor = os.open(lock, flags | os.O_NOFOLLOW, 0o600)
        try:
            operation = (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB
            deadline = time.monotonic() + BUSY_MS / 1000
            while True:
                try:
                    fcntl.flock(descriptor, operation)
                    break
                except BlockingIOError:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise
                    time.sleep(min(0.02, remaining))
            yield
        finally:
            os.close(descriptor)

    def _migrate(self, db):
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA_VERSION:
            return
        while version < SCHEMA_VERSION:
            version += 1
            db.execute('BEGIN IMMEDIATE')
            try:
                if db.execute('PRAGMA user_version').fetchone()[0] < version:
                    for statement in MIGRATIONS[version].split(';'):
                        if statement.strip():
                            db.execute(statement)
                    db.execute(f'PRAGMA user_version = {version}')
                db.execute('COMMIT')
            except BaseException:
                db.execute('ROLLBACK')
                raise

    @staticmethod
    def _is_corrupt(error):
        return (getattr(error, 'sqlite_errorcode', 0) & 0xFF) in (
            sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)

    def _checked_connection(self, check):
        try:
            self.db = self._connect()
            if check and not self.integrity():
                error = sqlite3.DatabaseError('quick_check or foreign_key_check failed')
                error.sqlite_errorcode = sqlite3.SQLITE_CORRUPT
                raise error
            if self.create:
                self._migrate(self.db)
            if not self.readonly:
                status = self.path.stat()
                self.file_identity = (status.st_dev, status.st_ino)
        except BaseException:
            self.close()
            raise

    def _open(self, check=False):
        if self.readonly:
            self._open_reader(check)
            return
        if not self.create:
            with self._file_lock(exclusive=True):
                self._checked_connection(check)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._file_lock(exclusive=True):
            try:
                self._checked_connection(check)
            except sqlite3.DatabaseError as error:
                if not self.recover or not self._is_corrupt(error):
                    raise
                self._set_aside()
                self._checked_connection(check)
                self.recreated = True

    def _open_reader(self, check):
        wal = self.path.with_name(self.path.name + '-wal')
        if wal.exists():
            self._checked_connection(check)
            return
        lease = self._file_lock()
        try:
            lease.__enter__()
        except FileNotFoundError:
            pass
        else:
            if wal.exists():
                lease.__exit__(None, None, None)
            else:
                self.reader_lease = lease
                self.immutable = True
        self._checked_connection(check)

    def _set_aside(self):
        stamp = f'{time.strftime("%Y%m%d-%H%M%S")}-{uuid.uuid4().hex}'
        archived = self.path.with_name(f'{self.path.name}.corrupt-{stamp}')
        moved = []
        try:
            for suffix in ('-wal', '-shm', ''):
                source, target = Path(f'{self.path}{suffix}'), Path(f'{archived}{suffix}')
                try:
                    source.rename(target)
                except FileNotFoundError:
                    if not suffix:
                        raise
                else:
                    moved.append((source, target))
        except OSError:
            for source, target in reversed(moved):
                target.rename(source)
            raise
        print(f'oninix-store: confirmed corruption archived at {archived}', file=sys.stderr)

    def close(self):
        if self.db is not None:
            with contextlib.suppress(sqlite3.Error):
                self.db.close()
            self.db = None
        if self.reader_lease is not None:
            self.reader_lease.__exit__(None, None, None)
            self.reader_lease = None

    @contextlib.contextmanager
    def _transaction(self):
        if self.db.in_transaction:
            yield self.db
            return
        with self._file_lock(exclusive=True):
            status = self.path.stat()
            if self.file_identity != (status.st_dev, status.st_ino):
                raise sqlite3.OperationalError('Notification store changed while open')
            self.db.execute('BEGIN IMMEDIATE')
            try:
                yield self.db
                self.db.execute('COMMIT')
            except BaseException:
                if self.db.in_transaction:
                    self.db.execute('ROLLBACK')
                raise

    @contextlib.contextmanager
    def _write(self, domain='notifications'):
        with self._transaction() as db:
            yield db
            db.execute('INSERT INTO change_seq (domain, seq) VALUES (?, 1) '
                       'ON CONFLICT (domain) DO UPDATE SET seq = seq + 1', (domain,))

    def apply_once(self, epoch, operation, kind, perform):
        if not isinstance(operation, str) or not operation or len(operation) > 160:
            raise ValueError('Invalid notification operation token')
        with self._transaction() as db:
            found = db.execute('SELECT kind, reply FROM server_operation WHERE server_epoch = ? AND operation = ?',
                               (epoch, operation)).fetchone()
            if found:
                if found['kind'] != kind:
                    raise ValueError('Notification operation token was reused')
                return json.loads(found['reply'])
            reply = perform()
            db.execute('INSERT INTO server_operation (server_epoch, operation, kind, reply, at) VALUES (?, ?, ?, ?, ?)',
                       (epoch, operation, kind, json.dumps(reply, ensure_ascii=False), time.time()))
        return reply

    def change_seq(self, domain='notifications'):
        found = self.db.execute('SELECT seq FROM change_seq WHERE domain = ?', (domain,)).fetchone()
        return found[0] if found else 0

    def integrity(self):
        return (self.db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
                and not self.db.execute('PRAGMA foreign_key_check').fetchall())

    def database_id(self):
        return self.db.execute('SELECT key FROM database_identity WHERE singleton = 1').fetchone()[0]

    def begin_epoch(self, key, live=None, now=None):
        now = time.time() if now is None else now
        with self._write() as db:
            found = db.execute('SELECT epoch FROM server_epoch WHERE key = ?', (str(key),)).fetchone()
            epoch = found[0] if found else db.execute(
                'INSERT INTO server_epoch (key, started_at) VALUES (?, ?)', (str(key), now)).lastrowid
            stale = [(r[0], 'server-gone') for r in db.execute(
                'SELECT row_id FROM notification WHERE closed_at IS NULL AND server_epoch != ?', (epoch,))]
            if live is not None:
                keep = {int(w) for w in live}
                stale += [(r[0], 'unknown') for r in db.execute(
                    'SELECT row_id, wire_id FROM notification WHERE closed_at IS NULL AND server_epoch = ?',
                    (epoch,)) if r[1] not in keep]
            for row_id, reason in stale:
                self._close_row(db, row_id, reason, now)
        return epoch

    def latest_epoch(self):
        found = self.db.execute('SELECT MAX(epoch) FROM server_epoch').fetchone()
        return found[0] or 0

    def _event(self, db, row_id, kind, now, attrs=None):
        return db.execute('INSERT INTO notification_event (notification_id, kind, at, attrs) VALUES (?, ?, ?, ?)',
                          (row_id, kind, now, json.dumps(attrs or {}, ensure_ascii=False))).lastrowid

    def _close_row(self, db, row_id, reason, now):
        closed = db.execute(
            'UPDATE notification SET closed_at = ?, close_reason = ? WHERE row_id = ? AND closed_at IS NULL',
            (now, reason, row_id)).rowcount
        if closed:
            self._event(db, row_id, 'close', now, {'reason': reason})
        return bool(closed)

    def arrive(self, epoch, wire, note, tier, carried=False, now=None):
        now = time.time() if now is None else now
        wire = int(wire)
        if tier == 'hidden' or note.get('transient') is True:
            with self._write() as db:
                found = db.execute('SELECT row_id FROM notification WHERE server_epoch = ? AND wire_id = ?',
                                   (epoch, wire)).fetchone()
                if found:
                    self._close_row(db, found[0], 'superseded' if note.get('transient') is True else 'expired', now)
                    db.execute('UPDATE notification SET hidden = 1, seen = 1 WHERE row_id = ?', (found[0],))
            return None
        limits = {'app_name': 256, 'summary': 512, 'body': 16384, 'category': 256, 'desktop_entry': 256, 'app_icon': 256}
        fields = {key: str(note.get(key) or '')[:limit] for key, limit in limits.items()}
        fields['summary'], fields['body'] = protected(fields['summary'], fields['body'])
        urgency = note.get('urgency') if note.get('urgency') in ('low', 'normal', 'critical') else 'normal'
        actions = note.get('actions') if isinstance(note.get('actions'), dict) else {}
        action_labels = {}
        for k, v in actions.items():
            sk = str(k)
            if not sk or len(sk) > 64:
                continue
            action_labels[sk] = str(v)[:128]
            if len(action_labels) >= 16:
                break
        action_labels = protected_actions(action_labels, fields['summary'], fields['body'])
        actions = json.dumps(action_labels, ensure_ascii=False)
        stamp = note.get('received_ms')
        known_stamp = type(stamp) is int and 0 < stamp <= 1 << 53
        received_ms = stamp if known_stamp else int(now * 1000)
        attrs = {'wire': wire, 'app': fields['app_name'], 'entry': fields['desktop_entry'],
                 'summary': fields['summary'], 'urgency': urgency, 'tier': tier}
        with self._write() as db:
            found = db.execute('SELECT row_id, closed_at FROM notification WHERE server_epoch = ? AND wire_id = ?',
                               (epoch, wire)).fetchone()
            if found and carried and found['closed_at'] is None:
                previous = self.get(found['row_id'])
                if ((not known_stamp or received_ms <= previous['received_ms'])
                        and previous['urgency'] == urgency and previous['actions'] == action_labels
                        and all(previous[key] == value for key, value in fields.items())):
                    return previous
            if found:
                row_id = found['row_id']
                event = self._event(db, row_id, 'replace', now, attrs)
                db.execute("""UPDATE notification SET app = ?, summary = ?, category = ?, desktop_entry = ?,
                              app_icon = ?, urgency = ?, tier = ?, updated_at = ?, received_ms = ?, closed_at = NULL,
                              hidden = CASE WHEN close_reason = 'superseded' THEN 0 ELSE hidden END,
                              close_reason = NULL, seen = 0, body_event = ? WHERE row_id = ?""",
                           (fields['app_name'], fields['summary'], fields['category'], fields['desktop_entry'],
                            fields['app_icon'], urgency, tier, now, received_ms, event, row_id))
            else:
                row_id = db.execute("""INSERT INTO notification (server_epoch, wire_id, app, summary, category,
                                       desktop_entry, app_icon, urgency, tier, created_at, updated_at, received_ms)
                                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                    (epoch, wire, fields['app_name'], fields['summary'], fields['category'],
                                     fields['desktop_entry'], fields['app_icon'], urgency, tier, now, now,
                                     received_ms)).lastrowid
                event = self._event(db, row_id, 'arrive', now, attrs)
                db.execute('UPDATE notification SET body_event = ? WHERE row_id = ?', (event, row_id))
            db.execute('INSERT INTO notification_body (event_id, body, actions) VALUES (?, ?, ?)',
                       (event, fields['body'], actions))
        return self.get(row_id)

    def close_notification(self, epoch, wire, reason, now=None, *, hide=False):
        now = time.time() if now is None else now
        reason = reason if reason in CLOSE_REASONS else 'unknown'
        with self._write() as db:
            found = db.execute('SELECT row_id FROM notification WHERE server_epoch = ? AND wire_id = ?',
                               (epoch, int(wire))).fetchone()
            if not found:
                return False
            closed = self._close_row(db, found[0], reason, now)
            if hide:
                db.execute('UPDATE notification SET hidden = 1, seen = 1 WHERE row_id = ?', (found[0],))
        return closed

    def action(self, epoch, wire, key, now=None):
        now = time.time() if now is None else now
        with self._write() as db:
            found = db.execute('SELECT row_id FROM notification WHERE server_epoch = ? AND wire_id = ?',
                               (epoch, int(wire))).fetchone()
            if found:
                skey = str(key)
                meta = {'key': '<oversized>', 'oversized': True} if len(skey) > 64 else {'key': logged_action_key(skey)}
                self._event(db, found[0], 'action', now, meta)
        return bool(found)

    def get(self, row_id):
        found = self.db.execute(f'SELECT {ROW_COLUMNS} FROM {ROW_FROM} WHERE n.row_id = ?', (int(row_id),)).fetchone()
        return _row(found) if found else None

    def find(self, epoch, wire):
        found = self.db.execute(f'SELECT {ROW_COLUMNS} FROM {ROW_FROM} WHERE n.server_epoch = ? AND n.wire_id = ?',
                                (epoch, int(wire))).fetchone()
        return _row(found) if found else None

    def open_rows(self, epoch):
        return [_row(r) for r in self.db.execute(
            f'SELECT {ROW_COLUMNS} FROM {ROW_FROM} WHERE n.server_epoch = ? AND n.closed_at IS NULL '
            'AND n.hidden = 0 ORDER BY n.row_id DESC', (epoch,))]

    def history(self, limit=HISTORY_LIMIT, *, predicate=None):
        limit = max(0, int(limit))
        if not limit:
            return []
        query = (f'SELECT {ROW_COLUMNS} FROM {ROW_FROM} WHERE n.closed_at IS NOT NULL AND n.hidden = 0 '
                 "AND n.tier != 'hidden' ORDER BY n.closed_at DESC, n.row_id DESC")
        if predicate is None:
            return [_row(r) for r in self.db.execute(f'{query} LIMIT ?', (limit,))]
        rows = []
        for record in self.db.execute(query):
            row = _row(record)
            if predicate(row):
                rows.append(row)
                if len(rows) == limit:
                    break
        return rows

    def last_closed(self, exclude=(), *, predicate=None):
        skip = {int(r) for r in exclude}
        rows = self.history(limit=1, predicate=lambda row: row['row'] not in skip and
                            (predicate is None or predicate(row)))
        return rows[0] if rows else None

    def mark_seen(self, up_to=None):
        with self._write() as db:
            db.execute('UPDATE notification SET seen = 1 WHERE seen = 0 AND row_id <= ?',
                       (up_to if up_to is not None else 1 << 62,))

    def hide(self, rows):
        rows = [int(r) for r in rows]
        with self._write() as db:
            db.executemany('UPDATE notification SET hidden = 1, seen = 1 WHERE row_id = ?', [(r,) for r in rows])

    def hide_all(self):
        with self._write() as db:
            db.execute('UPDATE notification SET hidden = 1, seen = 1 WHERE hidden = 0')

    def prune(self, now=None, keep_days=KEEP_DAYS):
        now = time.time() if now is None else now
        cutoff = now - keep_days * 86400
        with self._write() as db:
            lost = db.execute(
                'SELECT MAX(e.event_id) FROM notification_event e JOIN notification_body b USING (event_id) '
                'JOIN notification n ON n.row_id = e.notification_id '
                'WHERE n.closed_at IS NOT NULL AND n.updated_at < ?', (cutoff,)).fetchone()[0]
            if lost is not None:
                db.execute("INSERT INTO change_seq (domain, seq) VALUES ('events_pruned_through', ?) "
                           'ON CONFLICT (domain) DO UPDATE SET seq = MAX(seq, excluded.seq)', (lost,))
            removed = db.execute('DELETE FROM notification WHERE closed_at IS NOT NULL AND updated_at < ?',
                                 (cutoff,)).rowcount
            db.execute('DELETE FROM server_operation WHERE at < ?', (cutoff,))
            db.execute('DELETE FROM server_epoch WHERE epoch NOT IN (SELECT server_epoch FROM notification) '
                       'AND epoch != (SELECT MAX(epoch) FROM server_epoch)')
        return removed

    def privacy_scrub(self, *, write=False):
        count = 0
        if write:
            self.db.execute('PRAGMA secure_delete = ON')
        with self._write() if write else contextlib.nullcontext(self.db) as db:
            def patch(table, key, column, old, new):
                nonlocal count
                if old == new:
                    return
                count += 1
                if write:
                    identifier = 'row_id' if table == 'notification' else 'event_id'
                    db.execute(f'UPDATE {table} SET {column} = ? WHERE {identifier} = ?', (new, key))

            for row in db.execute("""SELECT e.event_id, e.attrs, b.body, b.actions, n.summary,
                                     n.row_id, n.body_event FROM notification_event e
                                     JOIN notification_body b USING (event_id)
                                     JOIN notification n ON n.row_id = e.notification_id"""):
                key, raw, body, labels, summary, rid, current = row
                existing, actions = _object(raw), _object(labels)
                attrs = dict(existing or {})
                title, clean = protected(str(attrs.get('summary') or summary), body or '')
                if key == current:
                    current_title, _ = protected(summary, body or '')
                    _, clean = protected(summary, clean)
                    patch('notification', rid, 'summary', summary, current_title)
                if 'summary' in attrs:
                    attrs['summary'] = title
                for table, field, original, value in (
                        ('notification_event', 'attrs', raw, attrs),
                        ('notification_body', 'actions', labels, protected_actions(actions, title, clean))):
                    before = existing if field == 'attrs' else actions
                    if before is not None and before != value:
                        patch(table, key, field, original, json.dumps(value, ensure_ascii=False))
                patch('notification_body', key, 'body', body, clean)
            for key, raw in db.execute("SELECT event_id, attrs FROM notification_event WHERE kind = 'action'"):
                attrs = _object(raw)
                if attrs and 'key' in attrs and not attrs.get('oversized'):
                    safe = logged_action_key(attrs['key'])
                    if attrs['key'] != safe:
                        attrs['key'] = safe
                        patch('notification_event', key, 'attrs', raw, json.dumps(attrs, ensure_ascii=False))
        if write and count:
            self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        return count

    def modes(self, now=None):
        now = time.time() if now is None else now
        out = {}
        for r in self.db.execute('SELECT name, enabled, until, revision FROM notification_mode'):
            expired = r['until'] is not None and r['until'] <= now
            out[r['name']] = {'on': bool(r['enabled']) and not expired,
                              'until': None if expired else r['until'], 'revision': r['revision']}
        for name in PERSISTED_MODES:
            out.setdefault(name, {'on': False, 'until': None, 'revision': 0})
        return out

    def set_mode(self, name, on, until=None, now=None):
        if name not in PERSISTED_MODES:
            raise ValueError(f'Not a stored notification mode: {name}')
        now = time.time() if now is None else now
        with self._write('modes') as db:
            if on is None:
                on = not self.modes(now)[name]['on']
            db.execute("""INSERT INTO notification_mode (name, enabled, until, revision, changed_at)
                          VALUES (?, ?, ?, 1, ?) ON CONFLICT (name) DO UPDATE SET
                          enabled = excluded.enabled, until = excluded.until,
                          revision = revision + 1, changed_at = excluded.changed_at""",
                       (name, 1 if on else 0, float(until) if on and until else None, now))
            result = self.modes(now)[name]
        return result

    def retention_gap(self, consumer=None, after=None):
        if after is None:
            after = self.cursor(consumer) if consumer else 0
        lost = self.change_seq('events_pruned_through')
        return lost if int(after) < lost else 0

    def events(self, consumer=None, after=None, limit=200):
        if after is None:
            after = self.cursor(consumer) if consumer else 0
        result = []
        for r in self.db.execute(
                """SELECT e.event_id, e.kind, e.at, e.attrs, n.row_id, n.server_epoch, n.wire_id, n.summary, b.body
                   FROM notification_event e JOIN notification n ON n.row_id = e.notification_id
                   JOIN notification_body b ON b.event_id = e.event_id
                   WHERE e.event_id > ? ORDER BY e.event_id LIMIT ?""", (int(after), int(limit))):
            attrs = _object(r['attrs']) or {}
            title, body = protected(str(attrs.get('summary') or r['summary'] or ''), r['body'] or '')
            if 'summary' in attrs:
                attrs['summary'] = title
            meta = {key: attrs.get(key) for key in ('app', 'entry', 'summary', 'urgency', 'tier')}
            result.append({'event': r['event_id'], 'kind': r['kind'], 't': r['at'], 'row': r['row_id'],
                           'epoch': r['server_epoch'], 'id': r['wire_id'], 'body': body,
                           'metadata_available': all(value is not None for value in meta.values()), **meta})
        return result

    def cursor(self, consumer):
        found = self.db.execute('SELECT event_id FROM consumer_cursor WHERE consumer = ?', (consumer,)).fetchone()
        return found[0] if found else 0

    def commit(self, consumer, event_id, now=None):
        now = time.time() if now is None else now
        with self._write('cursors') as db:
            db.execute("""INSERT INTO consumer_cursor (consumer, event_id, updated_at) VALUES (?, ?, ?)
                          ON CONFLICT (consumer) DO UPDATE SET
                          event_id = MAX(event_id, excluded.event_id), updated_at = excluded.updated_at""",
                       (str(consumer), int(event_id), now))
        return self.cursor(consumer)
