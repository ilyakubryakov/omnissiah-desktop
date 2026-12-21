import argparse
import json
import re
import subprocess

from . import config as wall_config
from . import daemon as wall_daemon
from . import library as wall_library
from . import state as wall_state
from . import status as wall_status
from . import workshop as wall_workshop

def valid_color(value):
    parts = str(value).split(' ')
    try:
        return len(parts) == 3 and all(re.fullmatch(r'\d+(\.\d+)?|\.\d+', p) and 0 <= float(p) <= 1 for p in parts)
    except ValueError:
        return False

def service_installed():
    try:
        return subprocess.run(['systemctl', '--user', 'cat', 'oninix-livewall.service'],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False

def edit_config(args):
    if args.cmd == 'set':
        if args.mode == 'live':
            if not service_installed():
                raise wall_state.Fail('Live wallpapers are not enabled on this system')
            if not args.item or not re.fullmatch(r'[0-9A-Za-z_.-]+', args.item):
                raise wall_state.Fail('Choose an installed wallpaper')
            item = wall_library.find_item(args.item)
            if not item:
                raise wall_state.Fail('This wallpaper is not installed yet: subscribe to it in Steam first')
            if not item['supported']:
                raise wall_state.Fail(item['reason'])
        config = wall_config.read_config()
        if args.mode == 'static' or config['mode'] != 'live' or args.item != config['item']:
            config['paused'] = False
        config.update(mode=args.mode, item=args.item or config['item'])
        wall_config.write_json(wall_state.CONFIG, config)
        return wall_status.status()
    elif args.cmd in ('battery', 'pause'):
        config = wall_config.read_config()
        if args.cmd == 'battery':
            config['battery'] = args.policy
        else:
            config['paused'] = args.policy == 'on'
        wall_config.write_json(wall_state.CONFIG, config)
        return wall_status.status()
    elif args.cmd == 'mark':
        if not re.fullmatch(r'[0-9A-Za-z_.-]+', args.item):
            raise wall_state.Fail('Unknown wallpaper')
        config = wall_config.read_config()
        broken = [i for i in config['broken'] if i != args.item]
        if args.state == 'broken':
            broken.append(args.item)
        config['broken'] = broken
        wall_config.write_json(wall_state.CONFIG, config)
        return {'id': args.item, 'broken': args.state == 'broken'}
    elif args.cmd == 'prop':
        item = wall_library.find_item(args.item)
        if not item:
            raise wall_state.Fail('Unknown wallpaper')
        config = wall_config.read_config()
        known = {p['key']: p for p in wall_config.item_properties(item, config)}
        if not args.reset_all and args.key not in known:
            raise wall_state.Fail('This wallpaper has no such setting')
        saved = config['properties'].setdefault(item['id'], {})
        if args.reset_all:
            saved.clear()
        elif args.reset:
            saved.pop(args.key, None)
        else:
            prop = known[args.key]
            value = args.value if args.value is not None else ''
            if prop['type'] == 'bool':
                if value not in {'true', 'false', '1', '0'}:
                    raise wall_state.Fail('Use true or false')
                value = value in {'true', '1'}
            elif prop['type'] == 'slider':
                try:
                    value = float(value)
                except ValueError:
                    raise wall_state.Fail('Use a number') from None
                value = min(float(prop['max']), max(float(prop['min']), value))
                value = int(round(value)) if prop.get('integer') else round(value, 4)
            elif prop['type'] == 'combo' and value not in {o['value'] for o in prop.get('options', [])}:
                raise wall_state.Fail('Unknown option')
            elif prop['type'] == 'color' and not valid_color(value):
                raise wall_state.Fail('Colours are three numbers from 0 to 1')
            elif re.search(r'[\n=]', str(value)):
                raise wall_state.Fail('Text cannot contain line breaks or =')
            saved[args.key] = value
        if not saved:
            config['properties'].pop(item['id'], None)
        wall_config.write_json(wall_state.CONFIG, config)
        return {'id': item['id'], 'properties': wall_config.item_properties(item, config)}
    elif args.cmd == 'place':
        if not re.fullmatch(r'[0-9A-Za-z_.-]+', args.item):
            raise wall_state.Fail('Unknown wallpaper')
        config = wall_config.read_config()
        place = wall_config.placement_of(config, args.item)
        if args.fit:
            place['fit'] = args.fit
        for axis in ('x', 'y'):
            value = getattr(args, axis)
            if value is not None:
                if not 0 <= value <= 1:
                    raise wall_state.Fail('Positions run from 0 to 1')
                place[axis] = round(value, 3)
        config['placement'][args.item] = place
        wall_config.write_json(wall_state.CONFIG, config)
        return {'id': args.item, 'placement': place}

def main():
    parser = argparse.ArgumentParser(prog='oninix-livewall', add_help=True)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status')
    sub.add_parser('battery').add_argument('policy', choices=wall_config.BATTERY_MODES)
    sub.add_parser('pause').add_argument('policy', choices=['on', 'off'])
    sub.add_parser('library')
    sub.add_parser('tags')
    q = sub.add_parser('query')
    q.add_argument('--sort', default='trend')
    q.add_argument('--days', type=int)
    q.add_argument('--type', action='append')
    q.add_argument('--rating', action='append')
    q.add_argument('--tag', action='append')
    q.add_argument('--resolution')
    q.add_argument('--search')
    q.add_argument('--cursor')
    q.add_argument('--per-page', type=int)
    s = sub.add_parser('set')
    s.add_argument('mode', choices=['static', 'live'])
    s.add_argument('item', nargs='?')
    pl = sub.add_parser('place')
    pl.add_argument('item')
    pl.add_argument('--fit', choices=['fill', 'fit'])
    pl.add_argument('--x', type=float)
    pl.add_argument('--y', type=float)
    mk = sub.add_parser('mark')
    mk.add_argument('item')
    mk.add_argument('state', choices=['broken', 'ok'])
    pr = sub.add_parser('prop')
    pr.add_argument('item')
    pr.add_argument('key', nargs='?')
    pr.add_argument('value', nargs='?')
    pr.add_argument('--reset', action='store_true')
    pr.add_argument('--reset-all', action='store_true')
    o = sub.add_parser('open')
    o.add_argument('item')
    sub.add_parser('open-workshop')
    sub.add_parser('install')
    k = sub.add_parser('key')
    k.add_argument('action', choices=['set'])
    sub.add_parser('daemon')
    args = parser.parse_args()
    try:
        if args.cmd == 'daemon':
            return wall_daemon.daemon()
        if args.cmd == 'status':
            result = wall_status.status()
        elif args.cmd == 'library':
            broken = set(wall_config.read_config()['broken'])
            items = wall_library.library()
            for item in items:
                item['broken'] = item['id'] in broken
            items.sort(key=lambda i: i['broken'])
            result = {'items': items}
        elif args.cmd == 'tags':
            result = {'type': wall_state.TYPES[:3], 'rating': wall_state.RATINGS, 'genre': wall_state.GENRES, 'resolution': wall_state.RESOLUTIONS, 'misc': wall_state.MISC}
        elif args.cmd == 'query':
            result = wall_workshop.query(args)
        elif args.cmd in {'set', 'mark', 'prop', 'place', 'pause', 'battery'}:
            with wall_config.config_lock():
                result = edit_config(args)
        elif args.cmd == 'open':
            if not re.fullmatch(r'[0-9]+', args.item):
                raise wall_state.Fail('Workshop ids are numeric')
            result = wall_workshop.steam_open(f'steam://url/CommunityFilePage/{args.item}')
        elif args.cmd == 'open-workshop':
            result = wall_workshop.steam_open(f'steam://url/SteamWorkshopPage/{wall_state.APPID}')
        elif args.cmd == 'install':
            result = wall_workshop.steam_open(f'steam://install/{wall_state.APPID}')
        else:
            result = wall_workshop.set_key()
    except wall_state.Fail as error:
        print(json.dumps({'error': str(error)}))
        return 1
    print(json.dumps(result))
    return 0
