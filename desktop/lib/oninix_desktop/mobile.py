import sys
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time
from urllib.parse import unquote, urlsplit

from . import common

SERVICE = 'org.kde.kdeconnect'
ROOT = '/modules/kdeconnect/devices/'
DEVICE = SERVICE + '.device'
ID = re.compile(r'[A-Za-z0-9_]{1,128}')

class MobileError(Exception):
    pass

def pairing_ids():
    raw = common.run(['busctl', '--user', '--auto-start=no', '--json=short', 'call', SERVICE, '/modules/kdeconnect',
                      SERVICE + '.daemon', 'devices', 'bb', 'false', 'true'], timeout=4)
    data = json.loads(raw)
    if data['type'] != 'as' or len(data['data']) != 1 or not isinstance(data['data'][0], list):
        raise MobileError('Could not read paired devices. Open KDE Connect.')
    return [i for i in dict.fromkeys(data['data'][0]) if isinstance(i, str) and ID.fullmatch(i)]

def prop(ident, field):
    result = json.loads(common.run(['busctl', '--user', '--auto-start=no', '--json=short', 'get-property',
                                   SERVICE, ROOT + ident, DEVICE, field], timeout=3))
    return result['data']

def device(ident):
    if not ID.fullmatch(ident) or prop(ident, 'isPaired') is not True:
        return None
    kind = {'phone': 'Phone', 'smartphone': 'Phone', 'tablet': 'Tablet'}.get(prop(ident, 'type'))
    if not kind:
        return None
    name = prop(ident, 'name')
    if not isinstance(name, str):
        return None
    label = ''.join(c for c in name if c.isprintable()).strip()[:64] or kind
    return {'id': ident, 'name': label, 'kind': kind, 'online': prop(ident, 'isReachable') is True}

def status():
    rows = []
    skipped = False
    for ident in pairing_ids():
        try:
            row = device(ident)
            if row:
                rows.append(row)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            skipped = True
    return {'ok': True, 'devices': rows, 'partial': skipped}

def local_file(url):
    value = urlsplit(url)
    if value.scheme != 'file' or value.netloc or value.query or value.fragment:
        raise MobileError('Select a local file.')
    path = Path(unquote(value.path, errors='strict'))
    try:
        if not path.is_absolute() or not stat.S_ISREG(path.lstat().st_mode):
            raise MobileError('Select a regular file, not a folder or link.')
    except OSError:
        raise MobileError('The selected file is no longer available.') from None
    return str(path)

def user_storage(root):
    probe = """
        cd "$1" || exit 1
        if [ ! -L storage ] && [ ! -L storage/emulated ] &&
           [ ! -L storage/emulated/0 ] && [ -d storage/emulated/0 ]; then
            echo primary
        elif [ ! -L sdcard ] && [ -d sdcard ]; then
            echo sdcard
        else
            for dir in Download Downloads DCIM Documents Pictures; do
                if [ ! -L "$dir" ] && [ -d "$dir" ]; then echo direct; exit 0; fi
            done
        fi
    """
    layout = common.run(['sh', '-c', probe, 'storage', root], timeout=5).strip()
    if layout == b'primary':
        return root / 'storage/emulated/0'
    if layout == b'sdcard':
        return root / 'sdcard'
    if layout == b'direct':
        return root
    raise MobileError('Share internal storage in KDE Connect, then try again.')

def storage_path(ident):
    mount = common.run(['busctl', '--user', '--auto-start=no', '--json=short', 'call', SERVICE,
                        ROOT + ident + '/sftp', DEVICE + '.sftp', 'mountAndWait'], timeout=25)
    if json.loads(mount)['data'][0] is not True:
        raise MobileError('Enable filesystem access in KDE Connect and grant access on the device.')
    raw = common.run(['kdeconnect-cli', '--device', ident, '--get-mount-point']).decode().splitlines()
    root = Path(os.environ['XDG_RUNTIME_DIR']) / ident
    if not root.is_absolute() or raw != [str(root)]:
        raise MobileError('KDE Connect did not provide a mount point.')
    check = ['findmnt', '-rn', '-t', 'fuse.sshfs', '-M', str(root), '-o', 'ID']
    for _ in range(8):
        try:
            mount_id = common.run(check, timeout=1).strip()
        except subprocess.CalledProcessError:
            time.sleep(0.25)
            continue
        try:
            path = user_storage(root)
            if mount_id.isdigit() and common.run(check, timeout=1).strip() == mount_id:
                return str(path)
        except subprocess.SubprocessError:
            break
        break
    raise MobileError('The device filesystem is not ready. Check SFTP access and retry.')

def folio(kind):
    if kind not in ('Phone', 'Tablet'):
        raise MobileError('Invalid device type.')
    state = status()
    rows = [r for r in state['devices'] if r['kind'] == kind]
    if state['partial'] or len(rows) > 1:
        raise MobileError('Select a device in Control Station → Devices → Phone & tablet.')
    if not rows:
        raise MobileError(f'Pair your {kind.lower()} in Control Station → Devices → Phone & tablet.')
    if not rows[0]['online']:
        raise MobileError(f'{kind} is offline. Open KDE Connect on the same network.')
    return {'path': storage_path(rows[0]['id'])}

def request(raw):
    action = None
    try:
        job = json.loads(raw)
        action = job.get('action')
        if action == 'status':
            return status()
        if action == 'folio':
            return folio(job.get('kind'))
        ident = job.get('id')
        if action not in ('ping', 'share', 'browse', 'clipboard', 'link') or not isinstance(ident, str) or not ID.fullmatch(ident):
            raise MobileError('Invalid device action.')
        if action == 'link':
            from .share_link import valid
            if not valid(job.get('url')):
                raise MobileError('Use a public HTTP or HTTPS link without credentials or access tokens.')
        path = local_file(job['url']) if action == 'share' else None
        row = device(ident) if ident in pairing_ids() else None
        if not row or not row['online'] or row['kind'] != job.get('kind') or row['name'] != job.get('name'):
            raise MobileError('Device changed or went offline. Refresh and select it again.')
        if action == 'browse':
            path = storage_path(ident)
            subprocess.Popen(['oninix-app', 'folio', '--', path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        elif action == 'link':
            common.run([sys.executable, '-P', Path(__file__).with_name('share_link.py')],
                       data=json.dumps({'id': ident, 'url': job['url']}, ensure_ascii=False).encode(), timeout=12)
        elif action == 'clipboard':
            common.run(['busctl', '--user', '--auto-start=no', 'call', SERVICE, ROOT + ident + '/clipboard',
                        DEVICE + '.clipboard', 'sendClipboard'])
        else:
            args = ['--share', path] if action == 'share' else ['--ping']
            common.run(['kdeconnect-cli', '--device', ident, *args], timeout=15)
        return {'ok': True}
    except MobileError as exc:
        return {'error': str(exc)}
    except Exception:
        if action in ('browse', 'folio'):
            return {'error': 'Could not open files. Check KDE Connect filesystem permissions and Folio.'}
        return {'error': 'Open KDE Connect on both devices. Check pairing and permissions.'}
