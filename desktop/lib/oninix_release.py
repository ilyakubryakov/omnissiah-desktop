import json
import re
import unicodedata
from pathlib import Path

ETC_RELEASE = Path('/etc/oninix/release.json')
SOURCE_RELEASE = 'nix/release.json'
VERSION = re.compile(r'\d+(?:\.\d+){0,3}')
LEGACY = '0.3 or earlier'
MAX_RELEASES = 40
MAX_NOTES = 12
MAX_LINE = 200
MAX_FILE = 256 * 1024

def clean(text):
    text = ''.join(ch for ch in str(text) if unicodedata.category(ch) not in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp'))
    return ' '.join(text.split())[:MAX_LINE]

def version_key(version):
    return tuple(int(part) for part in version.split('.'))

def parse(text):
    data = json.loads(text)
    items = data['releases'] if isinstance(data, dict) else None
    if not isinstance(items, list) or not items or len(items) > MAX_RELEASES:
        raise ValueError('releases must be a non-empty list')
    releases = []
    for item in items:
        version = item['version']
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError('invalid version')
        date = item.get('date')
        if date is not None and not isinstance(date, str):
            raise ValueError('invalid date')
        notes = item.get('notes', [])
        if not isinstance(notes, list):
            raise ValueError('invalid notes')
        lines = [line for line in (clean(note) for note in notes[:MAX_NOTES] if isinstance(note, str)) if line]
        releases.append({'version': version, 'date': clean(date) if date else None, 'notes': lines})
    keys = [version_key(release['version']) for release in releases]
    if keys != sorted(keys, reverse=True) or len(set(keys)) != len(keys):
        raise ValueError('releases must be newest first without repeats')
    return releases

def load(path):
    try:
        path = Path(path)
        if path.stat().st_size > MAX_FILE:
            return None
        return parse(path.read_text())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None

def load_source(root):
    return load(Path(root) / SOURCE_RELEASE)

def newest(releases):
    return releases[0] if releases else None

def lines_since(releases, installed):
    if not releases:
        return []
    if installed is None:
        chosen = releases[:1]
    else:
        floor = version_key(installed)
        chosen = [release for release in releases if version_key(release['version']) > floor]
    many = len(chosen) > 1
    return [(release['version'] + ': ' if many else '') + line for release in chosen for line in release['notes']]

def headline(installed, candidate, installed_rev='', candidate_rev=''):
    if candidate is None:
        return 'OniNix ' + (installed or LEGACY) + ' → ' + (candidate_rev[:7] or 'a newer revision')
    if installed is None:
        return 'OniNix ' + LEGACY + ' → ' + candidate
    if installed == candidate:
        return f'OniNix {candidate} · {installed_rev[:7]} → {candidate_rev[:7]}'
    return f'OniNix {installed} → {candidate}'

def installed_releases(path=ETC_RELEASE):
    return load(path)
