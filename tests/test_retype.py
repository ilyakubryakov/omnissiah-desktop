from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop/lib'))
import oninix_retype as r

class UsageTest(unittest.TestCase):
    def test_usage_with_arguments(self):
        script = Path(__file__).resolve().parents[1] / 'desktop/bin/oninix-retype'
        for argument, status in (('--help', 0), ('unexpected', 2)):
            with self.subTest(argument=argument):
                result = subprocess.run([sys.executable, script, argument], text=True, capture_output=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertTrue(result.stdout.startswith('Usage: oninix-retype'))
                self.assertEqual(result.stderr, '')

class FakeDesktop:

    def __init__(self, field='Hello ghbdtn', clip=(b'owner copy', ['text/plain;charset=utf-8']),
                 window=None, locked=False, layouts='us,ru', sets_primary=True):
        self.field = field
        self.clip, self.types = clip
        self.primary, self.primary_types = b'old primary', ['text/plain;charset=utf-8']
        self.win = window if window is not None else {'address': '0xabc', 'class': 'org.telegram.desktop', 'title': 'Chat'}
        self.is_locked = locked
        self.layout_list = layouts
        self.sets_primary = sets_primary
        self.selection = ''
        self.events = []
        self.switched = None
        self.history = []
        self.on_offered = None

    def window(self): return self.win
    def locked(self): return self.is_locked
    def layouts(self): return self.layout_list

    def offered(self, primary=False):
        if self.on_offered and not primary:
            self.on_offered(self)
        return list(self.primary_types if primary else self.types)

    def read(self, mime, primary=False):
        if primary:
            return self.primary if mime in self.primary_types else None
        if mime in self.types:
            return self.clip
        if mime.startswith('text/plain') and any(t.startswith('text/') for t in self.types):
            return self.clip
        return None

    def clear(self, primary=False):
        if primary:
            self.primary, self.primary_types = None, []
        else:
            self.clip, self.types = None, []

    def put(self, data, mime, sensitive=True):
        self.clip, self.types = data, [mime, r.SENSITIVE_HINT] if sensitive else [mime]
        self.events.append(('put', data, mime))

    def notify(self, body):
        self.events.append(('notify', body))

    def app_copy(self, data, types=('text/plain;charset=utf-8',)):
        self.clip, self.types = data, list(types)
        if r.SENSITIVE_HINT not in types:
            self.history.append(data)

    def shortcut(self, address, mods, key):
        self.events.append(('key', address, mods, key))
        if (mods, key) == ('CTRL SHIFT', r.KEY_LEFT):
            stripped = self.field.rstrip(' ')
            start = stripped.rfind(' ') + 1
            self.selection = self.field[start:]
            if self.sets_primary and self.selection:
                self.primary, self.primary_types = self.selection.encode(), ['text/plain;charset=utf-8']
        elif (mods, key) == ('CTRL', r.KEY_V):
            self.field = self.field[:len(self.field) - len(self.selection)] + self.clip.decode()
            self.selection = ''
        elif (mods, key) == ('', r.KEY_RIGHT):
            self.selection = ''

    def switch_layout(self, index): self.switched = index
    def sleep(self, seconds): pass

class ConversionTests(unittest.TestCase):
    def test_latin_typed_in_wrong_layout_becomes_russian(self):
        self.assertEqual(r.convert('ghbdtn'), ('привет', 'ru'))
        self.assertEqual(r.convert('Ghbdtn,'), ('Приветб', 'ru'))
        self.assertEqual(r.convert('j,]tlbybnm'), ('объединить', 'ru'))
        self.assertEqual(r.convert("`krf'"), ('ёлкаэ', 'ru'))

    def test_cyrillic_typed_in_wrong_layout_becomes_english(self):
        self.assertEqual(r.convert('руддщ'), ('hello', 'en'))
        self.assertEqual(r.convert('лгиусед'), ('kubectl', 'en'))
        self.assertEqual(r.convert('Ыщьуерштп.'), ('Something/', 'en'))

    def test_round_trip_and_neutral_text(self):
        for word in ('ghbdtn', 'Hello', 'qwerty[]', 'ЙЦУКЕН'):
            converted, target = r.convert(word)
            self.assertEqual(r.convert(converted, 'en' if target == 'ru' else 'ru')[0], word)
        self.assertEqual(r.convert('123 '), ('123 ', None))

    def test_tables_are_one_to_one(self):
        self.assertEqual(len(r.EN), len(r.RU))
        self.assertEqual(len(set(r.EN)), len(r.EN))
        self.assertEqual(len(set(r.RU)), len(r.RU))

    def test_layout_index(self):
        self.assertEqual(r.layout_index('us,ru', 'ru'), 1)
        self.assertEqual(r.layout_index('ru, us', 'en'), 1)
        self.assertIsNone(r.layout_index('us', 'ru'))

class RetypeTests(unittest.TestCase):
    def test_retypes_word_switches_layout_and_restores_clipboard(self):
        desk = FakeDesktop()
        self.assertEqual(r.retype(desk), 'retyped')
        self.assertEqual(desk.field, 'Hello привет')
        self.assertEqual(desk.switched, 1)
        self.assertEqual(desk.clip, b'owner copy', 'Restored although our copy carries the sensitive hint')
        self.assertEqual(desk.events[-1], ('put', b'owner copy', 'text/plain;charset=utf-8'))
        self.assertFalse([e for e in desk.events if e[0] == 'key' and e[3] == 'code:54'], 'Never Ctrl+C')
        self.assertEqual(desk.history, [], 'Nothing reaches the clipboard history')
        self.assertTrue(all(e[1] == '0xabc' for e in desk.events if e[0] == 'key'))

    def test_app_without_primary_selection_gets_a_notice_and_no_copy(self):
        desk = FakeDesktop(sets_primary=False)
        self.assertEqual(r.retype(desk), 'no primary selection')
        self.assertEqual(desk.field, 'Hello ghbdtn')
        self.assertEqual(desk.selection, '', 'Selection dropped with Right')
        self.assertIn(('notify', r.NO_PRIMARY), desk.events)
        self.assertFalse([e for e in desk.events if e[0] == 'put' or (e[0] == 'key' and e[3] == 'code:54')])
        self.assertEqual((desk.clip, desk.history), (b'owner copy', []))

    def test_trailing_space_is_kept(self):
        desk = FakeDesktop(field='руддщ ')
        r.retype(desk)
        self.assertEqual((desk.field, desk.switched), ('hello ', 0))

    def test_image_clipboard_is_restored_as_image(self):
        desk = FakeDesktop(clip=(b'\x89PNG', ['image/png']))
        self.assertEqual(r.retype(desk), 'retyped')
        self.assertEqual((desk.clip, desk.types[0]), (b'\x89PNG', 'image/png'))

    def test_plain_text_wins_when_offered_next_to_an_image(self):
        desk = FakeDesktop(clip=(b'caption', ['image/png', 'text/plain']))
        r.retype(desk)
        self.assertEqual((desk.clip, desk.types[0]), (b'caption', 'text/plain'))

    def test_html_copy_is_restored_as_plain_text(self):
        desk = FakeDesktop(clip=(b'plain', ['text/html', 'text/plain;charset=utf-8']))
        r.retype(desk)
        self.assertEqual((desk.clip, desk.types[0]), (b'plain', 'text/plain;charset=utf-8'))

    def test_empty_clipboard_is_left_empty(self):
        desk = FakeDesktop(clip=(None, []))
        self.assertEqual(r.retype(desk), 'retyped')
        self.assertEqual((desk.clip, desk.types), (None, []))

    def test_every_restore_is_sensitive(self):
        desk = FakeDesktop()
        r.retype(desk)
        self.assertEqual(desk.history, [])
        self.assertTrue(all(e[0] != 'put' or len(e) == 3 for e in desk.events))

    def test_password_managers_are_never_touched(self):
        for window in ({'address': '0x1', 'class': '1Password', 'title': 'x'},
                       {'address': '0x1', 'class': 'org.keepassxc.KeePassXC', 'title': 'x'},
                       {'address': '0x1', 'class': 'google-chrome', 'title': 'Unlock 1Password'}):
            desk = FakeDesktop(window=window)
            self.assertEqual(r.retype(desk), 'password manager')
            self.assertEqual(desk.events, [])
            self.assertEqual(desk.clip, b'owner copy')

    def test_sensitive_clipboard_is_never_touched(self):
        desk = FakeDesktop(clip=(b'secret', ['text/plain', r.SENSITIVE_HINT]))
        self.assertEqual(r.retype(desk), 'sensitive clipboard')
        self.assertEqual((desk.events, desk.clip), ([], b'secret'))

    def test_password_copied_between_listing_and_read_aborts(self):
        desk = FakeDesktop()
        calls = []
        def swap(d):
            calls.append(1)
            if len(calls) == 2:
                d.clip, d.types = b'pw', ['text/plain;charset=utf-8', r.SENSITIVE_HINT]
        desk.on_offered = swap
        self.assertEqual(r.retype(desk), 'clipboard changed')
        self.assertEqual(desk.events, [])
        self.assertEqual(desk.clip, b'pw')

    def test_password_copied_during_the_run_is_not_overwritten(self):
        desk = FakeDesktop()
        original = desk.shortcut
        def shortcut(address, mods, key):
            original(address, mods, key)
            if key == r.KEY_V:
                desk.clip, desk.types = b'pw', ['text/plain', r.SENSITIVE_HINT]
        desk.shortcut = shortcut
        r.retype(desk)
        self.assertEqual(desk.clip, b'pw')
        self.assertFalse([e for e in desk.events if e[0] == 'put' and e[1] == b'owner copy'])

    def test_fresh_owner_copy_before_our_paste_aborts_without_touching_it(self):
        desk = FakeDesktop()
        original = desk.read
        def read(mime, primary=False):
            value = original(mime, primary)
            if primary and value:
                desk.app_copy(b'fresh')
            return value
        desk.read = read
        self.assertEqual(r.retype(desk), 'clipboard changed')
        self.assertEqual((desk.clip, desk.field), (b'fresh', 'Hello ghbdtn'))
        self.assertFalse([e for e in desk.events if e[0] == 'put'])

    def test_fresh_owner_copy_during_the_run_is_kept(self):
        for fresh in ((b'new text', ['text/plain;charset=utf-8']), (b'\x89PNG', ['image/png'])):
            desk = FakeDesktop()
            original = desk.shortcut
            def shortcut(address, mods, key, fresh=fresh):
                original(address, mods, key)
                if key == r.KEY_V:
                    desk.clip, desk.types = fresh[0], list(fresh[1])
            desk.shortcut = shortcut
            r.retype(desk)
            self.assertEqual(desk.clip, fresh[0])

    def test_refuses_lock_screen_terminals_and_unknown_window(self):
        self.assertEqual(r.retype(FakeDesktop(locked=True)), 'locked')
        self.assertEqual(r.retype(FakeDesktop(window={'address': '0x1', 'class': 'kitty'})), 'unsupported window')
        self.assertEqual(r.retype(FakeDesktop(window={'address': '0x1', 'class': 'Wfica'})), 'unsupported window')
        self.assertEqual(r.retype(FakeDesktop(window={})), 'no window')
        self.assertEqual(r.retype(FakeDesktop(window={'address': '0x1; rm', 'class': 'x'})), 'no window')

    def test_nothing_convertible_drops_the_selection_and_restores(self):
        desk = FakeDesktop(field='total 123')
        self.assertEqual(r.retype(desk), 'nothing to retype')
        self.assertEqual(desk.field, 'total 123')
        self.assertEqual(desk.selection, '')
        self.assertEqual(desk.clip, b'owner copy')
        self.assertIsNone(desk.switched)

    def test_unknown_clipboard_format_is_refused_before_any_key(self):
        desk = FakeDesktop(clip=(b'x', ['application/x-custom']))
        self.assertEqual(r.retype(desk), 'clipboard format')
        self.assertEqual(desk.events, [])

class SelectionEdgeCases(unittest.TestCase):

    def test_pinentry_windows_are_refused(self):
        for cls in ('pinentry-gtk-2', 'pinentry-qt', 'org.gnupg.pinentry-qt', 'pinentry-gnome3'):
            self.assertTrue(r.is_sensitive_window({'class': cls, 'title': ''}), cls)

    def test_primary_with_plain_text_type_is_read(self):
        class D:
            def __init__(self): self.n = 0
            def sleep(self, s): pass
            def offered(self, primary=False): return ['text/plain', 'UTF8_STRING']
            def read(self, mime, primary=False): return 'ghbdtn' if mime == 'text/plain' else None
        self.assertEqual(r.selected_word(D()), 'ghbdtn')

if __name__ == '__main__':
    unittest.main()
