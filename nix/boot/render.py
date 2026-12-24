"""Render OniNix Relay boot assets from the brand palette, without editing artwork."""
from pathlib import Path
import re
import struct
import sys
import tomllib
import zlib


def solid_png(hex_color):
    """Build a 1x1 RGB PNG from #RRGGBB using only the Python standard library."""
    rgb = bytes.fromhex(hex_color.lstrip('#'))
    raw = b'\x00' + rgb

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b'\x89PNG\r\n\x1a\n'
        + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
        + chunk(b'IDAT', zlib.compress(raw))
        + chunk(b'IEND', b'')
    )


palette_path, source_path, output_path = map(Path, sys.argv[1:])
palette = tomllib.loads(palette_path.read_text())
geometry_doc = tomllib.loads((source_path / 'geometry.toml').read_text())
geometry = geometry_doc['boot']
login_geometry = geometry_doc['login']
overlap = geometry.keys() & login_geometry.keys()
if overlap:
    raise SystemExit('geometry.toml: duplicate boot and login keys: ' + ', '.join(sorted(overlap)))
theme_dir = output_path / 'share/plymouth/themes/oninix'
replacements = {'@THEME_DIR@': str(theme_dir)}
replacements.update({f'@geo_{name}@': str(value) for name, value in geometry.items()})
replacements.update({f'@geo_{name}@': str(value) for name, value in login_geometry.items()})
for name, value in palette.items():
    if isinstance(value, str) and value.startswith('#'):
        replacements[f'@{name}@'] = value
        for component, offset in [('R', 1), ('G', 3), ('B', 5)]:
            replacements[f'@{name}{component}@'] = str(int(value[offset:offset + 2], 16) / 255)
for source, destination in [
    ('grub-theme.txt.in', 'grub/theme.txt'),
    ('oninix.plymouth.in', 'share/plymouth/themes/oninix/oninix.plymouth'),
    ('oninix.script.in', 'share/plymouth/themes/oninix/oninix.script'),
]:
    text = (source_path / source).read_text()
    for token, value in replacements.items():
        text = text.replace(token, value)
    leftover = re.search(r'@[A-Za-z0-9_]+@', text)
    if leftover:
        raise SystemExit(f'{source}: unresolved template token {leftover.group(0)}')
    (output_path / destination).write_text(text)

(theme_dir / 'field-bg.png').write_bytes(solid_png(palette['dark_background']))
(theme_dir / 'field-border.png').write_bytes(solid_png(palette['accent']))

# GRUB stretches these nine solid pieces to the selected row. The highlight
# follows the full label, including the generation number and date.
for part in ('nw', 'n', 'ne', 'w', 'c', 'e', 'sw', 's', 'se'):
    (output_path / 'grub' / f'selected_{part}.png').write_bytes(solid_png(palette['accent']))
