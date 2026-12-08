import copy
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('ONINIX_TEMPLATE', str(ROOT / 'nix/template'))
spec = importlib.util.spec_from_file_location('installer', ROOT / 'nix/installer/oninix-installer.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

GB = 10**9
ESP = m.ESP_TYPE
LINUX = '0fc63daf-8483-4772-8e79-3d69d8477de4'
MSDATA = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'


def part(path, size, fstype='', label='', parttype=LINUX, uuid=None, mounted=False):
    name = path.rsplit('/', 1)[1]
    return {'path': path, 'size': size, 'fstype': fstype, 'label': label, 'uuid': uuid or f'uuid-{name}',
            'partuuid': f'partuuid-{name}', 'parttype': parttype, 'partlabel': '', 'mounted': mounted}


def disk(path='/dev/vda', size=512 * GB, partitions=(), pttype='gpt', diskseq=7, mounted=False,
         model='Test Disk', serial='SN123', ro=False):
    return {'path': path, 'model': model, 'serial': serial, 'size': size, 'diskseq': diskseq, 'ro': ro,
            'pttype': pttype, 'fstype': '', 'mounted': mounted, 'partitions': list(partitions)}


def windows_disk():
    return disk(partitions=[
        part('/dev/vda1', 100 * 10**6, 'vfat', 'SYSTEM', ESP),
        part('/dev/vda2', 200 * GB, 'ntfs', 'Windows', MSDATA),
        part('/dev/vda3', 100 * GB),
        part('/dev/vda4', 1 * GB, 'ntfs', 'Recovery', MSDATA),
    ])


def inventory(*disks):
    return {'uefi': True, 'disks': list(disks)}


def whole(**extra):
    return {'mode': 'whole', 'device': '/dev/vda', 'disk_sequence': 7, 'encrypt': False, **extra}


def prepared(**extra):
    return {'mode': 'prepared', 'root_partition': '/dev/vda3', 'esp_partition': '/dev/vda1',
            'confirm_format_root': True, **extra}


class WholeDiskPlan(unittest.TestCase):
    def test_plain(self):
        plan = m.build_plan(whole(), inventory(windows_disk()))
        self.assertEqual(plan['target'], {'path': '/dev/vda', 'model': 'Test Disk', 'serial': 'SN123',
                                          'size': 512 * GB, 'diskseq': 7})
        self.assertEqual([action['op'] for action in plan['actions']],
                         ['erase_disk', 'create_partition', 'create_partition', 'format', 'create_subvolumes'])
        self.assertEqual(len(plan['actions'][0]['destroys']), 4)
        self.assertEqual(plan['untouched'], [])
        self.assertEqual(plan['boot']['efi_mount'], '/boot')
        self.assertFalse(plan['boot']['os_prober'])
        self.assertTrue(plan['root_confirmed'])
        self.assertIn('SN123', plan['description'])
        json.dumps(plan)

    def test_luks(self):
        plan = m.build_plan(whole(encrypt=True), inventory(disk()))
        self.assertTrue(plan['encrypt'])
        self.assertIn('luks_format', [action['op'] for action in plan['actions']])
        self.assertLess([a['op'] for a in plan['actions']].index('luks_format'),
                        [a['op'] for a in plan['actions']].index('format'))

    def test_has_no_side_effects(self):
        inv = inventory(windows_disk())
        before = copy.deepcopy(inv)
        with patch.object(subprocess, 'run') as run, patch.object(subprocess, 'check_output') as out:
            m.build_plan(whole(), inv)
            run.assert_not_called()
            out.assert_not_called()
        self.assertEqual(inv, before)

    def test_refusals(self):
        cases = [
            (whole(device='/dev/nope'), inventory(disk())),
            (whole(), inventory(disk(mounted=True))),
            (whole(), inventory(disk(ro=True))),
            (whole(), inventory(disk(size=16 * GB))),
            (whole(disk_sequence=8), inventory(disk())),
            ({'mode': 'other'}, inventory(disk())),
        ]
        for answers, inv in cases:
            with self.subTest(answers=answers), self.assertRaises(m.PlanError):
                m.build_plan(answers, inv)


class PreparedPlan(unittest.TestCase):
    def test_small_esp(self):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        self.assertEqual(plan['mode'], 'prepared')
        self.assertEqual(plan['boot'], {'efi_mount': '/boot/efi', 'os_prober': True})
        self.assertEqual([a['op'] for a in plan['actions']], ['format', 'create_subvolumes', 'keep', 'boot'])
        keep = plan['actions'][2]
        self.assertEqual(keep['mount'], '/boot/efi')
        self.assertFalse(keep['formatted'])
        self.assertEqual(keep['text'], 'keep /dev/vda1, mount at /boot/efi, not formatted')
        self.assertEqual([entry['target'] for entry in plan['untouched']], ['/dev/vda2', '/dev/vda4'])
        self.assertEqual(plan['untouched'][0]['text'], 'untouched: /dev/vda2 ntfs 200 GB "Windows"')
        self.assertFalse(plan['encrypt'])
        self.assertTrue(plan['root_confirmed'])
        self.assertEqual(plan['warnings'], [])

    def test_other_disks_listed_untouched(self):
        plan = m.build_plan(prepared(), inventory(windows_disk(), disk('/dev/vdb')))
        self.assertEqual(plan['other_disks_untouched'], ['/dev/vdb'])
        self.assertEqual({entry['path'] for entry in plan['identity']['disks']}, {'/dev/vda'})

    def test_existing_content_is_warned(self):
        disk_ = windows_disk()
        disk_['partitions'][2].update(fstype='ntfs', label='Old')
        plan = m.build_plan(prepared(), inventory(disk_))
        self.assertIn('filesystem of type ntfs labelled "Old"', plan['warnings'][0])
        disk_['partitions'][2]['fstype'] = 'BitLocker'
        plan = m.build_plan(prepared(), inventory(disk_))
        self.assertIn('BitLocker', plan['warnings'][0])

    def test_not_confirmed(self):
        answers = prepared()
        del answers['confirm_format_root']
        self.assertFalse(m.build_plan(answers, inventory(windows_disk()))['root_confirmed'])

    def test_refusals(self):
        def with_part(index, **change):
            d = windows_disk()
            d['partitions'][index].update(change)
            return inventory(d)
        cases = {
            'mounted root': with_part(2, mounted=True),
            'mounted esp': with_part(0, mounted=True),
            'esp not vfat': with_part(0, fstype='ntfs'),
            'esp no filesystem': with_part(0, fstype=''),
            'esp wrong type': with_part(0, parttype=LINUX),
            'esp too small': with_part(0, size=10 * 10**6),
            'root too small': with_part(2, size=20 * GB),
            'root is an esp': with_part(2, parttype=ESP),
            'mbr disk': inventory(disk(pttype='dos', partitions=windows_disk()['partitions'])),
            'ro disk': inventory(disk(ro=True, partitions=windows_disk()['partitions'])),
            'disk gone': inventory(),
        }
        for name, inv in cases.items():
            with self.subTest(name), self.assertRaises(m.PlanError):
                m.build_plan(prepared(), inv)
        for answers in (prepared(root_partition='/dev/vda1'), prepared(root_partition='/dev/vdz9'),
                        prepared(esp_partition='/dev/vdz1'), prepared(encrypt=True),
                        prepared(disk_sequence=99)):
            with self.subTest(answers), self.assertRaises(m.PlanError):
                m.build_plan(answers, inventory(windows_disk()))


class IdentityCheck(unittest.TestCase):
    def setUp(self):
        self.inv = inventory(windows_disk())
        self.plan = m.build_plan(prepared(), self.inv)

    def changed(self, mutate):
        inv = copy.deepcopy(self.inv)
        mutate(inv['disks'][0])
        return m.plan_changes(self.plan, inv)

    def test_same_inventory_passes(self):
        m.verify_identity(self.plan, copy.deepcopy(self.inv))

    def test_changes_are_refused(self):
        mutations = {
            'partuuid': lambda d: d['partitions'][1].update(partuuid='other'),
            'root partuuid': lambda d: d['partitions'][2].update(partuuid='other'),
            'diskseq': lambda d: d.update(diskseq=8),
            'size': lambda d: d['partitions'][2].update(size=50 * GB),
            'serial': lambda d: d.update(serial='SN999'),
            'fstype': lambda d: d['partitions'][1].update(fstype='ext4'),
            'mounted': lambda d: d['partitions'][1].update(mounted=True),
            'disk mounted': lambda d: d.update(mounted=True),
            'partition removed': lambda d: d['partitions'].pop(3),
            'partition added': lambda d: d['partitions'].append(part('/dev/vda5', GB)),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                self.assertTrue(self.changed(mutate))
                inv = copy.deepcopy(self.inv)
                mutate(inv['disks'][0])
                with self.assertRaises(m.PlanError):
                    m.verify_identity(self.plan, inv)

    def test_message_names_the_change(self):
        text = '; '.join(self.changed(lambda d: d['partitions'][2].update(partuuid='other')))
        self.assertIn('/dev/vda3', text)
        self.assertIn('partuuid', text)

    def test_whole_disk_identity(self):
        inv = inventory(windows_disk())
        plan = m.build_plan(whole(), inv)
        m.verify_identity(plan, copy.deepcopy(inv))
        inv['disks'][0]['partitions'][1]['partuuid'] = 'changed'
        with self.assertRaises(m.PlanError):
            m.verify_identity(plan, inv)

    def test_execute_refuses_before_touching_anything(self):
        inv = copy.deepcopy(self.inv)
        inv['disks'][0]['partitions'][2]['partuuid'] = 'changed'
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=inv), \
                patch.object(m, 'run') as run, patch.object(m, 'install_to') as install:
            with self.assertRaises(SystemExit) as caught:
                m.execute(self.plan, {})
        self.assertIn('partuuid', str(caught.exception))
        run.assert_not_called()
        install.assert_not_called()

    def test_execute_needs_confirmation(self):
        answers = prepared()
        del answers['confirm_format_root']
        plan = m.build_plan(answers, self.inv)
        with patch.object(m, 'install_to') as install, self.assertRaises(SystemExit):
            m.execute(plan, {})
        install.assert_not_called()


class Inventory(unittest.TestCase):
    def test_lsblk_conversion(self):
        data = {'blockdevices': [
            {'name': 'vda', 'path': '/dev/vda', 'size': '64000000000', 'model': 'QEMU ', 'serial': 'S1',
             'type': 'disk', 'ro': False, 'mountpoints': [None], 'pttype': 'gpt', 'fstype': None,
             'children': [
                 {'path': '/dev/vda1', 'size': '104857600', 'type': 'part', 'mountpoints': [None],
                  'fstype': 'vfat', 'label': 'SYSTEM', 'uuid': 'AB', 'partuuid': 'AA-BB',
                  'parttype': ESP.upper(), 'partlabel': 'EFI'},
                 {'path': '/dev/vda2', 'size': '100000000000', 'type': 'part', 'mountpoints': ['/mnt'],
                  'fstype': 'ext4', 'partuuid': 'cc', 'parttype': LINUX}]},
            {'name': 'zram0', 'path': '/dev/zram0', 'size': '5000000000', 'type': 'disk', 'mountpoints': ['[SWAP]']},
            {'name': 'sr0', 'path': '/dev/sr0', 'size': '1', 'type': 'rom', 'mountpoints': [None]}]}
        inv = m.inventory_from_lsblk(data, lambda path: 3)
        self.assertEqual([d['path'] for d in inv], ['/dev/vda'])
        self.assertEqual(inv[0]['diskseq'], 3)
        self.assertEqual(inv[0]['model'], 'QEMU')
        self.assertTrue(inv[0]['mounted'])
        self.assertEqual(inv[0]['partitions'][0]['parttype'], ESP)
        self.assertTrue(m.is_esp(inv[0]['partitions'][0]))
        self.assertFalse(inv[0]['partitions'][0]['mounted'])
        self.assertTrue(inv[0]['partitions'][1]['mounted'])

    def test_whole_disk_choices_skip_busy_disks(self):
        inv = inventory(disk('/dev/vda'), disk('/dev/vdb', mounted=True), disk('/dev/vdc', size=8 * GB))
        self.assertEqual(list(m.disk_choices(inv).values()), ['/dev/vda'])

    def test_candidates(self):
        inv = inventory(windows_disk())
        self.assertEqual([p['path'] for _, p in m.root_candidates(inv)], ['/dev/vda2', '/dev/vda3'])
        self.assertEqual([p['path'] for _, p in m.esp_candidates(inv)], ['/dev/vda1'])


class Settings(unittest.TestCase):
    ANSWERS = {'device': '/dev/vda', 'encrypt': False, 'fullname': 'Demo "Quoted" User', 'user': 'demo',
               'hostname': 'oninix', 'timezone': 'Europe/Berlin', 'layout': 'us,ru', 'gpu': 'amd',
               'laptop': True, 'features': ['gaming', 'unity']}

    def parse(self, text):
        subprocess.run(['nix-instantiate', '--readonly-mode', '--parse', '-'], input=text, text=True,
                       check=True, stdout=subprocess.DEVNULL)

    def test_whole_settings_have_no_boot_overrides(self):
        text = m.settings(self.ANSWERS)
        self.assertIn('unity = true;', text)
        self.assertNotIn('efiSysMountPoint', text)
        self.parse(text)

    def test_prepared_settings(self):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        text = m.with_extra_settings(m.settings(self.ANSWERS, plan), '  fileSystems."/".options = [ "noatime" ];')
        for line in ('boot.loader.efi.efiSysMountPoint = "/boot/efi";', 'boot.loader.grub.useOSProber = true;',
                     'boot.loader.efi.canTouchEfiVariables = true;', 'boot.loader.grub.efiInstallAsRemovable = false;',
                     'fileSystems."/".options'):
            self.assertIn(line, text)
        self.parse(text)

    def test_disko_configs_parse(self):
        for text in (m.disko_config('/dev/vda', True), m.disko_config('/dev/nvme0n1', False), '{ }\n'):
            self.parse(text)

    def test_missing_mount_options(self):
        generated = '''
  fileSystems."/" =
    { device = "/dev/disk/by-uuid/x";
      fsType = "btrfs";
      options = [ "subvol=@" "compress=zstd" "noatime" ];
    };

  fileSystems."/home" =
    { device = "/dev/disk/by-uuid/x";
      fsType = "btrfs";
      options = [ "subvol=@home" ];
    };
'''
        extra = m.missing_mount_options(generated)
        self.assertNotIn('"/"', extra)
        self.assertIn('fileSystems."/home".options = [ "compress=zstd" "noatime" ];', extra)
        self.assertIn('fileSystems."/nix".options', extra)


class Backend(unittest.TestCase):
    def test_secrets_never_in_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'a.json'
            path.write_text(json.dumps({'password': 'x'}))
            with self.assertRaises(SystemExit):
                m.load_answers(path)

    def test_secret_file_rules(self):
        with tempfile.TemporaryDirectory(dir='/run' if os.access('/run', os.W_OK) else None) as folder:
            good = Path(folder) / 'secret'
            good.write_text('hunter2\n')
            os.chmod(good, 0o600)
            with patch.object(m, 'SECRET_ROOT', Path(folder)):
                self.assertEqual(m.load_secret(good), 'hunter2')
                os.chmod(good, 0o644)
                with self.assertRaises(SystemExit):
                    m.load_secret(good)
                os.chmod(good, 0o600)
                link = Path(folder) / 'link'
                link.symlink_to(good)
                with self.assertRaises(SystemExit):
                    m.load_secret(link)
            with self.assertRaises(SystemExit):
                m.load_secret(good)

    def test_validation(self):
        good = dict(Settings.ANSWERS, timezone='UTC')
        m.validate_answers(good, reserved_users=set())
        for key, value in (('user', 'Bad Name'), ('hostname', '-x'), ('gpu', 'matrox'), ('features', ['nope']),
                           ('laptop', 'yes'), ('layout', '')):
            with self.subTest(key), self.assertRaises(m.PlanError):
                m.validate_answers({**good, key: value}, reserved_users=set())
        with self.assertRaises(m.PlanError):
            m.validate_answers(good, reserved_users={'demo'})


if __name__ == '__main__':
    unittest.main()
