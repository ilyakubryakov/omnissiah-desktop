import argparse
import html
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parent
DEFAULTS_FILE = ROOT / 'ui-metrics.toml'
KEYS = {'ui_font': 'font_family', 'ui_font_size': 'font_size',
        'ui_radius_small': 'radius_small', 'ui_radius_control': 'radius_control',
        'ui_radius_card': 'radius_card', 'ui_radius_window': 'radius_window',
        'ui_space_unit': 'space_unit', 'ui_control_height': 'control_height', 'ui_focus_width': 'focus_width'}
BOUNDS = {'font_size': (8, 20), 'radius_small': (0, 24), 'radius_control': (0, 24),
          'radius_card': (0, 32), 'radius_window': (0, 24), 'space_unit': (2, 8),
          'control_height': (28, 56), 'focus_width': (1, 3)}
BEGIN, END = '/* theme:metrics-begin */', '/* theme:metrics-end */'
CORNER_KEYS = ('panel_corners', 'window_corners')
CORNER_VALUES = ('flat', 'soft')

def defaults():
    base = tomllib.loads(DEFAULTS_FILE.read_text())
    base.pop('native_apps')
    return base

def application_defaults():
    _, effective = resolve({})
    native = tomllib.loads(DEFAULTS_FILE.read_text())['native_apps']
    size = effective['font_size']
    return {
        'font_family': effective['font_family'],
        'font_size': size,
        'mako_radius': effective['window_rounding'],
        'fuzzel_font_size': size + 1,
        'lock_caption_size': size + 1,
        'lock_label_size': size + 2,
        'lock_summary_size': size + 3,
        'lock_date_size': size + 6,
        'lock_clock_size': round(64 * size / 11),
        **native,
    }

def preference_defaults():
    base = defaults()
    return {'ui_geometry': 'native', **{key: str(base[token]) for key, token in KEYS.items()}}

def valid_preference(key, value):
    if key == 'ui_geometry':
        return value in ('native', 'unified')
    token = KEYS.get(key)
    if token == 'font_family':
        return isinstance(value, str) and bool(re.fullmatch(r'[\w][\w .+-]{0,79}', value))
    if token in BOUNDS and isinstance(value, str) and value.isascii() and value.isdigit():
        low, high = BOUNDS[token]
        return low <= int(value) <= high
    return False

def corners(prefs, key):
    for name in (key, 'windows'):
        if prefs.get(name) in CORNER_VALUES:
            return prefs[name]
    return 'flat'

def state_dir():
    return Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'theme'

def preferences(path=None):
    result = {}
    try:
        for line in (path or state_dir() / 'desktop.conf').read_text().splitlines():
            if '=' in line:
                key, value = line.split('=', 1)
                if key in ('windows', 'density', *CORNER_KEYS) or valid_preference(key, value):
                    result[key] = value
    except OSError:
        pass
    return result

def resolve(prefs=None):
    prefs = preferences() if prefs is None else prefs
    base = defaults()
    for key, token in KEYS.items():
        value = prefs.get(key)
        if valid_preference(key, value):
            base[token] = value if token == 'font_family' else int(value)
    raw = dict(base)
    unified = prefs.get('ui_geometry') == 'unified'
    panels_square = corners(prefs, 'panel_corners') != 'soft'
    windows_square = corners(prefs, 'window_corners') != 'soft'
    comfortable = prefs.get('density') == 'comfortable'
    unit = base['space_unit']
    border = base['legacy']['border_width']
    minimum = math.ceil(base['font_size'] * 96 / 72 * 1.35) + 2 * unit + 2 * border
    base['control_height'] = max(base['control_height'], minimum)
    base['control_height_comfortable'] = max(raw['control_height'] + unit, minimum)
    base['height'] = base['control_height_comfortable'] if comfortable else base['control_height']
    base['window_rounding'] = 0 if windows_square else base['radius_window']
    radii = ('radius_small', 'radius_control', 'radius_card', 'radius_panel')
    soft = {'soft_' + name: base[name] for name in radii}
    soft.update({'panel_' + name: 0 if panels_square else base[name] for name in radii})
    if unified and windows_square:
        for name in radii:
            base[name] = 0
    legacy = base.pop('legacy')
    base.update(soft)
    base.update(unified=unified, space=unit * (4 if comfortable else 3), padding_x=unit * 3,
                padding_y=unit, card_padding=unit * 4, card_spacing=unit * (4 if unified and comfortable else 3),
                border_width=border, control_min_height=base['height'] - 2 * unit - 2 * border,
                row_min_height=base['height'] - 2 * unit,
                combo_radius=base['radius_control'] if unified else legacy['combo_radius'],
                row_radius=base['radius_small'] if unified else legacy['row_radius'],
                popup_radius=base['radius_card'] if unified else legacy['popup_radius'],
                slider_height=base['height'] if unified else legacy['slider_height'],
                text_px=round(15 * base['font_size'] / 11), button_text_px=round(14 * base['font_size'] / 11),
                combo_text_px=round(13 * base['font_size'] / 11), caption_text_px=round(12 * base['font_size'] / 11),
                small_font_size=max(8, base['font_size'] - 2))
    return raw, base

def atomic_write(path, content, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.')
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(content)
            os.fchmod(output.fileno(), mode)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)

def atomic(path, text):
    content = text.encode('utf-8')
    if not path.is_file() or path.read_bytes() != content:
        atomic_write(path, content)

def gtk_settings(content, values):
    for key, value in values.items():
        key = key.encode('utf-8') + b'='
        line = key + value.encode('utf-8')
        pattern = re.compile(b'^' + re.escape(key) + rb'[^\r\n]*', re.M)
        content, count = pattern.subn(lambda _: line, content)
        if not count:
            if content and not content.endswith(b'\n'):
                content += b'\n'
            content += line + b'\n'
    return content

def install_gtk_settings(root, theme, font, icon):
    values = {'gtk-theme-name': theme, 'gtk-font-name': font}
    if icon:
        values['gtk-icon-theme-name'] = icon
    for version in ('3.0', '4.0'):
        path = root / ('gtk-' + version) / 'settings.ini'
        exists = path.is_file()
        content = path.read_bytes() if exists else b'[Settings]\n'
        updated = gtk_settings(content, values)
        if content != updated:
            if exists:
                mode = stat.S_IMODE(path.stat().st_mode)
            else:
                mask = os.umask(0)
                os.umask(mask)
                mode = 0o666 & ~mask
            atomic_write(path, updated, mode)

def apply(state):
    for name, text in outputs(preferences(state / 'desktop.conf')).items():
        atomic(state / name, text)

def geometry_block(name):
    text = (ROOT / 'templates' / name).read_text()
    return text.split(BEGIN, 1)[1].split(END, 1)[0].strip() + '\n'

def render(text, raw, effective):
    values = dict(effective, radius_window=raw['radius_window'],
                  font_family_xml=html.escape(effective['font_family']),
                  mono_family_xml=html.escape(effective['mono_family']))
    def replace(match):
        key = match[1]
        if key not in values:
            raise ValueError(f'Undefined UI metric: {key}')
        return str(values[key])
    return re.sub(r'\{\{([a-z_]+)\}\}', replace, text)

def outputs(prefs):
    raw, effective = resolve(prefs)
    result = {'ui-metrics.json': json.dumps(effective, indent=2, ensure_ascii=False) + '\n'}
    for name in ('gtk', 'gtk4'):
        result[name + '-metrics.css'] = render(geometry_block(name + '.tpl'), raw, effective) if effective['unified'] else '/* Native toolkit geometry retained. */\n'
    for name, output in [('kde.tpl', 'kde-fonts.ini'), ('qt5ct.tpl', 'qt-fonts.ini')]:
        result[output] = render(geometry_block(name), raw, effective)
    for name in ('metrics-fontconfig.tpl', 'metrics-hyprland.tpl'):
        source = (ROOT / 'templates' / name).read_text()
        output = re.search(r'^# theme:out=(.+)$', source, re.M)[1]
        body = '\n'.join(line for line in source.splitlines() if not line.startswith('# theme:')) + '\n'
        result[output] = render(body, raw, effective)
    return result

def generated_defaults():
    raw, effective = resolve({})
    return {
        ROOT.parent / 'quickshell/shared/UiMetricsDefaults.js': '.pragma library\nvar values = ' + json.dumps(effective, indent=2) + '\n',
        ROOT.parent / 'hypr/ui-metrics-defaults.lua': 'return { radius_window = ' + str(raw['radius_window']) + ' }\n',
    }

def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('render-defaults', 'check', 'apply', 'status'):
        commands.add_parser(name)
    gtk = commands.add_parser('gtk-settings')
    gtk.add_argument('root', type=Path)
    gtk.add_argument('theme')
    gtk.add_argument('font')
    gtk.add_argument('icon')
    args = parser.parse_args()
    if args.command in ('render-defaults', 'check'):
        stale = False
        for path, text in generated_defaults().items():
            if args.command == 'check':
                if not path.exists() or path.read_text() != text:
                    print('stale: ' + str(path.relative_to(ROOT.parent)))
                    stale = True
            else:
                atomic(path, text)
        if stale:
            raise SystemExit(1)
    elif args.command == 'status':
        raw, effective = resolve()
        print(json.dumps({'settings': raw, 'effective': effective}, ensure_ascii=False))
    elif args.command == 'apply':
        apply(state_dir())
    else:
        install_gtk_settings(args.root, args.theme, args.font, args.icon)

if __name__ == '__main__':
    main()
