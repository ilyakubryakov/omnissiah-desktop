import fcntl
import json
import os
import re
import subprocess
import sys
import oninix_notifications as notes
import oninix_shell as shell
import oninix_shelf
from oninix_hypr import argv as hypr
from oninix_power import set_profile as set_power_profile
from . import agents, appearance, clipboard, modes, network, notifications, settings
from .common import ENV, SHARE, run, runtime
from .settings import ONINIX_STATE

def action(command, args):
    if command == 'system-agent' and not args:
        agents.terminal('Machine spirit', ['oninix-spirit'])
    elif command == 'agent-launch' and len(args) == 1:
        agents.launch(args[0])
    elif command == 'agent-login' and len(args) == 1:
        agents.login(args[0])
    elif command == 'agent-default' and len(args) == 1:
        agents.set_default(args[0])
    elif command == 'window-mode' and len(args) == 1 and args[0] in {'toggle', 'floating', 'tiling'}:
        ONINIX_STATE.mkdir(parents=True, exist_ok=True)
        expression = 'require("windowmode").' + ('toggle()' if args[0] == 'toggle' else 'set(' + ('true' if args[0] == 'floating' else 'false') + ')')
        if run(hypr('eval', expression)).decode().strip() != 'ok':
            raise RuntimeError('Could not change the global window mode')
    elif command == 'appearance':
        appearance.appearance_action(args)
    elif command == 'display' and len(args) == 1 and args[0] in {'desk', 'extended'}:
        run(['oninix-display', 'profile', args[0]])
    elif command == 'power-profile' and len(args) == 1 and args[0] in {'power-saver', 'balanced', 'performance'}:
        if not set_power_profile(args[0]):
            raise RuntimeError('Could not change the power profile')
    elif command == 'brightness' and len(args) == 1 and args[0].isdigit() and 5 <= int(args[0]) <= 100:
        run(['brightnessctl', '-c', 'backlight', 'set', args[0] + '%'])
    elif command == 'mode' and len(args) == 1:
        modes.profile(args[0])
    elif command == 'mode' and len(args) == 3 and args[1] == '--if-current':
        return {'ok': True, 'switched': modes.profile(args[0], expect=lambda old: old.get('name', 'normal') == args[2])}
    elif command == 'game-offer' and not args:
        modes.game_offer('game')
    elif command == 'game-offer' and args == ['normal']:
        modes.game_closed()
    elif command == 'game-started' and not args:
        modes.game_started()
    elif command == 'game-closed' and not args:
        modes.game_closed()
    elif command == 'keep-awake' and not args:
        run([SHARE / 'hypr/scripts/keep-awake.sh'], timeout=15)
    elif command == 'dnd' and not args:
        modes.set_dnd('do-not-disturb' not in modes.modes())
    elif command == 'nightlight' and not args:
        run(['oninix-theme-schedule', '--nightlight', 'toggle'])
    elif command == 'network-dns' and len(args) == 2:
        network.network_dns(args[0], args[1])
    elif command == 'network-portal' and not args:
        subprocess.Popen(['xdg-open', 'http://networkcheck.kde.org/'], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif command == 'wifi-radio' and len(args) == 1 and args[0] in {'on', 'off'}:
        run(['nmcli', 'radio', 'wifi', args[0]])
    elif command == 'wifi-scan' and not args:
        run(['nmcli', 'device', 'wifi', 'rescan'], timeout=20)
    elif command == 'wifi-connect' and len(args) == 1:
        network.wifi_connect(args[0], '' if sys.stdin.isatty() else sys.stdin.read().rstrip('\n'))
    elif command == 'wifi-forget' and len(args) == 1:
        if args[0] not in {n['known'] for n in network.wifi()['networks'] if n['known']}:
            raise ValueError('Saved network is unavailable')
        run(['nmcli', 'connection', 'delete', 'uuid', args[0]])
    elif command in {'copy', 'delete'} and len(args) == 1 and args[0].startswith('pin:'):
        if command == 'copy':
            subprocess.run(['wl-copy'], input=clipboard.clip_text(args[0]), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=6, check=True, env=ENV)
        else:
            path = clipboard.clip_pins_path()
            path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with path.with_suffix('.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                clipboard.clip_pins_save([p for p in clipboard.clip_pins() if 'pin:' + p['key'] != args[0]])
    elif command == 'clip-pin' and len(args) == 1:
        clipboard.clip_pin(args[0])
    elif command == 'clip-format' and len(args) == 2:
        clipboard.clip_transform(args[0], args[1])
    elif command in {'copy', 'delete'} and len(args) == 1:
        line = clipboard.clip_line(args[0])
        if command == 'copy':
            subprocess.run(['wl-copy'], input=clipboard.decode(line), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=6, check=True, env=ENV)
        else:
            run(['cliphist', 'delete'], (line+'\n').encode())
    elif command == 'shelf-add' and args:
        copy = args[0] == '--copy'
        clipboard.shelf_add(args[1:] if copy else args, copy)
    elif command == 'shelf-clip' and not args:
        if os.environ.get('CLIPBOARD_STATE', 'data') == 'data':
            clipboard.shelf_clip(sys.stdin.buffer.read(256 * 1024))
    elif command == 'shelf-remove' and len(args) == 1:
        clipboard.shelf_remove(args[0])
    elif command == 'shelf-copy' and len(args) == 1:
        oninix_shelf.copy(args)
    elif command == 'notification-fullscreen' and len(args) == 1 and args[0] in {'00', '01', '10', '11'}:
        modes.update_mako_modes({'fullscreen-quiet': args[0][0] == '1', 'fullscreen-quiet-actions': args[0][1] == '1'})
    elif command == 'popup-dismiss' and 2 <= len(args) <= 201 and re.fullmatch(r':\d+\.\d+', args[0]) and all(a.isdigit() for a in args[1:]):
        notifications.popup_dismiss(args[0], [int(a) for a in args[1:]])
    elif command == 'popup-open' and len(args) == 2 and re.fullmatch(r':\d+\.\d+', args[0]) and args[1].isdigit():
        notifications.popup_open(args[0], int(args[1]))
    elif command == 'clear-previews' and not args:
        for p in (runtime() / 'clipboard').glob('*.preview'):
            p.unlink()
    elif command == 'dismiss-all' and not args:
        run(['makoctl', 'dismiss', '--all'])
    elif command == 'mark-seen' and not args:
        data = notifications.notifications()
        notifications.notification_update(data['owner'], seen=data['latest'])
    elif command == 'clear' and not args:
        data = notifications.notifications()
        run(['makoctl', 'dismiss', '--all', '--no-history'])
        notifications.notification_update(data['owner'], cleared=data['latest'], seen=data['latest'], hidden=[])
    elif command == 'restore' and not args:
        run(['makoctl', 'restore'])
    elif command == 'dismiss' and args and len(args) <= 200 and all(a.isdigit() for a in args):
        snapshot = notifications.notifications()
        for identifier in args:
            notifications.notification_hide(int(identifier), snapshot)
    elif command == 'notification-rule' and len(args) == 3:
        notes.set_rule(args[1], args[2], args[0])
        run(['makoctl', 'reload'])
    elif command == 'notification-render' and not args:
        notes.render()
    elif command == 'notification-copy-code' and len(args) == 1 and args[0].isdigit():
        data = notifications.notifications()
        item = next((n for n in data['current'] + data['history'] if str(n['id']) == args[0]), None)
        if not item:
            raise ValueError('Notification is no longer available')
        text = re.sub(r'<[^>]*>', '', item.get('summary', '') + ' ' + item.get('body', ''))
        if not re.search(r'verif|one.time|login|sign.in|authentic|security|код|подтвержд|вход', text, re.I):
            raise ValueError('No verification code found')
        code = re.search(r'\b\d{4,8}\b', text)
        if not code:
            raise ValueError('No verification code found')
        subprocess.run(['wl-copy', '--sensitive'], input=code[0].encode(), check=True, timeout=6,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
    elif command == 'notification-open' and len(args) == 1 and args[0].isdigit():
        notifications.notification_open(int(args[0]))
    elif command == 'invoke' and len(args) == 2 and args[0].isdigit():
        run(['makoctl', 'invoke', '-n', args[0], '--', args[1]])
    elif not settings.settings_action(command, args):
        raise ValueError('Unknown desktop action')
    return {'ok': True}

def main():
    os.umask(0o077)
    try:
        command, *args = sys.argv[1:]
        if command == 'scanners-refresh' and not args:
            settings.scanners_refresh()
            return
        if command == 'shell':
            result = shell.dispatch(args)
        elif command == 'appearance' and args and args[0] in {
                'palette', 'launchers', 'desktop', 'panels', 'layout', 'panel-width', 'panel-height', 'panel-radius',
                'panel-opacity', 'panel-background', 'adaptive-panels', 'group-tone', 'group-strength',
                'button-mode', 'button-tone', 'button-strength', 'icons',
                'dock-visibility', 'dock-position', 'dock-icon-size', 'dock-magnify', 'dock-icon-style',
                'dock-running', 'dock-shelf', 'dock-opacity', 'dock-bar-style', 'dock-bar-height',
                'dock-bar-opacity', 'dock-bar-background', 'dock-adaptive-bar', 'dock-telemetry',
                'dock-glass-popups', 'icon-tint', 'icon-tint-role', 'icon-tint-scope'}:
            with shell.change_lock():
                before = shell.snapshot()
                result = action(command, args)
                shell.remember(before)
        elif command == 'wallpaper-preview' and len(args) <= 1:
            result = appearance.wallpaper_thumbnail(*args)
        elif command == 'data' and args == ['notifications', '--suggestions']:
            result = notifications.notifications(include_suggestions=True)
        elif command == 'data' and args in (['agent-budget'], ['agent-budget', '--refresh']):
            result = agents.spending(refresh=len(args) == 2)
        elif command == 'data' and len(args) == 1:
            result = {'controls': network.controls, 'notifications': notifications.notifications, 'notification-popups': lambda: notifications.notifications(popup_only=True), 'clipboard': clipboard.clipboard, 'shelf': clipboard.shelf,
                      'appearance': appearance.appearance, 'wallpapers': appearance.wallpaper_gallery, 'wifi': network.wifi, 'settings': settings.settings, 'agents': agents.accounts, 'agents-harness': agents.harness}[args[0]]()
        else:
            result = action(command, args)
        print(json.dumps(result))
    except Exception as error:
        message = str(error) if isinstance(error, (ValueError, RuntimeError)) else 'Service unavailable or action failed'
        print(json.dumps({'error': message}))
        raise SystemExit(1)
