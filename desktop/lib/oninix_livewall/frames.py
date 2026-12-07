import hashlib
import contextlib
import os
from pathlib import Path
import re
import struct
import zlib
import subprocess
import time

import oninix_hypr

from . import config as wall_config
from . import session as wall_session
from . import state as wall_state

_SIZES = {}

def output_size(output, fresh=False):
    cached = _SIZES.get(output)
    if cached and not fresh and time.monotonic() - cached[0] < 30:
        return cached[1]
    size = _output_size(output)
    if size:
        _SIZES[output] = (time.monotonic(), size)
    return size

def _output_size(output):
    try:
        monitor = next(m for m in wall_session.hypr('monitors', 'all') if m.get('name') == output)
        width, height = int(monitor['width']), int(monitor['height'])
        return (height, width) if int(monitor.get('transform') or 0) % 2 else (width, height)
    except (StopIteration, KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        return None

def still_filter(size, placement):
    placement = wall_config.effective(placement)
    width, height = size
    if placement['fit'] == 'fit':
        return (f'scale={width}:{height}:force_original_aspect_ratio=decrease,'
                f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black')
    return (f'scale={width}:{height}:force_original_aspect_ratio=increase,'
            f'crop={width}:{height}:(iw-{width})*{placement["x"]:.3f}:(ih-{height})*{placement["y"]:.3f}')

def frame_path(item, output, placement, properties):
    size = output_size(output)
    if not size:
        return None
    place = wall_config.effective(placement)
    settings = hashlib.sha1('\0'.join(properties).encode()).hexdigest()[:8]
    return wall_state.CACHE / f'frame-{item["id"]}-{size[0]}x{size[1]}-{place["fit"]}-{place["x"]:.3f}-{place["y"]:.3f}-{settings}.png'

def output_size_cached_only(path):
    found = re.search(r'-(\d+)x(\d+)-', path.name)
    return (int(found.group(1)), int(found.group(2))) if found else None

def has_image_data(path):
    try:
        with open(path, 'rb') as png:
            png.seek(8)
            while True:
                header = png.read(8)
                if len(header) < 8:
                    return False
                length, kind = struct.unpack('>I4s', header)
                if kind == b'IDAT':
                    return length > 0
                if kind == b'IEND':
                    return False
                png.seek(length + 4, os.SEEK_CUR)
    except OSError:
        return False

_DECODED = {}
_FLAT = {}
FLAT_SPREAD = 8
FLAT_DAYS = 7

def is_flat(path, timeout=20):
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return False
    if key not in _FLAT:
        try:
            out = subprocess.run(['ffmpeg', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-i', str(path), '-vf',
                                  'scale=256:-1,signalstats,metadata=print:file=-', '-f', 'null', '-'],
                                 capture_output=True, text=True, timeout=timeout).stdout
        except (OSError, subprocess.SubprocessError):
            out = ''
        values = {k: float(v) for k, v in re.findall(r'signalstats\.([YUV](?:MIN|MAX))=([0-9.]+)', out)}
        if len(values) != 6:
            return None
        _FLAT[key] = all(values[c + 'MAX'] - values[c + 'MIN'] < FLAT_SPREAD for c in 'YUV')
    return _FLAT[key]

def frame_failed(path):
    if path is None:
        return False
    try:
        return time.time() - path.with_suffix('.flat').stat().st_mtime < FLAT_DAYS * 86400
    except OSError:
        return False

def png_decodes(path, width, height):
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return False
    if key in _DECODED:
        return _DECODED[key]
    row = 1 + width * 3
    expected, total, ok = height * row, 0, False
    inflate = zlib.decompressobj()

    def rows_valid(chunk, start):
        first = (-start) % row
        return all(b <= 4 for b in chunk[first::row])
    try:
        with open(path, 'rb') as png:
            png.seek(8)
            while True:
                header = png.read(8)
                if len(header) < 8:
                    break
                length, kind = struct.unpack('>I4s', header)
                if kind == b'IDAT':
                    data = png.read(length)
                    crc = png.read(4)
                    if len(data) != length or struct.unpack('>I', crc)[0] != zlib.crc32(b'IDAT' + data):
                        break
                    while data:
                        out = inflate.decompress(data, 1 << 20)
                        if not rows_valid(out, total):
                            data = b''
                            total = -1
                            break
                        total += len(out)
                        data = inflate.unconsumed_tail
                    if total < 0:
                        break
                elif kind == b'IEND':
                    rest = inflate.flush()
                    ok = inflate.eof and rows_valid(rest, total) and total + len(rest) == expected
                    break
                else:
                    png.seek(length + 4, os.SEEK_CUR)
    except (OSError, zlib.error, struct.error):
        ok = False
    _DECODED[key] = ok
    return ok

def frame_ready(path):
    try:
        info = path.stat()
        if info.st_size < 64 or time.time() - info.st_mtime <= 2:
            return False
        with open(path, 'rb') as png:
            head = png.read(33)
            png.seek(-12, os.SEEK_END)
            tail = png.read(12)
    except (OSError, AttributeError, TypeError):
        return False
    if head[:8] != b'\x89PNG\r\n\x1a\n' or head[12:16] != b'IHDR' or tail[4:8] != b'IEND' or not has_image_data(path):
        return False
    width, height = struct.unpack('>II', head[16:24])
    size = output_size_cached_only(path)
    if not width or not height or head[24:29] != b'\x08\x02\x00\x00\x00':
        return False
    if len(head) < 33 or struct.unpack('>I', head[29:33])[0] != zlib.crc32(head[12:29]):
        return False
    if size is not None and abs(width / height - size[0] / size[1]) >= 0.02:
        return False
    if not png_decodes(path, width, height):
        return False
    flat = is_flat(path)
    if flat is None:
        return False
    if flat:
        with contextlib.suppress(OSError):
            path.with_suffix('.flat').touch()
            path.unlink()
        return False
    return True

def prune_cache(keep):
    keep = set(keep) | {p.with_suffix('.flat') for p in keep}
    captured = sorted(wall_state.CACHE.glob('frame-*.captured'), key=lambda p: p.stat().st_mtime, reverse=True)
    for marker in captured[:KEEP_CAPTURED]:
        keep |= {marker, marker.with_suffix('.png')}
    for old in (list(wall_state.CACHE.glob('still-*.png')) + list(wall_state.CACHE.glob('frame-*.png')) + list(wall_state.CACHE.glob('frame-*.flat'))
                + list(wall_state.CACHE.glob('frame-*.captured'))):
        if old not in keep:
            old.unlink(missing_ok=True)

def still_frame(item, output, placement):
    source = item['file'] if item['type'] == 'video' else item['preview']
    size = output_size(output)
    if not source or not Path(source).is_file() or not size:
        return None
    wall_state.CACHE.mkdir(parents=True, exist_ok=True)
    placement = wall_config.effective(placement)
    key = f'{size[0]}x{size[1]}-{placement["fit"]}-{placement["x"]:.3f}-{placement["y"]:.3f}'
    target = wall_state.CACHE / f'still-{item["id"]}-{key}.png'
    if not target.is_file() or target.stat().st_mtime < Path(source).stat().st_mtime:
        part = target.with_suffix('.part.png')
        try:
            done = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-protocol_whitelist', 'file',
                                   '-format_whitelist', wall_state.VIDEO_FORMATS if item['type'] == 'video' else wall_state.IMAGE_FORMATS,
                                   '-i', source, '-frames:v', '1',
                                   '-vf', still_filter(size, placement), str(part)],
                                  stdin=subprocess.DEVNULL, timeout=15).returncode == 0
        except (OSError, subprocess.SubprocessError):
            done = False
        if not done:
            part.unlink(missing_ok=True)
            return None
        part.replace(target)
    return target

def set_hyprpaper(output, path):
    if not path:
        return False
    try:
        out = oninix_hypr.run('hyprpaper', 'wallpaper', f'{output},{path}', capture_output=True,
                             text=True, timeout=12)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip().lower() in {'', 'ok'}

def hyprpaper_shows(output):
    try:
        out = oninix_hypr.run('hyprpaper', 'listactive', capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.stdout.splitlines():
        name, _, path = line.partition(':')
        if name.strip() == output:
            return path.strip()
    return None

def static_wallpaper():
    try:
        out = subprocess.run(['oninix-theme', 'wallpaper-path'], capture_output=True, text=True, timeout=20, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''

KEEP_CAPTURED = 10
