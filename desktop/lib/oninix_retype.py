import re
import shutil
import subprocess
import time

import oninix_hypr
import oninix_notify

EN = "`qwertyuiop[]asdfghjkl;'zxcvbnm,./" + '~QWERTYUIOP{}ASDFGHJKL:"ZXCVBNM<>?@#$^&'
RU = 'ёйцукенгшщзхъфывапролджэячсмитьбю.' + 'ЁЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,"№;:?'
TO_RU = dict(zip(EN, RU))
TO_EN = dict(zip(RU, EN))

PASSWORD_MANAGERS = {'1password', 'com.onepassword.onepassword', 'keepassxc', 'org.keepassxc.keepassxc',
                     'bitwarden', 'com.bitwarden.desktop', 'org.gnome.seahorse.application', 'kwalletmanager5',
                     'org.kde.kwalletmanager', 'org.kde.kwalletmanager5', 'pinentry', 'gcr-prompter'}
UNSUPPORTED = {'kitty', 'foot', 'alacritty', 'org.wezfurlong.wezterm', 'com.mitchellh.ghostty',
               'org.kde.konsole', 'emacs', 'wfica'}
SENSITIVE_HINT = 'x-kde-passwordManagerHint'

KEY_LEFT, KEY_RIGHT, KEY_V = 'code:113', 'code:114', 'code:55'

def direction(text):
    cyrillic = sum(1 for c in text if 'а' <= c.lower() <= 'я' or c in 'ёЁ')
    latin = sum(1 for c in text if 'a' <= c.lower() <= 'z')
    if not cyrillic and not latin:
        return None
    return 'en' if cyrillic > latin else 'ru'

def convert(text, target=None):
    target = target or direction(text)
    if target is None:
        return text, None
    table = TO_EN if target == 'en' else TO_RU
    return ''.join(table.get(c, c) for c in text), target

def is_sensitive_window(window):
    name = str(window.get('class') or '').lower()
    title = str(window.get('title') or '').lower()
    return (name in PASSWORD_MANAGERS or 'keepass' in name or 'pinentry' in name
            or '1password' in title or 'keepass' in title)

def refusal(window, locked, offered):
    if locked:
        return 'locked'
    if not window.get('address') or not re.fullmatch(r'0x[0-9a-f]+', str(window['address'])):
        return 'no window'
    if is_sensitive_window(window):
        return 'password manager'
    if str(window.get('class') or '').lower() in UNSUPPORTED:
        return 'unsupported window'
    if SENSITIVE_HINT in offered:
        return 'sensitive clipboard'
    return ''

def layout_index(layouts, target):
    names = [n.strip() for n in str(layouts or '').split(',')]
    wanted = 'us' if target == 'en' else 'ru'
    return names.index(wanted) if wanted in names else None

def saved_type(offered):
    text = next((t for t in ('text/plain;charset=utf-8', 'text/plain') if t in offered), None)
    image = next((t for t in offered if t.startswith('image/')), None)
    return text or image or ('text/html' if 'text/html' in offered else None)

class Desktop:

    def __init__(self):
        self.copy = shutil.which('wl-copy')
        self.paste = shutil.which('wl-paste')
        if not self.copy or not self.paste:
            raise RuntimeError('wl-clipboard is not installed.')

    def hypr(self, *args):
        return oninix_hypr.query(*args, stdin=subprocess.DEVNULL, timeout=2)

    def window(self):
        return self.hypr('activewindow')

    def locked(self):
        return self.hypr('locked').get('locked', True)

    def layouts(self):
        keyboards = self.hypr('devices').get('keyboards', [])
        main = next((k for k in keyboards if k.get('main')), keyboards[0] if keyboards else {})
        return main.get('layout', '')

    def offered(self, primary=False):
        flags = ['--primary'] if primary else []
        result = subprocess.run([self.paste, *flags, '--list-types'], capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=3)
        return result.stdout.decode(errors='replace').splitlines() if result.returncode == 0 else []

    def read(self, mime, primary=False):
        flags = ['--primary'] if primary else []
        result = subprocess.run([self.paste, *flags, '--no-newline', '--type', mime], capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=3)
        return result.stdout if result.returncode == 0 else None

    def clear(self, primary=False):
        flags = ['--primary'] if primary else []
        subprocess.run([self.copy, *flags, '--clear'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=3)

    def put(self, data, mime, sensitive=True):
        flags = ['--sensitive'] if sensitive else []
        subprocess.run([self.copy, *flags, '--type', mime], input=data, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=3, check=True)

    def notify(self, body):
        oninix_notify.send('-a', 'OniNix', '-t', '3000', '--', 'Retype', body, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)

    def shortcut(self, address, mods, key):
        command = "hl.dsp.send_shortcut({mods='" + mods + "', key='" + key + "', window='address:" + address + "'})"
        oninix_hypr.run('dispatch', command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=3, check=True)

    def switch_layout(self, index):
        oninix_hypr.run('switchxkblayout', 'all', str(index), stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)

    def sleep(self, seconds):
        time.sleep(seconds)

TEXT = 'text/plain;charset=utf-8'

def snapshot(desktop):
    offered = desktop.offered()
    if SENSITIVE_HINT in offered:
        return 'sensitive clipboard'
    mime = saved_type(offered)
    if offered and not mime:
        return 'clipboard format'
    data = desktop.read(mime) if mime else None
    if mime and data is None:
        return 'clipboard unreadable'
    if desktop.offered() != offered:
        return 'clipboard changed'
    return offered, mime, data

NO_PRIMARY = 'Retype: this app does not share its selection'

def selected_word(desktop):
    for _ in range(5):
        desktop.sleep(.03)
        offered = desktop.offered(primary=True)
        if SENSITIVE_HINT in offered:
            return None
        mime = next((m for m in (TEXT, 'text/plain', 'UTF8_STRING', 'STRING') if m in offered), None)
        word = desktop.read(mime, primary=True) if mime else None
        if word:
            return word
    return None

def unchanged(desktop, offered, saved):
    now = desktop.offered()
    if now != offered:
        return False
    mime = saved_type(now)
    return not mime or desktop.read(mime) == saved

def holds_ours(desktop, put):
    now = [t for t in desktop.offered() if t != SENSITIVE_HINT]
    return bool(now) and TEXT in now and desktop.read(TEXT) == put

def retype(desktop):
    window = desktop.window()
    reason = refusal(window, desktop.locked(), [])
    if reason:
        return reason
    taken = snapshot(desktop)
    if isinstance(taken, str):
        return taken
    offered, mime, saved = taken
    address = window['address']
    status = 'nothing to retype'
    selected = False
    put = None
    try:
        desktop.clear(primary=True)
        desktop.shortcut(address, 'CTRL SHIFT', KEY_LEFT)
        selected = True
        word = selected_word(desktop)
        if not word:
            status = 'no primary selection'
            desktop.notify(NO_PRIMARY)
            return status
        text = word.decode(errors='replace')
        if '\n' in text or len(text) > 64:
            return status
        converted, target = convert(text)
        if not target or converted == text:
            return status
        if not unchanged(desktop, offered, saved):
            status = 'clipboard changed'
            return status
        put = converted.encode()
        desktop.put(put, TEXT)
        desktop.shortcut(address, 'CTRL', KEY_V)
        desktop.sleep(.3)
        index = layout_index(desktop.layouts(), target)
        if index is not None:
            desktop.switch_layout(index)
        status = 'retyped'
        return status
    finally:
        if selected and status != 'retyped':
            desktop.shortcut(address, '', KEY_RIGHT)
        if put is not None and holds_ours(desktop, put):
            if mime:
                desktop.put(saved, mime, sensitive=False)
            else:
                desktop.clear()
