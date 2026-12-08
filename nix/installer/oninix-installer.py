import fcntl
import json
import os
import pwd
import re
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

LSBLK_COLUMNS = ('NAME,PATH,SIZE,MODEL,SERIAL,TYPE,RO,MOUNTPOINTS,PTTYPE,FSTYPE,LABEL,UUID,'
                 'PARTUUID,PARTTYPE,PARTLABEL')
ESP_TYPE = 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
MIN_ROOT = 32 * 10**9
MIN_ESP = 50 * 10**6
SUBVOLUMES = ('@', '@home', '@nix')
MOUNT_OPTIONS = ('compress=zstd', 'noatime')
FEATURE_KEYS = [key for key, _ in FEATURES]
GPUS = ['nvidia', 'amd', 'intel', 'none']
SECRET_ROOT = Path('/run')

class PlanError(Exception):
    pass

def disk_sequence(device):
    try:
        return int((Path('/sys/class/block') / Path(device).name / 'diskseq').read_text())
    except (OSError, ValueError):
        return None

def device_in_use(dev):
    return any(dev.get('mountpoints') or []) or any(
        child.get('type', 'part') != 'part' or device_in_use(child)
        for child in dev.get('children', [])
    )

def inventory_from_lsblk(data, sequence=lambda path: None):
    result = []
    for dev in data['blockdevices']:
        if dev.get('type') != 'disk' or dev['path'].startswith('/dev/zram'):
            continue
        partitions = []
        for child in dev.get('children', []):
            if child.get('type', 'part') != 'part':
                continue
            partitions.append({
                'path': child['path'], 'size': int(child['size']),
                'fstype': child.get('fstype') or '', 'label': child.get('label') or '',
                'uuid': child.get('uuid') or '', 'partuuid': (child.get('partuuid') or '').lower(),
                'parttype': (child.get('parttype') or '').lower(),
                'partlabel': child.get('partlabel') or '', 'mounted': device_in_use(child),
            })
        result.append({
            'path': dev['path'], 'model': (dev.get('model') or '').strip() or 'disk',
            'serial': (dev.get('serial') or '').strip(), 'size': int(dev['size']),
            'diskseq': sequence(dev['path']), 'ro': bool(dev.get('ro')),
            'pttype': dev.get('pttype') or '', 'fstype': dev.get('fstype') or '',
            'mounted': device_in_use(dev), 'partitions': partitions,
        })
    return result

def read_inventory():
    data = json.loads(subprocess.check_output(['lsblk', '-J', '-b', '-o', LSBLK_COLUMNS], text=True))
    return {'uefi': Path('/sys/firmware/efi').exists(), 'disks': inventory_from_lsblk(data, disk_sequence)}

def full_inventory():
    inventory = read_inventory()
    inventory.update(gpu=detect_gpu(), laptop=detect_laptop(), virt=detect_virt())
    return inventory

def fmt_size(size):
    return f'{size / 1e9:.0f} GB' if size >= 1e9 else f'{size / 1e6:.0f} MB'

def eligible_disk(disk):
    return not disk['ro'] and not disk['mounted'] and disk['size'] >= MIN_ROOT

def find_disk(inventory, path):
    return next((disk for disk in inventory['disks'] if disk['path'] == path), None)

def find_partition(inventory, path):
    for disk in inventory['disks']:
        for part in disk['partitions']:
            if part['path'] == path:
                return disk, part
    return None, None

def content_phrase(part):
    if not part['fstype']:
        return 'no recognised filesystem'
    label = f' labelled "{part["label"]}"' if part['label'] else ''
    if part['fstype'].lower() == 'bitlocker':
        return f'a BitLocker encrypted volume{label}'
    return f'a filesystem of type {part["fstype"]}{label}'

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

def is_esp(part):
    return part['parttype'] == ESP_TYPE

def root_candidates(inventory):
    return [(disk, part) for disk in inventory['disks']
            if disk['pttype'] == 'gpt' and not disk['ro']
            for part in disk['partitions']
            if not part['mounted'] and part['size'] >= MIN_ROOT and not is_esp(part)]

def esp_candidates(inventory):
    return [(disk, part) for disk in inventory['disks']
            if disk['pttype'] == 'gpt' and not disk['ro']
            for part in disk['partitions']
            if not part['mounted'] and is_esp(part) and part['fstype'] == 'vfat'
            and part['size'] >= MIN_ESP]

def choice_label(disk, part):
    label = f' "{part["label"]}"' if part['label'] else ''
    return (f'{part["path"]}  {fmt_size(part["size"])}  {part["fstype"] or "no filesystem"}{label}'
            f'  on {disk["model"]}')

def disk_identity(disk):
    return {key: disk[key] for key in ('path', 'model', 'serial', 'size', 'diskseq', 'pttype', 'mounted')}

def partition_identity(part):
    return {key: part[key] for key in
            ('path', 'size', 'fstype', 'uuid', 'partuuid', 'parttype', 'mounted')}

def target_description(disk):
    serial = f' serial {disk["serial"]}' if disk['serial'] else ' no serial'
    return f'{disk["path"]}  {disk["model"]}{serial}  {fmt_size(disk["size"])}'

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
    if not eligible_disk(disk):
        raise PlanError('The selected disk is in use, read-only or smaller than 32 GB.')
    expected = answers.get('disk_sequence')
    if expected is not None and expected != disk['diskseq']:
        raise PlanError('The selected disk changed or is in use. Start again and select it anew.')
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
    return {'mode': 'whole', 'target': {key: disk[key] for key in ('path', 'model', 'serial', 'size', 'diskseq')},
            'description': target_description(disk), 'encrypt': encrypt, 'root': None, 'esp': None,
            'actions': actions, 'untouched': [], 'warnings': [], 'root_confirmed': True,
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
            raise PlanError(f'{disk["path"]} does not use a GPT partition table.')
        if disk['ro']:
            raise PlanError(f'{disk["path"]} is read-only.')
    if root['mounted']:
        raise PlanError(f'{root["path"]} is mounted or in use. Unmount it first.')
    if esp['mounted']:
        raise PlanError(f'{esp["path"]} is mounted or in use. Unmount it first.')
    if is_esp(root):
        raise PlanError(f'{root["path"]} is an EFI system partition and cannot be the root.')
    if root['size'] < MIN_ROOT:
        raise PlanError(f'{root["path"]} is {fmt_size(root["size"])}. The root partition needs at least 32 GB.')
    if not is_esp(esp):
        raise PlanError(f'{esp["path"]} is not an EFI system partition.')
    if esp['fstype'] != 'vfat':
        raise PlanError(f'{esp["path"]} holds {esp["fstype"] or "no filesystem"}, not vfat. It will not be reformatted.')
    if esp['size'] < MIN_ESP:
        raise PlanError(f'{esp["path"]} is only {fmt_size(esp["size"])}, too small for the boot loader.')
    expected = answers.get('disk_sequence')
    if expected is not None and expected != root_disk['diskseq']:
        raise PlanError('The selected disk changed or is in use. Start again and select it anew.')
    warnings = []
    if root['fstype']:
        warnings.append(f'{root["path"]} currently holds {content_phrase(root)} and all of it will be destroyed.')
    chosen = {root['path'], esp['path']}
    involved = list({disk['path']: disk for disk in (root_disk, esp_disk)}.values())
    untouched = [untouched_entry(part) for disk in involved for part in disk['partitions']
                 if part['path'] not in chosen]
    actions = [
        {'op': 'format', 'target': root['path'], 'fstype': 'btrfs', 'previous': content_phrase(root),
         'text': f'format {root["path"]} as btrfs (now {content_phrase(root)}, {fmt_size(root["size"])}; its content is lost)'},
        {'op': 'create_subvolumes', 'subvolumes': list(SUBVOLUMES),
         'text': 'create subvolumes @ (/), @home (/home), @nix (/nix) on it'},
        {'op': 'keep', 'target': esp['path'], 'mount': '/boot/efi', 'formatted': False,
         'text': f'keep {esp["path"]}, mount at /boot/efi, not formatted'},
        {'op': 'boot', 'text': 'keep /boot on the root filesystem and let GRUB find other systems with os-prober'},
    ]
    return {'mode': 'prepared',
            'target': {key: root_disk[key] for key in ('path', 'model', 'serial', 'size', 'diskseq')},
            'description': target_description(root_disk), 'encrypt': False,
            'root': {key: root[key] for key in ('path', 'size', 'fstype', 'label')},
            'esp': {key: esp[key] for key in ('path', 'size', 'fstype', 'label')},
            'actions': actions, 'untouched': untouched, 'warnings': warnings,
            'other_disks_untouched': sorted(disk['path'] for disk in inventory['disks']
                                            if disk['path'] not in {item['path'] for item in involved}),
            'root_confirmed': answers.get('confirm_format_root') is True,
            'boot': {'efi_mount': '/boot/efi', 'os_prober': True},
            'identity': identity_of(involved)}

def build_plan(answers, inventory):
    mode = answers.get('mode')
    if mode == 'whole':
        return plan_whole(answers, inventory)
    if mode == 'prepared':
        return plan_prepared(answers, inventory)
    raise PlanError('The install mode must be "whole" or "prepared".')

def plan_changes(plan, inventory):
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
        _, part = find_partition(inventory, old['path'])
        if part is None:
            changes.append(f'{old["path"]} is gone')
            continue
        new = partition_identity(part)
        changes += [f'{old["path"]}: {key} changed from {old[key]!r} to {new[key]!r}'
                    for key in old if old[key] != new[key]]
    return changes

def verify_identity(plan, inventory):
    changes = plan_changes(plan, inventory)
    if changes:
        raise PlanError('The disks changed since the plan was made, so nothing was touched: ' + '; '.join(changes))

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

def disko_config(device, encrypt, password_file=None):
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
  disko.devices.disk.main = {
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

def missing_mount_options(hardware):
    lines = []
    for mount in ('/', '/home', '/nix'):
        block = re.search(r'fileSystems\."' + re.escape(mount) + r'"\s*=\s*\{(.*?)\n\s*\};', hardware, re.DOTALL)
        have = block.group(1) if block else ''
        missing = [option for option in MOUNT_OPTIONS if f'"{option}"' not in have]
        if missing:
            lines.append(f'  fileSystems."{mount}".options = [ {" ".join(json.dumps(option) for option in missing)} ];')
    return '\n'.join(lines)

def with_extra_settings(text, extra):
    if not extra:
        return text
    head, _, tail = text.rstrip('\n').rpartition('}')
    return f'{head}{extra}\n}}\n'

def ask_password(label):
    while True:
        first = ask(label, password=True)
        if len(first) < 4:
            say('Use at least 4 characters.', CRIMSON)
            continue
        if len(first.encode()) > 511:
            say('Use a password of at most 511 UTF-8 bytes.', CRIMSON)
            continue
        if first == ask('Repeat ' + label.lower(), password=True):
            return first
        say('The passwords do not match.', CRIMSON)

def pick_whole_disk(inventory):
    targets = disk_choices(inventory)
    label = choose('Install OniNix on which disk? Everything on it will be erased.', list(targets))
    device = targets[label]
    disk = find_disk(inventory, device)
    encrypt = confirm('Encrypt the disk (LUKS)?', default=False)
    luks = ask_password('Disk encryption passphrase') if encrypt else ''
    return {'mode': 'whole', 'device': device, 'disk_sequence': disk['diskseq'],
            'encrypt': encrypt, 'luks': luks}

def show_prepared_help():
    say('Prepare the partitions first. Never resize Windows from Linux: shrink it in Windows itself.', BRASS)
    print('  1. Shrink the Windows volume in Windows (Disk Management), turn off Fast Startup,')
    print('     suspend BitLocker and keep the recovery key.')
    print('  2. Create an empty partition of 32 GB or more in the freed space with GParted or')
    print('     `sudo cfdisk /dev/DISK`. Leave the existing EFI partition alone.')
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
                       for disk in inventory['disks'] if not disk['ro']}
            if targets:
                subprocess.run(['cfdisk', targets[choose('Which disk?', list(targets))]])
            inventory = read_inventory()
        elif action == 'Rescan the disks':
            inventory = read_inventory()
        else:
            if not roots:
                say('No unused partition of 32 GB or more on a GPT disk was found. Prepare one first.', CRIMSON)
                continue
            if not esps:
                say('No unmounted vfat EFI system partition was found. Windows creates one; do not delete it.', CRIMSON)
                continue
            root_labels = {choice_label(disk, part): (disk, part) for disk, part in roots}
            root_disk, root = root_labels[choose('Root partition: it WILL be formatted as btrfs', list(root_labels))]
            esp_labels = {choice_label(disk, part): part for disk, part in esps}
            esp = esp_labels[choose('EFI system partition: it is kept and never formatted', list(esp_labels))]
            say(f'{root["path"]} currently holds {content_phrase(root)} ({fmt_size(root["size"])}).', CRIMSON)
            if not confirm(f'Destroy everything on {root["path"]} and format it as btrfs?', default=False):
                continue
            return {'mode': 'prepared', 'root_partition': root['path'], 'esp_partition': esp['path'],
                    'disk_sequence': root_disk['diskseq'], 'confirm_format_root': True,
                    'encrypt': False, 'luks': ''}

def collect():
    say('OniNix installer · the machine spirit awaits')
    if not Path('/sys/firmware/efi').exists():
        raise SystemExit('OniNix needs a UEFI boot. Switch the firmware to UEFI and start again.')
    if not any(eligible_disk(disk) for disk in read_inventory()['disks']):
        raise SystemExit('No unused disk of 32 GB or more was found.')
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

def mount_prepared(plan, target):
    root, esp = plan['root']['path'], plan['esp']['path']
    options = ','.join(MOUNT_OPTIONS)
    progress(f'Formatting {root} as btrfs')
    run(['wipefs', '--all', root])
    run(['mkfs.btrfs', '-f', '-L', 'oninix', root])
    run(['udevadm', 'settle'])
    run(['mount', root, str(target)])
    for name in SUBVOLUMES:
        run(['btrfs', 'subvolume', 'create', str(target / name)])
    run(['umount', str(target)])
    progress('Mounting the new subvolumes and the kept EFI partition')
    run(['mount', '-o', f'subvol=@,{options}', root, str(target)])
    for name, mountpoint in (('@home', 'home'), ('@nix', 'nix')):
        (target / mountpoint).mkdir()
        run(['mount', '-o', f'subvol={name},{options}', root, str(target / mountpoint)])
    (target / 'boot/efi').mkdir(parents=True)
    run(['mount', '-o', 'umask=0077', esp, str(target / 'boot/efi')])

def prepare_whole(plan, answers, work, target):
    progress(f'Partitioning and formatting {plan["target"]["path"]}')
    disko_file = work / 'disko.nix'
    password_file = None
    if answers['encrypt']:
        password_file = work / 'luks-passphrase'
        with os.fdopen(os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as handle:
            handle.write(answers['luks'])
    disko_file.write_text(disko_config(answers['device'], answers['encrypt'], password_file))
    try:
        run(['disko', '--mode', 'destroy,format,mount', '--yes-wipe-all-disks',
             '--root-mountpoint', str(target), str(disko_file)])
    finally:
        if password_file:
            password_file.unlink()

def install_to(plan, answers, work, target):
    if plan['mode'] == 'whole':
        prepare_whole(plan, answers, work, target)
    else:
        mount_prepared(plan, target)
    etc = target / 'etc/nixos'
    etc.mkdir(parents=True, exist_ok=True)
    progress('Writing the machine configuration')
    if plan['mode'] == 'whole':
        run(['nixos-generate-config', '--no-filesystems', '--root', str(target)])
        disko_text = disko_config(answers['device'], answers['encrypt'])
        extra = ''
    else:
        run(['nixos-generate-config', '--root', str(target)])
        disko_text = '{ }\n'
        extra = missing_mount_options((etc / 'hardware-configuration.nix').read_text())
    (etc / 'configuration.nix').unlink(missing_ok=True)
    shutil.copy(TEMPLATE / 'flake.nix', etc / 'flake.nix')
    (etc / 'disko.nix').write_text(disko_text)
    (etc / 'settings.nix').write_text(with_extra_settings(settings(answers, plan), extra))
    save_wired_profiles(answers['wired_profiles'], target)
    for name in ('flake.nix', 'disko.nix', 'settings.nix'):
        os.chmod(etc / name, 0o644)
    progress('Locking the flake inputs')
    lock = ['nix', '--extra-experimental-features', 'nix-command flakes', 'flake', 'lock', str(etc)]
    if SOURCE:
        lock += ['--override-input', 'oninix', 'path:' + SOURCE]
    run(lock)
    progress('Building and installing the system')
    run(['nixos-install', '--root', str(target), '--flake', f'{etc}#oninix',
         '--no-root-passwd', '--no-channel-copy'])
    if plan['boot']['os_prober']:
        progress('Looking for other systems to list in the boot menu')
        detect_other_systems(target)
    progress('Setting the user password')
    run(['nixos-enter', '--root', str(target), '--', 'chpasswd'],
        input=f'{answers["user"]}:{answers["password"]}\n', text=True)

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

def detect_other_systems(target):
    run(['nixos-enter', '--root', str(target), '-c', BOOTLOADER_PASS],
        env={**os.environ, 'NIXOS_INSTALL_BOOTLOADER': '1', 'mountPoint': str(target)})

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
        verify_identity(plan, read_inventory())
    except PlanError as error:
        raise SystemExit(str(error))
    if plan['encrypt'] and Path('/dev/mapper/cryptroot').exists():
        raise SystemExit('A LUKS volume named cryptroot is already open. Close it or reboot the live system.')
    with tempfile.TemporaryDirectory(dir='/run', prefix='oninix-install-') as work:
        target = Path(tempfile.mkdtemp(dir='/run', prefix='oninix-target-'))
        try:
            install_to(plan, answers, Path(work), target)
        except (KeyboardInterrupt, OSError, subprocess.CalledProcessError):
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
    for action in plan['actions']:
        print(f'  - {action["text"]}')
        for lost in action.get('destroys', []):
            print(f'      lost: {lost}')
    for entry in plan['untouched']:
        print(f'  - {entry["text"]}')
    if plan.get('other_disks_untouched'):
        print('  - untouched: every other disk (' + ', '.join(plan['other_disks_untouched']) + ')')
    for warning in plan['warnings']:
        say(warning, CRIMSON)

def load_secret(path):
    resolved = Path(path)
    if not resolved.is_absolute() or SECRET_ROOT not in resolved.parents:
        raise SystemExit(f'Secret file {path} must be an absolute path under /run.')
    try:
        fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise SystemExit(f'Could not open secret file {path}: {error.strerror}.')
    with os.fdopen(fd) as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o777 != 0o600 or info.st_uid != os.geteuid():
            raise SystemExit(f'Secret file {path} must be a regular file with mode 0600 owned by the installer user.')
        return handle.read().removesuffix('\n')

def known_timezones():
    return set(subprocess.check_output(['timedatectl', 'list-timezones'], text=True).split())

def validate_answers(answers, reserved_users=None):
    if reserved_users is None:
        reserved_users = {entry.pw_name for entry in pwd.getpwall() if entry.pw_name != 'nixos'}
    problems = []
    def text(key):
        value = answers.get(key)
        if not isinstance(value, str) or not value or any(ord(char) < 32 for char in value):
            problems.append(f'{key} must be a non-empty text without control characters')
            return ''
        return value
    text('fullname')
    if not LOGIN.fullmatch(text('user')) or answers.get('user') in reserved_users:
        problems.append('user is not a valid or free login name')
    if not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', text('hostname')):
        problems.append('hostname is not a valid computer name')
    zone = text('timezone')
    if zone and zone != 'UTC' and zone not in known_timezones():
        problems.append('timezone is unknown')
    text('layout')
    if answers.get('gpu') not in GPUS:
        problems.append('gpu must be one of ' + ', '.join(GPUS))
    if not isinstance(answers.get('laptop'), bool):
        problems.append('laptop must be true or false')
    features = answers.get('features')
    if not isinstance(features, list) or any(item not in FEATURE_KEYS for item in features):
        problems.append('features must be a list of ' + ', '.join(FEATURE_KEYS))
    if problems:
        raise PlanError('; '.join(problems))

def load_answers(path, secrets=True):
    try:
        answers = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        raise SystemExit(f'Could not read the answers file {path}: {error}.')
    if not isinstance(answers, dict):
        raise SystemExit('The answers file must hold a JSON object.')
    for key in ('password', 'luks'):
        if key in answers:
            raise SystemExit(f'Do not put "{key}" in the answers file. Name a file in "{key}_file" instead.')
    answers.setdefault('virt', '')
    answers.setdefault('encrypt', False)
    answers['wired_profiles'] = []
    if secrets:
        if not answers.get('password_file'):
            raise SystemExit('The answers need "password_file".')
        answers['password'] = load_secret(answers['password_file'])
        answers['luks'] = ''
        if answers.get('encrypt'):
            if not answers.get('luks_file'):
                raise SystemExit('The answers need "luks_file" when "encrypt" is true.')
            answers['luks'] = load_secret(answers['luks_file'])
        if answers.get('keep_static_ethernet'):
            answers['wired_profiles'] = static_wired_profiles()
    return answers

def emit_json(value, code=0):
    print(json.dumps(value, indent=2, ensure_ascii=False), flush=True)
    if code:
        raise SystemExit(code)

def backend_plan(path):
    try:
        answers = load_answers(path, secrets=False)
        validate_answers(answers)
        plan = build_plan(answers, read_inventory())
    except PlanError as error:
        emit_json({'error': str(error)}, 2)
    emit_json(plan)

def backend_apply(path):
    answers = load_answers(path)
    try:
        validate_answers(answers)
        inventory = read_inventory()
        if not inventory['uefi']:
            raise PlanError('OniNix needs a UEFI boot.')
        plan = build_plan(answers, inventory)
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
    except subprocess.CalledProcessError as error:
        print(f'result: error {error.cmd[0]} exited with status {error.returncode}', flush=True)
        raise SystemExit(1)
    print('result: ok', flush=True)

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
    if args and not (len(args) == 2 and args[0] == '--apply'):
        raise SystemExit('Usage: oninix-installer [--inventory | --plan ANSWERS.json | --apply ANSWERS.json]')
    with open('/run/oninix-installer.lock', 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('An OniNix installer is already running.')
        if args:
            backend_apply(args[1])
        else:
            interactive_install()

def interactive_install():
    answers = collect()
    try:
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
    question = ('Erase the disk and install OniNix?' if plan['mode'] == 'whole'
                else f'Format {plan["root"]["path"]} and install OniNix? Nothing else is touched.')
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
    except (OSError, EOFError) as error:
        raise SystemExit(f'Installation could not continue: {error}.')
