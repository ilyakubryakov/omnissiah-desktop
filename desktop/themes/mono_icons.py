import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import unquote, urlparse

INDEX = Path(os.environ.get('ONINIX_BRAND_ICONS', '/etc/oninix/brand-icons.json'))
MAGICK = Path(os.environ.get('ONINIX_MONO_ICONS_MAGICK', '/etc/oninix/mono-icons-magick'))
CACHE = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache'))) / 'oninix' / 'mono-icons'
MASK_VERSION = 2
MASK_SIZE = 128
WORK_SIZE = 256
RETRY_AFTER = 600

GENERIC = {
    'files', 'terminal', 'calendar', 'mail', 'maps', 'music', 'photos', 'notes', 'contacts', 'clock',
    'camera', 'settings', 'calculator', 'weather', 'store', 'software', 'help', 'manual', 'draw', 'base',
    'math', 'writer', 'calc', 'impress', 'play', 'tv', 'news', 'books', 'drive', 'home', 'meet', 'chat',
    'docs', 'sheets', 'slides', 'forms', 'keep', 'tasks', 'messages', 'phone', 'wallet', 'pay', 'fit',
    'one', 'go', 'git', 'launcher', 'desktop', 'system', 'monitor', 'player', 'viewer', 'editor', 'hub',
    'dolphin', 'ark', 'kate', 'hype', 'vital', 'signed', 'receiver', 'monologue', 'wine', 'proton',
}
FILLER = {'desktop', 'client', 'app', 'launcher', 'hub', 'studio', 'player', 'viewer', 'editor', 'browser',
          'linux', 'pwa', 'web', 'beta', 'nightly', 'stable', 'community', 'edition', 'for', 'url', 'handler'}
HOSTS = {'mail.google.com': 'gmail', 'web.telegram.org': 'telegram', 'app.slack.com': 'slack',
         'chat.openai.com': 'openai', 'chatgpt.com': 'openai', 'claude.ai': 'claude',
         'music.youtube.com': 'youtubemusic', 'open.spotify.com': 'spotify'}
SECOND_LEVEL = {'co', 'com', 'org', 'net', 'ac', 'gov', 'edu'}
PRIVATE_TLDS = {'local', 'localhost', 'lan', 'internal', 'intranet', 'home', 'corp', 'test', 'example', 'invalid', 'arpa'}

def norm(text):
    text = unicodedata.normalize('NFKD', str(text or '')).lower()
    return re.sub(r'[^a-z0-9]', '', text)

def build_index(package, out):
    package = Path(package)
    paths, names = {}, {}
    for entry in json.loads((package / 'data' / 'simple-icons.json').read_text()):
        slug = entry.get('slug') or norm(entry.get('title'))
        try:
            svg = (package / 'icons' / (slug + '.svg')).read_text()
        except OSError:
            continue
        found = re.search(r'<path d="([^"]+)"', svg)
        if not found:
            continue
        paths[slug] = found.group(1)
        aliases = entry.get('aliases') or {}
        titles = [entry.get('title'), *(aliases.get('aka') or []),
                  *(d.get('title') for d in aliases.get('dup') or [] if isinstance(d, dict))]
        for title in titles:
            key = norm(title)
            if key:
                names.setdefault(key, slug)
    for slug in paths:
        names[slug] = slug
    Path(out).write_text(json.dumps({'names': names, 'paths': paths}, separators=(',', ':')))

def load_index(path=None):
    try:
        data = json.loads(Path(path or INDEX).read_text())
        if isinstance(data.get('names'), dict) and isinstance(data.get('paths'), dict):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return {'names': {}, 'paths': {}}

def host_of(app):
    for word in re.split(r'\s+', str(app.get('exec') or '')):
        word = word.strip('"\'')
        word = word.split('=', 1)[1] if word.startswith('--app=') else word
        if word.startswith(('http://', 'https://')):
            try:
                host = (urlparse(word).hostname or '').lower()
            except ValueError:
                host = ''
            if host:
                return host
    cls = str(app.get('cls') or '').lower()
    found = re.match(r'chrome-([a-z0-9.-]+\.[a-z]{2,})__', cls)
    return found.group(1) if found else ''

def host_candidates(host):
    host = re.sub(r'^www\.', '', host)
    if not host or '.' not in host or host.rsplit('.', 1)[1] in PRIVATE_TLDS or not re.search(r'[a-z]', host.rsplit('.', 1)[1]):
        return []
    out = [HOSTS[host]] if host in HOSTS else []
    labels = host.split('.')[:-1]
    if len(labels) > 1 and labels[-1] in SECOND_LEVEL:
        labels = labels[:-1]
    if labels:
        out.append(''.join(reversed(labels)))
        if len(labels) == 1 or labels[0] in {'app', 'web', 'my', 'go', 'open', 'm'}:
            out.append(labels[-1])
    return out

def name_candidates(name):
    name = re.sub(r'\([^)]*\)', ' ', str(name or ''))
    words = [w for w in re.split(r'[\s_\-]+', name) if w]
    out = []
    while words:
        out.append(norm(''.join(words)))
        if len(words) == 1 or norm(words[-1]) not in FILLER:
            break
        words = words[:-1]
    return out

def candidates(app):
    out = [(norm(c), True) for c in host_candidates(host_of(app))]
    web = bool(out) or str(app.get('cls') or '').lower().startswith(('chrome-', 'crx_'))
    for key in name_candidates(app.get('name')):
        out.append((key, False))
    if not web:
        for field in ('id', 'cls', 'icon'):
            value = str(app.get(field) or '')
            if '/' in value:
                value = Path(value).stem
            last = [s for s in value.split('.') if s and s.lower() != 'desktop']
            for key in name_candidates(last[-1] if last else ''):
                out.append((key, False))
    seen, unique = set(), []
    for key, from_host in out:
        if key and key not in seen:
            seen.add(key)
            unique.append((key, from_host))
    return unique

def brand(app, index):
    for key, from_host in candidates(app):
        if not from_host and (len(key) < 3 or key in GENERIC):
            continue
        slug = index['names'].get(key)
        if slug and slug in index['paths']:
            return index['paths'][slug]
    return ''

def icon_file(value):
    value = str(value or '')
    if value.startswith('file://'):
        value = unquote(urlparse(value).path)
    path = Path(value)
    return path if value.startswith('/') and path.is_file() else None

def load_image(path):
    from PIL import Image
    if path.suffix.lower() in {'.svg', '.svgz'}:
        raw = subprocess.run(
            [str(MAGICK) if MAGICK.exists() else 'magick', '-limit', 'memory', '256MiB', '-limit', 'map', '512MiB',
             '-limit', 'disk', '0', '-background', 'none', '-density', '384', str(path),
             '-resize', f'{WORK_SIZE}x{WORK_SIZE}', 'png:-'],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True).stdout
        import io
        image = Image.open(io.BytesIO(raw))
    else:
        image = Image.open(path)
    image = image.convert('RGBA')
    image.thumbnail((WORK_SIZE, WORK_SIZE), Image.LANCZOS)
    canvas = Image.new('RGBA', (WORK_SIZE, WORK_SIZE), (0, 0, 0, 0))
    canvas.paste(image, ((WORK_SIZE - image.width) // 2, (WORK_SIZE - image.height) // 2))
    return canvas

def erode(mask, steps):
    import numpy as np
    out = mask.copy()
    for _ in range(steps):
        padded = np.pad(out, 1, constant_values=False)
        out = out & padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:]
    return out

def otsu(values):
    import numpy as np
    hist, edges = np.histogram(values, bins=128)
    total = hist.sum()
    centers = (edges[:-1] + edges[1:]) / 2
    weight = np.cumsum(hist)
    mean = np.cumsum(hist * centers)
    with np.errstate(divide='ignore', invalid='ignore'):
        between = (mean[-1] * weight - mean * total) ** 2 / (weight * (total - weight))
    between = np.nan_to_num(between[:-1])
    top = np.nonzero(between >= between.max() * (1 - 1e-9))[0]
    best = int(top[len(top) // 2])
    variance = float(values.var())
    eta = float(between[best] / (total * total) / variance) if variance > 0 else 0.0
    return float(edges[best + 1]), eta

def soft_step(values, low, high):
    import numpy as np
    return np.clip((values - low) / max(high - low, 1e-6), 0.0, 1.0)

def stencil(colors, shape, opaque):
    import numpy as np
    from PIL import Image, ImageFilter
    reach = max(2, WORK_SIZE // 128)
    edge = np.zeros(shape.shape)
    for axis in (0, 1):
        ahead, behind = np.roll(colors, -reach, axis), np.roll(colors, reach, axis)
        both = np.roll(opaque, -reach, axis) & np.roll(opaque, reach, axis) & opaque
        step = np.sqrt(((ahead - behind) ** 2).sum(axis=-1))
        edge = np.maximum(edge, np.where(both, step, 0.0))
    lines = Image.fromarray((soft_step(edge, 0.12, 0.26) * 255).astype('uint8'), 'L')
    lines = lines.filter(ImageFilter.MaxFilter(2 * (WORK_SIZE // 52) + 1)).filter(ImageFilter.GaussianBlur(WORK_SIZE / 256))
    return shape * (1.0 - np.asarray(lines, dtype=np.float64) / 255.0)

def flat_mask(image):
    import numpy as np
    data = np.asarray(image, dtype=np.float64) / 255.0
    alpha, colors = data[..., 3], data[..., :3]
    opaque = alpha > 0.5
    area = int(opaque.sum())
    if area < 0.02 * opaque.size:
        return None
    ys, xs = np.nonzero(opaque)
    height, width = ys.max() - ys.min() + 1, xs.max() - xs.min() + 1
    plate = min(height, width) > 0.7 * max(height, width) and area > 0.72 * height * width
    if plate:
        rim = opaque & ~erode(opaque, max(2, WORK_SIZE // 24))
        plate_color = np.median(colors[rim], axis=0)
        distance = np.sqrt(((colors - plate_color) ** 2).sum(axis=-1))
        threshold, eta = otsu(distance[opaque])
        inside = distance[opaque] > threshold
        if eta >= 0.5 and inside.any() and not inside.all():
            far, near = float(distance[opaque][inside].mean()), float(distance[opaque][~inside].mean())
            figure = alpha * soft_step(distance, threshold - 0.15 * (far - near), threshold + 0.15 * (far - near))
            share = float(figure.sum()) / area
            if far - near > 0.12 and 0.05 < share < 0.7:
                fy, fx = np.nonzero((figure > 0.5) & opaque)
                if len(fx) and np.ptp(fx) + 1 >= 0.25 * width and np.ptp(fy) + 1 >= 0.25 * height:
                    return figure
    carved = stencil(colors, alpha, opaque)
    return carved if float(carved.sum()) > 0.35 * area else alpha

def render_mask(mask):
    import numpy as np
    from PIL import Image
    ys, xs = np.nonzero(mask > 0.1)
    if not len(ys):
        return None
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    glyph = Image.fromarray((np.clip(crop, 0, 1) * 255).astype('uint8'), 'L')
    fit = round(MASK_SIZE * 0.94)
    scale = fit / max(glyph.size)
    glyph = glyph.resize((max(1, round(glyph.width * scale)), max(1, round(glyph.height * scale))), Image.LANCZOS)
    alpha = Image.new('L', (MASK_SIZE, MASK_SIZE), 0)
    alpha.paste(glyph, ((MASK_SIZE - glyph.width) // 2, (MASK_SIZE - glyph.height) // 2))
    out = Image.new('RGBA', (MASK_SIZE, MASK_SIZE), (255, 255, 255, 0))
    out.putalpha(alpha)
    return out

def mask_uri(source, cache=None):
    cache = Path(cache or CACHE)
    try:
        stat = source.stat()
        key = hashlib.sha256(f'{MASK_VERSION}\0{source}\0{stat.st_mtime_ns}\0{stat.st_size}'.encode()).hexdigest()[:32]
        target = cache / (key + '.png')
        if target.is_file():
            return target.as_uri() if target.stat().st_size else ''
        cache.mkdir(parents=True, exist_ok=True)
        waiting = cache / (key + '.retry')
        try:
            if time.time() - waiting.stat().st_mtime < RETRY_AFTER:
                return ''
        except OSError:
            pass
        try:
            mask = flat_mask(load_image(source))
            picture = render_mask(mask) if mask is not None else None
        except (ImportError, FileNotFoundError, subprocess.TimeoutExpired) as error:
            print(f'mono-icons: {error}', file=sys.stderr)
            if isinstance(error, subprocess.TimeoutExpired):
                waiting.touch()
            return ''
        except Exception as error:
            print(f'mono-icons: {source}: {error}', file=sys.stderr)
            picture = None
        fd, tmp = tempfile.mkstemp(prefix='.mask-', dir=cache)
        with os.fdopen(fd, 'wb') as stream:
            if picture is not None:
                picture.save(stream, 'PNG')
        os.replace(tmp, target)
        return target.as_uri() if picture is not None else ''
    except OSError:
        return ''

def resolve(apps, index=None, cache=None):
    index = index if index is not None else load_index()
    out = {}
    for app in apps if isinstance(apps, list) else []:
        if not isinstance(app, dict) or not isinstance(app.get('key'), str):
            continue
        out[app['key']] = {}
        try:
            path = brand(app, index)
            if path:
                out[app['key']] = {'path': path}
                continue
            source = icon_file(app.get('file'))
            uri = mask_uri(source, cache) if source else ''
            if uri:
                out[app['key']] = {'mask': uri}
        except Exception as error:
            print(f"mono-icons: {app['key']}: {error}", file=sys.stderr)
    return out

if __name__ == '__main__':
    command, *args = sys.argv[1:]
    if command == 'index':
        build_index(args[0], args[1])
    elif command == 'resolve':
        print(json.dumps(resolve(json.load(sys.stdin))))
