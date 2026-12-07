import fcntl
from contextlib import contextmanager
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import library as wall_library
from . import state as wall_state
from oninix_files import atomic_write

KEY_RE = re.compile(r'[0-9A-Fa-f]{32}')

def store_key(key):
    atomic_write(wall_state.KEY_FILE, key + '\n', parent_mode=0o700)

def cache_key(key):
    wall_state.RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic_write(wall_state.KEY_CACHE, key + '\n', parent_mode=None)

@contextmanager
def key_lock():
    wall_state.RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(wall_state.RUNTIME / '.key.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield

def api_key(quiet=False):
    try:
        key = wall_state.KEY_CACHE.read_text().strip()
    except OSError:
        key = ''
    if KEY_RE.fullmatch(key):
        return key
    with key_lock():
        return _api_key_slow(quiet)

def _api_key_slow(quiet):
    try:
        key = wall_state.KEY_FILE.read_text().strip()
    except OSError:
        key = ''
    if not KEY_RE.fullmatch(key):
        if quiet:
            return ''
        raise wall_state.Fail('Steam Web API key missing: run oninix-livewall key set')
    cache_key(key)
    return key

def set_key():
    key = sys.stdin.readline().strip()
    if not KEY_RE.fullmatch(key):
        raise wall_state.Fail('A Steam Web API key is 32 hexadecimal characters')
    with key_lock():
        store_key(key)
        cache_key(key)
    return {'key': True}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def query_request(args):
    types = {t.capitalize() for t in args.type or []}
    ratings = {r.capitalize() for r in args.rating or []} or {'Everyone'}
    required = list(args.tag or [])
    if args.resolution:
        required.append(args.resolution)
    excluded = [t for t in wall_state.TYPES if types and t not in types] + [r for r in wall_state.RATINGS if r not in ratings]
    if not types:
        excluded.append('Application')
    sort = args.sort or 'trend'
    if sort not in wall_state.SORTS:
        raise wall_state.Fail('Unknown sort')
    request = {
        'query_type': wall_state.SORTS[sort],
        'cursor': args.cursor or '*',
        'numperpage': max(1, min(100, args.per_page or 30)),
        'appid': int(wall_state.APPID), 'creator_appid': int(wall_state.APPID),
        'requiredtags': required, 'excludedtags': excluded, 'match_all_tags': True,
        'filetype': 0, 'return_tags': True, 'return_previews': False,
        'return_short_description': False, 'return_vote_data': True,
        'strip_description_bbcode': True,
    }
    if args.search:
        request['search_text'] = args.search
        if sort == 'trend':
            request['query_type'] = 12
    if sort == 'trend':
        request['days'] = max(1, min(365, args.days or 7))
        request['include_recent_votes_only'] = False
    return request

def item_type(tags):
    for tag in tags:
        if tag in wall_state.TYPES:
            return tag.lower()
    return 'unknown'

def query(args):
    request = query_request(args)
    url = wall_state.QUERY_URL + '?' + urllib.parse.urlencode({'input_json': json.dumps(request)})
    http = urllib.request.Request(url, headers={'x-webapi-key': api_key(), 'User-Agent': 'oninix-livewall'})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(http, timeout=20) as reply:
            body = json.loads(reply.read().decode())
    except urllib.error.HTTPError as error:
        raise wall_state.Fail('Steam rejected the key' if error.code in (401, 403) else f'Steam Workshop answered {error.code}') from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise wall_state.Fail('Steam Workshop is unreachable') from None
    response = body.get('response') or {}
    installed = set()
    for root in wall_library.workshop_dirs():
        try:
            installed |= {d.name for d in root.iterdir() if d.is_dir()}
        except OSError:
            continue
    items = []
    for entry in response.get('publishedfiledetails') or []:
        if entry.get('result', 1) != 1:
            continue
        tags = [t.get('tag', '') for t in entry.get('tags') or [] if isinstance(t, dict)]
        file_id = str(entry.get('publishedfileid', ''))
        items.append({
            'id': file_id, 'title': entry.get('title') or file_id,
            'preview_url': entry.get('preview_url') or '',
            'type': item_type(tags), 'tags': [t for t in tags if t not in wall_state.TYPES and t not in wall_state.RATINGS],
            'rating': next((t for t in tags if t in wall_state.RATINGS), ''),
            'subscriptions': int(entry.get('lifetime_subscriptions') or entry.get('subscriptions') or 0),
            'favorited': int(entry.get('lifetime_favorited') or entry.get('favorited') or 0),
            'file_size': int(entry.get('file_size') or 0),
            'time_updated': int(entry.get('time_updated') or 0),
            'installed': file_id in installed,
        })
    return {'items': items, 'next_cursor': response.get('next_cursor') or '', 'total': int(response.get('total') or 0)}

def steam_open(url):
    subprocess.Popen(['steam', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL, start_new_session=True)
    return {}
