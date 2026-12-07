import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'desktop/bin/oninix-clip-keep'
PNG = b'\x89PNG\r\n\x1a\n' + b'\0IHDR' + bytes(range(256))
TEXT_TYPES = 'text/plain;charset=utf-8\ntext/plain\nUTF8_STRING\n'

class ClipKeepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.stubs = self.root / 'stubs'
        self.stubs.mkdir()
        self.calls = self.root / 'calls'
        self.calls.touch()
        self.types = self.root / 'types'
        self.window = self.root / 'window.json'
        self.fixed_window = False
        self.source = None
        self.copied = self.root / 'copied'
        self.stub('cliphist', f'n=$(cat | wc -c); echo "cliphist $* $CLIPBOARD_STATE $n" >> "{self.calls}"')
        self.wlfail = self.root / 'wlfail'
        self.stub('wl-paste', f'[ "$1" = --list-types ] || exit 2\n[ -e "{self.wlfail}" ] && exit 1\n'
                  f'[ -s "{self.types}" ] || {{ echo "Nothing is copied" >&2; exit 1; }}\ncat "{self.types}"')
        self.stub('wl-copy', f'cat > "{self.copied}"; echo "wl-copy $*" >> "{self.calls}"; '
                  f'echo "$TMPDIR" > "{self.root}/tmpdir"')
        self.monitors = self.root / 'monitors.json'
        self.monitors.write_text(json.dumps([{'activeWorkspace': {'id': 1}}]))
        self.clients = self.root / 'clients.json'
        self.clients.write_text('[]')
        self.slow = self.root / 'slow-hyprctl'
        self.stub('hyprctl', f'[ -e "{self.slow}" ] && {{ rm -f "{self.slow}"; sleep 1.5; }}\n'
                  f'case "$*" in *monitors*) cat "{self.monitors}";; *clients*) cat "{self.clients}";; '
                  f'*) cat "{self.window}";; esac')
        self.runtime = self.root / 'run'
        self.runtime.mkdir(mode=0o700)

    def stub(self, name, body):
        path = self.stubs / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def env(self, state):
        return {'PATH': f'{self.stubs}:{os.environ["PATH"]}', 'HOME': str(self.root),
                'XDG_RUNTIME_DIR': str(self.runtime), 'CLIPBOARD_STATE': state, 'LANG': 'C.UTF-8',
                'ONINIX_CLIP_KEEP_DEADLINE': '2'}

    def set_window(self, **window):
        self.fixed_window = True
        self.window.write_text(json.dumps(window))

    def new_source(self):
        self.source = subprocess.Popen(['sleep', '120'], stdin=subprocess.DEVNULL)
        self.addCleanup(self.source.wait)
        self.addCleanup(self.source.kill)
        self.window.write_text(json.dumps({'class': 'kitty', 'title': 'notes', 'pid': self.source.pid,
                                           'address': '0x55aa'}))

    def event(self, state, data=b'', types=None, **extra_env):
        if state == 'data' and not self.fixed_window:
            self.new_source()
        self.types.write_text(TEXT_TYPES if types is None else types)
        env = {**self.env(state), **extra_env}
        done = subprocess.run([sys.executable, str(SCRIPT)], input=data, env=env, capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode())

    def gone(self):
        if self.source:
            self.source.kill()
            self.source.wait()
        self.event('nil', types='')

    def cleared(self):
        self.event('nil', types='')

    def log(self):
        return self.calls.read_text().splitlines()

    def copies(self):
        return [line for line in self.log() if line.startswith('wl-copy')]

    def test_text_comes_back_after_its_source_exits(self):
        self.event('data', 'привет, world'.encode())
        self.assertEqual(self.log(), ['cliphist store data 19'])
        self.gone()
        self.assertEqual(self.copies(), ['wl-copy --type text/plain;charset=utf-8'])
        self.assertEqual(self.copied.read_text(), 'привет, world')
        kept = self.runtime / 'oninix-clip-keep'
        self.assertEqual(oct(kept.stat().st_mode & 0o777), '0o700')
        self.assertEqual(oct((kept / 'payload').stat().st_mode & 0o777), '0o600')

    def test_image_comes_back_as_its_type(self):
        self.event('data', PNG, types='image/png\n')
        self.gone()
        self.assertEqual(self.copies(), ['wl-copy --type image/png'])
        self.assertEqual(self.copied.read_bytes(), PNG)

    def test_sensitive_copy_forgets_the_kept_one(self):
        self.event('data', b'regular')
        self.event('sensitive', types=TEXT_TYPES + 'x-kde-passwordManagerHint\n')
        self.gone()
        self.assertEqual(self.copies(), [])
        self.assertIn('cliphist store sensitive 0', self.log())

    def test_hint_in_offered_types_is_never_kept(self):
        self.event('data', b'secret', types=TEXT_TYPES + 'x-kde-passwordManagerHint\n')
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_copy_from_a_password_manager_window_is_not_kept(self):
        self.set_window(**{'class': '1Password', 'initialClass': '1Password', 'pid': os.getpid()})
        self.event('data', b'hunter2')
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_huge_binary_and_non_text_copies_are_not_kept_but_reach_history(self):
        big = b'a' * (16 * 1024 * 1024 + 1)
        for data, types in ((big, TEXT_TYPES), (b'\0\1\2binary', 'application/x-thing\n'),
                            (b'file:///tmp/a.txt\r\n', 'text/uri-list\n'), (b'\xff\xfe bad', TEXT_TYPES)):
            self.event('data', data, types=types)
            self.gone()
        self.assertEqual(self.copies(), [])
        self.assertIn(f'cliphist store data {len(big)}', self.log())

    def test_a_newer_unkeepable_copy_replaces_the_kept_one(self):
        self.event('data', b'old text')
        self.event('data', b'', types=TEXT_TYPES)
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_no_reoffer_while_something_owns_the_clipboard(self):
        self.event('data', b'kept')
        self.event('nil', types='text/plain\n')
        self.assertEqual(self.copies(), [])

    def test_reoffer_happens_once_and_a_later_clear_is_final(self):
        self.event('data', b'loop')
        self.gone()
        self.event('data', b'loop')
        meta = json.loads((self.runtime / 'oninix-clip-keep/meta.json').read_text())
        self.assertEqual(len(meta['offers']), 1)
        for _ in range(4):
            self.cleared()
        self.assertEqual(len(self.copies()), 1)
        self.assertFalse((self.runtime / 'oninix-clip-keep/payload').exists())

    def test_focused_window_is_read_before_the_payload(self):
        self.new_source()
        self.set_window(**{'class': 'KeePassXC', 'pid': self.source.pid})
        proc = subprocess.Popen([sys.executable, str(SCRIPT)], stdin=subprocess.PIPE, env=self.env('data'),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        self.set_window(**{'class': 'kitty', 'pid': self.source.pid})
        proc.communicate(b'client data', timeout=30)
        self.assertEqual(proc.returncode, 0)
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_stale_slow_event_does_not_replace_a_newer_one(self):
        self.new_source()
        slow = subprocess.Popen([sys.executable, str(SCRIPT)], stdin=subprocess.PIPE, env=self.env('data'),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        slow.stdin.write(b'older copy')
        self.event('data', b'newer copy')
        slow.communicate(timeout=30)
        self.assertEqual(slow.returncode, 0)
        self.gone()
        self.assertEqual(self.copied.read_bytes(), b'newer copy')

    def test_missing_cliphist_does_not_break_keeping(self):
        (self.stubs / 'cliphist').unlink()
        os.symlink('/nonexistent', self.stubs / 'cliphist')
        self.event('data', b'still kept')
        self.gone()
        self.assertEqual(self.copied.read_bytes(), b'still kept')

    def test_secret_looking_text_is_not_kept_and_drops_the_older_copy(self):
        for secret in ('Xk9#mPq2vL7zR', 'password: hunter2hunter2', 'ghp_' + 'a1B2' * 9,
                       '-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n', 'api_key=sk-abcdefabcdefabcdefabcdefabcd'):
            self.event('data', b'harmless note')
            self.event('data', secret.encode())
            self.gone()
            self.assertEqual(self.copies(), [], secret)
        self.event('data', b'a normal sentence to keep')
        self.gone()
        self.assertEqual(self.copied.read_bytes(), b'a normal sentence to keep')

    def test_copy_while_the_title_names_a_password_manager_is_not_kept(self):
        self.set_window(**{'class': 'google-chrome', 'title': '1Password - Google Chrome', 'pid': os.getpid()})
        self.event('data', b'plain words')
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_wl_copy_spools_into_the_runtime_dir(self):
        self.event('data', b'kept text')
        self.gone()
        self.assertEqual((self.root / 'tmpdir').read_text().strip(), str(self.runtime / 'oninix-clip-keep'))

    def test_hung_source_is_dropped_within_the_deadline(self):
        self.event('data', b'older copy')
        self.types.write_text(TEXT_TYPES)
        proc = subprocess.Popen([sys.executable, str(SCRIPT)], stdin=subprocess.PIPE, env=self.env('data'),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        proc.stdin.write(b'partial')
        proc.stdin.flush()
        try:
            self.assertEqual(proc.wait(timeout=15), 0)
        finally:
            proc.stdin.close()
            proc.kill()
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_stalled_cliphist_does_not_block_the_watcher(self):
        self.stub('cliphist', 'exec sleep 30')
        started = time.monotonic()
        self.event('data', b'x' * (4 * 1024 * 1024))
        self.assertLess(time.monotonic() - started, 15)
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_live_source_clearing_its_copy_is_respected(self):
        self.event('data', b'cedar-river-orbit-cobalt')
        self.cleared()
        self.assertEqual(self.copies(), [])
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_unknown_source_never_restores(self):
        self.set_window(**{'class': 'kitty'})
        self.event('data', b'no source known')
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_unknown_clipboard_state_never_restores(self):
        self.event('data', b'kept text')
        self.wlfail.touch()
        self.gone()
        self.assertEqual(self.copies(), [])

    def test_long_whitespace_text_is_checked_within_the_deadline(self):
        started = time.monotonic()
        self.event('data', b'password' + b' ' * 200000 + b'|' * 200000)
        self.assertLess(time.monotonic() - started, 5)
        self.gone()
        self.assertEqual(len(self.copies()), 1)

    def origin(self):
        path = self.runtime / 'oninix-clip-keep/origin.json'
        self.assertEqual(oct(path.stat().st_mode & 0o777), '0o600')
        return json.loads(path.read_text())

    def test_event_number_is_taken_before_the_window_queries(self):
        self.new_source()
        self.slow.touch()
        first = subprocess.Popen([sys.executable, str(SCRIPT)], stdin=subprocess.PIPE, env=self.env('data'),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        self.event('data', b'newer copy')
        first.communicate(b'older copy', timeout=30)
        self.assertEqual(first.returncode, 0)
        self.gone()
        self.assertEqual(self.copied.read_bytes(), b'newer copy')

if __name__ == '__main__':
    unittest.main()
