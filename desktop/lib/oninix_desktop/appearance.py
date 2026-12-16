import sys
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from .agents import AGENTS, default_agent, set_default
from oninix_files import atomic_write

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'themes'))
import ui_metrics

import oninix_hypr

from . import common

DESKTOP_DEFAULTS = {'panel_corners': 'flat', 'panel_backgrounds': 'follow', 'window_corners': 'flat', 'gap': '0', 'outer': '0', 'motion': 'off', 'density': 'compact',
                    'effects': 'classic', 'effects_anim': 'spring', 'effects_border': 'gradient',
                    'effects_blur': 'glass', 'effects_dim': 'subtle', 'effects_squircle': 'on',
                    **ui_metrics.preference_defaults()}

EFFECT_PRESETS = {'classic', 'omarchy', 'haiku', 'breeze'}

def default_effects():
    value = os.environ.get('ONINIX_HYPR_EFFECTS', '')
    return value if value in EFFECT_PRESETS else 'classic'

def desktop_path():
    return Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'theme/desktop.conf'

def stored_desktop_keys():
    try:
        return {line.split('=', 1)[0] for line in desktop_path().read_text().splitlines() if '=' in line}
    except (OSError, ValueError):
        return set()

def desktop_preferences():
    values = {**DESKTOP_DEFAULTS, 'effects': default_effects()}
    stored = {}
    try:
        for line in desktop_path().read_text().splitlines():
            if '=' not in line:
                continue
            key, value = line.split('=', 1)
            stored[key] = value
            if key in values and valid_preference(key, value):
                values[key] = value
    except (OSError, ValueError):
        pass
    for key in ('panel_corners', 'window_corners'):
        legacy = stored.get('windows', 'flat')
        values[key] = stored.get(key, legacy) if stored.get(key, legacy) in {'flat', 'soft'} else 'flat'
    if stored.get('panel_corners') not in ui_metrics.CORNER_VALUES:
        values['panel_backgrounds'] = 'own'
    return {**values, 'agent': default_agent()}

def valid_preference(key, value):
    if key.startswith('ui_'):
        return ui_metrics.valid_preference(key, value)
    return (key in {'gap', 'outer'} and value.isdigit() and 0 <= int(value) <= 24 and int(value) % 2 == 0) or value in {
        'panel_corners': {'flat', 'soft'}, 'window_corners': {'flat', 'soft'},
        'panel_backgrounds': {'follow', 'own'}, 'motion': {'off', 'subtle', 'smooth'},
        'density': {'compact', 'comfortable'}, 'agent': AGENTS,
        'effects': EFFECT_PRESETS,
        'effects_anim': {'spring', 'subtle', 'off'},
        'effects_border': {'gradient', 'accent', 'thin'},
        'effects_blur': {'glass', 'soft', 'off'},
        'effects_dim': {'off', 'subtle'},
        'effects_squircle': {'on', 'off'},
    }.get(key, set())

def set_desktop_preference(key, value):
    if not valid_preference(key, value):
        raise ValueError('Invalid desktop preference')
    if key == 'agent':
        set_default(value)
        return
    path = desktop_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / 'desktop.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = path.read_bytes() if path.exists() else None
        prefs = desktop_preferences()
        prefs.pop('agent')
        if key != 'effects' and 'effects' not in stored_desktop_keys():
            prefs.pop('effects')
        prefs[key] = value
        if key == 'panel_corners':
            prefs['panel_backgrounds'] = 'follow'
        atomic_write(path, ''.join(f'{k}={v}\n' for k, v in prefs.items()))
        expression = 'ONINIX_APPEARANCE_LIVE = true; dofile(' + json.dumps(str(common.SHARE / 'hypr/appearance.lua')) + ')'
        metrics = key in {'panel_corners', 'panel_backgrounds', 'window_corners', 'density'} or key.startswith('ui_')
        compositor = None if key in {'panel_corners', 'panel_backgrounds', 'density'} else (
            'reload' if key in {'effects', 'window_corners'} or key.startswith('effects_') else 'eval')

        def apply(strict):
            if metrics:
                common.run(['oninix-theme', 'metrics-apply'], timeout=120)
            if compositor == 'reload':
                common.run(oninix_hypr.argv('reload'), timeout=10)
            elif compositor == 'eval':
                output = common.run(oninix_hypr.argv('eval', expression)).decode().strip()
                if strict and output != 'ok':
                    raise RuntimeError('Hyprland could not apply desktop appearance')
        try:
            apply(True)
        except Exception:
            if old is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, old)
            try:
                apply(False)
            except Exception:
                pass
            raise

def wallpaper_command(command, *args):
    try:
        return json.loads(common.run(['oninix-theme', command, *args], timeout=30))
    except subprocess.CalledProcessError as error:
        try:
            message = json.loads(error.stdout).get('error')
        except (ValueError, AttributeError):
            message = None
        raise ValueError(message or 'Could not update wallpaper settings') from None

def appearance():
    repo = Path(__file__).resolve().parents[2]
    palettes = []
    wallpaper = wallpaper_command('wallpaper-config')
    directory = wallpaper.get('directory', '')
    wallpaper['directoryUrl'] = Path(directory).as_uri() if directory and Path(directory).is_absolute() else ''
    for directory in sorted((repo / 'themes').iterdir()):
        if not (directory / 'colors.toml').is_file():
            continue
        import tomllib
        colors = tomllib.loads((directory / 'colors.toml').read_text())
        palettes.append({'id': directory.name, 'mode': colors['mode'],
                         'background': colors['background'],
                         'surface': colors.get('light_background', colors['background']),
                         'accent': colors['accent'],
                         'foreground': colors['foreground'],
                         'muted': colors.get('muted', colors['foreground']),
                         'warn': colors.get('yellow', colors['accent']),
                         'error': colors.get('red', colors['accent'])})
    schedule = json.loads(common.run(['oninix-theme-schedule', '--status']))
    metric_settings, metric_values = ui_metrics.resolve(desktop_preferences())
    return {'desktop': desktop_preferences(), 'metrics': {'settings': metric_settings, 'effective': metric_values},
            'palettes': palettes, 'schedule': schedule,
            'wallpaper': wallpaper}

def wallpaper_gallery():
    directory = wallpaper_command('wallpaper-config').get('directory', '')
    if not directory:
        return {'images': [], 'error': 'Choose a wallpaper folder to start.'}
    root = Path(directory)
    if not root.is_dir():
        return {'images': [], 'error': 'This folder is unavailable. Reconnect the drive or choose another folder.'}
    images = []
    for folder, dirs, files in os.walk(root, onerror=lambda _: None):
        relative = Path(folder).relative_to(root)
        dirs[:] = [] if len(relative.parts) >= 3 else [d for d in dirs if not d.startswith('.')]
        images += [Path(folder) / f for f in files
                   if Path(f).suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'} and not f.startswith('.')]
    images.sort(key=lambda p: str(p.relative_to(root)).casefold())
    return {'images': [{'path': str(p), 'name': ' / '.join(p.relative_to(root).with_suffix('').parts).replace('_', ' ')}
                       for p in images[:5000]]}

def wallpaper_thumbnail(value=None):
    if value is None:
        value = wallpaper_command('wallpaper-config').get('current', '')
    if not value:
        return {'url': ''}
    path = Path(value).expanduser().resolve()
    if path.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.webp'} or not path.is_file():
        raise ValueError('This image is no longer available')
    stat = path.stat()
    key = hashlib.sha256(f'v1:{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
    cache = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache'))) / 'oninix/wallpapers'
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (key + '.jpg')
    if not target.is_file():
        with (cache / '.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not target.is_file():
                fd, name = tempfile.mkstemp(suffix='.jpg', prefix='.preview-', dir=cache)
                os.close(fd)
                try:
                    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1',
                                    '-max_alloc', '536870912', '-i', str(path), '-frames:v', '1',
                                    '-vf', 'scale=512:320:force_original_aspect_ratio=decrease',
                                    '-threads', '1', '-q:v', '3', '-update', '1', '-y', name],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=15, check=True, env=common.ENV)
                    os.replace(name, target)
                except (OSError, subprocess.SubprocessError):
                    raise ValueError('Preview unavailable for this image') from None
                finally:
                    Path(name).unlink(missing_ok=True)
                files = sorted(cache.glob('*.jpg'), key=lambda p: p.stat().st_mtime, reverse=True)
                total = 0
                for item in files:
                    total += item.stat().st_size
                    if total > 128 * 1024 * 1024 and item != target:
                        item.unlink(missing_ok=True)
    return {'url': target.as_uri(), 'path': str(path)}

ICON_TINT_MODES = {'off', 'mono', 'duotone'}
ICON_TINT_ROLES = {'accent', 'foreground', 'bright', 'muted', 'dim', 'selection', 'background',
                   'red', 'green', 'yellow', 'blue', 'magenta', 'cyan'}
ICON_TINT_SLOTS = {'mono': 'iconTintRole', 'shadow': 'iconTintShadow', 'highlight': 'iconTintHighlight'}
ICON_TINT_SCOPES = {'launchpad': 'iconTintLaunchpad', 'dock': 'iconTintDock', 'panel': 'iconTintPanel'}

VALID_LAYOUTS = {'classic', 'omarchy', 'beos', 'plasma'}

def default_layout():
    value = os.environ.get('ONINIX_DESKTOP_STYLE', '')
    return value if value in VALID_LAYOUTS else 'classic'
BEOS_REPLICANTS = {'workspaces', 'pulse', 'ai', 'media', 'meeting', 'care', 'weather', 'shelf'}
PLASMA_TRAY_ITEMS = {'notebook', 'shelf', 'tools', 'controls', 'network', 'volume', 'microphone',
                     'notifications', 'doctor', 'updates', 'resources', 'ai', 'media', 'weather', 'capture'}
PANEL_ACTIONS = {
    'layout', 'panel-width', 'panel-height', 'panel-radius', 'panel-opacity', 'panel-background',
    'adaptive-panels', 'group-tone', 'group-strength', 'button-mode', 'button-tone', 'button-strength',
    'dock-visibility', 'dock-position', 'dock-icon-size', 'dock-magnify', 'dock-icon-style', 'dock-running', 'dock-shelf',
    'dock-opacity', 'dock-bar-style', 'dock-bar-height', 'dock-bar-opacity', 'dock-bar-background',
    'dock-adaptive-bar', 'dock-telemetry', 'dock-glass-popups', 'wallpaper-dim',
    'icon-tint', 'icon-tint-role', 'icon-tint-scope',
    'beos-mode', 'beos-edge', 'beos-height', 'beos-width', 'beos-surface', 'beos-window-list',
    'beos-expand-new', 'beos-sort', 'beos-visibility', 'beos-replicants',
    'beos-tab-double-click', 'beos-tab-middle-click',
    'plasma-edge', 'plasma-width', 'plasma-height', 'plasma-floating', 'plasma-defloat',
    'plasma-visibility', 'plasma-opacity', 'plasma-launcher', 'plasma-tasks', 'plasma-group-tasks',
    'plasma-click-active', 'plasma-middle-click', 'plasma-clock-lines', 'plasma-peek', 'plasma-tray-inline',
}

def appearance_action(args):
    if not args:
        raise ValueError('Choose an appearance action')
    kind, *values = args
    repo = Path(__file__).resolve().parents[2]
    valid_palettes = {p.parent.name for p in (repo / 'themes').glob('*/colors.toml')}
    if kind == 'desktop' and len(values) == 2:
        set_desktop_preference(*values)
    elif kind == 'icons' and len(values) == 1 and values[0] in {'papirus', 'breeze', 'tela', 'colloid', 'fluent', 'retrosmart'}:
        common.run(['oninix-theme', 'icons', values[0]], timeout=120)
    elif kind == 'launchers' and len(values) == 1:
        config = json.loads(values[0])
        ids = config.get('ids') if isinstance(config, dict) else None
        if (not isinstance(ids, list) or len(ids) > 100
                or any(not isinstance(i, str) or not re.fullmatch(r'[\w. @+-]{1,200}', i) for i in ids) or len(set(ids)) != len(ids)):
            raise ValueError('Invalid pinned applications')
        state = desktop_path().parent
        state.mkdir(parents=True, exist_ok=True)
        with (state / 'launchers.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            common.save(state / 'launchers.json', {'ids': ids})
    elif kind == 'palette' and len(values) == 1 and values[0] in valid_palettes:
        common.run(['oninix-theme-schedule', '--set', 'manual'], timeout=120)
        common.run(['oninix-theme', 'set', values[0]], timeout=120)
    elif (kind == 'schedule-palette' and len(values) == 2
          and values[0] in {'light', 'dark'} and values[1] in valid_palettes):
        common.run(['oninix-theme-schedule', '--palette', *values], timeout=120)
    elif kind == 'schedule' and len(values) == 1 and values[0] in {'manual', 'sun', 'fixed'}:
        common.run(['oninix-theme-schedule', '--set', values[0]], timeout=120)
    elif (kind == 'time' and len(values) == 2 and values[0] in {'light', 'dark'}
          and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', values[1])):
        common.run(['oninix-theme-schedule', '--time', *values], timeout=120)
    elif kind == 'wallpaper' and len(values) == 2 and values[0] in {'shared', 'light', 'dark'} | valid_palettes:
        wallpaper_command('wallpaper', *values)
    elif kind == 'wallpaper-directory' and len(values) == 1:
        wallpaper_command('wallpaper-directory', *values)
    elif kind == 'wallpaper-mode' and len(values) == 1 and values[0] in {'shared', 'variant'}:
        wallpaper_command('wallpaper-mode', *values)
    elif kind == 'panels' and len(values) == 1 and values[0] in {'flat', 'islands'}:
        state = Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'theme'
        state.mkdir(parents=True, exist_ok=True)
        common.save(state / 'panels.json', {'style': values[0]})
    elif kind in PANEL_ACTIONS:
        state = Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'theme'
        state.mkdir(parents=True, exist_ok=True)
        with (state / 'shell.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            target = state / 'shell.json'
            config = common.read_json(target, {})
            if not isinstance(config, dict):
                raise ValueError('Invalid shell settings file')
            if kind == 'layout' and len(values) == 1 and values[0] in VALID_LAYOUTS:
                config['layout'] = values[0]
            elif kind == 'panel-width' and len(values) == 1 and values[0].isdigit() and 60 <= int(values[0]) <= 100:
                config['panelWidth'] = int(values[0])
            elif kind == 'panel-height' and len(values) == 1 and values[0].isdigit() and 28 <= int(values[0]) <= 56:
                config['panelHeight'] = int(values[0])
            elif kind == 'panel-radius' and len(values) == 1 and values[0].isdigit() and 0 <= int(values[0]) <= 24:
                config['panelRadius'] = int(values[0])
            elif kind == 'panel-opacity' and len(values) == 1 and values[0].isdigit() and 40 <= int(values[0]) <= 100:
                config['panelOpacity'] = int(values[0])
            elif kind == 'panel-background' and len(values) == 1 and values[0] in {'plain', 'accent', 'wallpaper'}:
                config['panelBackground'] = values[0]
            elif kind == 'adaptive-panels' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['adaptivePanels'] = values[0] == 'on'
            elif kind == 'group-strength' and len(values) == 1 and values[0].isdigit() and 0 <= int(values[0]) <= 30:
                config['groupStrength'] = int(values[0])
            elif kind == 'button-mode' and len(values) == 1 and values[0] in {'neutral', 'theme', 'groups'}:
                config['buttonMode'] = values[0]
            elif kind == 'button-strength' and len(values) == 1 and values[0].isdigit() and 0 <= int(values[0]) <= 100:
                config['buttonStrength'] = int(values[0])
            elif (kind in {'group-tone', 'button-tone'} and len(values) == 2
                  and values[0] in {'launchers', 'workspaces', 'status', 'media', 'window', 'metrics'}
                  and values[1] in {'none', 'neutral', 'accent', 'warm', 'green', 'cyan', 'blue', 'magenta'}):
                key = 'groupTones' if kind == 'group-tone' else 'buttonTones'
                tones = config.get(key, {})
                if not isinstance(tones, dict):
                    tones = {}
                config[key] = dict(tones, **{values[0]: values[1]})
            elif kind == 'dock-visibility' and len(values) == 1 and values[0] in {'smart', 'always', 'autohide'}:
                config['dockVisibility'] = values[0]
            elif kind == 'dock-position' and len(values) == 1 and values[0] in {'bottom', 'left', 'right'}:
                config['dockPosition'] = values[0]
            elif kind == 'dock-icon-size' and len(values) == 1 and values[0].isdigit() and 36 <= int(values[0]) <= 64:
                config['dockIconSize'] = int(values[0])
            elif kind == 'dock-magnify' and len(values) == 1 and values[0] in {'off', 'subtle', 'smooth'}:
                config['dockMagnify'] = values[0]
            elif kind == 'dock-icon-style' and len(values) == 1 and values[0] in {'theme', 'mono'}:
                config['dockIconStyle'] = values[0]
            elif kind == 'dock-running' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['dockRunning'] = values[0] == 'on'
            elif kind == 'dock-shelf' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['dockShelf'] = values[0] == 'on'
            elif kind == 'dock-opacity' and len(values) == 1 and values[0].isdigit() and 40 <= int(values[0]) <= 100:
                config['dockOpacity'] = int(values[0])
            elif kind == 'dock-bar-style' and len(values) == 1 and values[0] in {'floating', 'full'}:
                config['dockBarStyle'] = values[0]
            elif kind == 'dock-bar-height' and len(values) == 1 and values[0].isdigit() and 28 <= int(values[0]) <= 48:
                config['dockBarHeight'] = int(values[0])
            elif kind == 'dock-bar-opacity' and len(values) == 1 and values[0].isdigit() and 40 <= int(values[0]) <= 100:
                config['dockBarOpacity'] = int(values[0])
            elif kind == 'dock-bar-background' and len(values) == 1 and values[0] in {'plain', 'accent', 'wallpaper'}:
                config['dockBarBackground'] = values[0]
            elif kind == 'dock-adaptive-bar' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['dockAdaptiveBar'] = values[0] == 'on'
            elif kind == 'dock-telemetry' and len(values) == 1 and values[0] in {'auto', 'quiet', 'full', 'compact'}:
                config['dockTelemetry'] = values[0]
            elif kind == 'dock-glass-popups' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['dockGlassPopups'] = values[0] == 'on'
            elif kind == 'wallpaper-dim' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['wallpaperDimOnWindows'] = values[0] == 'on'
            elif kind == 'icon-tint' and len(values) == 1 and values[0] in ICON_TINT_MODES:
                config['iconTint'] = values[0]
            elif (kind == 'icon-tint-role' and len(values) == 2
                  and values[0] in ICON_TINT_SLOTS and values[1] in ICON_TINT_ROLES):
                config[ICON_TINT_SLOTS[values[0]]] = values[1]
            elif (kind == 'icon-tint-scope' and len(values) == 2
                  and values[0] in ICON_TINT_SCOPES and values[1] in {'on', 'off'}):
                config[ICON_TINT_SCOPES[values[0]]] = values[1] == 'on'
            elif kind == 'beos-mode' and len(values) == 1 and values[0] in {'expanded', 'mini'}:
                config['beosMode'] = values[0]
            elif kind == 'beos-edge' and len(values) == 1 and values[0] in {'right', 'left', 'top', 'bottom'}:
                config['beosEdge'] = values[0]
            elif kind == 'beos-height' and len(values) == 1 and values[0] in {'auto', 'full'}:
                config['beosHeight'] = values[0]
            elif kind == 'beos-width' and len(values) == 1 and values[0].isdigit() and 168 <= int(values[0]) <= 280:
                config['beosWidth'] = int(values[0])
            elif kind == 'beos-surface' and len(values) == 1 and values[0] in {'bevel', 'flat'}:
                config['beosSurface'] = values[0]
            elif kind == 'beos-window-list' and len(values) == 1 and values[0] in {'expando', 'submenu'}:
                config['beosWindowList'] = values[0]
            elif kind == 'beos-expand-new' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['beosExpandNew'] = values[0] == 'on'
            elif kind == 'beos-sort' and len(values) == 1 and values[0] in {'launch', 'alpha'}:
                config['beosSort'] = values[0]
            elif kind == 'beos-visibility' and len(values) == 1 and values[0] in {'always', 'autohide'}:
                config['beosVisibility'] = values[0]
            elif kind == 'beos-replicants' and len(values) == 1:
                chosen = [item for item in values[0].split(',') if item]
                if len(chosen) != len(set(chosen)) or any(item not in BEOS_REPLICANTS for item in chosen):
                    raise ValueError('Invalid BeOS replicants list')
                config['beosReplicants'] = chosen
            elif kind == 'beos-tab-double-click' and len(values) == 1 and values[0] in {'minimize', 'maximize'}:
                config['beosTabDoubleClick'] = values[0]
            elif kind == 'beos-tab-middle-click' and len(values) == 1 and values[0] in {'lower', 'close', 'none'}:
                config['beosTabMiddleClick'] = values[0]
            elif kind == 'plasma-edge' and len(values) == 1 and values[0] in {'bottom', 'top', 'left'}:
                config['plasmaEdge'] = values[0]
            elif kind == 'plasma-width' and len(values) == 1 and values[0] in {'fill', 'fit'}:
                config['plasmaWidth'] = values[0]
            elif kind == 'plasma-height' and len(values) == 1 and values[0].isdigit() and 32 <= int(values[0]) <= 60:
                config['plasmaHeight'] = int(values[0])
            elif kind == 'plasma-floating' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['plasmaFloating'] = values[0] == 'on'
            elif kind == 'plasma-defloat' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['plasmaDeFloat'] = values[0] == 'on'
            elif kind == 'plasma-visibility' and len(values) == 1 and values[0] in {'always', 'dodge', 'autohide'}:
                config['plasmaVisibility'] = values[0]
            elif kind == 'plasma-opacity' and len(values) == 1 and values[0].isdigit() and 40 <= int(values[0]) <= 100:
                config['plasmaOpacity'] = int(values[0])
            elif kind == 'plasma-launcher' and len(values) == 1 and values[0] in {'kickoff', 'launchpad'}:
                config['plasmaLauncher'] = values[0]
            elif kind == 'plasma-tasks' and len(values) == 1 and values[0] in {'icons-text', 'icons-only'}:
                config['plasmaTasks'] = values[0]
            elif kind == 'plasma-group-tasks' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['plasmaGroupTasks'] = values[0] == 'on'
            elif kind == 'plasma-click-active' and len(values) == 1 and values[0] in {'minimize', 'none'}:
                config['plasmaClickActive'] = values[0]
            elif kind == 'plasma-middle-click' and len(values) == 1 and values[0] in {'new', 'close'}:
                config['plasmaMiddleClick'] = values[0]
            elif kind == 'plasma-clock-lines' and len(values) == 1 and values[0] in {'two', 'one'}:
                config['plasmaClockLines'] = values[0]
            elif kind == 'plasma-peek' and len(values) == 1 and values[0] in {'on', 'off'}:
                config['plasmaPeek'] = values[0] == 'on'
            elif kind == 'plasma-tray-inline' and len(values) == 1:
                chosen = [item for item in values[0].split(',') if item]
                if len(chosen) != len(set(chosen)) or any(item not in PLASMA_TRAY_ITEMS for item in chosen):
                    raise ValueError('Invalid Plasma inline tray items')
                config['plasmaTrayInline'] = chosen
            else:
                raise ValueError('Invalid layout setting')
            config = {key: value for key, value in config.items() if key in {
                'layout', 'panelWidth', 'panelHeight', 'panelRadius', 'panelOpacity', 'panelBackground',
                'adaptivePanels', 'groupStrength', 'groupTones', 'buttonMode', 'buttonTones', 'buttonStrength',
                'dockVisibility', 'dockPosition', 'dockIconSize', 'dockMagnify', 'dockIconStyle', 'dockRunning', 'dockShelf',
                'dockOpacity', 'dockBarStyle', 'dockBarHeight', 'dockBarOpacity', 'dockBarBackground',
                'dockAdaptiveBar', 'dockTelemetry', 'dockGlassPopups', 'wallpaperDimOnWindows', 'iconTint',
                'beosMode', 'beosEdge', 'beosHeight', 'beosWidth', 'beosSurface', 'beosWindowList',
                'beosExpandNew', 'beosSort', 'beosVisibility', 'beosReplicants',
                'beosTabDoubleClick', 'beosTabMiddleClick',
                'plasmaEdge', 'plasmaWidth', 'plasmaHeight', 'plasmaFloating', 'plasmaDeFloat',
                'plasmaVisibility', 'plasmaOpacity', 'plasmaLauncher', 'plasmaTasks', 'plasmaGroupTasks',
                'plasmaClickActive', 'plasmaMiddleClick', 'plasmaClockLines', 'plasmaPeek', 'plasmaTrayInline',
                *ICON_TINT_SLOTS.values(), *ICON_TINT_SCOPES.values()}}
            if 'layout' in config and config['layout'] not in VALID_LAYOUTS:
                config['layout'] = default_layout()
            common.save(target, config)
            if kind in {'layout', 'dock-glass-popups', 'beos-tab-double-click', 'beos-tab-middle-click'} and os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
                try:
                    common.run(oninix_hypr.argv('reload'), timeout=10)
                except Exception:
                    pass
    else:
        raise ValueError('Invalid appearance setting')
