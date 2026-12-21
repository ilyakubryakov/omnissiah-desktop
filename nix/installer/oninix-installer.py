import atexit
import errno
import fcntl
import hashlib
import json
import os
import pwd
import re
import secrets
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

BRASS, GLOW, BONE, CRIMSON, MUTED = '#c1893e', '#e0a95a', '#d9c4a3', '#b8473a', '#a68a6f'
for key, value in {
    'GUM_CHOOSE_CURSOR_FOREGROUND': GLOW, 'GUM_CHOOSE_SELECTED_FOREGROUND': BRASS,
    'GUM_CHOOSE_HEADER_FOREGROUND': GLOW, 'GUM_CHOOSE_ITEM_FOREGROUND': BONE,
    'GUM_INPUT_CURSOR_FOREGROUND': GLOW, 'GUM_INPUT_PROMPT_FOREGROUND': BRASS,
    'GUM_INPUT_HEADER_FOREGROUND': GLOW, 'GUM_FILTER_INDICATOR_FOREGROUND': GLOW,
    'GUM_FILTER_MATCH_FOREGROUND': BRASS, 'GUM_FILTER_HEADER_FOREGROUND': GLOW,
    'GUM_FILTER_PROMPT_FOREGROUND': BRASS, 'GUM_CONFIRM_PROMPT_FOREGROUND': GLOW,
    'GUM_CONFIRM_SELECTED_BACKGROUND': BRASS, 'GUM_CONFIRM_SELECTED_FOREGROUND': '#121010',
    'GUM_CONFIRM_UNSELECTED_BACKGROUND': '#3a2418', 'GUM_CONFIRM_UNSELECTED_FOREGROUND': BONE,
    'GUM_WRITE_HEADER_FOREGROUND': GLOW, 'GUM_WRITE_CURSOR_FOREGROUND': GLOW,
}.items():
    os.environ.setdefault(key, value)

TEMPLATE = Path(os.environ['ONINIX_TEMPLATE'])
SOURCE = os.environ.get('ONINIX_SOURCE', '')
FEATURES = [
    ('gaming', 'Gaming: Steam, Proton, Game mode, launchers'),
    ('coding', 'Coding: editors and developer tools'),
    ('music', 'Music: low-latency audio and a DAW'),
    ('ai', 'AI: Claude, Codex and local models'),
    ('unity', 'Unity: Unity Hub and editor launcher'),
]
LAYOUTS = ['us', 'us,ru', 'us,de', 'us,ru,de', 'us,fr', 'us,es', 'us,ua', 'gb', 'de', 'fr']
LOGIN = re.compile(r'[a-z_][a-z0-9_-]{0,31}')

def gum(*args, stdin=None):
    result = subprocess.run(['gum', *args], input=stdin, stdout=subprocess.PIPE, text=True)
    if result.returncode in (130, -2):
        raise KeyboardInterrupt
    if result.returncode != 0:
        raise SystemExit(f'Installer prompt failed (exit {result.returncode}).')
    return result

def say(text, color=GLOW):
    subprocess.run(['gum', 'style', '--foreground', color, '--bold', text])

def choose(header, options, selected=None, many=False):
    args = ['choose', '--header', header]
    if many:
        args.append('--no-limit')
    if selected:
        args += ['--selected', ','.join(selected)]
    out = gum(*args, *options).stdout.strip()
    return [line for line in out.splitlines() if line] if many else out

def ask(header, value='', placeholder='', password=False):
    args = ['input', '--header', header, '--value', value, '--placeholder', placeholder]
    if password:
        args += ['--password', '--char-limit', '0']
        return gum(*args).stdout.removesuffix('\n')
    return gum(*args).stdout.strip()

def confirm(text, default=True):
    args = ['confirm', text] + ([] if default else ['--default=false'])
    code = subprocess.run(['gum', *args]).returncode
    if code in (130, -2):
        raise KeyboardInterrupt
    if code not in (0, 1):
        raise SystemExit(f'Installer confirmation failed (exit {code}).')
    return code == 0

def run(args, **kwargs):
    print('$ ' + ' '.join(args), flush=True)
    subprocess.run(args, check=True, **kwargs)

def detect_gpu():
    try:
        out = subprocess.run(['lspci', '-nn'], capture_output=True, text=True).stdout
    except OSError:
        return 'none'
    lines = [line for line in out.splitlines() if re.search(r'VGA|3D|Display', line)]
    joined = '\n'.join(lines)
    if '[10de:' in joined:
        return 'nvidia'
    if '[1002:' in joined:
        return 'amd'
    if '[8086:' in joined:
        return 'intel'
    return 'none'

def detect_laptop():
    if any(Path('/proc/acpi/button/lid').glob('*')):
        return True
    for supply in Path('/sys/class/power_supply').glob('*'):
        try:
            if (supply / 'type').read_text().strip() != 'Battery':
                continue
            scope = supply / 'scope'
            if not scope.exists() or scope.read_text().strip() != 'Device':
                return True
        except OSError:
            continue
    return False

def detect_virt():
    result = subprocess.run(['systemd-detect-virt'], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ''

def static_wired_profiles():
    active = subprocess.check_output([
        'nmcli', '--terse', '--escape', 'no', '--fields', 'UUID,TYPE,DEVICE,FILENAME',
        'connection', 'show', '--active',
    ], text=True)
    profiles = []
    for line in active.splitlines():
        uuid, kind, device, filename = line.split(':', 3)
        path = Path(filename)
        if kind != '802-3-ethernet' or path.suffix != '.nmconnection' or not path.is_file():
            continue
        methods = subprocess.check_output([
            'nmcli', '--get-values', 'ipv4.method,ipv6.method', 'connection', 'show', 'uuid', uuid,
        ], text=True).splitlines()
        if 'manual' in methods:
            profiles.append((uuid, device, path.read_bytes()))
    return profiles

def save_wired_profiles(profiles, target):
    if not profiles:
        return
    directory = target / 'etc/NetworkManager/system-connections'
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    for connection, _, contents in profiles:
        target = directory / f'{connection}.nmconnection'
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(contents)

LSBLK_COLUMNS = ('NAME,PATH,SIZE,MODEL,SERIAL,WWN,TYPE,RO,MOUNTPOINTS,PTTYPE,FSTYPE,LABEL,UUID,'
                 'PARTUUID,PARTTYPE,PARTLABEL,START,PKNAME')
ESP_TYPE = 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
LINUX_TYPE = '0fc63daf-8483-4772-8e79-3d69d8477de4'
UNSAFE_TYPES = {
    '5808c8aa-7e8f-42e0-85d2-e1e90434cfb3': 'a Windows dynamic disk (LDM metadata)',
    'af9b60a0-1431-4f62-bc68-3311714a69ad': 'a Windows dynamic disk (LDM data)',
    'e75caf8f-f680-4cee-afa3-b001e56efc2d': 'a Windows Storage Spaces pool',
}
SHARED_SIGNATURES = {'LVM2_member', 'linux_raid_member', 'zfs_member', 'bcache', 'ldm'}
MIN_ROOT = 32 * 10**9
MIN_ESP = 50 * 10**6
MIN_ESP_FREE = 24 * 2**20
SUBVOLUMES = ('@', '@home', '@nix')
MOUNT_OPTIONS = ('compress=zstd', 'noatime')
FEATURE_KEYS = [key for key, _ in FEATURES]
GPUS = ['nvidia', 'amd', 'intel', 'none']
SECRET_ROOT = Path('/run')
SCOPE_NOTE = ('The write checks assume the disk is not unplugged or replaced while the install runs. '
              'Virtual devices that can be hot-replaced are not supported in this version.')
FIX_IN_GPARTED = 'Clear it in GParted first (delete its partitions), then rescan.'
ANSWER_KEYS = {
    'mode', 'device', 'encrypt', 'root_partition', 'esp_partition', 'confirm_format_root', 'fullname', 'user',
    'hostname', 'timezone', 'layout', 'gpu', 'laptop', 'features', 'virt', 'keep_static_ethernet',
    'password_file', 'luks_file', 'confirm_serial_tail',
}

class PlanError(Exception):
    pass

def disk_sequence(device):
    try:
        return int((Path('/sys/class/block') / Path(device).name / 'diskseq').read_text())
    except (OSError, ValueError):
        return None

def read_holders(path):
    try:
        return sorted(entry.name for entry in (Path('/sys/class/block') / Path(path).name / 'holders').iterdir())
    except OSError:
        return None

def read_signatures(path):
    result = subprocess.run(['wipefs', '--noheadings', '--output', 'TYPE', path],
                            capture_output=True, text=True)
    if result.returncode != 0:
        return ['unreadable']
    return sorted({line.strip() for line in result.stdout.splitlines() if line.strip()})

def read_sys_flag(path, name):
    try:
        return int((Path('/sys/class/block') / Path(path).name / name).read_text()) == 1
    except (OSError, ValueError):
        return None

def read_usb(path):
    try:
        return '/usb' in os.path.realpath(Path('/sys/class/block') / Path(path).name)
    except OSError:
        return None

def device_in_use(dev):
    return any(dev.get('mountpoints') or []) or any(
        child.get('type', 'part') != 'part' or device_in_use(child)
        for child in dev.get('children', [])
    )

def stable_path(disk, part=None):
    base = f'/dev/disk/by-diskseq/{disk["diskseq"]}'
    return base if part is None else f'{base}-part{part["number"]}'

def inventory_from_lsblk(data, sequence=lambda path: None, holders=lambda path: [],
                         signatures=lambda path: [], live_sources=(), uncertain=False,
                         removable=lambda path: False, usb=lambda path: False, recorded=()):
    result = []
    for dev in data['blockdevices']:
        if dev.get('type') != 'disk' or dev['path'].startswith('/dev/zram'):
            continue
        partitions = []
        for child in dev.get('children', []):
            if child.get('type', 'part') != 'part':
                continue
            number = re.search(r'(\d+)$', child['path'])
            partitions.append({
                'path': child['path'], 'number': int(number.group(1)) if number else 0,
                'parent': dev['path'], 'start': int(child.get('start') or 0), 'size': int(child['size']),
                'ro': bool(child.get('ro')),
                'fstype': child.get('fstype') or '', 'label': child.get('label') or '',
                'uuid': child.get('uuid') or '', 'partuuid': (child.get('partuuid') or '').lower(),
                'parttype': (child.get('parttype') or '').lower(),
                'partlabel': child.get('partlabel') or '', 'mounted': device_in_use(child),
                'holders': holders(child['path']), 'signatures': signatures(child['path']), 'members': 1,
            })
        entries = [dev, *dev.get('children', [])]
        is_removable, is_usb = removable(dev['path']), usb(dev['path'])
        live = (any(entry.get('fstype') == 'iso9660' or (entry.get('label') or '').startswith('oninix-')
                    for entry in entries) or dev['path'] in live_sources
                or any(item['seq'] == sequence(dev['path']) for item in recorded)
                or (uncertain and (is_removable is not False or is_usb is not False)))
        result.append({
            'path': dev['path'], 'model': (dev.get('model') or '').strip() or 'disk',
            'serial': (dev.get('serial') or '').strip(), 'wwn': (dev.get('wwn') or '').strip(),
            'size': int(dev['size']), 'diskseq': sequence(dev['path']), 'ro': bool(dev.get('ro')),
            'pttype': dev.get('pttype') or '', 'fstype': dev.get('fstype') or '',
            'mounted': device_in_use(dev), 'holders': holders(dev['path']), 'live': live,
            'removable': is_removable, 'usb': is_usb, 'signatures': signatures(dev['path']),
            'table': None, 'members': 1, 'partitions': partitions,
        })
    return result

def sys_block(name):
    return Path('/sys/class/block') / name

BOOT_RECORD = Path('/var/lib/oninix-boot-source')

def physical_disks(name, seen=None):
    seen = set() if seen is None else seen
    if name in seen:
        return set()
    seen.add(name)
    base = sys_block(name)
    try:
        if not base.exists():
            return set()
        real = Path(os.path.realpath(base))
        if (base / 'partition').exists():
            return physical_disks(real.parent.name, seen)
        backing = base / 'loop' / 'backing_file'
        if backing.exists():
            source = subprocess.run(['findmnt', '--noheadings', '--output', 'SOURCE', '--target',
                                     backing.read_text().strip()], capture_output=True, text=True).stdout.strip()
            source = source.split('[')[0]
            return physical_disks(Path(os.path.realpath(source)).name, seen) if source.startswith('/dev/') else set()
        slaves = base / 'slaves'
        children = sorted(slaves.iterdir()) if slaves.is_dir() else []
        if children:
            found = set()
            for slave in children:
                found |= physical_disks(slave.name, seen)
            return found
        return {name}
    except OSError:
        return set()

def parse_boot_record(text):
    recorded, sources, malformed = [], [], False
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split('\t')
        if len(fields) >= 2 and fields[0].isdigit() and fields[1].isdigit() and int(fields[1]) > 0:
            recorded.append({'seq': int(fields[0]), 'size': int(fields[1]),
                             'serial': fields[2] if len(fields) > 2 else '', 'wwn': fields[3] if len(fields) > 3 else ''})
        elif line.startswith('/dev/'):
            sources.append(line.strip())
        else:
            malformed = True
    return recorded, sources, malformed

def boot_sources():
    recorded, sources, malformed = [], [], False
    try:
        recorded, sources, malformed = parse_boot_record(BOOT_RECORD.read_text())
    except OSError:
        pass
    if malformed:
        recorded = []
    for target in ('/iso', '/nix/.ro-store'):
        source = subprocess.run(['findmnt', '--noheadings', '--output', 'SOURCE', target],
                                capture_output=True, text=True).stdout.strip().split('[')[0]
        if source:
            sources.append(source)
    return recorded, sources, malformed

def copytoram_requested():
    try:
        cmdline = Path('/proc/cmdline').read_text().split()
    except OSError:
        return False
    return 'copytoram' in cmdline or 'boot.copytoram' in cmdline

def medium_state():
    recorded, sources, malformed = boot_sources()
    names = set()
    for source in sources:
        if source.startswith('/dev/'):
            names |= physical_disks(Path(os.path.realpath(source)).name)
    ram = copytoram_requested()
    if (names or recorded) and not malformed:
        state = 'resolved'
    else:
        state = 'ram_unresolved' if ram else 'boot_unresolved'
    return {f'/dev/{name}' for name in names}, state, recorded

def esp_info(path):
    mount = tempfile.mkdtemp(dir='/run', prefix='oninix-esp-')
    try:
        mounted = subprocess.run(['mount', '-t', 'vfat', '-o', 'ro,noexec,nosuid,nodev', path, mount],
                                 capture_output=True, text=True)
        if mounted.returncode != 0:
            return {'error': 'could not mount read-only: ' + mounted.stderr.strip()}
        try:
            stats = os.statvfs(mount)
            efi = Path(mount) / 'EFI'
            names = [entry.name.lower() for entry in efi.iterdir()] if efi.is_dir() else []
            return {'free': stats.f_bavail * stats.f_frsize, 'dirs': sorted(names)}
        finally:
            subprocess.run(['umount', mount], capture_output=True)
    except OSError as error:
        return {'error': str(error)}
    finally:
        try:
            os.rmdir(mount)
        except OSError:
            pass

def read_table(path):
    result = subprocess.run(['sfdisk', '--json', path], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    try:
        table = json.loads(result.stdout)['partitiontable']
        unit = int(table.get('sectorsize', 512)) // 512
        return {'label': table.get('label', ''), 'id': table.get('id', '').lower(),
                'sector': int(table.get('sectorsize', 512)),
                'first': int(table['firstlba']) * unit, 'last': int(table['lastlba']) * unit + unit - 1,
                'extents': [{'start': int(entry['start']) * unit, 'size': int(entry['size']) * unit,
                             'uuid': entry.get('uuid', '').lower(), 'type': entry.get('type', '').lower()}
                            for entry in table.get('partitions', [])]}
    except (ValueError, KeyError):
        return None

def btrfs_members(path):
    result = subprocess.run(['btrfs', 'inspect-internal', 'dump-super', path], capture_output=True, text=True)
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[0] == 'num_devices':
            try:
                return int(fields[1])
            except ValueError:
                return None
    return None

def read_inventory(with_esp=True):
    data = json.loads(subprocess.check_output(['lsblk', '-J', '-b', '-o', LSBLK_COLUMNS], text=True))
    sources, state, recorded = medium_state()
    uncertain = state == 'ram_unresolved'
    disks = inventory_from_lsblk(data, disk_sequence, read_holders, read_signatures, sources, uncertain,
                                 lambda path: read_sys_flag(path, 'removable'), read_usb, recorded)
    for disk in disks:
        disk['table'] = read_table(stable_path(disk)) if disk['diskseq'] is not None else None
        for entry in [disk, *disk['partitions']]:
            if 'btrfs' in ({entry['fstype']} | set(entry['signatures'])):
                entry['members'] = btrfs_members(entry['path'])
    if with_esp:
        for disk in disks:
            for part in disk['partitions']:
                if is_esp(part) and part['fstype'] == 'vfat' and not part['mounted'] and disk['diskseq'] is not None:
                    part['esp'] = esp_info(stable_path(disk, part))
    if state == 'resolved' and any(item['seq'] == disk['diskseq'] and item['size'] != disk['size'] // 512
                                    for item in recorded for disk in disks):
        state = 'ram_unresolved' if copytoram_requested() else 'boot_unresolved'
        uncertain = state == 'ram_unresolved'
        for disk in disks:
            if uncertain and (disk['removable'] is not False or disk['usb'] is not False):
                disk['live'] = True
    try:
        boot_id = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except OSError:
        boot_id = ''
    return {'uefi': Path('/sys/firmware/efi').exists(), 'boot_id': boot_id, 'live_uncertain': uncertain,
            'live_state': state, 'boot_sources': boot_sources()[1], 'boot_record': recorded,
            'disks': disks}

def full_inventory():
    inventory = read_inventory()
    inventory.update(gpu=detect_gpu(), laptop=detect_laptop(), virt=detect_virt())
    return inventory

def fmt_size(size):
    return f'{size / 1e9:.0f} GB' if size >= 1e9 else f'{size / 1e6:.0f} MB'

def unreadable(entry):
    return entry['holders'] is None or 'unreadable' in entry['signatures']

def disk_signature_problems(disk, inventory=None):
    found = set()
    for entry in [disk, *disk['partitions']]:
        names = {entry.get('fstype', '')} | set(entry.get('signatures', []))
        found |= {name for name in names if name in SHARED_SIGNATURES or name.endswith('_raid_member')}
    problems = []
    if found:
        problems.append('it carries shared storage signatures (' + ', '.join(sorted(found)) + ')')
    kinds = sorted({UNSAFE_TYPES[part['parttype']] for part in disk['partitions'] if part['parttype'] in UNSAFE_TYPES})
    problems += [f'it holds {kind}' for kind in kinds]
    if any(unreadable(entry) for entry in [disk, *disk['partitions']]):
        problems.append('its holders or signatures could not be read, so it cannot be judged safe')
    elif disk['holders'] or any(part['holders'] for part in disk['partitions']):
        problems.append('other devices are stacked on it (LVM, RAID, LUKS or similar)')
    if inventory is not None:
        mine = {part['uuid'] for part in disk['partitions'] if part['uuid'] and part['fstype'] in ('btrfs', 'zfs_member')}
        for other in inventory['disks']:
            if other['path'] != disk['path'] and any(part['uuid'] in mine for part in other['partitions']):
                problems.append('a filesystem on it spans another disk')
                break
    if any(part['ro'] for part in disk['partitions']):
        problems.append('one of its partitions is read-only')
    for entry in [disk, *disk['partitions']]:
        if 'btrfs' in ({entry['fstype']} | set(entry['signatures'])) and entry.get('members') != 1:
            problems.append(f'the btrfs filesystem on {entry["path"]} has {entry.get("members")} member devices or '
                            'could not be read, so it is not standalone')
    return problems

def geometry_problems(disk, chosen):
    table = disk.get('table')
    if not table or table.get('label') != 'gpt':
        return ['its on-disk GPT could not be read']
    extents, problems = table['extents'], []
    for entry in extents:
        if entry['start'] < table['first'] or entry['start'] + entry['size'] - 1 > table['last']:
            problems.append(f'a table entry at sector {entry["start"]} is out of bounds')
    ordered = sorted(extents, key=lambda entry: entry['start'])
    for left, right in zip(ordered, ordered[1:]):
        if left['start'] + left['size'] > right['start']:
            problems.append(f'table entries at sectors {left["start"]} and {right["start"]} overlap')
    on_disk = sorted((entry['start'], entry['size']) for entry in extents)
    if sorted((part['start'], part['size'] // 512) for part in disk['partitions']) != on_disk:
        problems.append("the kernel's partition list differs from the on-disk table")
    for part in chosen:
        match = [entry for entry in extents if entry['uuid'] == part['partuuid']]
        if len(match) != 1 or (match[0]['start'], match[0]['size']) != (part['start'], part['size'] // 512):
            problems.append(f'{part["path"]} does not match exactly one on-disk table entry')
    return problems

def disk_problems(disk, whole=False, inventory=None):
    problems = []
    if disk['diskseq'] is None:
        problems.append('the kernel gave it no disk sequence number, so it cannot be pinned')
    if disk['ro']:
        problems.append('it is read-only')
    if disk['live']:
        problems.append('it is the live installation medium or cannot be told apart from it')
    if whole and disk['mounted']:
        problems.append('it or one of its partitions is mounted, in use as swap or opened')
    if whole and disk['size'] < MIN_ROOT:
        problems.append('it is smaller than 32 GB')
    problems += disk_signature_problems(disk, inventory)
    return problems

def eligible_disk(disk, inventory=None):
    return not disk_problems(disk, whole=True, inventory=inventory)

def refusal_text(disk, problems):
    return f'{disk["path"]} ({disk["model"]}) was refused: ' + '; '.join(problems) + '. ' + FIX_IN_GPARTED

def find_disk(inventory, path):
    return next((disk for disk in inventory['disks'] if disk['path'] == path), None)

def find_partition(inventory, path):
    for disk in inventory['disks']:
        for part in disk['partitions']:
            if part['path'] == path:
                return disk, part
    return None, None

def content_phrase(part):
    kinds = [part['fstype']] if part['fstype'] else []
    kinds += [name for name in part.get('signatures', []) if name not in kinds]
    if not kinds:
        return 'no recognised filesystem'
    label = f' labelled "{part["label"]}"' if part['label'] else ''
    if any(kind.lower() == 'bitlocker' for kind in kinds):
        return f'a BitLocker encrypted volume{label}'
    return 'signatures of type ' + ', '.join(kinds) + label

def part_summary(part):
    label = f' "{part["label"]}"' if part['label'] else ''
    return f'{part["path"]} {part["fstype"] or "no filesystem"} {fmt_size(part["size"])}{label}'

def disk_choices(inventory):
    result = {}
    for disk in inventory['disks']:
        if not eligible_disk(disk, inventory):
            continue
        signatures = ', '.join(sorted({entry['fstype'] for entry in [disk, *disk['partitions']]
                                       if entry['fstype']})) or disk['pttype']
        details = f'{disk["model"]}  [contains {signatures}]' if signatures else disk['model']
        result[f'{disk["path"]}  {disk["size"] / 1e9:.0f} GB  {details}'] = disk['path']
    return result

def refused_disks(inventory, whole=True):
    return [refusal_text(disk, problems) for disk in inventory['disks']
            if not disk['live'] and (problems := disk_problems(disk, whole=whole, inventory=inventory))]

def is_esp(part):
    return part['parttype'] == ESP_TYPE

def root_problems(part):
    problems = []
    if part['parttype'] != LINUX_TYPE:
        problems.append('its partition type is not Linux filesystem')
    if part['fstype'] or part.get('signatures'):
        problems.append('it already holds ' + content_phrase(part))
    if part['mounted'] or part['holders'] or part['holders'] is None:
        problems.append('it is mounted, in use or could not be probed')
    if part['ro']:
        problems.append('it is read-only')
    if part['size'] < MIN_ROOT:
        problems.append(f'it is {fmt_size(part["size"])} and the root needs at least 32 GB')
    return problems

def prepared_disk_ok(disk, inventory=None):
    return disk['pttype'] == 'gpt' and not disk_problems(disk, inventory=inventory)

def root_candidates(inventory):
    return [(disk, part) for disk in inventory['disks'] if prepared_disk_ok(disk, inventory)
            for part in disk['partitions'] if not root_problems(part)]

def esp_candidates(inventory):
    return [(disk, part) for disk in inventory['disks'] if prepared_disk_ok(disk, inventory)
            for part in disk['partitions']
            if is_esp(part) and part['fstype'] == 'vfat' and not part['mounted'] and part['size'] >= MIN_ESP]

def choice_label(disk, part):
    label = f' "{part["label"]}"' if part['label'] else ''
    free = f'  {fmt_size(part["esp"]["free"])} free' if part.get('esp', {}).get('free') is not None else ''
    return (f'{part["path"]}  {fmt_size(part["size"])}  {part["fstype"] or "no filesystem"}{label}{free}'
            f'  on {disk["model"]}')

def disk_identity(disk):
    return {key: disk[key] for key in ('path', 'model', 'serial', 'wwn', 'size', 'diskseq', 'pttype', 'ro',
                                       'mounted', 'holders', 'live', 'removable', 'usb', 'signatures', 'fstype', 'members')}

def partition_identity(part):
    return {key: part[key] for key in ('path', 'parent', 'start', 'size', 'ro', 'fstype', 'uuid', 'partuuid',
                                       'parttype', 'mounted', 'holders', 'signatures', 'members')}

def target_description(disk):
    serial = f' serial {disk["serial"]}' if disk['serial'] else ' no serial'
    wwn = f' wwn {disk["wwn"]}' if disk['wwn'] else ''
    return f'{disk["path"]}  {disk["model"]}{serial}{wwn}  {fmt_size(disk["size"])}'

def identity_of(disks):
    unique = list({disk['path']: disk for disk in disks}.values())
    return {'disks': [disk_identity(disk) for disk in unique],
            'partitions': [partition_identity(part) for disk in unique for part in disk['partitions']]}

def untouched_entry(part):
    label = f' "{part["label"]}"' if part['label'] else ''
    return {'op': 'untouched', 'target': part['path'], 'fstype': part['fstype'], 'size': part['size'],
            'label': part['label'],
            'text': f'untouched: {part["path"]} {part["fstype"] or "no filesystem"} {fmt_size(part["size"])}{label}'}

def plan_whole(answers, inventory):
    disk = find_disk(inventory, answers.get('device', ''))
    if disk is None:
        raise PlanError(f'Disk {answers.get("device")} was not found.')
    problems = disk_problems(disk, whole=True, inventory=inventory)
    if problems:
        raise PlanError(refusal_text(disk, problems))
    if answers.get('root_partition') or answers.get('esp_partition') or 'confirm_format_root' in answers:
        raise PlanError('Whole-disk mode takes no partition or format-confirmation fields.')
    encrypt = bool(answers.get('encrypt'))
    lost = [part_summary(part) for part in disk['partitions']]
    erase = f'Erase the whole disk {disk["path"]}'
    erase += f' (it holds {len(lost)} partition{"s" if len(lost) != 1 else ""}: all lost)' if lost else ' (it holds no partitions)'
    actions = [
        {'op': 'erase_disk', 'target': disk['path'], 'destroys': lost, 'text': erase},
        {'op': 'create_partition', 'target': disk['path'], 'role': 'esp', 'size': '1G',
         'fstype': 'vfat', 'mount': '/boot', 'text': 'Create ESP 1G, format as vfat, mount at /boot'},
        {'op': 'create_partition', 'target': disk['path'], 'role': 'root', 'size': 'rest',
         'text': 'Create root partition on the rest of the disk'},
    ]
    if encrypt:
        actions.append({'op': 'luks_format', 'target': disk['path'], 'name': 'cryptroot',
                        'text': 'Encrypt the root partition with LUKS (cryptroot)'})
    actions += [
        {'op': 'format', 'target': disk['path'], 'role': 'root', 'fstype': 'btrfs',
         'text': 'Format root as btrfs' + (' inside LUKS' if encrypt else '')},
        {'op': 'create_subvolumes', 'subvolumes': list(SUBVOLUMES),
         'text': 'Create subvolumes @ (/), @home (/home), @nix (/nix)'},
    ]
    return {'mode': 'whole', 'target': {key: disk[key] for key in ('path', 'model', 'serial', 'wwn', 'size', 'diskseq')},
            'description': target_description(disk), 'encrypt': encrypt, 'root': None, 'esp': None,
            'devices': {'disk': stable_path(disk)},
            'actions': actions, 'untouched': [], 'warnings': [], 'notes': [SCOPE_NOTE], 'root_confirmed': True,
            'boot': {'efi_mount': '/boot', 'os_prober': False},
            'identity': identity_of([disk])}

def plan_prepared(answers, inventory):
    if answers.get('encrypt'):
        raise PlanError('Encryption is not available with prepared partitions in this version.')
    root_disk, root = find_partition(inventory, answers.get('root_partition', ''))
    esp_disk, esp = find_partition(inventory, answers.get('esp_partition', ''))
    if root is None:
        raise PlanError(f'Root partition {answers.get("root_partition")} was not found.')
    if esp is None:
        raise PlanError(f'EFI partition {answers.get("esp_partition")} was not found.')
    if root['path'] == esp['path']:
        raise PlanError('The root partition and the EFI partition must be different partitions.')
    if esp_disk['path'] != root_disk['path']:
        raise PlanError('The root partition and the EFI partition must be on the same disk in this version: some '
                        'firmware cannot start GRUB from another disk without the boot menu. Cross-disk installs '
                        'are planned for later. Nothing was changed.')
    for disk in (root_disk, esp_disk):
        if disk['pttype'] != 'gpt':
            raise PlanError(f'{disk["path"]} does not use a basic GPT partition table.')
        problems = disk_problems(disk, inventory=inventory)
        if problems:
            raise PlanError(refusal_text(disk, problems))
    if answers.get('device'):
        raise PlanError('Prepared mode takes no whole-disk device field.')
    if 'confirm_format_root' in answers and not isinstance(answers['confirm_format_root'], bool):
        raise PlanError('confirm_format_root must be a boolean.')
    for disk in {root_disk['path']: root_disk, esp_disk['path']: esp_disk}.values():
        wanted = [part for part in (root, esp) if part['parent'] == disk['path']]
        geometry = geometry_problems(disk, wanted)
        if geometry:
            raise PlanError(f'{disk["path"]} has an unsafe partition table: ' + '; '.join(geometry)
                            + '. Nothing was changed. Repair the table in GParted first.')
    confirmed = answers.get('confirmed_root')
    if confirmed and confirmed != [root['partuuid'], root_disk['diskseq'], root_disk['serial']]:
        raise PlanError('The root partition changed after it was confirmed. Start again and select it anew.')
    problems = root_problems(root)
    if problems:
        raise PlanError(
            f'{root["path"]} cannot be the root: ' + '; '.join(problems)
            + '. Prepared mode only takes a new, empty partition. In GParted delete the partition and '
              'create it again as unformatted (type Linux filesystem).')
    if not is_esp(esp):
        raise PlanError(f'{esp["path"]} is not an EFI system partition.')
    if esp['mounted'] or esp['holders']:
        raise PlanError(f'{esp["path"]} is mounted or in use. Unmount it first.')
    if esp['fstype'] != 'vfat':
        raise PlanError(f'{esp["path"]} holds {esp["fstype"] or "no filesystem"}, not vfat. It will not be reformatted.')
    if esp['size'] < MIN_ESP:
        raise PlanError(f'{esp["path"]} is only {fmt_size(esp["size"])}, too small for the boot loader.')
    info = esp.get('esp')
    if not info or 'error' in info:
        raise PlanError(f'The EFI partition {esp["path"]} could not be inspected: '
                        f'{(info or {}).get("error", "no information")}.')
    loader = derive_loader(inventory, root_disk, root)
    if any(name.startswith(loader.lower()) for name in info.get('dirs', [])):
        raise PlanError(f'The EFI partition already has a folder for boot loader {loader}. Nothing was changed.')
    if info['free'] < MIN_ESP_FREE:
        raise PlanError(f'The EFI partition has only {fmt_size(info["free"])} free and the boot loader needs '
                        f'{MIN_ESP_FREE // 2**20} MiB. Free space on it first. Nothing was changed.')
    partuuids = [part['partuuid'] for disk in inventory['disks'] for part in disk['partitions'] if part['partuuid']]
    if partuuids.count(esp['partuuid']) != 1:
        raise PlanError(f'The EFI partition PARTUUID {esp["partuuid"]} is not unique on this machine (cloned disk?).')
    uuids = [part['uuid'] for disk in inventory['disks'] for part in disk['partitions'] if part['uuid']]
    if uuids.count(esp['uuid']) != 1:
        raise PlanError(f'The EFI partition UUID {esp["uuid"]} is not unique on this machine (cloned disk?).')
    chosen = {root['path'], esp['path']}
    involved = list({disk['path']: disk for disk in (root_disk, esp_disk)}.values())
    untouched = [untouched_entry(part) for disk in involved for part in disk['partitions']
                 if part['path'] not in chosen]
    actions = [
        {'op': 'format', 'target': root['path'], 'fstype': 'btrfs', 'previous': content_phrase(root),
         'text': f'format {root["path"]} as btrfs (new empty partition, {fmt_size(root["size"])})'},
        {'op': 'create_subvolumes', 'subvolumes': list(SUBVOLUMES),
         'text': 'create subvolumes @ (/), @home (/home), @nix (/nix) on it'},
        {'op': 'keep', 'target': esp['path'], 'mount': '/boot/efi', 'formatted': False,
         'text': f'keep {esp["path"]} on {esp_disk["path"]} ({esp_disk["model"]}), mount at /boot/efi, not formatted'
                 + (' (a different disk from the root)' if esp_disk['path'] != root_disk['path'] else '')},
        {'op': 'boot', 'text': 'keep /boot on the root filesystem and let GRUB find other systems with os-prober'},
    ]
    notes = [
        SCOPE_NOTE,
        f'GRUB will be written to {esp["path"]} in its own folder EFI/{loader} ({fmt_size(info["free"])} free there). '
        'Existing boot folders and firmware entries are not removed.',
        'OniNix becomes the first firmware boot entry. Windows stays reachable from the firmware boot menu; '
        'the GRUB menu may also list it, but that is not guaranteed.',
    ]
    return {'mode': 'prepared',
            'target': {key: root_disk[key] for key in ('path', 'model', 'serial', 'wwn', 'size', 'diskseq')},
            'description': target_description(root_disk), 'encrypt': False,
            'root': {key: root[key] for key in ('path', 'size', 'fstype', 'label', 'partuuid', 'start')},
            'esp': {'path': esp['path'], 'size': esp['size'], 'start': esp['start'], 'fstype': esp['fstype'],
                    'label': esp['label'], 'partuuid': esp['partuuid'], 'uuid': esp['uuid'], 'free': info['free'],
                    'number': esp['number'], 'disk': target_description(esp_disk)},
            'esp_target': {key: esp_disk[key] for key in ('path', 'model', 'serial', 'wwn', 'size', 'diskseq')},
            'devices': {'disk': stable_path(root_disk), 'root': stable_path(root_disk, root),
                        'esp_disk': stable_path(esp_disk), 'esp': stable_path(esp_disk, esp)},
            'actions': actions, 'untouched': untouched, 'warnings': [], 'notes': notes,
            'other_disks_untouched': sorted(disk['path'] for disk in inventory['disks']
                                            if disk['path'] not in {item['path'] for item in involved}),
            'root_confirmed': answers.get('confirm_format_root') is True,
            'boot': {'efi_mount': '/boot/efi', 'os_prober': True},
            'identity': identity_of(involved)}

def derive_loader(inventory, disk, root):
    seed = '|'.join([inventory.get('boot_id', ''), disk['serial'], disk['wwn'], str(disk['diskseq']),
                     root['partuuid'] if root else ''])
    return 'OniNix-' + hashlib.sha256(seed.encode()).hexdigest()[:8]

def ethernet_fingerprint(answers):
    profiles = answers.get('wired_profiles') or []
    if not profiles:
        return 'none' if not answers.get('keep_static_ethernet') else 'requested'
    entries = sorted([connection, device, hashlib.sha256(contents).hexdigest()] for connection, device, contents in profiles)
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()

def normalized_settings(answers):
    return {'mode': answers.get('mode'), 'encrypt': bool(answers.get('encrypt')), 'user': answers.get('user'),
            'fullname': answers.get('fullname'), 'hostname': answers.get('hostname'),
            'timezone': answers.get('timezone'), 'layout': answers.get('layout'), 'gpu': answers.get('gpu'),
            'laptop': answers.get('laptop'), 'features': sorted(answers.get('features') or []),
            'static_ethernet': ethernet_fingerprint(answers)}

def plan_digest(plan):
    body = {key: value for key, value in plan.items() if key != 'digest'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()

def build_plan(answers, inventory):
    mode = answers.get('mode')
    if mode == 'whole':
        plan = plan_whole(answers, inventory)
    elif mode == 'prepared':
        plan = plan_prepared(answers, inventory)
    else:
        raise PlanError('The install mode must be "whole" or "prepared".')
    if not inventory.get('boot_id'):
        raise PlanError('The kernel boot session ID could not be read, so the plan cannot be bound to this boot.')
    plan['boot_id'] = inventory['boot_id']
    plan['serial_confirmed'] = False
    state = inventory.get('live_state', 'live_uncertain' if inventory.get('live_uncertain') else 'resolved')
    if state == 'boot_unresolved':
        raise PlanError('The installer could not tell which disk it is running from, and it runs from that medium: '
                        'erasing or rewriting the medium would kill the running installer. Nothing was changed. '
                        'Boot the stick with Copy to RAM, or write the ISO to the stick again.')
    if inventory.get('live_uncertain') or state == 'ram_unresolved':
        serial = plan['target']['serial']
        given = str(answers.get('confirm_serial_tail', '')).strip().lower()
        if len(serial) < 4 or given != serial[-4:].lower():
            raise PlanError(f'The installer could not tell where it booted from. {plan["target"]["path"]} will be '
                            'erased even if the ISO file lives on it. To confirm that you picked the right disk, '
                            'give the last 4 characters of its serial number (confirm_serial_tail).')
        plan['serial_confirmed'] = True
        plan['notes'] = plan['notes'] + [f'The installer could not tell where it booted from. {plan["target"]["path"]} '
                                         'will be erased even if the ISO file lives on it.']
    plan['settings'] = normalized_settings(answers)
    target = find_disk(inventory, plan['target']['path'])
    plan['loader'] = derive_loader(inventory, target, plan['root'] and {'partuuid': plan['root']['partuuid']})
    plan['digest'] = plan_digest(plan)
    return plan

def plan_changes(plan, inventory, skip=()):
    changes = []
    recorded = plan['identity']
    for old in recorded['disks']:
        disk = find_disk(inventory, old['path'])
        if disk is None:
            changes.append(f'{old["path"]} is gone')
            continue
        new = disk_identity(disk)
        changes += [f'{old["path"]}: {key} changed from {old[key]!r} to {new[key]!r}'
                    for key in old if old[key] != new[key]]
        known = {part['path'] for part in recorded['partitions']}
        changes += [f'{part["path"]} appeared' for part in disk['partitions'] if part['path'] not in known]
    for old in recorded['partitions']:
        if old['path'] in skip:
            continue
        _, part = find_partition(inventory, old['path'])
        if part is None:
            changes.append(f'{old["path"]} is gone')
            continue
        new = partition_identity(part)
        changes += [f'{old["path"]}: {key} changed from {old[key]!r} to {new[key]!r}'
                    for key in old if old[key] != new[key]]
    return changes

def verify_identity(plan, inventory, skip=()):
    changes = plan_changes(plan, inventory, skip)
    if changes:
        raise PlanError('The disks changed since the plan was made, so nothing further was touched: '
                        + '; '.join(changes))

def wait_for_network(retry=True):
    while subprocess.run(
        ['curl', '-fsS', '--max-time', '5', 'https://cache.nixos.org/nix-cache-info'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode != 0:
        if not retry:
            raise SystemExit('Installation needs a connection to the NixOS binary cache.')
        say('Could not reach the NixOS binary cache. Connect with the panel or nmtui.', BRASS)
        if not confirm('Retry the network check?'):
            raise SystemExit('Installation needs a connection to the NixOS binary cache.')

def nix_string(value):
    return json.dumps(value, ensure_ascii=False).replace('${', r'\${')

def strip_swap(hardware):
    if 'swapDevices' not in hardware:
        return hardware
    result, count = re.subn(r'swapDevices\s*=\s*\[.*?\];', 'swapDevices = [ ];', hardware, flags=re.DOTALL)
    if count != 1 or result.count('swapDevices') != 1:
        raise PlanError('The generated hardware configuration has an unexpected swapDevices entry.')
    return result

def settings(answers, plan=None):
    features = '\n'.join(f'      {key} = {"true" if key in answers["features"] else "false"};' for key, _ in FEATURES)
    boot = ''
    header = '{ config, lib, ... }:\n'
    if plan:
        mount = plan['boot']['efi_mount']
        boot = f'''
  boot.loader.grub.mirroredBoots = lib.mkForce [
    {{ path = "/boot"; devices = [ "nodev" ]; efiSysMountPoint = {nix_string(mount)}; efiBootloaderId = {nix_string(plan['loader'])}; }}
  ];
'''
    if plan:
        boot += '  boot.loader.efi.canTouchEfiVariables = false;\n'
    if plan and plan['mode'] == 'prepared':
        boot += f'''  boot.loader.efi.efiSysMountPoint = {nix_string(plan['boot']['efi_mount'])};
  boot.loader.grub.efiInstallAsRemovable = false;
  boot.loader.grub.useOSProber = true;
'''
    return f'''{header}{{
  oninix = {{
    enable = true;
    user = {{
      name = {nix_string(answers["user"])};
      description = {nix_string(answers["fullname"])};
    }};
    hardware = {{
      gpu = {nix_string(answers["gpu"])};
      laptop = {"true" if answers["laptop"] else "false"};
    }};
    features = {{
{features}
    }};
    agents.instructions.enable = {"true" if "ai" in answers["features"] else "false"};
  }};

  environment.etc."oninix/welcome".text = config.oninix.user.name;
  networking.hostName = {nix_string(answers["hostname"])};
  time.timeZone = {nix_string(answers["timezone"])};
  services.xserver.xkb.layout = {nix_string(answers["layout"])};
  console.useXkbConfig = true;
  system.stateVersion = "26.11";
{boot}}}
'''

def known_timezones():
    return set(subprocess.check_output(['timedatectl', 'list-timezones'], text=True).split())

def validate_secret(value, label):
    if not isinstance(value, str) or not value or any(char in value for char in '\n\r\0'):
        raise PlanError(f'{label} must be one non-empty line.')
    if len(value) < 4:
        raise PlanError(f'{label} needs at least 4 characters.')
    if len(value.encode()) > 511:
        raise PlanError(f'{label} must be at most 511 UTF-8 bytes.')

def validate_answers(answers, reserved_users=None, zones=None):
    if reserved_users is None:
        reserved_users = {entry.pw_name for entry in pwd.getpwall() if entry.pw_name != 'nixos'}
    problems = []
    def typed(key, kind):
        value = answers.get(key)
        if not isinstance(value, kind) or (kind is str and not value):
            problems.append(f'{key} must be a {"text" if kind is str else "boolean"}')
            return None
        return value
    def plain_text(key, forbidden=''):
        value = typed(key, str)
        if value is None:
            return ''
        try:
            value.encode('utf-8')
        except UnicodeEncodeError:
            problems.append(f'{key} is not valid UTF-8 text')
            return ''
        if any(ord(char) < 32 or ord(char) == 127 or char in forbidden for char in value) or len(value) > 120:
            problems.append(f'{key} has forbidden characters or is too long')
        return value
    if answers.get('mode') not in ('whole', 'prepared'):
        problems.append('mode must be "whole" or "prepared"')
    typed('encrypt', bool)
    typed('laptop', bool)
    for key in ('confirm_format_root', 'keep_static_ethernet'):
        if key in answers and not isinstance(answers[key], bool):
            problems.append(f'{key} must be a boolean')
    plain_text('fullname', forbidden=':,=')
    user = plain_text('user')
    if not LOGIN.fullmatch(user) or user in reserved_users:
        problems.append('user is not a valid or free login name')
    if not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', plain_text('hostname')):
        problems.append('hostname is not a valid computer name')
    zone = plain_text('timezone')
    if zone and zone != 'UTC' and zone not in (zones if zones is not None else known_timezones()):
        problems.append('timezone is unknown')
    if answers.get('layout') not in LAYOUTS:
        problems.append('layout must be one of ' + ', '.join(LAYOUTS))
    if answers.get('gpu') not in GPUS:
        problems.append('gpu must be one of ' + ', '.join(GPUS))
    features = answers.get('features')
    if (not isinstance(features, list) or any(item not in FEATURE_KEYS for item in features)
            or len(set(features)) != len(features)):
        problems.append('features must be a list of distinct names from ' + ', '.join(FEATURE_KEYS))
    if 'confirm_serial_tail' in answers and not (isinstance(answers['confirm_serial_tail'], str)
                                                  and 4 <= len(answers['confirm_serial_tail']) <= 8
                                                  and answers['confirm_serial_tail'].isprintable()):
        problems.append('confirm_serial_tail must be the last 4 characters of the disk serial')
    for key in ('device', 'root_partition', 'esp_partition'):
        if key in answers and not (isinstance(answers[key], str) and re.fullmatch(r'/dev/[A-Za-z0-9/_.-]+', answers[key])):
            problems.append(f'{key} must be a /dev path')
    if problems:
        raise PlanError('; '.join(problems))
    if 'password' in answers:
        validate_secret(answers['password'], 'The user password')
    if answers.get('encrypt') and 'luks' in answers:
        validate_secret(answers['luks'], 'The disk passphrase')

def ask_password(label):
    while True:
        first = ask(label, password=True)
        try:
            validate_secret(first, label)
        except PlanError as error:
            say(str(error), CRIMSON)
            continue
        if first == ask('Repeat ' + label.lower(), password=True):
            return first
        say('The passwords do not match.', CRIMSON)

def pick_whole_disk(inventory):
    targets = disk_choices(inventory)
    for text in refused_disks(inventory):
        say(text, CRIMSON)
    if not targets:
        say('No disk can be erased as it is. Clear refused disks in GParted first.', CRIMSON)
        return None
    label = choose('Install OniNix on which disk? Everything on it will be erased.', list(targets))
    device = targets[label]
    encrypt = confirm('Encrypt the disk (LUKS)?', default=False)
    luks = ask_password('Disk encryption passphrase') if encrypt else ''
    return {'mode': 'whole', 'device': device, 'encrypt': encrypt, 'luks': luks}

def show_prepared_help():
    say('Prepare the partitions first. Never resize Windows from Linux: shrink it in Windows itself.', BRASS)
    print('  1. In Windows: back up, keep the BitLocker recovery key, suspend BitLocker, turn off Fast Startup and')
    print('     shrink the volume in Disk Management. Then shut Windows down completely (not hibernate)')
    print('     right before you boot this USB.')
    print('  2. Create one empty UNFORMATTED partition of 32 GB or more (type Linux filesystem) in the')
    print('     freed space with GParted or `sudo cfdisk /dev/DISK`. Leave the existing EFI partition alone.')
    print('  3. Come back here, rescan and pick that partition as the root.')

def pick_prepared(inventory):
    say('Encryption is not offered with prepared partitions in this version. Use the whole-disk mode for LUKS.', MUTED)
    while True:
        roots, esps = root_candidates(inventory), esp_candidates(inventory)
        menu = ['Choose the partitions', 'Open GParted (graphical partition editor)',
                'Open cfdisk on a disk', 'How to prepare the partitions', 'Rescan the disks', 'Back']
        action = choose('Use prepared partitions: nothing is resized, moved or deleted', menu)
        if action == 'Back':
            return None
        if action == 'How to prepare the partitions':
            show_prepared_help()
        elif action == 'Open GParted (graphical partition editor)':
            if shutil.which('oninix-gparted'):
                say('GParted is open. Close it when you finish; the installer then rescans.', BRASS)
                subprocess.run(['oninix-gparted'])
            else:
                say('GParted is not available here. Run sudo cfdisk /dev/DISK in another terminal.', CRIMSON)
            inventory = read_inventory()
        elif action == 'Open cfdisk on a disk':
            targets = {f'{disk["path"]}  {fmt_size(disk["size"])}  {disk["model"]}': (disk['path'], disk['diskseq'])
                       for disk in inventory['disks'] if not disk['ro'] and not disk['live'] and disk['diskseq'] is not None}
            if targets:
                path, seq = targets[choose('Which disk?', list(targets))]
                fresh = find_disk(read_inventory(with_esp=False), path)
                if fresh is None or fresh['diskseq'] != seq or fresh['live'] or fresh['ro']:
                    say(f'{path} is no longer the disk you picked. Nothing was opened.', CRIMSON)
                else:
                    subprocess.run(['cfdisk', stable_path(fresh)])
            inventory = read_inventory()
        elif action == 'Rescan the disks':
            inventory = read_inventory()
        else:
            if not roots:
                say('No new empty (unformatted) Linux partition of 32 GB or more on a basic GPT disk was found. '
                    'Create one first. Partitions that already hold a filesystem are refused.', CRIMSON)
                continue
            if not esps:
                say('No unmounted vfat EFI system partition was found. Windows creates one; do not delete it.', CRIMSON)
                continue
            root_labels = {choice_label(disk, part): (disk, part) for disk, part in roots}
            root_disk, root = root_labels[choose('Root partition: it WILL be formatted as btrfs', list(root_labels))]
            esps = [(disk, part) for disk, part in esps if disk['path'] == root_disk['path']]
            if not esps:
                say('The EFI partition must be on the same disk as the root partition in this version (some firmware '
                    'cannot start GRUB from another disk without the boot menu). Cross-disk installs are planned '
                    'for later.', CRIMSON)
                continue
            esp_labels = {choice_label(disk, part): part for disk, part in esps}
            esp = esp_labels[choose('EFI system partition: it is kept and never formatted', list(esp_labels))]
            say(f'{root["path"]} is {content_phrase(root)} ({fmt_size(root["size"])}) on {target_description(root_disk)}.', CRIMSON)
            if not confirm(f'Format {root["path"]} as btrfs?', default=False):
                continue
            return {'mode': 'prepared', 'root_partition': root['path'], 'esp_partition': esp['path'],
                    'confirm_format_root': True, 'encrypt': False, 'luks': '',
                    'confirmed_root': [root['partuuid'], root_disk['diskseq'], root_disk['serial']]}

def collect():
    say('OniNix installer · the machine spirit awaits')
    if not Path('/sys/firmware/efi').exists():
        raise SystemExit('OniNix needs a UEFI boot. Switch the firmware to UEFI and start again.')
    if not read_inventory(with_esp=False)['disks']:
        raise SystemExit('No disk was found.')
    state = read_inventory(with_esp=False)['live_state']
    if state == 'boot_unresolved':
        raise SystemExit('I could not tell which disk this installer is running from, and it runs from that medium. '
                         'Erasing or rewriting the medium would kill the running installer, so I refuse to continue. '
                         'Boot the stick with Copy to RAM or write the ISO to the stick again.')
    if state == 'ram_unresolved':
        say('This session runs from RAM and I could not tell where it booted from. Every removable or USB-attached '
            'disk and every disk with an ISO signature is hidden, and the disk you pick will be erased even if the '
            'ISO file lives on it.', CRIMSON)
    wait_for_network()
    wired_profiles = static_wired_profiles()
    if wired_profiles and not confirm('Keep the active static Ethernet settings on the installed system?'):
        wired_profiles = []
    target = None
    while target is None:
        inventory = read_inventory()
        mode = choose('How should OniNix get its disk space?',
                      ['Erase a whole disk', 'Use prepared partitions (keep Windows or another system)'])
        target = pick_whole_disk(inventory) if mode == 'Erase a whole disk' else pick_prepared(inventory)
    fresh = read_inventory(with_esp=False)
    if fresh['live_uncertain']:
        disk = (find_disk(fresh, target['device']) if target['mode'] == 'whole'
                else find_partition(fresh, target['root_partition'])[0])
        say('I could not tell where I booted from. The chosen disk will be erased even if the ISO file lives on it.', CRIMSON)
        if disk is None or len(disk['serial']) < 4:
            raise SystemExit('This disk has no usable serial number to confirm. Nothing was changed.')
        target['confirm_serial_tail'] = ask(f'Type the last 4 characters of the serial number of {disk["path"]} '
                                            f'({disk["model"]}) to confirm').strip()
    fullname = ask('Your name', placeholder='Alex Morgan')
    reserved_users = {entry.pw_name for entry in pwd.getpwall() if entry.pw_name != 'nixos'}
    default_user = re.sub(r'[^a-z0-9_-]', '', fullname.lower().split(' ')[0])[:32]
    if not LOGIN.fullmatch(default_user) or default_user in reserved_users:
        default_user = 'user'
    while True:
        user = ask('Login name', value=default_user)
        if user in reserved_users:
            say('This login name is reserved by the system. Choose another.', CRIMSON)
        elif not LOGIN.fullmatch(user):
            say('Use lowercase letters, digits, - or _. Start with a lowercase letter or _. Use up to 32 characters.', CRIMSON)
        else:
            break
    password = ask_password('Password for ' + user)
    hostname = ask('Computer name', value='oninix')
    while not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', hostname):
        say('Use up to 63 letters, digits or hyphens. Start and end with a letter or digit.', CRIMSON)
        hostname = ask('Computer name', value='oninix')
    zones = '\n'.join(sorted(known_timezones()))
    timezone = gum('filter', '--header', 'Time zone', '--placeholder', 'Type a city',
                   stdin=zones).stdout.strip() or 'UTC'
    layout = choose('Keyboard layouts (switch with Caps Lock)', LAYOUTS)
    gpu, laptop, virt = detect_gpu(), detect_laptop(), detect_virt()
    gpu = choose(f'Graphics: detected {gpu}', GPUS, selected=[gpu])
    picked = choose('What should OniNix bring? X toggles, Enter confirms.',
                    [text for _, text in FEATURES], selected=[FEATURES[1][1]], many=True)
    features = [key for key, text in FEATURES if text in picked]
    return {**target, 'fullname': fullname, 'user': user,
            'password': password, 'hostname': hostname, 'timezone': timezone, 'layout': layout,
            'gpu': gpu, 'laptop': laptop, 'virt': virt, 'features': features, 'wired_profiles': wired_profiles}

def progress(text):
    print(f'progress: {text}', flush=True)

BLKGETSIZE64 = 0x80081272
BLKSSZGET = 0x1268
BLKROGET = 0x125E
BLKGETDISKSEQ = 0x80081280
BLKRRPART = 0x125F

class DeviceGone(PlanError):
    pass

class DestructiveStageFailed(Exception):
    pass

def sys_read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        raise PlanError(f'Kernel data {path} is missing, so the device cannot be verified. Nothing was changed.')

def fd_path(fd):
    return f'/proc/self/fd/{fd}'

def fd_devt(fd):
    info = os.fstat(fd)
    if not stat.S_ISBLK(info.st_mode):
        raise PlanError('The opened path is not a block device.')
    return os.major(info.st_rdev), os.minor(info.st_rdev)

def block_sysfs(fd):
    major, minor = fd_devt(fd)
    return Path('/sys/dev/block') / f'{major}:{minor}'

def devt_path(fd):
    major, minor = fd_devt(fd)
    path = Path(f'/dev/block/{major}:{minor}')
    if not path.exists():
        raise PlanError(f'{path} is missing, so the device cannot be addressed safely.')
    return str(path)

def ioctl_value(fd, request, fmt):
    buffer = bytearray(struct.calcsize(fmt))
    fcntl.ioctl(fd, request, buffer, True)
    return struct.unpack(fmt, buffer)[0]

class Anchor:
    def __init__(self, fd, label, seq, size, sector=512):
        self.fd, self.label, self.seq, self.size, self.sector = fd, label, seq, size, sector

    def check(self):
        try:
            seq = ioctl_value(self.fd, BLKGETDISKSEQ, '=Q')
            size = ioctl_value(self.fd, BLKGETSIZE64, '=Q')
            ioctl_value(self.fd, BLKSSZGET, '=i')
            read_only = ioctl_value(self.fd, BLKROGET, '=i')
        except OSError as error:
            if error.errno in (errno.ENODEV, errno.ENXIO, errno.EIO, errno.ENOENT):
                raise DeviceGone(f'{self.label} no longer answers ({error.strerror}); the device is gone.')
            raise PlanError(f'{self.label} could not be queried ({error.strerror}).')
        if seq != self.seq or size != self.size or read_only:
            raise DeviceGone(f'{self.label} no longer matches the reviewed device (sequence, size or read-only state).')

def open_anchor(path, label, seq=None, size=None):
    try:
        fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
    except OSError as error:
        raise PlanError(f'Could not open {label} {path}: {error.strerror}. Nothing was changed.')
    try:
        if seq is None:
            seq = ioctl_value(fd, BLKGETDISKSEQ, '=Q')
        if size is None:
            size = ioctl_value(fd, BLKGETSIZE64, '=Q')
    except OSError as error:
        os.close(fd)
        raise PlanError(f'Could not query {label} {path}: {error.strerror}.')
    try:
        sector = ioctl_value(fd, BLKSSZGET, '=i')
    except OSError:
        sector = 512
    anchor = Anchor(fd, label, seq, size, sector)
    try:
        anchor.check()
    except PlanError:
        os.close(fd)
        raise
    return anchor

def assert_no_signatures(anchor, label):
    result = subprocess.run(['wipefs', '--noheadings', '--output', 'TYPE', fd_path(anchor.fd)],
                            capture_output=True, text=True, pass_fds=(anchor.fd,))
    if result.returncode != 0:
        raise PlanError(f'{label} could not be probed for signatures, so it will not be formatted.')
    found = sorted({line.strip() for line in result.stdout.splitlines() if line.strip()})
    if found:
        raise PlanError(f'{label} carries the signature(s) {", ".join(found)} that this run did not write, '
                        'so it will not be formatted.')

PARTITION_EDITORS = {'gparted', 'gpartedbin', 'gparted-pkexec', 'oninix-gparted', 'cfdisk', 'parted', 'gdisk', 'sgdisk',
                     'fdisk', 'sfdisk', 'gnome-disks', 'gnome-disk-utility', 'partitionmanager', 'cgdisk'}

def normalized_name(name):
    name = name.strip().lstrip('.')
    return name.removesuffix('-wrapped')

def process_names(entry):
    names = set()
    try:
        names.add((entry / 'comm').read_text().strip())
    except OSError:
        pass
    try:
        names.add(os.path.basename(os.readlink(entry / 'exe')))
    except OSError:
        pass
    try:
        argv = (entry / 'cmdline').read_bytes().split(b'\0')
        if argv and argv[0]:
            names.add(os.path.basename(argv[0].decode(errors='replace')))
        if len(argv) > 1 and argv[1]:
            names.add(os.path.basename(argv[1].decode(errors='replace')))
    except OSError:
        pass
    return {name for name in names if name}

def running_partition_editors(proc=Path('/proc')):
    found = set()
    for entry in proc.iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        for name in process_names(entry):
            if normalized_name(name) in PARTITION_EDITORS:
                found.add(normalized_name(name))
    return sorted(found)

AUTOMOUNT_UNIT = 'udisks2.service'

def unit_property(name, prop):
    result = subprocess.run(['systemctl', 'show', '-p', prop, '--value', name], capture_output=True, text=True,
                            timeout=30, stdin=subprocess.DEVNULL)
    return result.stdout.strip()

class AutomountInhibit:
    CONTROL = Path('/run/systemd/system.control')

    def __init__(self):
        self.held = False
        self.link = None

    def systemctl(self, *args):
        subprocess.run(['systemctl', *args], capture_output=True, timeout=30, stdin=subprocess.DEVNULL)

    def __enter__(self):
        try:
            self.CONTROL.mkdir(parents=True, exist_ok=True)
            link = self.CONTROL / AUTOMOUNT_UNIT
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to('/dev/null')
            self.link = link
            self.held = True
            self.systemctl('daemon-reload')
            self.systemctl('stop', AUTOMOUNT_UNIT)
            load, active = unit_property(AUTOMOUNT_UNIT, 'LoadState'), unit_property(AUTOMOUNT_UNIT, 'ActiveState')
        except (OSError, subprocess.TimeoutExpired):
            self.release()
            raise PlanError('Could not stop and mask the desktop automounter (udisks2), so nothing was written.')
        if load not in ('masked', 'not-found') or active not in ('inactive', 'failed', ''):
            self.release()
            raise PlanError(f'The desktop automounter (udisks2) is not blocked (load state {load}, active state '
                            f'{active}), so nothing was written.')
        return self

    def release(self):
        if not self.held:
            return
        self.held = False
        try:
            if self.link is not None:
                self.link.unlink(missing_ok=True)
            self.systemctl('daemon-reload')
        except (OSError, subprocess.TimeoutExpired):
            pass

    def __exit__(self, *args):
        self.release()
        return False

def checked_run(sess, args, anchors, **kwargs):
    for anchor in sess.anchors:
        anchor.check()
    run(args, pass_fds=tuple(anchor.fd for anchor in anchors), **kwargs)
    for anchor in sess.anchors:
        anchor.check()

def blkid_probe(fd):
    result = subprocess.run(['blkid', '--probe', '--output', 'export', fd_path(fd)],
                            capture_output=True, text=True, pass_fds=(fd,))
    if result.returncode not in (0, 2):
        raise PlanError('Probing the device with blkid failed.')
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

def lsblk_identity(fd):
    result = subprocess.run(['lsblk', '--nodeps', '--noheadings', '--json', '--output', 'SERIAL,WWN', fd_path(fd)],
                            capture_output=True, text=True, pass_fds=(fd,))
    try:
        device = json.loads(result.stdout)['blockdevices'][0]
    except (ValueError, KeyError, IndexError):
        raise PlanError('Reading the device identity failed.')
    return (device.get('serial') or '').strip(), (device.get('wwn') or '').strip()

def devt_users(base):
    devt = sys_read(base / 'dev')
    mounted = any(line.split()[2] == devt for line in Path('/proc/self/mountinfo').read_text().splitlines()
                  if len(line.split()) > 2)
    swapping = False
    for line in Path('/proc/swaps').read_text().splitlines()[1:]:
        path = line.split()[0]
        try:
            info = os.stat(path)
        except OSError:
            continue
        if stat.S_ISBLK(info.st_mode) and f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}' == devt:
            swapping = True
    return mounted, swapping

def verify_disk_handle(fd, target):
    base = block_sysfs(fd)
    if (base / 'partition').exists():
        raise PlanError('The opened device is a partition, not the reviewed disk.')
    try:
        seq, sectors, ro = int(sys_read(base / 'diskseq')), int(sys_read(base / 'size')), int(sys_read(base / 'ro'))
    except ValueError:
        raise PlanError('Kernel data for the disk is unreadable.')
    if seq != target['diskseq'] or sectors * 512 != target['size'] or ro:
        raise PlanError('The opened device is not the reviewed disk (sequence, size or read-only state differ).')
    if lsblk_identity(fd) != (target['serial'], target['wwn']):
        raise PlanError('The opened device is not the reviewed disk (serial or WWN differ).')
    return base

def partition_children(base):
    real = Path(os.path.realpath(base))
    return real, sorted(entry for entry in os.listdir(real) if (real / entry / 'partition').exists())

def kernel_extents(real, kids):
    result = []
    for kid in kids:
        result.append({'name': kid, 'start': int(sys_read(real / kid / 'start')),
                       'size': int(sys_read(real / kid / 'size')), 'dev': sys_read(real / kid / 'dev'),
                       'number': int(sys_read(real / kid / 'partition'))})
    return result

def verify_partition_handle(fd, disk_seq, expect):
    base = block_sysfs(fd)
    if not (base / 'partition').exists():
        raise PlanError('The opened device is not a partition.')
    parent = Path(os.path.realpath(base)).parent
    try:
        seq, start, sectors, ro = (int(sys_read(parent / 'diskseq')), int(sys_read(base / 'start')),
                                   int(sys_read(base / 'size')), int(sys_read(base / 'ro')))
    except ValueError:
        raise PlanError('Kernel data for the partition is unreadable.')
    if seq != disk_seq:
        raise PlanError('The partition does not belong to the reviewed disk.')
    if start != expect['start'] or sectors * 512 != expect['size'] or ro:
        raise PlanError('The partition geometry differs from the reviewed one.')
    probe = blkid_probe(fd)
    if probe.get('PART_ENTRY_UUID', '').lower() != expect['partuuid'] or \
            probe.get('PART_ENTRY_TYPE', '').lower() != expect['parttype']:
        raise PlanError('The partition identity (PARTUUID or type) differs from the reviewed one.')
    if not (base / 'holders').is_dir() or list((base / 'holders').iterdir()):
        raise PlanError('The partition has holders or its holders cannot be read.')
    mounted, swapping = devt_users(base)
    if mounted or swapping:
        raise PlanError('The partition is mounted or used as swap.')
    return base, probe

def check_filesystem(fd, uuid_value, fstype):
    probe = blkid_probe(fd)
    if probe.get('UUID', '').lower() != uuid_value.lower() or probe.get('TYPE') != fstype:
        raise PlanError(f'The device does not carry the {fstype} filesystem {uuid_value} that was just created.')

def device_names():
    try:
        return sorted(entry.name for entry in Path('/sys/class/block').iterdir()
                      if not entry.name.startswith(('loop', 'ram', 'zram', 'sr')))
    except OSError:
        return []

def uuid_owners(value):
    owners = []
    for name in device_names():
        try:
            devt = (Path('/sys/class/block') / name / 'dev').read_text().strip()
        except OSError:
            continue
        probe = subprocess.run(['blkid', '--probe', '--match-tag', 'UUID', '--output', 'value', f'/dev/block/{devt}'],
                               capture_output=True, text=True)
        if probe.stdout.strip().lower() == value.lower():
            owners.append(devt)
    return owners

def verify_uuid_binding(value, devt):
    owners = uuid_owners(value)
    if owners != [f'{devt[0]}:{devt[1]}']:
        raise PlanError(f'Filesystem UUID {value} is carried by {owners or "no device"}, not only by the verified '
                        f'device {devt[0]}:{devt[1]}.')
    link = Path('/dev/disk/by-uuid') / value
    for _ in range(50):
        try:
            info = os.stat(link)
            if (os.major(info.st_rdev), os.minor(info.st_rdev)) == tuple(devt):
                return
        except OSError:
            pass
        time.sleep(0.1)
    raise PlanError(f'{link} does not resolve to the verified device {devt[0]}:{devt[1]}.')

def unescape_mount(value):
    return re.sub(r'\\([0-7]{3})', lambda match: chr(int(match.group(1), 8)), value)

def mount_source_devt(path):
    source = None
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        left, _, right = line.partition(' - ')
        fields = left.split()
        if len(fields) > 4 and unescape_mount(fields[4]) == str(path):
            source = right.split()[1] if len(right.split()) > 1 else None
    if not source or not source.startswith('/dev/'):
        return None
    try:
        info = os.stat(source)
    except OSError:
        return None
    return (os.major(info.st_rdev), os.minor(info.st_rdev)) if stat.S_ISBLK(info.st_mode) else None

def verify_mount(path, devt):
    if mount_source_devt(path) != tuple(devt):
        raise PlanError(f'{path} is not mounted from the verified device {devt[0]}:{devt[1]}.')

def new_uuid():
    return str(uuid.uuid4())

def new_volume_id():
    return f'{secrets.randbits(32):08X}'

def esp_uuid_of(volume_id):
    return f'{volume_id[:4]}-{volume_id[4:]}'

ESP_SIZE_512 = 2 * 1024 * 1024
ESP_START_512 = 2048

def gpt_script(disk_guid, esp_guid, root_guid):
    return (f'label: gpt\nlabel-id: {disk_guid}\nunit: sectors\n\n'
            f'start=1MiB, size=1GiB, type={ESP_TYPE}, uuid={esp_guid}, name="oninix-esp"\n'
            f'type={LINUX_TYPE}, uuid={root_guid}, name="oninix-root"\n')

def check_new_table(table, children, disk_guid, esp_guid, root_guid, sector=None):
    if not table or table['label'] != 'gpt' or table['id'] != disk_guid.lower():
        return ['the table read back is not the GPT that was written']
    extents = {entry['uuid']: entry for entry in table['extents']}
    problems = []
    if set(extents) != {esp_guid.lower(), root_guid.lower()} or len(table['extents']) != 2:
        return ['the table read back does not hold exactly the two partitions that were written']
    esp, root = extents[esp_guid.lower()], extents[root_guid.lower()]
    if (esp['start'], esp['size'], esp['type']) != (ESP_START_512, ESP_SIZE_512, ESP_TYPE):
        problems.append('the ESP entry differs from what was written')
    if root['type'] != LINUX_TYPE or root['start'] != esp['start'] + esp['size'] or root['size'] <= 0 \
            or root['start'] + root['size'] - 1 > table['last']:
        problems.append('the root entry differs from what was written')
    elif root['size'] * 512 < MIN_ROOT - ESP_SIZE_512 * 512 or table['last'] - (root['start'] + root['size'] - 1) > 4096:
        problems.append('the root entry does not extend to the end of the disk')
    if sector is not None and table.get('sector') != sector:
        problems.append('the logical sector size of the table differs from the device')
    if sorted((entry['start'], entry['size']) for entry in table['extents']) != \
            sorted((kid['start'], kid['size']) for kid in children):
        problems.append("the kernel's partitions differ from the table that was written")
    return problems

def read_table_fd(fd):
    result = subprocess.run(['sfdisk', '--json', fd_path(fd)], capture_output=True, text=True, pass_fds=(fd,))
    if result.returncode != 0:
        return None
    try:
        table = json.loads(result.stdout)['partitiontable']
        unit = int(table.get('sectorsize', 512)) // 512
        return {'label': table.get('label', ''), 'id': table.get('id', '').lower(),
                'sector': int(table.get('sectorsize', 512)),
                'first': int(table['firstlba']) * unit, 'last': int(table['lastlba']) * unit + unit - 1,
                'extents': [{'start': int(entry['start']) * unit, 'size': int(entry['size']) * unit,
                             'uuid': entry.get('uuid', '').lower(), 'type': entry.get('type', '').lower()}
                            for entry in table.get('partitions', [])]}
    except (ValueError, KeyError):
        return None

def wait_for_node(sysfs_child):
    node = Path('/dev/block') / sys_read(sysfs_child / 'dev')
    for _ in range(50):
        if node.exists():
            return str(node)
        time.sleep(0.1)
    raise PlanError(f'{node} did not appear after partitioning.')

class Session:
    def __init__(self, target, encrypt):
        self.target = target
        self.encrypt = encrypt
        self.mapping = ''
        self.root_uuid = self.esp_uuid = self.luks_uuid = ''
        self.root_partuuid = self.esp_partuuid = self.loader = ''
        self.root_devt = self.esp_devt = None
        self.root_dev = self.esp_dev = ''
        self.esp_mount = '/boot'
        self.esp_number = 0
        self.esp_disk_node = ''
        self.anchors = []
        self.inhibit = None
        self.mapping_verified = False
        self.mounts = {}
        self.destructive = False
        self.stage = ''

    def track(self, anchor):
        self.anchors.append(anchor)
        return anchor

    def identity(self):
        return {'version': 1, 'root_uuid': self.root_uuid, 'root_partuuid': self.root_partuuid,
                'luks_uuid': self.luks_uuid, 'esp_uuid': self.esp_uuid, 'esp_partuuid': self.esp_partuuid,
                'esp_mount': self.esp_mount, 'loader': self.loader}

def write_whole_disk(plan, sess, guard, consume=lambda: None):
    target = plan['target']
    disk = sess.track(open_anchor(plan['devices']['disk'], 'the target disk', target['diskseq'], target['size']))
    verify_disk_handle(disk.fd, target)
    guard(None)
    try:
        claim = os.open(plan['devices']['disk'], os.O_RDWR | os.O_EXCL | os.O_CLOEXEC)
    except OSError as error:
        raise PlanError(f'The target disk is busy and cannot be claimed ({error.strerror}). Nothing was changed.')
    disk_guid, esp_guid, root_guid = new_uuid(), new_uuid(), new_uuid()
    try:
        if fd_devt(claim) != fd_devt(disk.fd):
            raise PlanError('The claimed device is not the reviewed disk.')
        disk.check()
        consume()
        sess.destructive, sess.stage = True, 'writing the partition table'
        run(['sfdisk', '--no-reread', '--no-tell-kernel', '--wipe', 'always', '--wipe-partitions', 'always',
             fd_path(claim)], input=gpt_script(disk_guid, esp_guid, root_guid), text=True, pass_fds=(claim,))
        disk.check()
        try:
            fcntl.ioctl(claim, BLKRRPART)
        except OSError as error:
            raise PlanError(f'The kernel refused the new partition table ({error.strerror}).')
    finally:
        os.close(claim)
    run(['udevadm', 'settle'])
    disk.check()
    verify_disk_handle(disk.fd, target)
    sess.stage = 'checking the new partition table'
    real, kids = partition_children(block_sysfs(disk.fd))
    children = kernel_extents(real, kids)
    table = read_table_fd(disk.fd)
    problems = check_new_table(table, children, disk_guid, esp_guid, root_guid, disk.sector)
    if problems:
        raise PlanError('The new partition table was not accepted as written: ' + '; '.join(problems))
    result = {}
    for role, guid, kind in (('esp', esp_guid, ESP_TYPE), ('root', root_guid, LINUX_TYPE)):
        entry = next(item for item in table['extents'] if item['uuid'] == guid.lower())
        child = next(kid for kid in children if kid['start'] == entry['start'])
        expect = {'start': entry['start'], 'size': entry['size'] * 512, 'partuuid': guid.lower(), 'parttype': kind}
        anchor = sess.track(open_anchor(wait_for_node(real / child['name']), f'the new {role} partition',
                                        target['diskseq'], expect['size']))
        verify_partition_handle(anchor.fd, target['diskseq'], expect)
        result[role] = (anchor, expect, child['number'])
    return disk, result

def verify_dm_mapping(sess, root_anchor, mapping_fd):
    base = block_sysfs(mapping_fd)
    expected = 'CRYPT-LUKS2-' + sess.luks_uuid.replace('-', '') + '-' + sess.mapping
    kernel_name = Path(os.path.realpath(block_sysfs(root_anchor.fd))).name
    slaves = sorted(entry.name for entry in (base / 'slaves').iterdir())
    if sys_read(base / 'dm' / 'uuid') != expected or sys_read(base / 'dm' / 'name') != sess.mapping \
            or slaves != [kernel_name]:
        raise PlanError('The opened LUKS mapping is not the one created for the verified partition.')

def format_whole_disk(plan, answers, sess, disk, parts):
    target = plan['target']
    esp, esp_expect, esp_number = parts['esp']
    root, root_expect, root_number = parts['root']
    esp_volume = new_volume_id()
    sess.esp_uuid = esp_uuid_of(esp_volume)
    sess.esp_partuuid, sess.root_partuuid = esp_expect['partuuid'], root_expect['partuuid']
    sess.esp_number = esp_number
    sess.esp_disk_node = devt_path(disk.fd)
    sess.stage = 'formatting the new partitions'
    verify_partition_handle(esp.fd, target['diskseq'], esp_expect)
    assert_no_signatures(esp, 'The new EFI partition')
    checked_run(sess, ['mkfs.vfat', '-F', '32', '-i', esp_volume, '-n', 'ONINIX', fd_path(esp.fd)], [esp])
    check_filesystem(esp.fd, sess.esp_uuid, 'vfat')
    verify_partition_handle(root.fd, target['diskseq'], root_expect)
    sess.root_uuid = new_uuid()
    holder, holder_anchor = root, root
    assert_no_signatures(root, 'The new root partition')
    if plan['encrypt']:
        sess.luks_uuid = new_uuid()
        sess.mapping = 'oninix-' + secrets.token_hex(4)
        checked_run(sess, ['cryptsetup', 'luksFormat', '--batch-mode', '--type', 'luks2', '--uuid', sess.luks_uuid,
                           '--key-file', '-', fd_path(root.fd)], [root], input=answers['luks'], text=True)
        checked_run(sess, ['cryptsetup', 'open', '--type', 'luks2', '--key-file', '-', fd_path(root.fd), sess.mapping],
                    [root], input=answers['luks'], text=True)
        holder = sess.track(open_anchor(f'/dev/mapper/{sess.mapping}', 'the LUKS mapping'))
        verify_dm_mapping(sess, root, holder.fd)
        sess.mapping_verified = True
        holder_anchor = holder
        assert_no_signatures(holder, 'The new LUKS volume')
    checked_run(sess, ['mkfs.btrfs', '-L', 'oninix', '-U', sess.root_uuid, fd_path(holder.fd)],
                [holder_anchor] + ([root] if plan['encrypt'] else []))
    run(['udevadm', 'settle'])
    check_filesystem(holder.fd, sess.root_uuid, 'btrfs')
    sess.esp_devt, sess.root_devt = fd_devt(esp.fd), fd_devt(holder.fd)
    verify_uuid_binding(sess.esp_uuid, sess.esp_devt)
    verify_uuid_binding(sess.root_uuid, sess.root_devt)
    if sess.luks_uuid:
        verify_uuid_binding(sess.luks_uuid, fd_devt(root.fd))
    sess.root_dev, sess.esp_dev = devt_path(holder.fd), devt_path(esp.fd)

def prepare_prepared(plan, sess, guard, consume=lambda: None):
    target, esp_target = plan['target'], plan['esp_target']
    root_disk = sess.track(open_anchor(plan['devices']['disk'], 'the root disk', target['diskseq'], target['size']))
    verify_disk_handle(root_disk.fd, target)
    if plan['devices']['esp_disk'] == plan['devices']['disk']:
        esp_disk = root_disk
    else:
        esp_disk = sess.track(open_anchor(plan['devices']['esp_disk'], 'the EFI disk',
                                          esp_target['diskseq'], esp_target['size']))
        verify_disk_handle(esp_disk.fd, esp_target)
    handles = {}
    for role, disk_anchor, disk_target in (('root', root_disk, target), ('esp', esp_disk, esp_target)):
        info = plan[role]
        anchor = sess.track(open_anchor(plan['devices'][role], f'the {role} partition', disk_target['diskseq'], info['size']))
        expect = {'start': info['start'], 'size': info['size'], 'partuuid': info['partuuid'],
                  'parttype': LINUX_TYPE if role == 'root' else ESP_TYPE}
        verify_partition_handle(anchor.fd, disk_target['diskseq'], expect)
        handles[role] = (anchor, expect, info)
    for disk_anchor in {root_disk.fd: root_disk, esp_disk.fd: esp_disk}.values():
        real, kids = partition_children(block_sysfs(disk_anchor.fd))
        chosen = [dict(path=plan[role]['path'], start=plan[role]['start'], size=plan[role]['size'],
                       partuuid=plan[role]['partuuid'])
                  for role in ('root', 'esp') if handles[role][0] is not None and
                  (root_disk if role == 'root' else esp_disk) is disk_anchor]
        pseudo = {'table': read_table_fd(disk_anchor.fd),
                  'partitions': [{'start': kid['start'], 'size': kid['size'] * 512} for kid in kernel_extents(real, kids)]}
        problems = geometry_problems(pseudo, chosen)
        if problems:
            raise PlanError('The partition table on the opened disk is unsafe: ' + '; '.join(problems) + '. Nothing was changed.')
    guard(None)
    root, root_expect, _ = handles['root']
    esp, esp_expect, esp_info = handles['esp']
    sess.esp_uuid, sess.esp_partuuid, sess.root_partuuid = plan['esp']['uuid'], plan['esp']['partuuid'], plan['root']['partuuid']
    sess.esp_number = esp_info['number']
    sess.esp_disk_node = devt_path(esp_disk.fd)
    sess.stage = 'formatting the root partition'
    assert_no_signatures(root, 'The root partition')
    consume()
    sess.destructive = True
    sess.root_uuid = new_uuid()
    checked_run(sess, ['mkfs.btrfs', '-L', 'oninix', '-U', sess.root_uuid, fd_path(root.fd)], [root])
    run(['udevadm', 'settle'])
    check_filesystem(root.fd, sess.root_uuid, 'btrfs')
    if blkid_probe(esp.fd).get('UUID', '').lower() != sess.esp_uuid.lower():
        raise PlanError('The EFI partition UUID changed since the plan was made.')
    verify_partition_handle(esp.fd, esp_target['diskseq'], esp_expect)
    sess.root_devt, sess.esp_devt = fd_devt(root.fd), fd_devt(esp.fd)
    verify_uuid_binding(sess.root_uuid, sess.root_devt)
    verify_uuid_binding(sess.esp_uuid, sess.esp_devt)
    sess.root_dev, sess.esp_dev = devt_path(root.fd), devt_path(esp.fd)

def mount_facts(path):
    found = None
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        left, _, right = line.partition(' - ')
        fields = left.split()
        if len(fields) > 4 and unescape_mount(fields[4]) == str(path):
            source = right.split()[1] if len(right.split()) > 1 else ''
            devt = None
            if source.startswith('/dev/'):
                try:
                    info = os.stat(source)
                    devt = (os.major(info.st_rdev), os.minor(info.st_rdev)) if stat.S_ISBLK(info.st_mode) else None
                except OSError:
                    devt = None
            found = {'id': fields[0], 'root': unescape_mount(fields[3]), 'devt': devt}
    return found

def remember_mounts(sess):
    for path in (sess.target, sess.target / 'nix', sess.target / 'home', sess.target / sess.esp_mount.lstrip('/')):
        sess.mounts[str(path)] = mount_facts(path)

def mount_layout(sess, target, esp_mountpoint, esp_options):
    options = ','.join(MOUNT_OPTIONS)
    sess.stage = 'mounting the new filesystems'
    run(['mount', sess.root_dev, str(target)])
    verify_mount(target, sess.root_devt)
    for name in SUBVOLUMES:
        run(['btrfs', 'subvolume', 'create', str(target / name)])
    run(['umount', str(target)])
    run(['mount', '-o', f'subvol=@,{options}', sess.root_dev, str(target)])
    verify_mount(target, sess.root_devt)
    for name, mountpoint in (('@home', 'home'), ('@nix', 'nix')):
        (target / mountpoint).mkdir()
        run(['mount', '-o', f'subvol={name},{options}', sess.root_dev, str(target / mountpoint)])
        verify_mount(target / mountpoint, sess.root_devt)
    esp_path = target / esp_mountpoint.lstrip('/')
    esp_path.mkdir(parents=True, exist_ok=True)
    run(['mount', '-o', esp_options, sess.esp_dev, str(esp_path)])
    verify_mount(esp_path, sess.esp_devt)
    remember_mounts(sess)

def filesystems_module(root_uuid, esp_uuid, esp_mount, luks_uuid=None):
    for value in (root_uuid, esp_uuid, luks_uuid or '0000-0000'):
        if not re.fullmatch(r'[0-9A-Fa-f-]{8,40}', value):
            raise PlanError(f'Unexpected filesystem UUID {value!r}.')
    options = ' '.join(json.dumps(option) for option in MOUNT_OPTIONS)
    lines = ['{']
    if luks_uuid:
        lines.append(f'  boot.initrd.luks.devices."cryptroot" = {{ device = "/dev/disk/by-uuid/{luks_uuid}"; '
                     'allowDiscards = true; };')
    for mount, subvolume in (('/', '@'), ('/home', '@home'), ('/nix', '@nix')):
        lines.append(f'  fileSystems."{mount}" = {{ device = "/dev/disk/by-uuid/{root_uuid}"; fsType = "btrfs"; '
                     f'options = [ "subvol={subvolume}" {options} ]; }};')
    esp_options = '"umask=0077"' if esp_mount == '/boot' else '"fmask=0077" "dmask=0077"'
    lines.append(f'  fileSystems."{esp_mount}" = {{ device = "/dev/disk/by-uuid/{esp_uuid}"; fsType = "vfat"; '
                 f'options = [ {esp_options} ]; }};')
    lines.append('  swapDevices = [ ];')
    lines.append('}')
    return '\n'.join(lines) + '\n'

INSTALL_RECORD = 'var/lib/oninix/install.json'

BOOTLOADER_PASS = '''set -e
hash -r
mkdir -p /run/udev
mount -t tmpfs tmpfs /run/udev
cp -a /proc/1/root/run/udev/. /run/udev/ || true
mount --rbind --mkdir / "$mountPoint"
mount --make-rslave "$mountPoint"
/run/current-system/bin/switch-to-configuration boot
umount -R "$mountPoint" && (rmdir "$mountPoint" 2>/dev/null || true)
'''

class BootloaderFailed(Exception):
    def __init__(self, session, reason):
        super().__init__(reason)
        self.session = session

def read_record(target):
    try:
        return json.loads((target / INSTALL_RECORD).read_text())
    except (OSError, ValueError):
        return None

def make_public_dirs(path, root):
    missing = []
    current = Path(path)
    while not current.exists() and current != root:
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        directory.mkdir()
        os.chmod(directory, 0o755)

CONFIG_FILES = ('flake.nix', 'flake.lock', 'disko.nix', 'settings.nix', 'hardware-configuration.nix', 'AGENTS.md', 'CLAUDE.md')

def set_config_modes(etc):
    for directory in (etc.parent, etc):
        os.chmod(directory, 0o755)
    for name in CONFIG_FILES:
        if (etc / name).exists():
            os.chmod(etc / name, 0o644)
            if os.geteuid() == 0:
                os.chown(etc / name, 0, 0)

def write_record(sess):
    path = sess.target / INSTALL_RECORD
    make_public_dirs(path.parent, sess.target)
    os.chmod(path.parent, 0o755)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as handle:
        json.dump(sess.identity(), handle)
    os.chmod(path, 0o600)

APPLIED_RECORD = 'var/lib/oninix/applied.json'
STORE_NAME = re.compile(r'[A-Za-z0-9+._?=-]{1,200}')

def resolve_installed_toplevel(target):
    current = target / 'nix/var/nix/profiles/system'
    for _ in range(8):
        try:
            raw = os.readlink(current)
        except OSError:
            return None
        if raw.startswith('/nix/store/'):
            normalized = Path(os.path.normpath(raw))
            if normalized.parent == Path('/nix/store') and STORE_NAME.fullmatch(normalized.name):
                return str(normalized)
            return None
        current = (target / raw.lstrip('/')) if raw.startswith('/') else (current.parent / raw)
    return None

def flake_tree_digest(etc):
    entries = []
    def walk(folder, prefix):
        for entry in sorted(os.scandir(folder), key=lambda item: item.name):
            name = entry.name
            if not prefix and (name == '.git' or (name == 'result' and entry.is_symlink())):
                continue
            relative = prefix + name
            if entry.is_dir(follow_symlinks=False):
                before = len(entries)
                if not walk(Path(entry.path), relative + '/'):
                    return False
                if len(entries) == before:
                    entries.append((relative + '/', False, b''))
            elif entry.is_file(follow_symlinks=False):
                info = entry.stat(follow_symlinks=False)
                entries.append((relative, bool(info.st_mode & 0o111), Path(entry.path).read_bytes()))
            else:
                return False
        return True
    try:
        if not walk(etc, ''):
            return None
    except OSError:
        return None
    digest = hashlib.sha256()
    for relative, executable, data in sorted(entries):
        file_hash = hashlib.sha256(data).hexdigest()
        digest.update(f'{relative}\0{int(executable)}\0{file_hash}\0'.encode())
    return digest.hexdigest()

def write_applied(target, etc):
    toplevel = resolve_installed_toplevel(target)
    tree = flake_tree_digest(etc)
    if not toplevel or not tree:
        return False
    path = target / APPLIED_RECORD
    make_public_dirs(path.parent, target)
    os.chmod(path.parent, 0o755)
    temp = path.parent / f'.applied.{secrets.token_hex(4)}.tmp'
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, 'w') as handle:
            json.dump({'target': toplevel, 'tree': tree}, handle)
            os.fchmod(handle.fileno(), 0o644)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            temp.unlink()
        except OSError:
            pass
        raise
    dir_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return True

def verify_session_mounts(sess):
    expected = [(sess.target, '/@', sess.root_devt), (sess.target / 'nix', '/@nix', sess.root_devt),
                (sess.target / sess.esp_mount.lstrip('/'), '/', sess.esp_devt)]
    for path, root, devt in expected:
        if devt is None:
            raise PlanError('The verified device numbers of this install are unknown.')
        facts = mount_facts(path)
        if not facts or facts['devt'] != tuple(devt) or facts['root'] != root:
            raise PlanError(f'{path} is not mounted as expected (device {devt[0]}:{devt[1]}, subvolume {root}).')
        remembered = sess.mounts.get(str(path))
        if remembered and remembered['id'] != facts['id']:
            raise PlanError(f'{path} was remounted since the install, so it is not trusted any more.')
    record = read_record(sess.target)
    if record != sess.identity():
        raise PlanError('The install record in the target does not match this install.')

FIRMWARE_ENTRY = re.compile(r'^Boot([0-9A-Fa-f]{4})(\*?)\s+(.*?)\t(.*)$')

def normalize_loader(path):
    match = re.search(r'[\\/]EFI[\\/][^)\s]*', path)
    return match.group(0).replace('/', '\\').lower() if match else ''

def firmware_state():
    result = subprocess.run(['efibootmgr', '--verbose'], capture_output=True, text=True)
    if result.returncode != 0:
        raise PlanError('Could not read the firmware boot entries with efibootmgr.')
    entries, order = [], []
    for line in result.stdout.splitlines():
        if line.startswith('BootOrder:'):
            order = [item.strip().upper() for item in line.split(':', 1)[1].split(',') if item.strip()]
        match = FIRMWARE_ENTRY.match(line)
        if match:
            part = re.search(r'HD\((\d+),GPT,([0-9a-fA-F-]{36})', match.group(4))
            entries.append({'num': match.group(1).upper(), 'active': match.group(2) == '*', 'label': match.group(3),
                            'partuuid': part.group(2).lower() if part else '', 'path': match.group(4),
                            'loader': normalize_loader(match.group(4))})
    return {'entries': entries, 'order': order}

def firmware_entries():
    return firmware_state()['entries']

def firmware_conflicts(entries, loader, partuuid):
    return [entry for entry in entries if loader.lower() in entry['label'].lower() and entry['partuuid'] != partuuid.lower()]

def partuuid_unique(value):
    result = subprocess.run(['lsblk', '--raw', '--noheadings', '--output', 'PARTUUID'], capture_output=True, text=True)
    if result.returncode != 0:
        raise PlanError('Could not list the partition UUIDs.')
    count = sum(1 for line in result.stdout.splitlines() if line.strip().lower() == value.lower())
    if count != 1:
        raise PlanError(f'The EFI partition PARTUUID {value} is carried by {count} partitions, so a firmware entry '
                        'for it would be ambiguous (cloned disk?).')

def bootloader_precheck(sess):
    mount_path = sess.target / sess.esp_mount.lstrip('/')
    verify_mount(mount_path, sess.esp_devt)
    source = subprocess.run(['findmnt', '--noheadings', '--output', 'SOURCE', '--target', str(mount_path)],
                            capture_output=True, text=True).stdout.strip()
    uuid_now = subprocess.run(['blkid', '--probe', '--match-tag', 'UUID', '--output', 'value', source],
                              capture_output=True, text=True).stdout.strip()
    if uuid_now.lower() != sess.esp_uuid.lower():
        raise PlanError('The mounted EFI partition is not the reviewed one.')
    stats = os.statvfs(mount_path)
    if stats.f_bavail * stats.f_frsize < MIN_ESP_FREE:
        raise PlanError('The EFI partition no longer has enough free space.')
    partuuid_unique(sess.esp_partuuid)
    entries = firmware_entries()
    bad = firmware_conflicts(entries, sess.loader, sess.esp_partuuid)
    if bad:
        raise PlanError(f'Firmware entry Boot{bad[0]["num"]} "{bad[0]["label"]}" on another EFI partition matches '
                        f'{sess.loader}. The boot loader was not written.')
    for entry in entries:
        if (entry['label'].lower() == sess.loader.lower()
                and entry['loader'] != f'\\efi\\{sess.loader.lower()}\\grubx64.efi'):
            raise PlanError(f'Firmware entry Boot{entry["num"]} already uses {sess.loader} for another loader. '
                            'The boot loader was not written.')

def check_registration(sess, state):
    ours = [entry for entry in state['entries'] if entry['label'] == sess.loader]
    if len(ours) != 1:
        raise PlanError(f'Expected exactly one firmware entry named {sess.loader}, found {len(ours)}.')
    entry = ours[0]
    wanted = f'\\efi\\{sess.loader.lower()}\\grubx64.efi'
    if entry['partuuid'] != sess.esp_partuuid.lower() or entry['loader'] != wanted or not entry['active']:
        raise PlanError(f'Firmware entry Boot{entry["num"]} {sess.loader} does not point at this install\'s EFI '
                        f'partition and loader, or is inactive. Remove it with `efibootmgr -B -b {entry["num"]}` '
                        'and retry.')
    return entry

def register_firmware(sess):
    state = firmware_state()
    if not [entry for entry in state['entries'] if entry['label'] == sess.loader]:
        loader_file = sess.target / sess.esp_mount.lstrip('/') / 'EFI' / sess.loader / 'grubx64.efi'
        if not loader_file.exists():
            raise PlanError(f'The boot loader file {loader_file} was not written.')
        run(['efibootmgr', '--create', '--disk', sess.esp_disk_node, '--part', str(sess.esp_number),
             '--label', sess.loader, '--loader', f'\\EFI\\{sess.loader}\\grubx64.efi'])
        state = firmware_state()
    entry = check_registration(sess, state)
    if not state['order'] or state['order'][0] != entry['num']:
        order = [entry['num']] + [num for num in state['order'] if num != entry['num']]
        run(['efibootmgr', '--bootorder', ','.join(order)])
        entry = check_registration(sess, firmware_state())
        if firmware_state()['order'][:1] != [entry['num']]:
            raise PlanError('The firmware entry for this install is not first in the boot order.')

def install_bootloader(sess):
    run(['ln', '-sfn', '/proc/mounts', str(sess.target / 'etc/mtab')])
    run(['nixos-enter', '--root', str(sess.target), '-c', BOOTLOADER_PASS],
        env={**os.environ, 'NIXOS_INSTALL_BOOTLOADER': '1', 'mountPoint': str(sess.target)})

def run_bootloader(sess):
    try:
        for anchor in sess.anchors:
            anchor.check()
        verify_session_mounts(sess)
        bootloader_precheck(sess)
        install_bootloader(sess)
        register_firmware(sess)
        for anchor in sess.anchors:
            anchor.check()
    except (PlanError, subprocess.CalledProcessError, OSError) as error:
        raise BootloaderFailed(sess, str(error) if not isinstance(error, subprocess.CalledProcessError)
                               else f'{error.cmd[0]} exited with status {error.returncode}')

def retry_message(sess):
    return (f'The system is installed and the disk is formatted. Only the boot loader step failed. Nothing was '
            f'torn down: the target stays mounted at {sess.target}. For a later repair, unmount the target and run '
            f'`oninix-installer --repair-boot {sess.root_uuid}` (for an encrypted install unlock the volume manually '
            'first and give the UUID of the btrfs inside). No reformatting is needed.')

def install_to(plan, answers, work, sess, guard, consume=lambda: None):
    target = sess.target
    sess.loader = plan['loader']
    if plan['mode'] == 'whole':
        progress(f'Partitioning {plan["target"]["path"]}')
        sess.esp_mount = '/boot'
        disk, parts = write_whole_disk(plan, sess, guard, consume)
        progress('Formatting the new partitions')
        format_whole_disk(plan, answers, sess, disk, parts)
        esp_options = 'umask=0077'
    else:
        progress(f'Formatting {plan["root"]["path"]} as btrfs')
        sess.esp_mount = '/boot/efi'
        prepare_prepared(plan, sess, guard, consume)
        esp_options = 'umask=0077'
    progress('Mounting the new subvolumes and the EFI partition')
    mount_layout(sess, target, sess.esp_mount, esp_options)
    sess.stage = 'installing the system'
    etc = target / 'etc/nixos'
    make_public_dirs(etc, target)
    progress('Writing the machine configuration')
    run(['nixos-generate-config', '--no-filesystems', '--root', str(target)])
    hardware = etc / 'hardware-configuration.nix'
    hardware.write_text(strip_swap(hardware.read_text()))
    (etc / 'configuration.nix').unlink(missing_ok=True)
    shutil.copy(TEMPLATE / 'flake.nix', etc / 'flake.nix')
    (etc / 'disko.nix').write_text(filesystems_module(sess.root_uuid, sess.esp_uuid, sess.esp_mount, sess.luks_uuid))
    (etc / 'settings.nix').write_text(settings(answers, plan))
    write_record(sess)
    save_wired_profiles(answers['wired_profiles'], target)
    for name in ('AGENTS.md', 'CLAUDE.md'):
        shutil.copy(TEMPLATE / name, etc / name)
    set_config_modes(etc)
    progress('Locking the flake inputs')
    lock = ['nix', '--extra-experimental-features', 'nix-command flakes', 'flake', 'lock', str(etc)]
    if SOURCE:
        lock += ['--override-input', 'oninix', 'path:' + SOURCE]
    run(lock)
    set_config_modes(etc)
    progress('Building and installing the system')
    run(['nixos-install', '--root', str(target), '--flake', f'{etc}#oninix',
         '--no-root-passwd', '--no-channel-copy', '--no-bootloader'])
    progress('Setting the user password')
    run(['nixos-enter', '--root', str(target), '--', 'chpasswd'],
        input=f'{answers["user"]}:{answers["password"]}\n', text=True)
    progress('Writing the boot loader and registering it with the firmware')
    sess.stage = 'writing the boot loader'
    run_bootloader(sess)
    try:
        write_applied(target, etc)
    except OSError as error:
        print(f'Warning: could not record applied system marker ({error}); updates will check after one rebuild.',
              file=sys.stderr)

def release_target(sess):
    if subprocess.run(['mountpoint', '-q', str(sess.target)]).returncode == 0:
        run(['umount', '--recursive', str(sess.target)])
    if sess.mapping and sess.mapping_verified and Path(f'/dev/mapper/{sess.mapping}').exists():
        run(['cryptsetup', 'close', sess.mapping])
    sess.target.rmdir()

def make_target():
    return Path(tempfile.mkdtemp(dir='/run', prefix='oninix-target-'))

def work_directory():
    return tempfile.TemporaryDirectory(dir='/run', prefix='oninix-install-')

class PreflightExit(SystemExit):
    pass

def before_install(plan, answers, retry_network):
    if not plan['root_confirmed']:
        raise SystemExit('Formatting was not confirmed. Nothing was changed.')
    wait_for_network(retry_network)
    try:
        fresh = build_plan(answers, read_inventory())
        if fresh['digest'] != plan['digest']:
            changes = plan_changes(plan, read_inventory())
            raise PlanError('The plan changed since it was reviewed, so nothing was touched'
                            + (': ' + '; '.join(changes) if changes else '.'))
    except PlanError as error:
        raise SystemExit(str(error))
    editors = running_partition_editors()
    if editors:
        raise SystemExit('A partition editor is still running (' + ', '.join(editors) + '). Close it first. '
                         'Nothing was changed.')

def execute(plan, answers, retry_network=True):
    try:
        before_install(plan, answers, retry_network)
    except (SystemExit, OSError, subprocess.CalledProcessError) as error:
        raise PreflightExit(str(error)) from error
    def guard(skip):
        try:
            inventory = read_inventory()
            verify_identity(plan, inventory, skip or ())
            if build_plan(answers, inventory)['digest'] != plan['digest']:
                raise PlanError('The plan no longer holds on the current disks, so nothing was written.')
        except PlanError as error:
            raise PreflightExit(str(error)) from error
    sess = Session(make_target(), plan['encrypt'])
    keep = False
    try:
        sess.inhibit = AutomountInhibit()
        sess.inhibit.__enter__()
        atexit.register(sess.inhibit.__exit__, None, None, None)
        with work_directory() as work:
            install_to(plan, answers, Path(work), sess, guard, lambda: delete_secrets(answers))
    except BootloaderFailed:
        keep = True
        raise
    except (KeyboardInterrupt, OSError, subprocess.CalledProcessError, PlanError) as error:
        if sess.destructive and not isinstance(error, KeyboardInterrupt):
            raise DestructiveStageFailed(f'The disk was already changed: {error} (stopped while {sess.stage}). '
                                         f'{state_description(sess)}')
        if not sess.destructive and not isinstance(error, KeyboardInterrupt):
            raise PreflightExit(str(error)) from error
        print('Installation stopped after disk changes may have started.', file=sys.stderr)
        raise
    finally:
        if not keep:
            close_session(sess)
            previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                release_target(sess)
            except (OSError, subprocess.CalledProcessError):
                raise SystemExit(f'Could not clean up {sess.target}. Reboot the live system before retrying.')
            finally:
                signal.signal(signal.SIGINT, previous)

def close_session(sess):
    for anchor in sess.anchors:
        try:
            os.close(anchor.fd)
        except OSError:
            pass
    sess.anchors = []
    if sess.inhibit is not None:
        sess.inhibit.__exit__(None, None, None)

def state_description(sess):
    if sess.esp_mount == '/boot/efi':
        return ('Installation is incomplete. Check the selected root partition before retrying. '
                'Prepared mode requires a new, empty root partition. Keep the existing EFI partition.')
    return ('The selected storage was partly rewritten and is not a working install; run the installer again on '
            'the same disk, or repair the partitions in GParted.')

def retry_bootloader(session):
    run_bootloader(session)
    close_session(session)
    release_target(session)

ESP_LINE = re.compile(r'fileSystems\."(/boot(?:/efi)?)" = \{ device = "/dev/disk/by-uuid/([0-9A-Fa-f-]+)"')

def probe_node(node):
    result = subprocess.run(['blkid', '--probe', '--output', 'export', node], capture_output=True, text=True)
    return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

def check_ancestry(record, root_probe, mapping_uuid, slave_probe, esp_probe):
    problems = []
    if root_probe.get('TYPE') != 'btrfs' or root_probe.get('UUID', '').lower() != record['root_uuid'].lower():
        problems.append('the root device is not the recorded btrfs filesystem')
    if record['luks_uuid']:
        if not mapping_uuid.lower().startswith('crypt-luks2-' + record['luks_uuid'].replace('-', '').lower()):
            problems.append('the root is not on the recorded LUKS mapping')
        if (slave_probe.get('TYPE') != 'crypto_LUKS' or slave_probe.get('UUID', '').lower() != record['luks_uuid'].lower()
                or slave_probe.get('PART_ENTRY_UUID', '').lower() != record['root_partuuid'].lower()):
            problems.append('the LUKS partition under the root is not the recorded one')
    elif root_probe.get('PART_ENTRY_UUID', '').lower() != record['root_partuuid'].lower():
        problems.append('the root partition is not the recorded one (PARTUUID differs)')
    if (esp_probe.get('PART_ENTRY_TYPE', '').lower() != ESP_TYPE or esp_probe.get('TYPE') != 'vfat'
            or esp_probe.get('UUID', '').lower() != record['esp_uuid'].lower()
            or esp_probe.get('PART_ENTRY_UUID', '').lower() != record['esp_partuuid'].lower()):
        problems.append('the EFI partition is not the recorded one (type, filesystem UUID or PARTUUID differ)')
    return problems

RECORD_KEYS = ('version', 'root_uuid', 'root_partuuid', 'luks_uuid', 'esp_uuid', 'esp_partuuid', 'esp_mount', 'loader')

def repair_boot(root_uuid):
    if not re.fullmatch(r'[0-9A-Fa-f-]{36}', root_uuid or ''):
        raise PlanError('--repair-boot needs the filesystem UUID of the installed root (btrfs).')
    owners = uuid_owners(root_uuid)
    if len(owners) != 1:
        raise PlanError(f'Exactly one device must carry UUID {root_uuid}; found {len(owners)}.')
    major, minor = (int(part) for part in owners[0].split(':'))
    node = f'/dev/block/{owners[0]}'
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        fields = line.split(' - ')[-1].split()
        if len(fields) > 1 and fields[1].startswith('/dev/'):
            try:
                if os.stat(fields[1]).st_rdev == os.makedev(major, minor):
                    raise PlanError('That root is already mounted. Unmount a retained target first.')
            except OSError:
                pass
    sess = Session(make_target(), False)
    sess.root_uuid, sess.root_dev, sess.root_devt = root_uuid.lower(), node, (major, minor)
    try:
        root_anchor = sess.track(open_anchor(node, 'the root device'))
        try:
            run(['mount', '-o', 'ro,rescue=nologreplay,subvol=@', node, str(sess.target)])
        except subprocess.CalledProcessError:
            raise PlanError('This btrfs filesystem has no @ subvolume or could not be mounted read-only without '
                            'replaying its log, so it is not accepted as an OniNix root. It was not written to.')
        record = read_record(sess.target)
        run(['umount', str(sess.target)])
        if (not isinstance(record, dict) or record.get('version') != 1
                or any(not isinstance(record.get(key), str) for key in RECORD_KEYS if key != 'version')
                or record['root_uuid'].lower() != root_uuid.lower()
                or not re.fullmatch(r'OniNix-[0-9a-f]{8}', record['loader'])):
            raise PlanError('This root carries no OniNix install record that matches, so it will not be written to.')
        sess.root_partuuid, sess.luks_uuid = record['root_partuuid'], record['luks_uuid']
        sess.esp_uuid, sess.esp_partuuid = record['esp_uuid'], record['esp_partuuid']
        sess.esp_mount, sess.loader = record['esp_mount'], record['loader']
        if sess.esp_mount not in ('/boot', '/boot/efi'):
            raise PlanError('The install record names an unexpected EFI mount point.')
        mapping_uuid, slave_probe, slave_anchor = '', {}, None
        if record['luks_uuid']:
            base = Path('/sys/dev/block') / owners[0]
            mapping_uuid = sys_read(base / 'dm' / 'uuid')
            slaves = sorted(entry.name for entry in (base / 'slaves').iterdir())
            if len(slaves) != 1:
                raise PlanError('The LUKS mapping does not sit on exactly one device.')
            slave_anchor = sess.track(open_anchor('/dev/block/' + sys_read(Path('/sys/class/block') / slaves[0] / 'dev'),
                                                  'the LUKS partition'))
            slave_probe = blkid_probe(slave_anchor.fd)
        esp_owners = uuid_owners(sess.esp_uuid)
        if len(esp_owners) != 1:
            raise PlanError(f'Exactly one device must carry the EFI UUID {sess.esp_uuid}; found {len(esp_owners)}.')
        esp_node = f'/dev/block/{esp_owners[0]}'
        esp_anchor = sess.track(open_anchor(esp_node, 'the EFI partition'))
        problems = check_ancestry(record, blkid_probe(root_anchor.fd), mapping_uuid, slave_probe,
                                  blkid_probe(esp_anchor.fd))
        if problems:
            raise PlanError('The devices do not match the install record: ' + '; '.join(problems) + '. Nothing was written.')
        partuuid_unique(sess.esp_partuuid)
        sess.esp_devt = tuple(int(part) for part in esp_owners[0].split(':'))
        sess.esp_dev = esp_node
        base = Path(os.path.realpath(Path('/sys/dev/block') / esp_owners[0]))
        sess.esp_number = int(sys_read(base / 'partition'))
        sess.esp_disk_node = '/dev/' + base.parent.name
        run(['mount', '-o', 'subvol=@,' + ','.join(MOUNT_OPTIONS), node, str(sess.target)])
        (sess.target / 'nix').mkdir(exist_ok=True)
        run(['mount', '-o', 'subvol=@nix,' + ','.join(MOUNT_OPTIONS), node, str(sess.target / 'nix')])
        esp_path = sess.target / sess.esp_mount.lstrip('/')
        esp_path.mkdir(parents=True, exist_ok=True)
        run(['mount', '-o', 'umask=0077', esp_node, str(esp_path)])
        remember_mounts(sess)
        progress('Writing the boot loader')
        run_bootloader(sess)
    except BootloaderFailed as error:
        raise PlanError(f'The boot loader step failed again: {error}. The target stays mounted at {sess.target}.')
    except BaseException:
        close_session(sess)
        release_target(sess)
        raise
    close_session(sess)
    release_target(sess)

def print_plan(plan):
    say('Plan', BRASS)
    print(f'  Disk        {plan["description"]}')
    if plan['esp']:
        print(f'  EFI disk    {plan["esp"]["disk"]}')
    for action in plan['actions']:
        print(f'  - {action["text"]}')
        for lost in action.get('destroys', []):
            print(f'      lost: {lost}')
    for entry in plan['untouched']:
        print(f'  - {entry["text"]}')
    if plan.get('other_disks_untouched'):
        print('  - untouched: every other disk (' + ', '.join(plan['other_disks_untouched']) + ')')
    for note in plan['notes']:
        print(f'  * {note}')
    for warning in plan['warnings']:
        say(warning, CRIMSON)
    print(f'  Plan ID     {plan["digest"]}')

def confined(path):
    try:
        relative = Path(path).relative_to(SECRET_ROOT)
    except ValueError:
        raise PlanError(f'Secret file {path} must be an absolute path under {SECRET_ROOT}.')
    parts = ('', *relative.parts)
    if not Path(path).is_absolute() or len(parts) < 2 or any(part in ('..', '.', '') for part in parts[1:]):
        raise PlanError(f'Secret file {path} must be an absolute path under {SECRET_ROOT} without "..".')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_DIRECTORY
    directory = os.open(SECRET_ROOT, flags)
    try:
        for part in parts[1:-1]:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
    except OSError as error:
        os.close(directory)
        raise PlanError(f'Could not open secret file {path}: {error.strerror}.')
    return directory, parts[-1]

def read_secret(path):
    directory, name = confined(path)
    try:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=directory)
        except OSError as error:
            raise PlanError(f'Could not open secret file {path}: {error.strerror}.')
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o777 != 0o600 or info.st_uid != os.geteuid()
                    or info.st_size > 1024):
                raise PlanError(f'Secret file {path} must be a regular file of at most 1 KiB, mode 0600, '
                                'owned by the installer user.')
            data = os.read(fd, 2048).decode(errors='strict')
        except UnicodeDecodeError:
            raise PlanError(f'Secret file {path} is not valid UTF-8.')
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    value = data.removesuffix('\n')
    validate_secret(value, f'The secret in {path}')
    return value

def delete_secret(path):
    try:
        directory, name = confined(path)
    except PlanError as error:
        return str(error)
    try:
        os.unlink(name, dir_fd=directory)
        return ''
    except OSError as error:
        return f'Could not delete secret file {path}: {error.strerror}.'
    finally:
        os.close(directory)

def load_secrets(answers):
    if not isinstance(answers.get('password_file'), str):
        raise PlanError('The answers need "password_file".')
    if answers['encrypt'] and not isinstance(answers.get('luks_file'), str):
        raise PlanError('The answers need "luks_file" when "encrypt" is true.')
    files = [answers['password_file']] + ([answers['luks_file']] if answers['encrypt'] else [])
    password = read_secret(answers['password_file'])
    luks = read_secret(answers['luks_file']) if answers['encrypt'] else ''
    answers['password'], answers['luks'] = password, luks
    answers['_secret_files'] = files

def delete_secrets(answers):
    for path in answers.pop('_secret_files', []):
        failure = delete_secret(path)
        if failure:
            print(f'progress: warning: {failure} Remove it yourself.', flush=True)

def load_answers(path, secrets_wanted=True):
    try:
        answers = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        raise PlanError(f'Could not read the answers file {path}: {error}.')
    if not isinstance(answers, dict):
        raise PlanError('The answers file must hold a JSON object.')
    for key in ('password', 'luks'):
        if key in answers:
            raise PlanError(f'Do not put "{key}" in the answers file. Name a file in "{key}_file" instead.')
    unknown = sorted(set(answers) - ANSWER_KEYS)
    if unknown:
        raise PlanError('Unknown answer keys: ' + ', '.join(unknown))
    answers.setdefault('virt', '')
    answers.setdefault('encrypt', False)
    answers['wired_profiles'] = []
    validate_answers(answers)
    if answers.get('keep_static_ethernet'):
        answers['wired_profiles'] = static_wired_profiles()
    if secrets_wanted:
        load_secrets(answers)
    return answers

def emit_json(value, code=0):
    print(json.dumps(value, indent=2, ensure_ascii=False), flush=True)
    if code:
        raise SystemExit(code)

def backend_plan(path):
    try:
        answers = load_answers(path, secrets_wanted=False)
        plan = build_plan(answers, read_inventory())
    except PlanError as error:
        emit_json({'error': str(error)}, 2)
    emit_json(plan)

def backend_apply(path, digest, supplied=None):
    try:
        if not re.fullmatch(r'[0-9a-f]{64}', digest or ''):
            raise PlanError('--plan-digest must be the 64-hex Plan ID printed by --plan.')
        answers = supplied if supplied is not None else load_answers(path, secrets_wanted=False)
        inventory = read_inventory()
        if not inventory['uefi']:
            raise PlanError('OniNix needs a UEFI boot.')
        plan = build_plan(answers, inventory)
        if plan['digest'] != digest:
            raise PlanError('The plan no longer matches the reviewed Plan ID, so nothing was touched. '
                            'Run --plan again and review it.')
        if not plan['root_confirmed']:
            raise PlanError('Formatting was not confirmed (confirm_format_root). Nothing was changed.')
        try:
            wait_for_network(False)
        except SystemExit as error:
            raise PlanError(str(error.code))
        if supplied is None:
            load_secrets(answers)
    except PlanError as error:
        if supplied is not None:
            print('oninix: ' + json.dumps({'error': str(error), 'preflight': True}), flush=True)
        else:
            print(f'result: error {error}', flush=True)
        raise SystemExit(2)
    progress('Plan accepted: ' + '; '.join(action['text'] for action in plan['actions']))
    try:
        execute(plan, answers, retry_network=False)
    except SystemExit as error:
        if supplied is not None and isinstance(error, PreflightExit):
            print('oninix: ' + json.dumps({'error': str(error), 'preflight': True}), flush=True)
        elif error.code not in (None, 0):
            print(f'result: error {error.code}', flush=True)
        raise
    except BootloaderFailed as error:
        print(f'result: error boot loader: {error}. {retry_message(error.session)}', flush=True)
        raise SystemExit(1)
    except DestructiveStageFailed as error:
        print(f'result: error {error}', flush=True)
        raise SystemExit(1)
    except PlanError as error:
        print(f'result: error {error}', flush=True)
        raise SystemExit(1)
    except subprocess.CalledProcessError as error:
        print(f'result: error {error.cmd[0]} exited with status {error.returncode}', flush=True)
        raise SystemExit(1)
    except Exception as error:
        print(f'result: error internal {type(error).__name__}: {error}', flush=True)
        raise SystemExit(1)
    print('result: ok', flush=True)

def gui_inventory(inv):
    if not inv['uefi']:
        raise PlanError('Restart the live image in UEFI mode.')
    if inv.get('live_state') == 'boot_unresolved':
        raise PlanError('Cannot identify the boot disk. Restart using Copy to RAM.')
    try:
        wired = bool(static_wired_profiles())
    except (OSError, ValueError, subprocess.CalledProcessError):
        wired = False
    def exclusions(whole):
        return [f"{d['path']} ({d['model']}): " + ', '.join(problems)
                for d in inv['disks'] if not d['live']
                and (problems := disk_problems(d, whole=whole, inventory=inv))]
    def candidate(disk, part=None):
        target = part or disk
        return {'path': target['path'], 'disk': disk['path'], 'serial': disk['serial'],
                'label': choice_label(disk, part) if part else target_description(disk)}
    return {
        'whole': [candidate(d) for d in inv['disks'] if eligible_disk(d, inv)],
        'roots': [candidate(d, p) for d, p in root_candidates(inv)],
        'efi': [candidate(d, p) for d, p in esp_candidates(inv)],
        'excluded': exclusions(True), 'prepared_excluded': exclusions(False), 'uncertain': inv['live_uncertain'],
        'gpu': inv['gpu'], 'gpus': GPUS, 'laptop': inv['laptop'], 'layouts': LAYOUTS,
        'zones': sorted(known_timezones() | {'UTC'}), 'features': FEATURES,
        'wired': wired,
    }

def gui_answers(payload, applying):
    allowed = ANSWER_KEYS - {'password_file', 'luks_file', 'virt'}
    if not isinstance(payload, dict) or set(payload) - allowed:
        raise PlanError('Invalid installer form.')
    answers = dict(payload, virt=detect_virt(), wired_profiles=[])
    validate_answers(answers)
    if answers.get('keep_static_ethernet'):
        answers['wired_profiles'] = static_wired_profiles()
    if applying and answers.get('mode') == 'prepared' and not answers.get('confirm_format_root'):
        raise PlanError('Confirm formatting the root partition.')
    return answers

def gui_request(action, request):
    if action == 'inventory':
        return gui_inventory(full_inventory())
    applying = action == 'apply'
    answers = gui_answers(request['answers'], applying)
    if not applying:
        inventory = read_inventory()
        if not inventory['uefi']:
            raise PlanError('OniNix needs a UEFI boot.')
        plan = build_plan(answers, inventory)
        lines = []
        for step in plan['actions']:
            lines.append(step['text'])
            lines.extend('    ' + item for item in step.get('destroys', []))
        lines.extend(item['text'] for item in plan['untouched'])
        lines.extend(plan['warnings'] + plan['notes'])
        return {'digest': plan['digest'], 'description': plan['description'], 'lines': lines}
    digest = request['digest']
    if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise PlanError('Review the plan again.')
    for field in (['password', 'luks'] if answers['encrypt'] else ['password']):
        value = request.get(field)
        validate_secret(value, 'Password' if field == 'password' else 'Disk passphrase')
        answers[field] = value
    backend_apply(None, digest, supplied=answers)
    return {'installed': True}

def gui_main(action):
    try:
        request = json.loads(sys.stdin.buffer.read(65537))
        if not isinstance(request, dict):
            raise PlanError('Invalid installer request.')
        result = gui_request(action, request)
    except (ValueError, KeyError, TypeError, UnicodeError):
        result = {'error': 'Invalid installer request. Check the fields and try again.'}
    except (PlanError, OSError, subprocess.CalledProcessError) as error:
        result = {'error': str(error), 'preflight': True}
    print('oninix: ' + json.dumps(result), flush=True)

USAGE = ('Usage: oninix-installer [--inventory | --plan ANSWERS.json | '
         '--apply ANSWERS.json --plan-digest PLAN_ID | --repair-boot ROOT_UUID]')

def main():
    args = sys.argv[1:]
    if args == ['--inventory']:
        emit_json(full_inventory())
        return
    if len(args) == 2 and args[0] == '--plan':
        backend_plan(args[1])
        return
    if os.geteuid() != 0:
        raise SystemExit('Run the packaged oninix-installer to install OniNix.')
    apply = len(args) == 4 and args[0] == '--apply' and args[2] == '--plan-digest'
    repair = len(args) == 2 and args[0] == '--repair-boot'
    gui = len(args) == 2 and args[0] == '--gui' and args[1] in ('inventory', 'plan', 'apply')
    if args and not apply and not repair and not gui:
        raise SystemExit(USAGE)
    with open('/run/oninix-installer.lock', 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if gui:
                print('oninix: ' + json.dumps({'error': 'An OniNix installer is already running.', 'preflight': True}), flush=True)
                return
            raise SystemExit('An OniNix installer is already running.')
        if gui:
            gui_main(args[1])
        elif apply:
            backend_apply(args[1], args[3])
        elif repair:
            repair_boot(args[1])
            print('result: ok', flush=True)
        else:
            interactive_install()

def interactive_install():
    answers = collect()
    try:
        validate_answers(answers)
        plan = build_plan(answers, read_inventory())
    except PlanError as error:
        raise SystemExit(str(error))
    say('Summary', BRASS)
    print_plan(plan)
    print(f"  User        {answers['user']} ({answers['fullname']})")
    print(f"  Computer    {answers['hostname']} · {answers['timezone']} · {answers['layout']}")
    print(f"  Graphics    {answers['gpu']}{' · laptop' if answers['laptop'] else ''}")
    print(f"  Sets        {', '.join(answers['features']) or 'base desktop only'}")
    if answers['wired_profiles']:
        print('  Network     Keep static Ethernet on ' + ', '.join(device for _, device, _ in answers['wired_profiles']))
    short = plan['digest'][:12]
    question = (f'Erase the disk and install OniNix? (plan {short})' if plan['mode'] == 'whole'
                else f'Format {plan["root"]["path"]} and add a boot loader to {plan["esp"]["path"]}? (plan {short})')
    if not confirm(question, default=False):
        say('Nothing was changed.', BRASS)
        return
    try:
        execute(plan, answers)
    except BootloaderFailed as failure:
        session = failure.session
        say(f'The boot loader step failed: {failure}', CRIMSON)
        say(retry_message(session), BRASS)
        while True:
            if not confirm('Retry the boot loader now?'):
                close_session(session)
                raise SystemExit('Left as is. Unmount ' + str(session.target) + ' and run oninix-installer '
                                 '--repair-boot ' + session.root_uuid + ' later.')
            try:
                retry_bootloader(session)
                break
            except BootloaderFailed as again:
                say(f'It failed again: {again}', CRIMSON)
    say('OniNix is installed. The machine spirit sleeps until you reboot.')
    try:
        reboot = confirm('Reboot now?')
    except KeyboardInterrupt:
        raise SystemExit('Reboot cancelled. OniNix is installed.')
    if reboot:
        run(['systemctl', 'reboot'])

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Installation cancelled.', file=sys.stderr)
        raise SystemExit(130)
    except subprocess.CalledProcessError as error:
        raise SystemExit(f'Installation could not continue: {error.cmd[0]} exited with status {error.returncode}.')
    except (PlanError, DestructiveStageFailed) as error:
        raise SystemExit(str(error))
    except (OSError, EOFError) as error:
        raise SystemExit(f'Installation could not continue: {error}.')
