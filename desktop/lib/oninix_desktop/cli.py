import fcntl
import json
import os
import re
import subprocess
import sys
import oninix_notifications as notes
import oninix_notify
import oninix_shell as shell
import oninix_shelf
from oninix_hypr import argv as hypr
from oninix_power import set_profile as set_power_profile
from . import agents, appearance, clipboard, modes, network, settings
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
    elif command == 'battery-policy' and len(args) == 2 and args[0] in {'battery-profile', 'ac-profile', 'wifi-policy', 'blur-off'}:
        run(['oninix-battery', 'policy-set', args[0], args[1]])
    elif command == 'kbd-brightness' and len(args) == 1 and args[0].isdigit() and 0 <= int(args[0]) <= 100:
        run(['brightnessctl', '-d', '*kbd*', 'set', args[0] + '%'])
    elif command == 'vpn' and len(args) == 2:
        network.set_nm_vpn(*args)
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
        oninix_notify.set_mode('do-not-disturb', None)
    elif command == 'nightlight' and not args:
        run(['oninix-theme-schedule', '--nightlight', 'toggle'])
    elif command == 'nightlight-override' and len(args) == 1:
        if not re.fullmatch(r'[0-9]{4}', args[0]) or not 2500 <= int(args[0]) <= 6000:
            raise ValueError('Warmth must be between 2500 and 6000 K')
        run(['oninix-theme-schedule', '--nightlight-override', args[0]])
    elif command == 'nightlight-clear' and not args:
        run(['oninix-theme-schedule', '--nightlight-clear'])
    elif command == 'network-dns' and len(args) == 2:
        network.network_dns(args[0], args[1])
    elif command == 'network-portal' and not args:
        subprocess.Popen(['xdg-open', 'http://networkcheck.kde.org/'], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif command == 'wifi-radio' and len(args) == 1 and args[0] in {'on', 'off'}:
        run(['nmcli', 'radio', 'wifi', args[0]])
    elif command == 'wifi-scan' and not args:
        run(['nmcli', 'device', 'wifi', 'rescan'], timeout=20)
    elif command == 'wifi-connect' and len(args) in (1, 2, 3):
        network.wifi_connect(args[0], '' if sys.stdin.isatty() else sys.stdin.read().rstrip('\n'), *args[1:])
    elif command == 'wifi-forget' and len(args) == 1:
        network.wifi_forget(args[0])
    elif command == 'wifi-priority' and len(args) == 2:
        try:
            priority = int(args[1])
        except ValueError as exc:
            raise ValueError('Priority must be an integer') from exc
        network.wifi_priority(args[0], priority)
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
            run(['cliphist', 'delete'], (line + '\n').encode())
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
    elif command == 'clear-previews' and not args:
        for p in (runtime() / 'clipboard').glob('*.preview'):
            p.unlink()
    elif command == 'notification-rule' and len(args) == 3:
        notes.set_rule(args[1], args[2], args[0])
        oninix_notify.tell('reloadRules')
    elif command == 'notification-copy-code' and len(args) == 1 and oninix_notify.BOUND_ID.fullmatch(args[0]):
        item = oninix_notify.lookup(args[0])
        if not item:
            raise ValueError('Notification is no longer available')
        text = re.sub(r'<[^>]*>', '', item.get('summary', '') + ' ' + item.get('body', ''))
        from oninix_store import verification_code
        code = verification_code(text)
        if not code:
            raise ValueError('No verification code found')
        subprocess.run(['wl-copy', '--sensitive'], input=code.encode(), check=True, timeout=6,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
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
        if command == 'mobile' and not args:
            from . import mobile
            result = mobile.request(sys.stdin.buffer.read(32768))
        elif command == 'widget-draft' and not args:
            from . import widgets
            result = widgets.read_draft(sys.stdin.buffer)
        elif command == 'shell':
            result = shell.dispatch(args)
        elif command == 'appearance' and args and args[0] in (
                appearance.PANEL_ACTIONS | {'palette', 'launchers', 'desktop', 'panels', 'icons'}):
            with shell.change_lock():
                before = shell.snapshot()
                result = action(command, args)
                shell.remember(before)
        elif command == 'wallpaper-studio' and not args:
            from . import wallpaper_studio
            wallpaper_studio.request(sys.stdin.buffer, sys.stdout)
            return
        elif command == 'wallpaper-preview' and len(args) <= 1:
            result = appearance.wallpaper_thumbnail(*args)
        elif command == 'data' and args in (['agent-budget'], ['agent-budget', '--refresh']):
            result = agents.spending(refresh=len(args) == 2)
        elif command == 'data' and len(args) == 1:
            result = {'controls': network.controls, 'clipboard': clipboard.clipboard, 'shelf': clipboard.shelf,
                      'appearance': appearance.appearance, 'wallpapers': appearance.wallpaper_gallery,
                      'wifi': network.wifi, 'settings': settings.settings, 'agents': agents.accounts,
                      'agents-harness': agents.harness}[args[0]]()
        else:
            result = action(command, args)
        print(json.dumps(result))
    except network.WifiAuthError as error:
        print(json.dumps({'error': str(error), 'retryUuid': error.uuid}))
        raise SystemExit(1)
    except Exception as error:
        message = str(error) if isinstance(error, (ValueError, RuntimeError)) else 'Service unavailable or action failed'
        print(json.dumps({'error': message}))
        raise SystemExit(1)
