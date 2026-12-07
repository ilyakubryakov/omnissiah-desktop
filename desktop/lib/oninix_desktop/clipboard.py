from .common import runtime
from .common import run
from .common import read_json
from .common import ENV
import fcntl
import hashlib
import json
import os
import re
import selectors
import time
import subprocess
import oninix_shell as shell
import oninix_shelf

def clipboard_rows():
    return [line for line in run(['cliphist', 'list']).decode(errors='replace').splitlines() if re.match(r'^\d+\t', line)]

def clip_line(identifier):
    if not re.fullmatch(r'\d+', identifier):
        raise ValueError('Invalid clipboard ID')
    line = next((line for line in clipboard_rows() if line.split('\t', 1)[0] == identifier), None)
    if line is None:
        raise ValueError('This clipboard entry has expired')
    return line

def decode(line, limit=16 * 1024 * 1024, timeout=3):
    with subprocess.Popen(['cliphist', 'decode'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=ENV) as process:
        try:
            process.stdin.write((line + '\n').encode())
            process.stdin.close()
            data = bytearray()
            deadline = time.monotonic() + timeout
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise ValueError('Clipboard entry took too long to read')
                    chunk = os.read(process.stdout.fileno(), min(65536, limit + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > limit:
                        raise ValueError('Entry is too large for the desktop preview (16 MiB)')
            if process.wait(timeout=max(0.01, deadline - time.monotonic())):
                raise ValueError('Clipboard entry is unavailable')
            return bytes(data)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()

CLIP_PINS_MAX = 12
CLIP_PIN_BYTES = 64 * 1024

def clip_pins_path():
    return shell.state() / 'oninix/clipboard-pins.json'

def clip_pins():
    pins = read_json(clip_pins_path(), [])
    return [p for p in pins if isinstance(p, dict) and isinstance(p.get('key'), str) and isinstance(p.get('text'), str)] if isinstance(pins, list) else []

def clip_pins_save(pins):
    shell.atomic(clip_pins_path(), json.dumps(pins))

def clip_text(identifier):
    if identifier.startswith('pin:'):
        pin = next((p for p in clip_pins() if p['key'] == identifier[4:]), None)
        if pin is None:
            raise ValueError('This pinned entry no longer exists')
        return pin['text'].encode()
    return decode(clip_line(identifier))

def clip_pin(identifier):
    data = clip_text(identifier)
    if b'\x00' in data[:4096] or data.startswith((b'\x89PNG', b'\xff\xd8\xff', b'GIF8', b'RIFF')):
        raise ValueError('Only text entries can be pinned')
    if len(data) > CLIP_PIN_BYTES:
        raise ValueError('Entry is too large to pin (64 KiB)')
    text = data.decode(errors='replace')
    path = clip_pins_path()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pins = [p for p in clip_pins() if p['text'] != text]
        if len(pins) >= CLIP_PINS_MAX:
            raise ValueError(f'Up to {CLIP_PINS_MAX} pins: unpin one first')
        pins.insert(0, {'key': hashlib.sha256(text.encode()).hexdigest()[:12], 'text': text, 'at': int(time.time())})
        clip_pins_save(pins)

def clip_transform(identifier, kind):
    text = clip_text(identifier).decode(errors='strict').strip()
    if kind == 'json':
        result = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    elif kind == 'base64':
        import base64
        import binascii
        try:
            raw = base64.b64decode(text + '=' * (-len(text) % 4), altchars=b'-_' if ('-' in text or '_' in text) else None, validate=True)
            result = raw.decode('utf-8')
        except (binascii.Error, UnicodeDecodeError):
            raise ValueError('Not base64-encoded text')
    else:
        raise ValueError('Unknown transform')
    command = ['wl-copy', '--sensitive'] if kind == 'base64' else ['wl-copy']
    subprocess.run(command, input=result.encode(), stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=6, check=True, env=ENV)

def clipboard():
    rows = []
    directory = runtime() / 'clipboard'
    directory.mkdir(mode=0o700, exist_ok=True)
    for old in directory.glob('*.preview'):
        old.unlink()
    rows = [{'id': 'pin:' + p['key'], 'text': p['text'][:8192], 'image': '', 'pinned': True} for p in clip_pins()]
    for line in clipboard_rows()[:200]:
        identifier, text = line.split('\t', 1)
        row = {'id': identifier, 'text': text, 'image': '', 'pinned': False}
        if len(rows) < 30:
            try:
                data = decode(line)
                if data.startswith((b'\x89PNG\r\n', b'\xff\xd8\xff', b'GIF87a', b'GIF89a')) or (data[:4] == b'RIFF' and data[8:12] == b'WEBP'):
                    target = directory / (identifier + '.preview')
                    target.write_bytes(data)
                    row['image'] = target.as_uri()
                elif b'\x00' not in data[:4096]:
                    row['text'] = data[:8192].decode(errors='replace')
            except Exception:
                pass
        rows.append(row)
    return rows

def shelf_items():
    return oninix_shelf.listing()['items']

def shelf_add(paths, copy=False):
    return oninix_shelf.add_paths(paths, copy=copy)

def shelf_clip(data):
    return oninix_shelf.add_clip(data)

def shelf_remove(path):
    return oninix_shelf.remove([path])

def shelf():
    return oninix_shelf.listing()
