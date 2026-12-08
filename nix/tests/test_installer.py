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
LINUX = m.LINUX_TYPE
MSDATA = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'
START = {'vda1': 2048, 'vda2': 206848, 'vda3': 239616, 'vda4': 6531072}


def part(path, size, fstype='', label='', parttype=LINUX, uuid=None, mounted=False, parent='/dev/vda', esp=None):
    name = path.rsplit('/', 1)[1]
    result = {'path': path, 'number': int(name[-1]), 'parent': parent, 'start': START.get(name, 4096),
              'size': size, 'fstype': fstype, 'label': label, 'uuid': uuid if uuid is not None else f'uuid-{name}',
              'partuuid': f'partuuid-{name}', 'parttype': parttype, 'partlabel': '', 'mounted': mounted,
              'holders': [], 'signatures': [fstype] if fstype else []}
    if esp is not None:
        result['esp'] = esp
    return result


def disk(path='/dev/vda', size=512 * GB, partitions=(), pttype='gpt', diskseq=7, mounted=False,
         model='Test Disk', serial='SN123', ro=False, wwn='', live=False, holders=()):
    return {'path': path, 'model': model, 'serial': serial, 'wwn': wwn, 'size': size, 'diskseq': diskseq,
            'ro': ro, 'pttype': pttype, 'fstype': '', 'mounted': mounted, 'holders': list(holders),
            'live': live, 'partitions': list(partitions)}


GOOD_ESP = {'free': 90 * 10**6, 'nixos_dir': False}


def windows_disk(**kwargs):
    return disk(partitions=[
        part('/dev/vda1', 100 * 10**6, 'vfat', 'SYSTEM', ESP, uuid='AAAA-BBBB', esp=dict(GOOD_ESP)),
        part('/dev/vda2', 16 * 10**6, parttype='e3c9e316-0b5c-4db8-817d-f92df00215ae'),
        part('/dev/vda3', 200 * GB, 'ntfs', 'Windows', MSDATA),
        part('/dev/vda4', 100 * GB),
    ], **kwargs)


def inventory(*disks):
    return {'uefi': True, 'disks': list(disks)}


def whole(**extra):
    return {'mode': 'whole', 'device': '/dev/vda', 'encrypt': False, **extra}


def prepared(**extra):
    return {'mode': 'prepared', 'root_partition': '/dev/vda4', 'esp_partition': '/dev/vda1',
            'confirm_format_root': True, **extra}


class WholeDiskPlan(unittest.TestCase):
    def test_plain(self):
        plan = m.build_plan(whole(), inventory(windows_disk()))
        self.assertEqual(plan['target']['serial'], 'SN123')
        self.assertEqual([action['op'] for action in plan['actions']],
                         ['erase_disk', 'create_partition', 'create_partition', 'format', 'create_subvolumes'])
        self.assertEqual(len(plan['actions'][0]['destroys']), 4)
        self.assertEqual(plan['devices'], {'disk': '/dev/disk/by-diskseq/7'})
        self.assertEqual(plan['boot']['efi_mount'], '/boot')
        self.assertTrue(plan['root_confirmed'])
        self.assertIn('SN123', plan['description'])
        self.assertEqual(plan['digest'], m.plan_digest(plan))
        json.dumps(plan)

    def test_luks(self):
        plan = m.build_plan(whole(encrypt=True), inventory(disk()))
        ops = [action['op'] for action in plan['actions']]
        self.assertLess(ops.index('luks_format'), ops.index('format'))

    def test_has_no_side_effects(self):
        inv = inventory(windows_disk())
        before = copy.deepcopy(inv)
        with patch.object(subprocess, 'run') as run, patch.object(subprocess, 'check_output') as out:
            m.build_plan(whole(), inv)
            run.assert_not_called()
            out.assert_not_called()
        self.assertEqual(inv, before)

    def test_refusals(self):
        lvm = disk(partitions=[part('/dev/vda1', 100 * GB, 'LVM2_member')])
        raid = disk(partitions=[part('/dev/vda1', 100 * GB, 'linux_raid_member')])
        zfs = disk(partitions=[part('/dev/vda1', 100 * GB, 'zfs_member')])
        bcache = disk(partitions=[part('/dev/vda1', 100 * GB, 'bcache')])
        ldm = disk(partitions=[part('/dev/vda1', 100 * GB, parttype='af9b60a0-1431-4f62-bc68-3311714a69ad')])
        whole_pv = disk(partitions=[])
        whole_pv['fstype'] = 'LVM2_member'
        cases = {
            'missing': (whole(device='/dev/nope'), inventory(disk())),
            'mounted': (whole(), inventory(disk(mounted=True))),
            'ro': (whole(), inventory(disk(ro=True))),
            'small': (whole(), inventory(disk(size=16 * GB))),
            'no diskseq': (whole(), inventory(disk(diskseq=None))),
            'live medium': (whole(), inventory(disk(live=True))),
            'holders': (whole(), inventory(disk(holders=['dm-0']))),
            'partition holders': (whole(), inventory(disk(partitions=[dict(part('/dev/vda1', 100 * GB), holders=['dm-1'])]))),
            'lvm': (whole(), inventory(lvm)),
            'raid': (whole(), inventory(raid)),
            'zfs': (whole(), inventory(zfs)),
            'bcache': (whole(), inventory(bcache)),
            'ldm': (whole(), inventory(ldm)),
            'whole disk pv': (whole(), inventory(whole_pv)),
            'bad mode': ({'mode': 'other'}, inventory(disk())),
        }
        for name, (answers, inv) in cases.items():
            with self.subTest(name), self.assertRaises(m.PlanError):
                m.build_plan(answers, inv)

    def test_refusal_tells_user_to_clear_it(self):
        lvm = disk(partitions=[part('/dev/vda1', 100 * GB, 'LVM2_member')])
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(whole(), inventory(lvm))
        self.assertIn('GParted', str(caught.exception))
        self.assertIn('LVM2_member', str(caught.exception))

    def test_signature_from_wipefs_counts(self):
        d = disk(partitions=[dict(part('/dev/vda1', 100 * GB), signatures=['LVM2_member'])])
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(), inventory(d))

    def test_choices_skip_refused(self):
        inv = inventory(disk('/dev/vda'), disk('/dev/vdb', mounted=True), disk('/dev/vdc', size=8 * GB),
                        disk('/dev/vdd', live=True), disk('/dev/vde', partitions=[part('/dev/vde1', GB, 'LVM2_member')]))
        self.assertEqual(list(m.disk_choices(inv).values()), ['/dev/vda'])


class PreparedPlan(unittest.TestCase):
    def test_small_esp(self):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        self.assertEqual(plan['boot'], {'efi_mount': '/boot/efi', 'os_prober': True})
        self.assertEqual([a['op'] for a in plan['actions']], ['format', 'create_subvolumes', 'keep', 'boot'])
        self.assertIn('keep /dev/vda1', plan['actions'][2]['text'])
        self.assertIn('mount at /boot/efi, not formatted', plan['actions'][2]['text'])
        self.assertEqual([entry['target'] for entry in plan['untouched']], ['/dev/vda2', '/dev/vda3'])
        self.assertEqual(plan['untouched'][1]['text'], 'untouched: /dev/vda3 ntfs 200 GB "Windows"')
        self.assertEqual(plan['devices'], {'disk': '/dev/disk/by-diskseq/7',
                                           'root': '/dev/disk/by-diskseq/7-part4',
                                           'esp': '/dev/disk/by-diskseq/7-part1'})
        self.assertTrue(any('first firmware boot entry' in note for note in plan['notes']))
        self.assertIn('Test Disk', plan['esp']['disk'])
        self.assertTrue(plan['root_confirmed'])

    def test_other_disks_listed_untouched(self):
        plan = m.build_plan(prepared(), inventory(windows_disk(), disk('/dev/vdb', diskseq=8)))
        self.assertEqual(plan['other_disks_untouched'], ['/dev/vdb'])
        self.assertEqual({entry['path'] for entry in plan['identity']['disks']}, {'/dev/vda'})

    def test_not_confirmed(self):
        answers = prepared()
        del answers['confirm_format_root']
        self.assertFalse(m.build_plan(answers, inventory(windows_disk()))['root_confirmed'])

    def test_confirmed_root_must_match(self):
        inv = inventory(windows_disk())
        m.build_plan(prepared(confirmed_root=['partuuid-vda4', 7, 'SN123']), inv)
        for stale in (['other', 7, 'SN123'], ['partuuid-vda4', 8, 'SN123'], ['partuuid-vda4', 7, 'SN9']):
            with self.assertRaises(m.PlanError):
                m.build_plan(prepared(confirmed_root=stale), inv)

    def test_refusals(self):
        def change(index, **fields):
            d = windows_disk()
            d['partitions'][index].update(fields)
            return inventory(d)
        def esp_info(**fields):
            return change(0, esp={**GOOD_ESP, **fields})
        cases = {
            'mounted root': change(3, mounted=True),
            'root holders': change(3, holders=['dm-0']),
            'mounted esp': change(0, mounted=True),
            'esp not vfat': change(0, fstype='ntfs'),
            'esp no filesystem': change(0, fstype=''),
            'esp wrong type': change(0, parttype=LINUX),
            'esp too small': change(0, size=10 * 10**6),
            'esp full': esp_info(free=1 * 10**6),
            'esp nixos dir exists': esp_info(nixos_dir=True),
            'esp unreadable': change(0, esp={'error': 'could not mount'}),
            'esp not inspected': change(0, esp=None),
            'root too small': change(3, size=20 * GB),
            'root is an esp': change(3, parttype=ESP),
            'root has ntfs': change(3, fstype='ntfs', signatures=['ntfs']),
            'root has bitlocker': change(3, fstype='BitLocker', signatures=['BitLocker']),
            'root has hidden signature': change(3, signatures=['ntfs']),
            'root ldm data': change(3, parttype='af9b60a0-1431-4f62-bc68-3311714a69ad'),
            'root is windows data type': change(3, parttype=MSDATA),
            'duplicate esp uuid': change(2, uuid='AAAA-BBBB'),
            'mbr disk': inventory(disk(pttype='dos', partitions=windows_disk()['partitions'])),
            'ro disk': inventory(disk(ro=True, partitions=windows_disk()['partitions'])),
            'live disk': inventory(disk(live=True, partitions=windows_disk()['partitions'])),
            'no diskseq': inventory(disk(diskseq=None, partitions=windows_disk()['partitions'])),
            'ldm sibling': change(1, parttype='5808c8aa-7e8f-42e0-85d2-e1e90434cfb3'),
            'lvm sibling': change(2, fstype='LVM2_member', signatures=['LVM2_member']),
            'disk gone': inventory(),
        }
        for name, inv in cases.items():
            with self.subTest(name), self.assertRaises(m.PlanError):
                m.build_plan(prepared(), inv)
        for answers in (prepared(root_partition='/dev/vda1'), prepared(root_partition='/dev/vdz9'),
                        prepared(esp_partition='/dev/vdz1'), prepared(encrypt=True)):
            with self.subTest(answers), self.assertRaises(m.PlanError):
                m.build_plan(answers, inventory(windows_disk()))

    def test_full_esp_message_says_nothing_changed(self):
        d = windows_disk()
        d['partitions'][0]['esp']['free'] = 1000
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(prepared(), inventory(d))
        self.assertIn('Nothing was changed', str(caught.exception))

    def test_existing_nixos_directory_is_named(self):
        d = windows_disk()
        d['partitions'][0]['esp']['nixos_dir'] = True
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(prepared(), inventory(d))
        self.assertIn('EFI/NixOS-boot-efi', str(caught.exception))

    def test_root_refusal_explains_recreate(self):
        d = windows_disk()
        d['partitions'][3].update(fstype='ntfs', signatures=['ntfs'])
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(prepared(), inventory(d))
        self.assertIn('unformatted', str(caught.exception))

    def test_candidates(self):
        inv = inventory(windows_disk())
        self.assertEqual([p['path'] for _, p in m.root_candidates(inv)], ['/dev/vda4'])
        self.assertEqual([p['path'] for _, p in m.esp_candidates(inv)], ['/dev/vda1'])
        inv = inventory(windows_disk(live=True))
        self.assertEqual(m.root_candidates(inv), [])
        self.assertEqual(m.esp_candidates(inv), [])


class DigestBinding(unittest.TestCase):
    def test_digest_is_stable_and_covers_identity(self):
        inv = inventory(windows_disk())
        first = m.build_plan(prepared(), inv)['digest']
        self.assertEqual(first, m.build_plan(prepared(), copy.deepcopy(inv))['digest'])
        mutations = {
            'serial': lambda d: d.update(serial='OTHER'),
            'wwn': lambda d: d.update(wwn='naa.1'),
            'diskseq': lambda d: d.update(diskseq=8),
            'size': lambda d: d.update(size=500 * GB),
            'partuuid': lambda d: d['partitions'][3].update(partuuid='x'),
            'start': lambda d: d['partitions'][3].update(start=1),
            'ntfs untouched partition': lambda d: d['partitions'][2].update(size=1),
            'esp free': lambda d: d['partitions'][0]['esp'].update(free=80 * 10**6),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                other = copy.deepcopy(inv)
                mutate(other['disks'][0])
                self.assertNotEqual(first, m.build_plan(prepared(), other)['digest'])

    def test_replaced_device_name_changes_digest(self):
        first = m.build_plan(whole(), inventory(disk(serial='SN123', diskseq=7)))
        swapped = m.build_plan(whole(), inventory(disk(serial='OTHER', diskseq=9)))
        self.assertNotEqual(first['digest'], swapped['digest'])

    def test_execute_refuses_a_changed_plan(self):
        plan = m.build_plan(whole(), inventory(disk(serial='SN123')))
        changed = inventory(disk(serial='OTHER'))
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=changed), \
                patch.object(m, 'run') as run, patch.object(m, 'install_to') as install:
            with self.assertRaises(SystemExit) as caught:
                m.execute(plan, whole())
        self.assertIn('serial', str(caught.exception))
        run.assert_not_called()
        install.assert_not_called()

    def test_execute_refuses_when_plan_becomes_invalid(self):
        plan = m.build_plan(whole(), inventory(disk()))
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=inventory(disk(live=True))), \
                patch.object(m, 'install_to') as install:
            with self.assertRaises(SystemExit):
                m.execute(plan, whole())
        install.assert_not_called()

    def test_execute_needs_confirmation(self):
        answers = prepared()
        del answers['confirm_format_root']
        plan = m.build_plan(answers, inventory(windows_disk()))
        with patch.object(m, 'install_to') as install, self.assertRaises(SystemExit):
            m.execute(plan, answers)
        install.assert_not_called()

    def test_apply_requires_matching_digest(self):
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        inv = inventory(disk())
        with patch.object(m, 'load_answers', return_value=answers), patch.object(m, 'read_inventory', return_value=inv), \
                patch.object(m, 'load_secrets') as secrets_read, patch.object(m, 'execute') as execute, patch('builtins.print'):
            for digest in (None, '', 'abc', 'g' * 64, '0' * 64):
                with self.subTest(digest), self.assertRaises(SystemExit):
                    m.backend_apply('x.json', digest)
            execute.assert_not_called()
            secrets_read.assert_not_called()
            m.backend_apply('x.json', m.build_plan(answers, inv)['digest'])
            execute.assert_called_once()

    def test_apply_refuses_digest_of_a_replaced_disk(self):
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        reviewed = m.build_plan(answers, inventory(disk(serial='SN123')))['digest']
        with patch.object(m, 'load_answers', return_value=answers), \
                patch.object(m, 'read_inventory', return_value=inventory(disk(serial='OTHER'))), \
                patch.object(m, 'execute') as execute, patch('builtins.print'):
            with self.assertRaises(SystemExit):
                m.backend_apply('x.json', reviewed)
            execute.assert_not_called()


class IdentityCheck(unittest.TestCase):
    def setUp(self):
        self.inv = inventory(windows_disk())
        self.plan = m.build_plan(prepared(), self.inv)

    def changed(self, mutate, relaxed=False):
        inv = copy.deepcopy(self.inv)
        mutate(inv['disks'][0])
        return m.plan_changes(self.plan, inv, relaxed)

    def test_same_inventory_passes(self):
        m.verify_identity(self.plan, copy.deepcopy(self.inv))

    def test_changes_are_refused(self):
        mutations = {
            'partuuid': lambda d: d['partitions'][2].update(partuuid='other'),
            'root partuuid': lambda d: d['partitions'][3].update(partuuid='other'),
            'diskseq': lambda d: d.update(diskseq=8),
            'size': lambda d: d['partitions'][3].update(size=50 * GB),
            'start': lambda d: d['partitions'][3].update(start=7),
            'parent': lambda d: d['partitions'][3].update(parent='/dev/vdb'),
            'type guid': lambda d: d['partitions'][3].update(parttype=MSDATA),
            'serial': lambda d: d.update(serial='SN999'),
            'wwn': lambda d: d.update(wwn='naa.9'),
            'fstype': lambda d: d['partitions'][2].update(fstype='ext4'),
            'mounted': lambda d: d['partitions'][2].update(mounted=True),
            'holders': lambda d: d['partitions'][2].update(holders=['dm-0']),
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

    def test_relaxed_allows_formatting_but_not_geometry(self):
        self.assertEqual(self.changed(lambda d: d['partitions'][3].update(fstype='btrfs', uuid='new', signatures=['btrfs']),
                                      relaxed=True), [])
        self.assertTrue(self.changed(lambda d: d['partitions'][3].update(partuuid='other'), relaxed=True))
        self.assertTrue(self.changed(lambda d: d.update(diskseq=9), relaxed=True))

    def test_whole_disk_may_lose_its_partition_table_after_destroy(self):
        plan = m.build_plan(whole(), inventory(windows_disk()))
        wiped = inventory(disk(pttype='', partitions=[]))
        m.verify_identity(plan, wiped, relaxed=True)
        with self.assertRaises(m.PlanError):
            m.verify_identity(plan, wiped)
        with self.assertRaises(m.PlanError):
            m.verify_identity(plan, inventory(disk(pttype='', serial='OTHER')), relaxed=True)

    def test_message_names_the_change(self):
        text = '; '.join(self.changed(lambda d: d['partitions'][3].update(partuuid='other')))
        self.assertIn('/dev/vda4', text)
        self.assertIn('partuuid', text)


class WriterBinding(unittest.TestCase):
    def prepared_run(self, fail_on_check):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        calls = []
        checks = []
        def recheck(relaxed):
            checks.append(relaxed)
            if len(checks) == fail_on_check:
                raise SystemExit('The disks changed')
        with tempfile.TemporaryDirectory() as folder, patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)), \
                patch.object(m, 'progress'), patch.object(m, 'blkid_uuid', return_value='1234-5678'):
            try:
                m.mount_prepared(plan, Path(folder), recheck)
            except SystemExit:
                pass
        return calls

    def test_every_write_uses_the_pinned_paths(self):
        calls = self.prepared_run(0)
        flat = [' '.join(call) for call in calls]
        self.assertTrue(any(line.startswith('wipefs --all /dev/disk/by-diskseq/7-part4') for line in flat))
        self.assertTrue(any(line.startswith('mkfs.btrfs') and line.endswith('/dev/disk/by-diskseq/7-part4') for line in flat))
        self.assertTrue(any(line.endswith('/dev/disk/by-diskseq/7-part1' + ' ' + line.split()[-1]) and 'umask=0077' in line for line in flat))
        for line in flat:
            self.assertNotIn('/dev/vda', line)

    def test_changed_identity_stops_before_the_next_destructive_step(self):
        self.assertFalse(any(call[0] in ('wipefs', 'mkfs.btrfs') for call in self.prepared_run(1)))
        calls = self.prepared_run(2)
        self.assertTrue(any(call[0] == 'wipefs' for call in calls))
        self.assertFalse(any(call[0] == 'mkfs.btrfs' for call in calls))

    def test_created_layout_must_be_on_the_reviewed_disk(self):
        plan = m.build_plan(whole(), inventory(disk()))
        def layout(parent='/dev/vda', seq=7, labels=('disk-oninixab-ESP', 'disk-oninixab-root')):
            parts = [dict(part(f'/dev/vda{i + 1}', GB), partlabel=label, parent=parent) for i, label in enumerate(labels)]
            return inventory(disk(diskseq=seq, partitions=parts))
        def resolved(path):
            return {'disk-oninixab-ESP': '/dev/vda1', 'disk-oninixab-root': '/dev/vda2'}[Path(path).name]
        with patch.object(m, 'read_inventory', return_value=layout()), \
                patch.object(Path, 'exists', return_value=True), \
                patch.object(Path, 'resolve', autospec=True, side_effect=lambda self: Path(resolved(self))):
            m.verify_created_layout(plan, 'oninixab', False)
            for bad in (layout(seq=9), layout(labels=('x', 'y')), layout(labels=('disk-oninixab-ESP',))):
                with patch.object(m, 'read_inventory', return_value=bad), self.assertRaises(m.PlanError):
                    m.verify_created_layout(plan, 'oninixab', False)

    def test_stale_label_on_another_disk_is_refused(self):
        plan = m.build_plan(whole(), inventory(disk()))
        parts = [dict(part(f'/dev/vda{i + 1}', GB), partlabel=label)
                 for i, label in enumerate(('disk-oninixab-ESP', 'disk-oninixab-root'))]
        inv = inventory(disk(partitions=parts))
        with patch.object(m, 'read_inventory', return_value=inv), patch.object(Path, 'exists', return_value=True), \
                patch.object(Path, 'resolve', autospec=True, side_effect=lambda self: Path('/dev/vdb1')):
            with self.assertRaises(m.PlanError):
                m.verify_created_layout(plan, 'oninixab', False)


class Inventory(unittest.TestCase):
    def test_lsblk_conversion(self):
        data = {'blockdevices': [
            {'name': 'vda', 'path': '/dev/vda', 'size': '64000000000', 'model': 'QEMU ', 'serial': 'S1', 'wwn': 'naa.5',
             'type': 'disk', 'ro': False, 'mountpoints': [None], 'pttype': 'gpt', 'fstype': None,
             'children': [
                 {'path': '/dev/vda1', 'size': '104857600', 'type': 'part', 'mountpoints': [None], 'start': '2048',
                  'fstype': 'vfat', 'label': 'SYSTEM', 'uuid': 'AB', 'partuuid': 'AA-BB',
                  'parttype': ESP.upper(), 'partlabel': 'EFI'},
                 {'path': '/dev/vda2', 'size': '100000000000', 'type': 'part', 'mountpoints': ['/mnt'],
                  'fstype': 'ext4', 'partuuid': 'cc', 'parttype': LINUX}]},
            {'name': 'zram0', 'path': '/dev/zram0', 'size': '5000000000', 'type': 'disk', 'mountpoints': ['[SWAP]']},
            {'name': 'vdb', 'path': '/dev/vdb', 'size': '3000000000', 'type': 'disk', 'mountpoints': [None],
             'fstype': 'iso9660', 'children': []},
            {'name': 'sr0', 'path': '/dev/sr0', 'size': '1', 'type': 'rom', 'mountpoints': [None]}]}
        inv = m.inventory_from_lsblk(data, lambda path: 3, lambda path: [], lambda path: ['vfat'])
        self.assertEqual([d['path'] for d in inv], ['/dev/vda', '/dev/vdb'])
        self.assertEqual(inv[0]['diskseq'], 3)
        self.assertEqual(inv[0]['model'], 'QEMU')
        self.assertEqual(inv[0]['wwn'], 'naa.5')
        self.assertTrue(inv[0]['mounted'])
        self.assertFalse(inv[0]['live'])
        self.assertTrue(inv[1]['live'])
        self.assertEqual(inv[0]['partitions'][0]['parttype'], ESP)
        self.assertEqual(inv[0]['partitions'][0]['start'], 2048)
        self.assertEqual(inv[0]['partitions'][0]['parent'], '/dev/vda')
        self.assertEqual(inv[0]['partitions'][0]['number'], 1)
        self.assertTrue(inv[0]['partitions'][1]['mounted'])

    def test_live_source_marks_its_disk(self):
        data = {'blockdevices': [{'name': 'sda', 'path': '/dev/sda', 'size': '64000000000', 'type': 'disk',
                                  'mountpoints': [None], 'children': []}]}
        self.assertTrue(m.inventory_from_lsblk(data, live_sources=['/dev/sda'])[0]['live'])
        labelled = {'blockdevices': [{'name': 'sda', 'path': '/dev/sda', 'size': '64000000000', 'type': 'disk',
                                      'mountpoints': [None], 'children': [
                                          {'path': '/dev/sda2', 'size': '1', 'type': 'part', 'mountpoints': [None],
                                           'label': 'oninix-27.05-x86_64', 'fstype': 'vfat'}]}]}
        self.assertTrue(m.inventory_from_lsblk(labelled)[0]['live'])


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
        text = m.settings(self.ANSWERS, plan)
        for line in ('boot.loader.efi.efiSysMountPoint = "/boot/efi";', 'boot.loader.grub.useOSProber = true;',
                     'boot.loader.efi.canTouchEfiVariables = true;', 'boot.loader.grub.efiInstallAsRemovable = false;'):
            self.assertIn(line, text)
        self.parse(text)

    def test_disko_configs_parse_and_share_the_name(self):
        for text in (m.disko_config('/dev/disk/by-diskseq/7', True, None, 'oninixab12'),
                     m.disko_config('/dev/nvme0n1', False)):
            self.parse(text)
        self.assertIn('disko.devices.disk.oninixab12 =', m.disko_config('/dev/vda', False, None, 'oninixab12'))
        self.assertIn('disko.devices.disk.main =', m.disko_config('/dev/vda', False))

    def test_filesystems_module(self):
        text = m.filesystems_module('1111-2222-3333', 'AAAA-BBBB')
        self.parse(text)
        for mount in ('"/"', '"/home"', '"/nix"', '"/boot/efi"'):
            self.assertIn(f'fileSystems.{mount}', text)
        self.assertEqual(text.count('fileSystems.'), 4)
        self.assertIn('swapDevices = [ ];', text)
        self.assertIn('"compress=zstd"', text)
        self.assertIn('/dev/disk/by-uuid/AAAA-BBBB', text)
        with self.assertRaises(m.PlanError):
            m.filesystems_module('"; evil', 'AAAA-BBBB')

    def test_strip_swap(self):
        generated = 'x = 1;\n  swapDevices =\n    [ { device = "/dev/disk/by-uuid/zz"; }\n    ];\n  y = 2;\n'
        self.assertIn('swapDevices = [ ];', m.strip_swap(generated))
        self.assertNotIn('by-uuid/zz', m.strip_swap(generated))
        self.assertEqual(m.strip_swap('nothing here'), 'nothing here')
        with self.assertRaises(m.PlanError):
            m.strip_swap('swapDevices = [ ]; swapDevices = [ ];')


class Validation(unittest.TestCase):
    GOOD = dict(Settings.ANSWERS, mode='whole', timezone='UTC', layout='us')

    def check(self, **change):
        m.validate_answers({**self.GOOD, **change}, reserved_users=set(), zones={'UTC', 'Europe/Berlin'})

    def test_good(self):
        self.check()
        self.check(timezone='Europe/Berlin', features=[], keep_static_ethernet=True)

    def test_typed_schema(self):
        bad = {'user': 'Bad Name', 'hostname': '-x', 'gpu': 'matrox', 'features': ['nope'],
               'laptop': 'yes', 'encrypt': 'false', 'layout': 'xx', 'timezone': 'Mars/Base',
               'fullname': 'a:b', 'mode': 'other', 'device': 'vda',
               'confirm_format_root': 'true', 'keep_static_ethernet': 1}
        for key, value in bad.items():
            with self.subTest(key), self.assertRaises(m.PlanError):
                self.check(**{key: value})
        for value in ('line\nbreak', 'tab\t', 'nul\0', ''):
            with self.subTest(repr(value)), self.assertRaises(m.PlanError):
                self.check(fullname=value)
        with self.assertRaises(m.PlanError):
            self.check(features=['gaming', 'gaming'])
        with self.assertRaises(m.PlanError):
            m.validate_answers(self.GOOD, reserved_users={'demo'}, zones={'UTC'})

    def test_secrets(self):
        self.check(password='abcd', luks='')
        for value in ('abc', 'a\nb', '', 'x' * 600, 'a\rb'):
            with self.subTest(repr(value)), self.assertRaises(m.PlanError):
                self.check(password=value)
        with self.assertRaises(m.PlanError):
            self.check(encrypt=True, luks='x\ny12')


class Backend(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        patcher = patch.object(m, 'SECRET_ROOT', self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def secret(self, text='hunter2\n', mode=0o600, name='secret'):
        path = self.root / name
        path.write_text(text)
        os.chmod(path, mode)
        return path

    def test_secret_is_read_and_deleted(self):
        path = self.secret()
        self.assertEqual(m.open_secret(path), 'hunter2')
        self.assertFalse(path.exists())

    def test_secret_rules(self):
        refused = {
            'mode': self.secret(mode=0o644, name='a'),
            'multi line': self.secret('one\ntwo\n', name='b'),
            'empty': self.secret('\n', name='c'),
            'too big': self.secret('x' * 2000, name='d'),
            'short': self.secret('ab\n', name='e'),
            'outside': Path('/etc/hostname'),
            'dotdot': self.root / 'sub' / '..' / 'secret',
        }
        (self.root / 'sub').mkdir()
        for name, path in refused.items():
            with self.subTest(name), self.assertRaises(m.PlanError):
                m.open_secret(path)

    def test_symlinks_and_fifo_are_refused(self):
        real = self.secret(name='real')
        (self.root / 'link').symlink_to(real)
        with self.assertRaises(m.PlanError):
            m.open_secret(self.root / 'link')
        (self.root / 'realdir').mkdir()
        (self.root / 'realdir' / 'secret').write_text('abcdef\n')
        os.chmod(self.root / 'realdir' / 'secret', 0o600)
        (self.root / 'linkdir').symlink_to(self.root / 'realdir')
        with self.assertRaises(m.PlanError):
            m.open_secret(self.root / 'linkdir' / 'secret')
        os.mkfifo(self.root / 'fifo', 0o600)
        with self.assertRaises(m.PlanError):
            m.open_secret(self.root / 'fifo')

    def test_secrets_never_in_answers(self):
        path = self.root / 'a.json'
        path.write_text(json.dumps({'password': 'x'}))
        with self.assertRaises(m.PlanError):
            m.load_answers(path)

    def test_unknown_keys_and_malformed_json(self):
        path = self.root / 'a.json'
        for text in ('not json', '[]', json.dumps({'surprise': 1})):
            path.write_text(text)
            with self.subTest(text), self.assertRaises(m.PlanError):
                m.load_answers(path, secrets_wanted=False)

    def test_load_answers_reads_secret_files(self):
        password = self.secret('pass1234\n', name='pw')
        answers = dict(Validation.GOOD, mode='whole', user='tester', password_file=str(password))
        path = self.root / 'a.json'
        path.write_text(json.dumps(answers))
        with patch.object(m, 'known_timezones', return_value={'UTC'}), patch.object(m.pwd, 'getpwall', return_value=[]):
            loaded = m.load_answers(path)
        self.assertEqual(loaded['password'], 'pass1234')
        self.assertFalse(password.exists())

    def test_plan_errors_are_json(self):
        path = self.root / 'a.json'
        path.write_text('{}')
        with patch('builtins.print') as printed, self.assertRaises(SystemExit):
            m.backend_plan(str(path))
        self.assertIn('"error"', printed.call_args[0][0])

    def test_inventory_json(self):
        with patch.object(m, 'read_inventory', return_value=inventory(disk())), patch.object(m, 'detect_gpu', return_value='none'), \
                patch.object(m, 'detect_laptop', return_value=False), patch.object(m, 'detect_virt', return_value='kvm'):
            self.assertEqual(json.loads(json.dumps(m.full_inventory()))['gpu'], 'none')


if __name__ == '__main__':
    unittest.main()
