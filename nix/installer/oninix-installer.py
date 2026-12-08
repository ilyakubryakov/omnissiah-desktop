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
import subprocess
import sys
import tempfile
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
    for uuid, _, contents in profiles:
        target = directory / f'{uuid}.nmconnection'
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
NIXOS_ESP_DIR = 'EFI/NixOS-boot-efi'
SECRET_ROOT = Path('/run')
FIX_IN_GPARTED = 'Clear it in GParted first (delete its partitions), then rescan.'
ANSWER_KEYS = {
    'mode', 'device', 'encrypt', 'root_partition', 'esp_partition', 'confirm_format_root', 'fullname', 'user',
    'hostname', 'timezone', 'layout', 'gpu', 'laptop', 'features', 'virt', 'keep_static_ethernet',
    'password_file', 'luks_file',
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
        return []

def read_signatures(path):
    result = subprocess.run(['wipefs', '--noheadings', '--output', 'TYPE', path],
                            capture_output=True, text=True)
    if result.returncode != 0:
        return ['unreadable']
    return sorted({line.strip() for line in result.stdout.splitlines() if line.strip()})

def device_in_use(dev):
    return any(dev.get('mountpoints') or []) or any(
        child.get('type', 'part') != 'part' or device_in_use(child)
        for child in dev.get('children', [])
    )

def stable_path(disk, part=None):
    base = f'/dev/disk/by-diskseq/{disk["diskseq"]}'
    return base if part is None else f'{base}-part{part["number"]}'

def inventory_from_lsblk(data, sequence=lambda path: None, holders=lambda path: [],
                         signatures=lambda path: [], live_sources=()):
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
                'fstype': child.get('fstype') or '', 'label': child.get('label') or '',
                'uuid': child.get('uuid') or '', 'partuuid': (child.get('partuuid') or '').lower(),
                'parttype': (child.get('parttype') or '').lower(),
                'partlabel': child.get('partlabel') or '', 'mounted': device_in_use(child),
                'holders': holders(child['path']), 'signatures': signatures(child['path']),
            })
        entries = [dev, *dev.get('children', [])]
        live = (any(entry.get('fstype') == 'iso9660' or (entry.get('label') or '').startswith('oninix-')
                    for entry in entries) or dev['path'] in live_sources)
        result.append({
            'path': dev['path'], 'model': (dev.get('model') or '').strip() or 'disk',
            'serial': (dev.get('serial') or '').strip(), 'wwn': (dev.get('wwn') or '').strip(),
            'size': int(dev['size']), 'diskseq': sequence(dev['path']), 'ro': bool(dev.get('ro')),
            'pttype': dev.get('pttype') or '', 'fstype': dev.get('fstype') or '',
            'mounted': device_in_use(dev), 'holders': holders(dev['path']), 'live': live,
            'partitions': partitions,
        })
    return result

def live_medium_sources(data):
    result = subprocess.run(['findmnt', '--noheadings', '--output', 'SOURCE', '/iso'], capture_output=True, text=True)
    source = result.stdout.strip()
    if not source:
        return []
    parent = subprocess.run(['lsblk', '--noheadings', '--nodeps', '--output', 'PKNAME', source],
                            capture_output=True, text=True).stdout.strip()
    return [f'/dev/{parent}'] if parent else [source]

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
            return {'free': stats.f_bavail * stats.f_frsize,
                    'nixos_dir': NIXOS_ESP_DIR.split('/')[1].lower() in names}
        finally:
            subprocess.run(['umount', mount], capture_output=True)
    except OSError as error:
        return {'error': str(error)}
    finally:
        try:
            os.rmdir(mount)
        except OSError:
            pass

def read_inventory(with_esp=True):
    data = json.loads(subprocess.check_output(['lsblk', '-J', '-b', '-o', LSBLK_COLUMNS], text=True))
    disks = inventory_from_lsblk(data, disk_sequence, read_holders, read_signatures, live_medium_sources(data))
    if with_esp:
        for disk in disks:
            for part in disk['partitions']:
                if is_esp(part) and part['fstype'] == 'vfat' and not part['mounted'] and disk['diskseq'] is not None:
                    part['esp'] = esp_info(stable_path(disk, part))
    return {'uefi': Path('/sys/firmware/efi').exists(), 'disks': disks}

def full_inventory():
    inventory = read_inventory()
    inventory.update(gpu=detect_gpu(), laptop=detect_laptop(), virt=detect_virt())
    return inventory

def fmt_size(size):
    return f'{size / 1e9:.0f} GB' if size >= 1e9 else f'{size / 1e6:.0f} MB'

def disk_signature_problems(disk):
    found = set()
    for entry in [disk, *disk['partitions']]:
        names = {entry.get('fstype', '')} | set(entry.get('signatures', []))
        found |= {name for name in names if name in SHARED_SIGNATURES or name.endswith('_raid_member')}
    problems = []
    if found:
        problems.append('it carries shared storage signatures (' + ', '.join(sorted(found)) + ')')
    kinds = sorted({UNSAFE_TYPES[part['parttype']] for part in disk['partitions'] if part['parttype'] in UNSAFE_TYPES})
    problems += [f'it holds {kind}' for kind in kinds]
    if disk['holders'] or any(part['holders'] for part in disk['partitions']):
        problems.append('other devices are stacked on it (LVM, RAID, LUKS or similar)')
    return problems

def disk_problems(disk, whole=False):
    problems = []
    if disk['diskseq'] is None:
        problems.append('the kernel gave it no disk sequence number, so it cannot be pinned')
    if disk['ro']:
        problems.append('it is read-only')
    if disk['live']:
        problems.append('it is the live installation medium')
    if whole and disk['mounted']:
        problems.append('it or one of its partitions is mounted, in use as swap or opened')
    if whole and disk['size'] < MIN_ROOT:
        problems.append('it is smaller than 32 GB')
    problems += disk_signature_problems(disk)
    return problems

def eligible_disk(disk):
    return not disk_problems(disk, whole=True)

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
        if not eligible_disk(disk):
            continue
        signatures = ', '.join(sorted({entry['fstype'] for entry in [disk, *disk['partitions']]
                                       if entry['fstype']})) or disk['pttype']
        details = f'{disk["model"]}  [contains {signatures}]' if signatures else disk['model']
        result[f'{disk["path"]}  {disk["size"] / 1e9:.0f} GB  {details}'] = disk['path']
    return result

def refused_disks(inventory, whole=True):
    return [refusal_text(disk, problems) for disk in inventory['disks']
            if not disk['live'] and (problems := disk_problems(disk, whole=whole))]

def is_esp(part):
    return part['parttype'] == ESP_TYPE

def root_problems(part):
    problems = []
    if part['parttype'] != LINUX_TYPE:
        problems.append('its partition type is not Linux filesystem')
    if part['fstype'] or part.get('signatures'):
        problems.append('it already holds ' + content_phrase(part))
    if part['mounted'] or part['holders']:
        problems.append('it is mounted or in use')
    if part['size'] < MIN_ROOT:
        problems.append(f'it is {fmt_size(part["size"])} and the root needs at least 32 GB')
    return problems

def prepared_disk_ok(disk):
    return disk['pttype'] == 'gpt' and not disk_problems(disk)

def root_candidates(inventory):
    return [(disk, part) for disk in inventory['disks'] if prepared_disk_ok(disk)
            for part in disk['partitions'] if not root_problems(part)]

def esp_candidates(inventory):
    return [(disk, part) for disk in inventory['disks'] if prepared_disk_ok(disk)
            for part in disk['partitions']
            if is_esp(part) and part['fstype'] == 'vfat' and not part['mounted'] and part['size'] >= MIN_ESP]

def choice_label(disk, part):
    label = f' "{part["label"]}"' if part['label'] else ''
    free = f'  {fmt_size(part["esp"]["free"])} free' if part.get('esp', {}).get('free') is not None else ''
    return (f'{part["path"]}  {fmt_size(part["size"])}  {part["fstype"] or "no filesystem"}{label}{free}'
            f'  on {disk["model"]}')

def disk_identity(disk):
    return {key: disk[key] for key in ('path', 'model', 'serial', 'wwn', 'size', 'diskseq', 'pttype', 'ro',
                                       'mounted', 'holders', 'live')}

def partition_identity(part):
    return {key: part[key] for key in ('path', 'parent', 'start', 'size', 'fstype', 'uuid', 'partuuid',
                                       'parttype', 'mounted', 'holders', 'signatures')}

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
    problems = disk_problems(disk, whole=True)
    if problems:
        raise PlanError(refusal_text(disk, problems))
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
            'actions': actions, 'untouched': [], 'warnings': [], 'notes': [], 'root_confirmed': True,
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
    for disk in (root_disk, esp_disk):
        if disk['pttype'] != 'gpt':
            raise PlanError(f'{disk["path"]} does not use a basic GPT partition table.')
        problems = disk_problems(disk)
        if problems:
            raise PlanError(refusal_text(disk, problems))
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
    if info['nixos_dir']:
        raise PlanError(f'The EFI partition already has {NIXOS_ESP_DIR}. Remove that directory from the EFI '
                        'partition (for example in Windows with an admin shell, or from a live system) and try again.')
    if info['free'] < MIN_ESP_FREE:
        raise PlanError(f'The EFI partition has only {fmt_size(info["free"])} free and the boot loader needs '
                        f'{MIN_ESP_FREE // 2**20} MiB. Free space on it first. Nothing was changed.')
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
         'text': f'keep {esp["path"]} on {esp_disk["path"]} ({esp_disk["model"]}), mount at /boot/efi, not formatted'},
        {'op': 'boot', 'text': 'keep /boot on the root filesystem and let GRUB find other systems with os-prober'},
    ]
    notes = [
        f'GRUB will be written to {esp["path"]} as {NIXOS_ESP_DIR} ({fmt_size(info["free"])} free there).',
        'OniNix becomes the first firmware boot entry. Windows stays reachable from the GRUB menu '
        'and from the firmware boot menu.',
    ]
    return {'mode': 'prepared',
            'target': {key: root_disk[key] for key in ('path', 'model', 'serial', 'wwn', 'size', 'diskseq')},
            'description': target_description(root_disk), 'encrypt': False,
            'root': {key: root[key] for key in ('path', 'size', 'fstype', 'label', 'partuuid', 'start')},
            'esp': {'path': esp['path'], 'size': esp['size'], 'fstype': esp['fstype'], 'label': esp['label'],
                    'partuuid': esp['partuuid'], 'uuid': esp['uuid'], 'free': info['free'],
                    'disk': target_description(esp_disk)},
            'devices': {'disk': stable_path(root_disk), 'root': stable_path(root_disk, root),
                        'esp': stable_path(esp_disk, esp)},
            'actions': actions, 'untouched': untouched, 'warnings': [], 'notes': notes,
            'other_disks_untouched': sorted(disk['path'] for disk in inventory['disks']
                                            if disk['path'] not in {item['path'] for item in involved}),
            'root_confirmed': answers.get('confirm_format_root') is True,
            'boot': {'efi_mount': '/boot/efi', 'os_prober': True},
            'identity': identity_of(involved)}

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
    plan['digest'] = plan_digest(plan)
    return plan

RELAXED_KEYS = ('fstype', 'uuid', 'mounted', 'holders', 'signatures')

def plan_changes(plan, inventory, relaxed=False):
    changes = []
    recorded = plan['identity']
    ignored = RELAXED_KEYS + (('pttype',) if plan['mode'] == 'whole' else ())
    def differs(old, new):
        return [key for key in old if old[key] != new[key] and not (relaxed and key in ignored)]
    for old in recorded['disks']:
        disk = find_disk(inventory, old['path'])
        if disk is None:
            changes.append(f'{old["path"]} is gone')
            continue
        new = disk_identity(disk)
        changes += [f'{old["path"]}: {key} changed from {old[key]!r} to {new[key]!r}' for key in differs(old, new)]
        if not relaxed:
            known = {part['path'] for part in recorded['partitions']}
            changes += [f'{part["path"]} appeared' for part in disk['partitions'] if part['path'] not in known]
    for old in recorded['partitions']:
        _, part = find_partition(inventory, old['path'])
        if part is None:
            if not relaxed or plan['mode'] != 'whole':
                changes.append(f'{old["path"]} is gone')
            continue
        new = partition_identity(part)
        changes += [f'{old["path"]}: {key} changed from {old[key]!r} to {new[key]!r}' for key in differs(old, new)]
    return changes

def verify_identity(plan, inventory, relaxed=False):
    changes = plan_changes(plan, inventory, relaxed)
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

def disko_config(device, encrypt, password_file=None, name='main'):
    btrfs = '''{
          type = "btrfs";
          extraArgs = [ "-f" ];
          subvolumes = {
            "@" = { mountpoint = "/"; mountOptions = [ "compress=zstd" "noatime" ]; };
            "@home" = { mountpoint = "/home"; mountOptions = [ "compress=zstd" "noatime" ]; };
            "@nix" = { mountpoint = "/nix"; mountOptions = [ "compress=zstd" "noatime" ]; };
          };
        }'''
    password_line = f'        passwordFile = {nix_string(str(password_file))};\n' if password_file else ''
    root = btrfs if not encrypt else '''{
        type = "luks";
        name = "cryptroot";
''' + password_line + '''        settings.allowDiscards = true;
        content = ''' + btrfs + ''';
      }'''
    return '''{
  disko.devices.disk.''' + name + ''' = {
    type = "disk";
    device = ''' + nix_string(device) + ''';
    content = {
      type = "gpt";
      partitions = {
        ESP = {
          size = "1G";
          type = "EF00";
          content = { type = "filesystem"; format = "vfat"; mountpoint = "/boot"; mountOptions = [ "umask=0077" ]; };
        };
        root = {
          size = "100%";
          content = ''' + root + ''';
        };
      };
    };
  };
}
'''

def nix_string(value):
    return json.dumps(value, ensure_ascii=False).replace('${', r'\${')

def filesystems_module(root_uuid, esp_uuid):
    for value in (root_uuid, esp_uuid):
        if not re.fullmatch(r'[0-9A-Fa-f-]{8,40}', value):
            raise PlanError(f'Unexpected filesystem UUID {value!r}.')
    options = ' '.join(json.dumps(option) for option in MOUNT_OPTIONS)
    lines = ['{']
    for mount, subvolume in (('/', '@'), ('/home', '@home'), ('/nix', '@nix')):
        lines.append(f'  fileSystems."{mount}" = {{ device = "/dev/disk/by-uuid/{root_uuid}"; fsType = "btrfs"; '
                     f'options = [ "subvol={subvolume}" {options} ]; }};')
    lines.append(f'  fileSystems."/boot/efi" = {{ device = "/dev/disk/by-uuid/{esp_uuid}"; fsType = "vfat"; '
                 'options = [ "fmask=0077" "dmask=0077" ]; };')
    lines.append('  swapDevices = [ ];')
    lines.append('}')
    return '\n'.join(lines) + '\n'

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
    if plan and plan['mode'] == 'prepared':
        boot = f'''
  boot.loader.efi.efiSysMountPoint = {nix_string(plan['boot']['efi_mount'])};
  boot.loader.efi.canTouchEfiVariables = true;
  boot.loader.grub.efiInstallAsRemovable = false;
  boot.loader.grub.useOSProber = true;
'''
    return f'''{{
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
  }};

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
    print('  1. Back up, keep the BitLocker recovery key, suspend BitLocker, shut Windows down completely')
    print('     (not Fast Startup, not hibernate) and shrink the volume in Windows Disk Management.')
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
            targets = {f'{disk["path"]}  {fmt_size(disk["size"])}  {disk["model"]}': disk['path']
                       for disk in inventory['disks'] if not disk['ro'] and not disk['live']}
            if targets:
                subprocess.run(['cfdisk', targets[choose('Which disk?', list(targets))]])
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

def blkid_uuid(path):
    return subprocess.check_output(['blkid', '--probe', '--match-tag', 'UUID', '--output', 'value', path],
                                   text=True).strip()

def mount_prepared(plan, target, recheck):
    root, esp = plan['devices']['root'], plan['devices']['esp']
    options = ','.join(MOUNT_OPTIONS)
    progress(f'Formatting {plan["root"]["path"]} as btrfs')
    recheck(False)
    run(['wipefs', '--all', root])
    recheck(True)
    run(['mkfs.btrfs', '-f', '-L', 'oninix', root])
    run(['udevadm', 'settle'])
    recheck(True)
    run(['mount', root, str(target)])
    for name in SUBVOLUMES:
        run(['btrfs', 'subvolume', 'create', str(target / name)])
    run(['umount', str(target)])
    progress('Mounting the new subvolumes and the kept EFI partition')
    recheck(True)
    run(['mount', '-o', f'subvol=@,{options}', root, str(target)])
    for name, mountpoint in (('@home', 'home'), ('@nix', 'nix')):
        (target / mountpoint).mkdir()
        run(['mount', '-o', f'subvol={name},{options}', root, str(target / mountpoint)])
    (target / 'boot/efi').mkdir(parents=True)
    run(['mount', '-o', 'umask=0077', esp, str(target / 'boot/efi')])
    return blkid_uuid(root)

def verify_created_layout(plan, name, encrypt):
    inventory = read_inventory(with_esp=False)
    disk = next((item for item in inventory['disks'] if item['diskseq'] == plan['target']['diskseq']), None)
    if disk is None or disk['serial'] != plan['target']['serial'] or disk['size'] != plan['target']['size']:
        raise PlanError('The reviewed disk is no longer the disk that was formatted.')
    labels = {part['partlabel']: part for part in disk['partitions']}
    for role in ('ESP', 'root'):
        label = f'disk-{name}-{role}'
        part = labels.get(label)
        link = Path('/dev/disk/by-partlabel') / label
        if part is None or not link.exists() or str(link.resolve()) != part['path'] or part['parent'] != disk['path']:
            raise PlanError(f'The created partition {label} is not on the reviewed disk.')
    if len(disk['partitions']) != 2:
        raise PlanError('The reviewed disk has an unexpected number of partitions after formatting.')

def prepare_whole(plan, answers, work, target, recheck, name):
    progress(f'Partitioning and formatting {plan["target"]["path"]}')
    disko_file = work / 'disko.nix'
    password_file = None
    if answers['encrypt']:
        password_file = work / 'luks-passphrase'
        with os.fdopen(os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as handle:
            handle.write(answers['luks'])
    disko_file.write_text(disko_config(plan['devices']['disk'], answers['encrypt'], password_file, name))
    try:
        recheck(False)
        run(['disko', '--mode', 'destroy', str(disko_file)], input='yes\n', text=True)
        recheck(True)
        run(['disko', '--mode', 'format', str(disko_file)])
        run(['udevadm', 'settle'])
        verify_created_layout(plan, name, answers['encrypt'])
        progress('Mounting the new partitions')
        run(['disko', '--mode', 'mount', '--root-mountpoint', str(target), str(disko_file)])
    finally:
        if password_file:
            password_file.unlink()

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

def install_bootloader(target):
    run(['ln', '-sfn', '/proc/mounts', str(target / 'etc/mtab')])
    run(['nixos-enter', '--root', str(target), '-c', BOOTLOADER_PASS],
        env={**os.environ, 'NIXOS_INSTALL_BOOTLOADER': '1', 'mountPoint': str(target)})

def install_to(plan, answers, work, target, recheck):
    name = 'oninix' + secrets.token_hex(3)
    if plan['mode'] == 'whole':
        prepare_whole(plan, answers, work, target, recheck, name)
    else:
        root_uuid = mount_prepared(plan, target, recheck)
    etc = target / 'etc/nixos'
    etc.mkdir(parents=True, exist_ok=True)
    progress('Writing the machine configuration')
    run(['nixos-generate-config', '--no-filesystems', '--root', str(target)])
    hardware = etc / 'hardware-configuration.nix'
    hardware.write_text(strip_swap(hardware.read_text()))
    if plan['mode'] == 'whole':
        disko_text = disko_config(plan['target']['path'], answers['encrypt'], None, name)
    else:
        disko_text = filesystems_module(root_uuid, plan['esp']['uuid'])
    (etc / 'configuration.nix').unlink(missing_ok=True)
    shutil.copy(TEMPLATE / 'flake.nix', etc / 'flake.nix')
    (etc / 'disko.nix').write_text(disko_text)
    (etc / 'settings.nix').write_text(settings(answers, plan))
    save_wired_profiles(answers['wired_profiles'], target)
    for name_ in ('flake.nix', 'disko.nix', 'settings.nix'):
        os.chmod(etc / name_, 0o644)
    progress('Locking the flake inputs')
    lock = ['nix', '--extra-experimental-features', 'nix-command flakes', 'flake', 'lock', str(etc)]
    if SOURCE:
        lock += ['--override-input', 'oninix', 'path:' + SOURCE]
    run(lock)
    progress('Building and installing the system')
    run(['nixos-install', '--root', str(target), '--flake', f'{etc}#oninix',
         '--no-root-passwd', '--no-channel-copy', '--no-bootloader'])
    progress('Setting the user password')
    run(['nixos-enter', '--root', str(target), '--', 'chpasswd'],
        input=f'{answers["user"]}:{answers["password"]}\n', text=True)
    if plan['mode'] == 'prepared':
        recheck(True)
        progress('Writing the boot loader to the EFI partition (once) and looking for other systems')
    else:
        progress('Installing the boot loader')
    install_bootloader(target)

def release_target(target, encrypt):
    if subprocess.run(['mountpoint', '-q', str(target)]).returncode == 0:
        run(['umount', '--recursive', str(target)])
    if encrypt and Path('/dev/mapper/cryptroot').exists():
        run(['cryptsetup', 'close', 'cryptroot'])
    target.rmdir()

def execute(plan, answers, retry_network=True):
    if not plan['root_confirmed']:
        raise SystemExit('Formatting the root partition was not confirmed. Nothing was changed.')
    wait_for_network(retry_network)
    try:
        fresh = build_plan(answers, read_inventory())
        if fresh['digest'] != plan['digest']:
            changes = plan_changes(plan, read_inventory())
            raise PlanError('The plan changed since it was reviewed, so nothing was touched'
                            + (': ' + '; '.join(changes) if changes else '.'))
    except PlanError as error:
        raise SystemExit(str(error))
    if plan['encrypt'] and Path('/dev/mapper/cryptroot').exists():
        raise SystemExit('A LUKS volume named cryptroot is already open. Close it or reboot the live system.')
    def recheck(relaxed):
        try:
            verify_identity(plan, read_inventory(with_esp=False), relaxed)
        except PlanError as error:
            raise SystemExit(str(error))
    with tempfile.TemporaryDirectory(dir='/run', prefix='oninix-install-') as work:
        target = Path(tempfile.mkdtemp(dir='/run', prefix='oninix-target-'))
        try:
            install_to(plan, answers, Path(work), target, recheck)
        except (KeyboardInterrupt, OSError, subprocess.CalledProcessError, PlanError):
            print('Installation stopped after disk changes may have started.', file=sys.stderr)
            raise
        finally:
            previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                release_target(target, plan['encrypt'])
            except (OSError, subprocess.CalledProcessError):
                raise SystemExit(f'Could not clean up {target}. Reboot the live system before retrying.')
            finally:
                signal.signal(signal.SIGINT, previous)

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

def open_secret(path):
    try:
        relative = Path(path).relative_to(SECRET_ROOT)
    except ValueError:
        raise PlanError(f'Secret file {path} must be an absolute path under {SECRET_ROOT}.')
    parts = ('', *relative.parts)
    if not Path(path).is_absolute() or len(parts) < 2 or any(part in ('..', '.', '') for part in parts[1:]):
        raise PlanError(f'Secret file {path} must be an absolute path under {SECRET_ROOT} without "..".')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    directory = os.open(SECRET_ROOT, flags | os.O_DIRECTORY)
    try:
        for part in parts[1:-1]:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=directory)
            os.close(directory)
            directory = child
        try:
            fd = os.open(parts[-1], flags | os.O_NONBLOCK, dir_fd=directory)
        except OSError as error:
            raise PlanError(f'Could not open secret file {path}: {error.strerror}.')
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o777 != 0o600 or info.st_uid != os.geteuid()
                    or info.st_size > 1024):
                raise PlanError(f'Secret file {path} must be a regular file of at most 1 KiB, mode 0600, '
                                'owned by the installer user.')
            data = os.read(fd, 2048).decode(errors='strict')
        finally:
            os.close(fd)
        try:
            os.unlink(parts[-1], dir_fd=directory)
        except OSError:
            pass
    except OSError as error:
        raise PlanError(f'Could not open secret file {path}: {error.strerror}.')
    except UnicodeDecodeError:
        raise PlanError(f'Secret file {path} is not valid UTF-8.')
    finally:
        os.close(directory)
    value = data.removesuffix('\n')
    validate_secret(value, f'The secret in {path}')
    return value

def load_secrets(answers):
    if not isinstance(answers.get('password_file'), str):
        raise PlanError('The answers need "password_file".')
    if answers['encrypt'] and not isinstance(answers.get('luks_file'), str):
        raise PlanError('The answers need "luks_file" when "encrypt" is true.')
    answers['password'] = open_secret(answers['password_file'])
    answers['luks'] = open_secret(answers['luks_file']) if answers['encrypt'] else ''
    if answers.get('keep_static_ethernet'):
        answers['wired_profiles'] = static_wired_profiles()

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

def backend_apply(path, digest):
    try:
        if not re.fullmatch(r'[0-9a-f]{64}', digest or ''):
            raise PlanError('--plan-digest must be the 64-hex Plan ID printed by --plan.')
        answers = load_answers(path, secrets_wanted=False)
        inventory = read_inventory()
        if not inventory['uefi']:
            raise PlanError('OniNix needs a UEFI boot.')
        plan = build_plan(answers, inventory)
        if plan['digest'] != digest:
            raise PlanError('The plan no longer matches the reviewed Plan ID, so nothing was touched. '
                            'Run --plan again and review it.')
        load_secrets(answers)
    except PlanError as error:
        print(f'result: error {error}', flush=True)
        raise SystemExit(2)
    progress('Plan accepted: ' + '; '.join(action['text'] for action in plan['actions']))
    try:
        execute(plan, answers, retry_network=False)
    except SystemExit as error:
        if error.code not in (None, 0):
            print(f'result: error {error.code}', flush=True)
        raise
    except PlanError as error:
        print(f'result: error {error}', flush=True)
        raise SystemExit(1)
    except subprocess.CalledProcessError as error:
        print(f'result: error {error.cmd[0]} exited with status {error.returncode}', flush=True)
        raise SystemExit(1)
    print('result: ok', flush=True)

USAGE = ('Usage: oninix-installer [--inventory | --plan ANSWERS.json | '
         '--apply ANSWERS.json --plan-digest PLAN_ID]')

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
    if args and not apply:
        raise SystemExit(USAGE)
    with open('/run/oninix-installer.lock', 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('An OniNix installer is already running.')
        if apply:
            backend_apply(args[1], args[3])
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
                else f'Format {plan["root"]["path"]} and install OniNix? Nothing else is touched. (plan {short})')
    if not confirm(question, default=False):
        say('Nothing was changed.', BRASS)
        return
    execute(plan, answers)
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
    except PlanError as error:
        raise SystemExit(str(error))
    except (OSError, EOFError) as error:
        raise SystemExit(f'Installation could not continue: {error}.')
