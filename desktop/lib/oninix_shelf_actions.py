import os
import json
from pathlib import Path
import shutil
import stat
import tempfile

import oninix_shelf as base

FORMATS = {'jpg', 'png', 'webp'}
LIMIT = 128 * 1024 * 1024

def send_link(key, peer):
    from oninix_desktop import mobile
    with base.Shelf() as shelf:
        item = shelf.by_id(key)
        if not item or item['kind'] != 'text' or not item.get('owned') or item.get('sensitive'):
            raise base.ShelfError('Only public text tiles can be shared as links.')
        with Path(item['path']).open('rb') as stream:
            data = stream.read(16385)
        if len(data) > 16384:
            raise base.ShelfError('Link is too long.')
        try:
            link = data.decode().strip()
            request = json.loads(peer)
            if not isinstance(request, dict) or base.looks_secret(link):
                raise ValueError()
        except ValueError:
            raise base.ShelfError('Select a public link and an available mobile device.') from None
    result = mobile.request(json.dumps(dict(request, action='link', url=link)))
    if not result.get('ok'):
        raise base.ShelfError(result.get('error', 'Link sharing failed.'))
    return {'sent': [key]}

def fingerprint(path):
    if base.is_remote_path(path):
        raise base.ShelfError('Save a local copy first.')
    try:
        info = Path(path).lstat()
    except OSError:
        raise base.ShelfError('A source is no longer available.') from None
    if not stat.S_ISREG(info.st_mode):
        raise base.ShelfError('Select local regular files.')
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size

def process(argv, message, timeout=60):
    if not shutil.which(argv[0]):
        raise base.ShelfError(f'{argv[0]} is not installed.')
    if base.run(argv, timeout=timeout, check=False).returncode:
        raise base.ShelfError(message)

def picture(src, target, cutout=False):
    args = ['magick', '-limit', 'thread', '2', '-limit', 'memory', '192MiB',
            '-limit', 'map', '256MiB', '-limit', 'disk', '0', '-limit', 'list-length', '2',
            f'{src.suffix[1:]}:{src}[0]', '-auto-orient', '-strip']
    if cutout:
        args += ['-alpha', 'set', '-fuzz', '8%', '-fill', 'none', '-draw', 'alpha 0,0 floodfill']
    elif target.suffix == '.jpg':
        args += ['-background', 'white', '-alpha', 'remove', '-alpha', 'off', '-quality', '92']
    process([*args, target], 'Image conversion failed. Choose a smaller still picture.')

def generate(action, inputs, target):
    if action in ('cutout', 'convert'):
        picture(inputs[0], target, action == 'cutout')
    elif action == 'pdf':
        pages = []
        for src in inputs:
            if src.suffix == '.pdf':
                pages.append(src)
                continue
            raster = src.with_suffix('.normalized.png')
            picture(src, raster)
            page = src.with_suffix('.pdf')
            process(['img2pdf', '-o', page, raster], 'Could not turn an image into a PDF.')
            raster.unlink()
            pages.append(page)
        process(['qpdf', '--empty', '--pages', *pages, '--', target],
                'PDF creation failed. Check the files for damage or password protection.')
    elif action == 'read-text':
        texts = []
        for src in inputs:
            done = base.run(['tesseract', '-l', base.OCR_LANGUAGES, src, '-'], timeout=90, check=False)
            text = done.stdout.decode(errors='replace').strip()
            if done.returncode or not text:
                raise base.ShelfError('No readable text in one of the pictures. Try a smaller selection.')
            texts.append(text)
        result = ('\n\n'.join(texts) + '\n').encode()
        if len(result) > base.TEXT_MAX:
            raise base.ShelfError('Recognized text exceeds the 1 MB limit.')
        target.write_bytes(result)

def derive(action, keys, fmt=None):
    if action not in ('convert', 'cutout', 'pdf', 'read-text') or action == 'convert' and fmt not in FORMATS:
        raise base.ShelfError('Choose PNG, JPG or WebP.')
    with base.Shelf() as shelf:
        items = [dict(i) for i in shelf.resolve(keys)]
        if not items or action in ('convert', 'cutout') and len(items) != 1:
            raise base.ShelfError('Choose a single picture.')
        if any(i['kind'] != 'image' and not (action == 'pdf' and i.get('mime') == 'application/pdf') for i in items):
            raise base.ShelfError('Select images or PDF files.' if action == 'pdf' else 'Select pictures.')
        if len(shelf.data['items']) >= base.VISIBLE_MAX:
            raise base.ShelfError('Make space on the shelf first. Original items have been kept.')
        stamps = [fingerprint(i['path']) for i in items]
        if sum(s[3] for s in stamps) > LIMIT:
            raise base.ShelfError('Selection exceeds 128 MB. Try fewer files.')
        new_id = base.new_id()
        folder = shelf.item_dir('pending-' + new_id)
    try:
        suffix = {'convert': fmt, 'cutout': 'png', 'pdf': 'pdf', 'read-text': 'txt'}[action]
        stem = Path(items[0]['name']).stem[:72] if len(items) == 1 else 'Shelf'
        tag = {'convert': 'converted', 'cutout': 'cutout', 'pdf': 'pages', 'read-text': 'text'}[action]
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            sources = []
            for n, (item, expected) in enumerate(zip(items, stamps)):
                src = Path(item['path'])
                ext = src.suffix.lower()
                if ext not in ('.png', '.jpeg', '.jpg', '.gif', '.webp') and not (ext == '.pdf' and action == 'pdf'):
                    raise base.ShelfError('Unsupported file format.')
                copy = Path(temp) / f'page-{n}{ext}'
                with os.fdopen(os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
                    info = os.fstat(f.fileno())
                    if (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size) != expected:
                        raise base.ShelfError('Source changed. Select again.')
                    with copy.open('xb') as out:
                        remaining = info.st_size
                        while remaining:
                            chunk = f.read(min(remaining, 1024 * 1024))
                            if not chunk:
                                raise base.ShelfError('Source changed. Select again.')
                            out.write(chunk)
                            remaining -= len(chunk)
                sources.append(copy)
            result = Path(temp) / ('output.' + suffix)
            generate(action, sources, result)
            if not 0 < result.stat().st_size <= base.BYTES_MAX:
                raise base.ShelfError('Output is empty or too large.')
            result.chmod(0o600)
            target = folder / base.clean_name(f'{stem} ({tag}).{suffix}')
            result.rename(target)
        with base.Shelf() as shelf:
            ids = [i['id'] for i in items]
            current = shelf.resolve(ids)
            if [fingerprint(i['path']) for i in current] != stamps:
                raise base.ShelfError('Originals changed. Select again.')
            private = any(i.get('sensitive') for i in items + current)
            if action == 'read-text':
                private |= base.looks_secret(target.read_text())
            new = shelf.make_item(target, owned=True, origin=action, parent=ids[0],
                                  sensitive=private)
            new.update(id=new_id, sources=ids)
            shelf.commit([new], preserve=True)
            row = shelf.row(new)
        if row['kind'] == 'image':
            updated = base._warm_thumbs([(new_id, row['path'], False)])
            if updated:
                row = updated.get(new_id, row)
        return {'item': row, 'count': len(items)}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
