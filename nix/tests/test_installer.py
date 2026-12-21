import copy
import hashlib
import io
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('ONINIX_TEMPLATE', str(ROOT / 'nix/template'))
spec = importlib.util.spec_from_file_location('installer', ROOT / 'nix/installer/oninix-installer.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class NoAutomountChange:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

REAL_INHIBIT = m.AutomountInhibit
REAL_EDITOR_SCAN = m.running_partition_editors
m.AutomountInhibit = NoAutomountChange
m.running_partition_editors = lambda proc=None: []

GB = 10**9
ESP = m.ESP_TYPE
LINUX = m.LINUX_TYPE
MSDATA = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'

def part(path, size, fstype='', label='', parttype=LINUX, uuid=None, mounted=False, parent='/dev/vda', esp=None):
    name = path.rsplit('/', 1)[1]
    result = {'path': path, 'number': int(name[-1]), 'parent': parent, 'start': 0,
              'ro': False, 'size': size, 'fstype': fstype, 'label': label, 'uuid': uuid if uuid is not None else f'uuid-{name}',
              'partuuid': f'partuuid-{name}', 'parttype': parttype, 'partlabel': '', 'mounted': mounted,
              'holders': [], 'signatures': [fstype] if fstype else [], 'members': 1}
    if esp is not None:
        result['esp'] = esp
    return result

def disk(path='/dev/vda', size=512 * GB, partitions=(), pttype='gpt', diskseq=7, mounted=False,
         model='Test Disk', serial='SN123', ro=False, wwn='', live=False, holders=()):
    parts = layout(list(partitions))
    return {'path': path, 'model': model, 'serial': serial, 'wwn': wwn, 'size': size, 'diskseq': diskseq,
            'ro': ro, 'pttype': pttype, 'fstype': '', 'mounted': mounted, 'holders': list(holders),
            'live': live, 'removable': False, 'usb': False, 'signatures': [], 'members': 1,
            'table': table_of(parts, size), 'partitions': parts}

def layout(parts):
    cursor = 2048
    for item in parts:
        if not item['start']:
            item['start'] = cursor
        cursor = item['start'] + item['size'] // 512 + 2048
        cursor += (-cursor) % 2048
    return parts

def table_of(parts, size):
    return {'label': 'gpt', 'id': 'diskguid', 'first': 2048, 'last': size // 512 - 34,
            'extents': [{'start': item['start'], 'size': item['size'] // 512, 'uuid': item['partuuid'],
                         'type': item['parttype']} for item in parts]}

GOOD_ESP = {'free': 90 * 10**6, 'dirs': ['boot', 'microsoft']}

def windows_disk(**kwargs):
    return disk(partitions=[
        part('/dev/vda1', 100 * 10**6, 'vfat', 'SYSTEM', ESP, uuid='AAAA-BBBB', esp=dict(GOOD_ESP)),
        part('/dev/vda2', 16 * 10**6, parttype='e3c9e316-0b5c-4db8-817d-f92df00215ae'),
        part('/dev/vda3', 200 * GB, 'ntfs', 'Windows', MSDATA),
        part('/dev/vda4', 100 * GB),
    ], **kwargs)

def inventory(*disks):
    return {'uefi': True, 'boot_id': 'boot-1', 'live_uncertain': False, 'disks': list(disks)}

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
                                           'esp_disk': '/dev/disk/by-diskseq/7',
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
            'esp has this loader folder': esp_info(dirs=['oninix-' + m.derive_loader(inventory(windows_disk()), windows_disk(), {'partuuid': 'partuuid-vda4'})[7:].lower()]),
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
            'start': lambda d: d['partitions'][3].update(start=d['partitions'][3]['start'] + 2048),
            'ntfs untouched partition': lambda d: d['partitions'][2].update(size=d['partitions'][2]['size'] - 512 * 2048),
            'esp free': lambda d: d['partitions'][0]['esp'].update(free=80 * 10**6),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                other = copy.deepcopy(inv)
                mutate(other['disks'][0])
                other['disks'][0]['table'] = table_of(other['disks'][0]['partitions'], other['disks'][0]['size'])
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
                patch.object(m, 'load_secrets') as secrets_read, patch.object(m, 'wait_for_network'), \
                patch.object(m, 'execute') as execute, patch('builtins.print'):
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

    def changed(self, mutate, skip=()):
        inv = copy.deepcopy(self.inv)
        mutate(inv['disks'][0])
        return m.plan_changes(self.plan, inv, skip)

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
            'new ntfs on the root': lambda d: d['partitions'][3].update(fstype='ntfs', signatures=['ntfs']),
            'esp uuid': lambda d: d['partitions'][0].update(uuid='CCCC-DDDD'),
            'mounted': lambda d: d['partitions'][2].update(mounted=True),
            'holders': lambda d: d['partitions'][2].update(holders=['dm-0']),
            'holders unreadable': lambda d: d['partitions'][2].update(holders=None),
            'partition read-only': lambda d: d['partitions'][2].update(ro=True),
            'disk mounted': lambda d: d.update(mounted=True),
            'raw disk signature': lambda d: d.update(signatures=['ext4']),
            'removable flag': lambda d: d.update(removable=True),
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

    def test_skip_only_covers_the_named_partition(self):
        self.assertEqual(self.changed(lambda d: d['partitions'][3].update(fstype='btrfs', uuid='new'),
                                      skip=('/dev/vda4',)), [])
        self.assertTrue(self.changed(lambda d: d['partitions'][0].update(uuid='new'), skip=('/dev/vda4',)))
        self.assertTrue(self.changed(lambda d: d.update(diskseq=9), skip=('/dev/vda4',)))

    def test_message_names_the_change(self):
        text = '; '.join(self.changed(lambda d: d['partitions'][3].update(partuuid='other')))
        self.assertIn('/dev/vda4', text)
        self.assertIn('partuuid', text)

class PlanId(unittest.TestCase):
    def digest(self, answers=None, inv=None):
        return m.build_plan(answers or whole(), inv or inventory(disk()))['digest']

    def base(self, **extra):
        fields = dict(fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none', laptop=False,
                      features=['coding'])
        fields.update(extra)
        return whole(**fields)

    def test_boot_session_is_covered(self):
        other = inventory(disk())
        other['boot_id'] = 'boot-2'
        self.assertNotEqual(self.digest(inv=inventory(disk())), self.digest(inv=other))

    def test_whole_disk_signature_state_is_covered(self):
        raw = disk()
        raw['signatures'] = ['ext4']
        self.assertNotEqual(self.digest(inv=inventory(disk())), self.digest(inv=inventory(raw)))

    def test_every_normalized_answer_is_covered(self):
        first = self.digest(self.base())
        changes = {'fullname': 'B', 'user': 'b', 'hostname': 'x', 'timezone': 'Europe/Berlin', 'layout': 'us,ru',
                   'gpu': 'amd', 'laptop': True, 'features': ['gaming'], 'encrypt': True,
                   'keep_static_ethernet': True}
        for key, value in changes.items():
            with self.subTest(key):
                self.assertNotEqual(first, self.digest(self.base(**{key: value})))

    def test_feature_order_and_unrelated_fields_do_not_matter(self):
        one = self.digest(self.base(features=['coding', 'gaming']))
        two = self.digest(self.base(features=['gaming', 'coding'], virt='kvm', password_file='/run/x'))
        self.assertEqual(one, two)

    def test_static_ethernet_is_fingerprinted(self):
        none = self.digest(self.base())
        flag = self.digest(self.base(keep_static_ethernet=True))
        one = self.digest(self.base(wired_profiles=[('u', 'eth0', b'address=1')]))
        other = self.digest(self.base(wired_profiles=[('u', 'eth0', b'address=2')]))
        self.assertEqual(len({none, flag, one, other}), 4)
        self.assertEqual(one, self.digest(self.base(wired_profiles=[('u', 'eth0', b'address=1')])))

    def test_loader_id_is_derived_and_covered(self):
        plan = m.build_plan(whole(), inventory(disk()))
        self.assertRegex(plan['loader'], r'^OniNix-[0-9a-f]{8}$')
        other = inventory(disk())
        other['boot_id'] = 'boot-2'
        self.assertNotEqual(plan['loader'], m.build_plan(whole(), other)['loader'])

    def test_contradictory_confirmation_fields_are_rejected(self):
        for answers in (whole(confirm_format_root=False), whole(confirm_format_root=True),
                        whole(root_partition='/dev/vda4'), prepared(device='/dev/vda'),
                        prepared(confirm_format_root='yes')):
            with self.subTest(answers), self.assertRaises(m.PlanError):
                m.build_plan(answers, inventory(windows_disk()))

class Probes(unittest.TestCase):
    def test_unreadable_probes_are_refusals(self):
        for change in ({'holders': None}, {'signatures': ['unreadable']}):
            d = disk(partitions=[dict(part('/dev/vda1', 100 * GB), **change)])
            with self.subTest(change), self.assertRaises(m.PlanError):
                m.build_plan(whole(), inventory(d))
            d = disk()
            d.update(change)
            with self.subTest(change, level='disk'), self.assertRaises(m.PlanError):
                m.build_plan(whole(), inventory(d))

    def test_filesystem_spanning_other_disks_is_refused(self):
        mine = disk('/dev/vda', partitions=[part('/dev/vda1', 100 * GB, 'btrfs', uuid='shared')])
        theirs = disk('/dev/vdb', diskseq=8, partitions=[part('/dev/vdb1', 100 * GB, 'btrfs', uuid='shared', parent='/dev/vdb')])
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(whole(), inventory(mine, theirs))
        self.assertIn('spans', str(caught.exception))
        alone = disk('/dev/vda', partitions=[part('/dev/vda1', 100 * GB, 'btrfs', uuid='solo')])
        m.build_plan(whole(), inventory(alone, theirs))

    def test_read_only_partition_is_refused(self):
        d = disk(partitions=[dict(part('/dev/vda1', 100 * GB), ro=True)])
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(), inventory(d))
        e = windows_disk()
        e['partitions'][3]['ro'] = True
        with self.assertRaises(m.PlanError):
            m.build_plan(prepared(), inventory(e))

class LiveMedium(unittest.TestCase):
    DATA = {'blockdevices': [
        {'name': 'sda', 'path': '/dev/sda', 'size': '64000000000', 'type': 'disk', 'mountpoints': [None], 'children': []},
        {'name': 'sdb', 'path': '/dev/sdb', 'size': '64000000000', 'type': 'disk', 'mountpoints': [None], 'children': []},
        {'name': 'sdc', 'path': '/dev/sdc', 'size': '64000000000', 'type': 'disk', 'mountpoints': [None], 'children': []}]}

    def test_copy_to_ram_hides_removable_and_usb_disks(self):
        inv = m.inventory_from_lsblk(self.DATA, lambda p: 1, uncertain=True,
                                     removable=lambda p: p == '/dev/sdb', usb=lambda p: p == '/dev/sdc')
        self.assertEqual([d['live'] for d in inv], [False, True, True])

    def test_unknown_removable_state_counts_as_removable_when_uncertain(self):
        inv = m.inventory_from_lsblk(self.DATA, lambda p: 1, uncertain=True, removable=lambda p: None)
        self.assertTrue(all(d['live'] for d in inv))

    def test_certain_medium_hides_only_itself(self):
        inv = m.inventory_from_lsblk(self.DATA, lambda p: 1, live_sources=['/dev/sdb'])
        self.assertEqual([d['live'] for d in inv], [False, True, False])

    def test_walks_partitions_device_mapper_and_loop_to_the_physical_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'dev/sdb/sdb2').mkdir(parents=True)
            (root / 'dev/sdb/sdb2/partition').write_text('2')
            (root / 'dev/dm-0/slaves').mkdir(parents=True)
            (root / 'dev/dm-0/slaves/sdb2').symlink_to(root / 'dev/sdb/sdb2')
            (root / 'dev/loop0/loop').mkdir(parents=True)
            (root / 'dev/loop0/loop/backing_file').write_text('/iso/nix-store.squashfs\n')
            (root / 'class').mkdir()
            for name, target in (('sdb', 'dev/sdb'), ('sdb2', 'dev/sdb/sdb2'), ('dm-0', 'dev/dm-0'), ('loop0', 'dev/loop0')):
                (root / 'class' / name).symlink_to(root / target)
            with patch.object(m, 'sys_block', side_effect=lambda name: root / 'class' / name):
                self.assertEqual(m.physical_disks('sdb2'), {'sdb'})
                self.assertEqual(m.physical_disks('dm-0'), {'sdb'})
                with patch.object(subprocess, 'run') as run:
                    run.return_value.stdout = '/dev/sdb2\n'
                    self.assertEqual(m.physical_disks('loop0'), {'sdb'})
                    run.return_value.stdout = 'tmpfs\n'
                    self.assertEqual(m.physical_disks('loop0'), set())

    def test_cmdline_copytoram_with_unknown_source_is_uncertain(self):
        with patch.object(Path, 'read_text', return_value='quiet copytoram'), \
                patch.object(subprocess, 'run') as run:
            run.return_value.stdout = ''
            self.assertEqual(m.medium_state()[1], 'ram_unresolved')
            run.return_value.stdout = 'tmpfs'
            self.assertEqual(m.medium_state()[1], 'ram_unresolved')

class Geometry(unittest.TestCase):
    def table(self, d, **change):
        table = copy.deepcopy(d['table'])
        table.update(change)
        d['table'] = table
        return d

    def refuse(self, d, text):
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(prepared(), inventory(d))
        self.assertIn(text, str(caught.exception))

    def test_root_inside_a_larger_extent_is_refused(self):
        d = windows_disk()
        big = d['partitions'][2]
        d['partitions'][3].update(start=big['start'] + 2048, size=10 * GB)
        d['table'] = table_of(d['partitions'], d['size'])
        self.refuse(d, 'overlap')

    def test_overlapping_table_entries_are_refused_even_if_the_kernel_agrees(self):
        d = windows_disk()
        d['partitions'][1]['size'] = d['partitions'][2]['start'] * 512
        d['table'] = table_of(d['partitions'], d['size'])
        self.refuse(d, 'overlap')

    def test_out_of_bounds_entry_is_refused(self):
        d = windows_disk()
        d['partitions'][3].update(size=d['size'])
        d['table'] = table_of(d['partitions'], d['size'])
        self.refuse(d, 'out of bounds')
        e = windows_disk()
        e['table']['extents'][0]['start'] = 10
        e['partitions'][0]['start'] = 10
        self.refuse(e, 'out of bounds')

    def test_kernel_view_must_equal_the_on_disk_table(self):
        d = windows_disk()
        d['table']['extents'].pop(1)
        self.refuse(d, "kernel's partition list differs")
        e = windows_disk()
        e['table']['extents'][3]['size'] += 2048
        self.refuse(e, 'differs')
        f = windows_disk()
        f['table']['extents'][3]['uuid'] = 'other'
        self.refuse(f, 'exactly one on-disk table entry')

    def test_unreadable_table_is_refused(self):
        d = windows_disk()
        d['table'] = None
        self.refuse(d, 'could not be read')

    def test_good_table_passes(self):
        m.build_plan(prepared(), inventory(windows_disk()))

    def test_btrfs_member_count_comes_from_the_superblock(self):
        for members in (2, None, 0):
            d = disk(partitions=[dict(part('/dev/vda1', 100 * GB, 'btrfs', uuid='solo'), members=members)])
            with self.subTest(members), self.assertRaises(m.PlanError) as caught:
                m.build_plan(whole(), inventory(d))
            self.assertIn('member', str(caught.exception))
        m.build_plan(whole(), inventory(disk(partitions=[part('/dev/vda1', 100 * GB, 'btrfs', uuid='solo')])))

    def test_superblock_reader(self):
        with patch.object(subprocess, 'run') as run:
            run.return_value.stdout = 'csum_type\t0\nnum_devices\t2\nsectorsize\t4096\n'
            self.assertEqual(m.btrfs_members('/dev/x'), 2)
            run.return_value.stdout = ''
            self.assertIsNone(m.btrfs_members('/dev/x'))

class Ancestry(unittest.TestCase):
    def build(self, root):
        sys_class = root / 'class'
        sys_class.mkdir()
        devices = root / 'devices'
        (devices / 'sda/sda1').mkdir(parents=True)
        (devices / 'sda/slaves').mkdir()
        (devices / 'sda/sda1/partition').write_text('1')
        (devices / 'sda/sda1/slaves').mkdir()
        (devices / 'sdb').mkdir()
        (devices / 'sdb/slaves').mkdir()
        (devices / 'loop0/slaves').mkdir(parents=True)
        (devices / 'loop0/loop').mkdir()
        (devices / 'loop0/loop/backing_file').write_text('/iso/nix-store.squashfs\n')
        (devices / 'dm-0/slaves').mkdir(parents=True)
        (devices / 'dm-0/slaves/sda1').symlink_to(devices / 'sda/sda1')
        (devices / 'dm-1/slaves').mkdir(parents=True)
        (devices / 'dm-1/slaves/dm-0').symlink_to(devices / 'dm-0')
        for name, target in (('sda', 'sda'), ('sda1', 'sda/sda1'), ('sdb', 'sdb'), ('loop0', 'loop0'),
                             ('dm-0', 'dm-0'), ('dm-1', 'dm-1')):
            (sys_class / name).symlink_to(devices / target)
        return sys_class

    def walk(self, name, backing_source=''):
        with tempfile.TemporaryDirectory() as folder:
            sys_class = self.build(Path(folder))
            with patch.object(m, 'sys_block', side_effect=lambda n: sys_class / n), patch.object(subprocess, 'run') as run:
                run.return_value.stdout = backing_source
                return m.physical_disks(name)

    def test_plain_disk_with_an_empty_slaves_directory_is_its_own_physical_disk(self):
        self.assertEqual(self.walk('sdb'), {'sdb'})
        self.assertEqual(self.walk('sda'), {'sda'})

    def test_partition_resolves_to_its_parent_disk(self):
        self.assertEqual(self.walk('sda1'), {'sda'})

    def test_device_mapper_chain_resolves_through_slaves(self):
        self.assertEqual(self.walk('dm-0'), {'sda'})
        self.assertEqual(self.walk('dm-1'), {'sda'})

    def test_loop_device_follows_its_backing_file_to_the_filesystem_device(self):
        self.assertEqual(self.walk('loop0', '/dev/sda1\n'), {'sda'})
        self.assertEqual(self.walk('loop0', '/dev/sdb[/iso]\n'), {'sdb'})
        self.assertEqual(self.walk('loop0', 'tmpfs\n'), set())
        self.assertEqual(self.walk('loop0', ''), set())

    def test_unknown_device_resolves_to_nothing(self):
        self.assertEqual(self.walk('nvme9n9'), set())

    def test_boot_record_and_mounts_are_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            record = Path(folder) / 'rec'
            record.write_text('/dev/sdb1\n7\t4000\tSER1\tWWN1\n')
            with patch.object(m, 'BOOT_RECORD', record), patch.object(subprocess, 'run') as run:
                run.return_value.stdout = '/dev/loop0\n'
                recorded, sources, malformed = m.boot_sources()
        self.assertFalse(malformed)
        self.assertEqual(recorded, [{'seq': 7, 'size': 4000, 'serial': 'SER1', 'wwn': 'WWN1'}])
        self.assertEqual(sources, ['/dev/sdb1', '/dev/loop0', '/dev/loop0'])

    def test_record_parser_ignores_junk(self):
        self.assertEqual(m.parse_boot_record('junk\n\t\nx\ty\n'), ([], [], True))
        self.assertEqual(m.parse_boot_record('3\t100')[0], [{'seq': 3, 'size': 100, 'serial': '', 'wwn': ''}])
        self.assertTrue(m.parse_boot_record('3\t100\nbroken\n')[2])
        self.assertTrue(m.parse_boot_record('3\t0\n')[2])
        self.assertEqual(m.parse_boot_record('/dev/sdb1\n\n'), ([], ['/dev/sdb1'], False))

    def test_recorded_disks_are_excluded_by_sequence_and_size(self):
        data = {'blockdevices': [{'name': 'sda', 'path': '/dev/sda', 'size': str(512 * 4000), 'type': 'disk',
                                  'mountpoints': [None], 'children': []},
                                 {'name': 'sdb', 'path': '/dev/sdb', 'size': str(512 * 4000), 'type': 'disk',
                                  'mountpoints': [None], 'children': []}]}
        seqs = {'/dev/sda': 7, '/dev/sdb': 8}
        inv = m.inventory_from_lsblk(data, lambda path: seqs[path], recorded=[{'seq': 7, 'size': 4000}])
        self.assertEqual([d['live'] for d in inv], [True, False])
        inv = m.inventory_from_lsblk(data, lambda path: seqs[path], recorded=[{'seq': 7, 'size': 4001}])
        self.assertEqual([d['live'] for d in inv], [True, False])

    def test_resolved_record_under_copy_to_ram_is_certain(self):
        with patch.object(Path, 'read_text', return_value='quiet copytoram'), \
                patch.object(m, 'boot_sources', return_value=([{'seq': 7, 'size': 4000}], [], False)):
            self.assertEqual(m.medium_state(), (set(), 'resolved', [{'seq': 7, 'size': 4000}]))
        with patch.object(Path, 'read_text', return_value='quiet copytoram'), patch.object(m, 'boot_sources', return_value=([], [], False)):
            self.assertEqual(m.medium_state(), (set(), 'ram_unresolved', []))
        with patch.object(Path, 'read_text', return_value='quiet copytoram'), \
                patch.object(m, 'boot_sources', return_value=([{'seq': 7, 'size': 4000}], [], True)):
            self.assertEqual(m.medium_state()[1], 'ram_unresolved')
        with patch.object(Path, 'read_text', return_value='quiet'), patch.object(m, 'boot_sources', return_value=([], [], False)):
            self.assertEqual(m.medium_state(), (set(), 'boot_unresolved', []))

class Confirmations(unittest.TestCase):
    def test_unresolved_copy_to_ram_needs_the_serial_tail(self):
        inv = inventory(disk(serial='SN1234567'))
        inv['live_uncertain'] = True
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(whole(), inv)
        self.assertIn('last 4 characters', str(caught.exception))
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(confirm_serial_tail='0000'), inv)
        plan = m.build_plan(whole(confirm_serial_tail='4567'), inv)
        self.assertTrue(plan['serial_confirmed'])
        self.assertTrue(m.build_plan(whole(confirm_serial_tail='4567'), inv)['digest'])
        no_serial = inventory(disk(serial=''))
        no_serial['live_uncertain'] = True
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(confirm_serial_tail=''), no_serial)

    def test_certain_medium_needs_no_confirmation(self):
        self.assertFalse(m.build_plan(whole(), inventory(disk()))['serial_confirmed'])

    def test_missing_boot_id_refuses(self):
        inv = inventory(disk())
        inv['boot_id'] = ''
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(), inv)

    def test_unconfirmed_root_is_refused_before_secrets_are_read(self):
        answers = dict(prepared(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[])
        del answers['confirm_format_root']
        inv = inventory(windows_disk())
        digest = m.build_plan(answers, inv)['digest']
        with patch.object(m, 'load_answers', return_value=answers), patch.object(m, 'read_inventory', return_value=inv), \
                patch.object(m, 'load_secrets') as secrets_read, patch.object(m, 'wait_for_network'), \
                patch.object(m, 'execute') as execute, patch('builtins.print') as printed:
            with self.assertRaises(SystemExit):
                m.backend_apply('x.json', digest)
        secrets_read.assert_not_called()
        execute.assert_not_called()
        self.assertIn('not confirmed', printed.call_args[0][0])

    def test_secrets_are_consumed_only_after_the_fresh_plan_check(self):
        order = []
        plan = m.build_plan(whole(), inventory(disk()))
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        plan = m.build_plan(answers, inventory(disk()))
        class Stop(Exception):
            pass
        def delete(a):
            order.append('delete')
        def fake_install(plan_, answers_, work, sess, guard, consume):
            order.append('install starts')
            consume()
            raise Stop
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=inventory(disk())), \
                patch.object(m, 'delete_secrets', side_effect=delete), patch.object(m, 'release_target'), \
                patch.object(m, 'make_target', return_value=Path('/nonexistent-target')), patch.object(m, 'work_directory', return_value=FakeWork()), \
                patch.object(m, 'install_to', side_effect=fake_install):
            with self.assertRaises(Stop):
                m.execute(plan, answers)
        self.assertEqual(order, ['install starts', 'delete'])
        changed = inventory(disk(serial='OTHER'))
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=changed), \
                patch.object(m, 'delete_secrets') as deleted:
            with self.assertRaises(SystemExit):
                m.execute(plan, answers)
        deleted.assert_not_called()

    def test_failures_after_the_first_wipe_say_the_disk_was_changed(self):
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        plan = m.build_plan(answers, inventory(disk()))
        def broken(plan_, answers_, work, sess, guard, consume):
            sess.destructive, sess.stage = True, 'formatting the new partitions'
            raise m.PlanError('mkfs failed')
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=inventory(disk())), \
                patch.object(m, 'delete_secrets'), patch.object(m, 'release_target'), \
                patch.object(m, 'make_target', return_value=Path('/nonexistent-target')), patch.object(m, 'work_directory', return_value=FakeWork()), patch.object(m, 'install_to', side_effect=broken):
            with self.assertRaises(m.DestructiveStageFailed) as caught:
                m.execute(plan, answers)
        self.assertIn('already changed', str(caught.exception))
        self.assertIn('formatting the new partitions', str(caught.exception))
        def early(plan_, answers_, work, sess, guard, consume):
            raise m.PlanError('before any write')
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=inventory(disk())), \
                patch.object(m, 'delete_secrets'), patch.object(m, 'release_target'), \
                patch.object(m, 'make_target', return_value=Path('/nonexistent-target')), patch.object(m, 'work_directory', return_value=FakeWork()), patch.object(m, 'install_to', side_effect=early):
            with self.assertRaisesRegex(m.PreflightExit, "before any write"):
                m.execute(plan, answers)

class InstallRecord(unittest.TestCase):
    def sess(self, folder):
        sess = m.Session(Path(folder), False)
        sess.root_uuid, sess.root_partuuid, sess.esp_uuid, sess.esp_partuuid = 'r-uuid', 'rp', 'AAAA-BBBB', 'ep'
        sess.loader, sess.esp_mount = 'OniNix-abcd1234', '/boot/efi'
        return sess

    def test_record_is_private_and_round_trips(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'etc/nixos').mkdir(parents=True)
            sess = self.sess(folder)
            m.write_record(sess)
            path = Path(folder) / m.INSTALL_RECORD
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(m.read_record(Path(folder)), sess.identity())
            self.assertIsNone(m.read_record(Path(folder) / 'missing'))

    def test_repair_refuses_a_root_without_a_matching_record(self):
        good = '12345678-1234-1234-1234-123456789abc'
        for record in (None, {'version': 1, 'root_uuid': 'other'}, {'version': 2, 'root_uuid': good}, {'version': 1}):
            with self.subTest(record), tempfile.TemporaryDirectory() as folder, \
                    patch.object(m, 'uuid_owners', return_value=['8:2']), patch.object(m, 'open_anchor', return_value=FakeAnchor()), \
                    patch.object(m, 'close_session'), \
                    patch.object(m, 'make_target', return_value=Path(folder)), patch.object(m, 'run') as runner, \
                    patch.object(m, 'read_record', return_value=record), patch.object(m, 'release_target') as release, \
                    patch.object(Path, 'read_text', return_value=''):
                with self.assertRaises(m.PlanError) as caught:
                    m.repair_boot(good)
                self.assertIn('record', str(caught.exception))
                self.assertEqual(runner.call_args_list[0][0][0], ['mount', '-o', 'ro,rescue=nologreplay,subvol=@', '/dev/block/8:2', folder])
                self.assertEqual(runner.call_args_list[1][0][0][0], 'umount')
                release.assert_called_once()
                self.assertFalse(any('compress' in ' '.join(call[0][0]) for call in runner.call_args_list))

    def test_repair_refuses_a_btrfs_without_the_oninix_subvolume(self):
        good = '12345678-1234-1234-1234-123456789abc'
        with tempfile.TemporaryDirectory() as folder, patch.object(m, 'uuid_owners', return_value=['8:2']), \
                patch.object(m, 'open_anchor', return_value=FakeAnchor()), patch.object(m, 'close_session'), \
                patch.object(subprocess, 'run') as run, patch.object(m, 'make_target', return_value=Path(folder)), \
                patch.object(Path, 'read_text', return_value=''), patch.object(m, 'release_target') as release, \
                patch.object(m, 'run', side_effect=subprocess.CalledProcessError(32, ['mount'])):
            run.return_value.stdout = 'TYPE=btrfs\n'
            with self.assertRaises(m.PlanError) as caught:
                m.repair_boot(good)
        self.assertIn('no @ subvolume', str(caught.exception))
        release.assert_called_once()

    def test_repair_refuses_a_mounted_root_and_ambiguous_uuid(self):
        good = '12345678-1234-1234-1234-123456789abc'
        with patch.object(m, 'uuid_owners', return_value=['8:2', '8:3']), self.assertRaises(m.PlanError):
            m.repair_boot(good)
        with patch.object(m, 'uuid_owners', return_value=['8:2']), patch.object(subprocess, 'run') as run, \
                patch.object(Path, 'read_text', return_value='36 29 0:30 / /mnt rw - btrfs /dev/vda2 rw'), \
                patch.object(m.os, 'stat') as stat_:
            run.return_value.stdout = 'TYPE=btrfs\n'
            stat_.return_value.st_rdev = m.os.makedev(8, 2)
            with self.assertRaises(m.PlanError) as caught:
                m.repair_boot(good)
        self.assertIn('already mounted', str(caught.exception))

class DescriptorBinding(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.disk = self.root / 'sda'
        self.part = self.disk / 'sda2'
        self.part.mkdir(parents=True)
        for name, value in (('diskseq', '7'), ('size', str(512 * GB // 512)), ('ro', '0')):
            (self.disk / name).write_text(value)
        for name, value in (('partition', '2'), ('start', '4096'), ('size', str(2 * GB // 512)), ('ro', '0'), ('dev', '8:2')):
            (self.part / name).write_text(value)
        (self.part / 'holders').mkdir()
        self.target = {'diskseq': 7, 'size': 512 * GB, 'serial': 'SN123', 'wwn': ''}
        self.expect = {'start': 4096, 'size': 2 * GB, 'partuuid': 'guid-1', 'parttype': LINUX}
        self.probe = {'PART_ENTRY_UUID': 'GUID-1', 'PART_ENTRY_TYPE': LINUX.upper()}

    def disk_checks(self, **change):
        for key, value in change.items():
            (self.disk / key).write_text(value)
        with patch.object(m, 'block_sysfs', return_value=self.disk), patch.object(m, 'lsblk_identity', return_value=('SN123', '')):
            return m.verify_disk_handle(7, self.target)

    def test_disk_handle(self):
        self.disk_checks()
        for change in ({'diskseq': '8'}, {'size': '1'}, {'ro': '1'}):
            with self.subTest(change), self.assertRaises(m.PlanError):
                self.disk_checks(**change)
            (self.disk / 'diskseq').write_text('7')
            (self.disk / 'size').write_text(str(512 * GB // 512))
            (self.disk / 'ro').write_text('0')

    def test_replaced_device_name_is_caught_by_serial_or_missing_data(self):
        with patch.object(m, 'block_sysfs', return_value=self.disk), patch.object(m, 'lsblk_identity', return_value=('OTHER', '')):
            with self.assertRaises(m.PlanError):
                m.verify_disk_handle(7, self.target)
        (self.disk / 'diskseq').unlink()
        with self.assertRaises(m.PlanError):
            self.disk_checks()

    def test_disk_handle_refuses_a_partition(self):
        (self.disk / 'partition').write_text('1')
        with self.assertRaises(m.PlanError):
            self.disk_checks()

    def partition_checks(self, probe=None, seq=7, expect=None, mounted=(False, False)):
        with patch.object(m, 'block_sysfs', return_value=self.part), patch.object(m, 'blkid_probe', return_value=self.probe if probe is None else probe), \
                patch.object(m, 'devt_users', return_value=mounted):
            return m.verify_partition_handle(9, seq, expect or self.expect)

    def test_partition_handle(self):
        self.partition_checks()
        bad = [dict(seq=8), dict(expect={**self.expect, 'start': 1}), dict(expect={**self.expect, 'size': 1}),
               dict(probe={**self.probe, 'PART_ENTRY_UUID': 'other'}), dict(probe={**self.probe, 'PART_ENTRY_TYPE': ESP}),
               dict(probe={}), dict(mounted=(True, False)), dict(mounted=(False, True))]
        for change in bad:
            with self.subTest(change), self.assertRaises(m.PlanError):
                self.partition_checks(**change)

    def test_partition_with_holders_or_unreadable_holders_is_refused(self):
        (self.part / 'holders' / 'dm-0').write_text('')
        with self.assertRaises(m.PlanError):
            self.partition_checks()
        (self.part / 'holders' / 'dm-0').unlink()
        (self.part / 'holders').rmdir()
        with self.assertRaises(m.PlanError):
            self.partition_checks()

    def test_gpt_script_uses_our_guids_and_both_partitions(self):
        text = m.gpt_script('d', 'e', 'r')
        self.assertIn('label-id: d', text)
        self.assertIn(f'type={ESP_TYPE_UPPER}'.lower(), text.lower())
        self.assertIn('uuid=e', text)
        self.assertIn('uuid=r', text)
        self.assertEqual(text.count('type='), 2)

    def test_volume_id_and_esp_uuid(self):
        self.assertRegex(m.new_volume_id(), r'^[0-9A-F]{8}$')
        self.assertEqual(m.esp_uuid_of('AABBCCDD'), 'AABB-CCDD')

    def test_pinned_path_must_exist_for_prepared(self):
        with self.assertRaises(OSError):
            os.open('/dev/disk/by-diskseq/99999999', os.O_RDWR)

ESP_TYPE_UPPER = m.ESP_TYPE.upper()

class FakeWork:
    def __enter__(self):
        return '/nonexistent-work'

    def __exit__(self, *args):
        return False

class FakeAnchor:
    def __init__(self, fd=3, fail=None):
        self.fd, self.fail, self.checks = fd, fail, 0

    def check(self):
        self.checks += 1
        if self.fail and self.checks >= self.fail:
            raise m.DeviceGone('gone')

class StageGuards(unittest.TestCase):
    def sess(self):
        return m.Session(Path('/nonexistent-session'), False)

    def test_guard_runs_before_the_first_write(self):
        plan = m.build_plan(whole(), inventory(disk()))
        calls = []
        def guard(skip):
            raise SystemExit('changed')
        with patch.object(m, 'open_anchor', return_value=FakeAnchor()), patch.object(m, 'verify_disk_handle'), \
                patch.object(m.os, 'open', side_effect=lambda *a, **k: calls.append('open')), \
                patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args[0])):
            with self.assertRaises(SystemExit):
                m.write_whole_disk(plan, self.sess(), guard)
        self.assertEqual(calls, [])

    def test_table_phase_claims_the_disk_and_checks_the_reread(self):
        plan = m.build_plan(whole(), inventory(disk()))
        calls = []
        sess = self.sess()
        with patch.object(m, 'open_anchor', return_value=FakeAnchor()), patch.object(m, 'verify_disk_handle'), \
                patch.object(m.os, 'open', return_value=9), patch.object(m.os, 'close'), \
                patch.object(m, 'fd_devt', return_value=(8, 0)), \
                patch.object(m.fcntl, 'ioctl', side_effect=OSError(errno_busy(), 'busy')), \
                patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)):
            with self.assertRaises(m.PlanError) as caught:
                m.write_whole_disk(plan, sess, lambda skip: None)
        self.assertIn('refused the new partition table', str(caught.exception))
        self.assertEqual(calls[0][:2], ['sfdisk', '--no-reread'])
        self.assertTrue(sess.destructive)
        self.assertEqual(len(calls), 1)

    def test_dead_descriptor_stops_checked_runs(self):
        sess = self.sess()
        sess.anchors = [FakeAnchor(fail=2)]
        calls = []
        with patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)):
            with self.assertRaises(m.DeviceGone):
                m.checked_run(sess, ['mkfs.vfat', 'x'], sess.anchors)
        self.assertEqual(len(calls), 1)
        sess.anchors = [FakeAnchor(fail=1)]
        calls.clear()
        with patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)):
            with self.assertRaises(m.DeviceGone):
                m.checked_run(sess, ['mkfs.vfat', 'x'], sess.anchors)
        self.assertEqual(calls, [])

    def test_anchor_ioctls(self):
        values = {m.BLKGETDISKSEQ: 7, m.BLKGETSIZE64: 1000, m.BLKSSZGET: 512, m.BLKROGET: 0}
        def ioctl(fd, request, buffer, flag):
            struct = __import__('struct')
            fmt = '=Q' if request in (m.BLKGETDISKSEQ, m.BLKGETSIZE64) else '=i'
            buffer[:] = struct.pack(fmt, values[request])
        anchor = m.Anchor(3, 'disk', 7, 1000)
        with patch.object(m.fcntl, 'ioctl', side_effect=ioctl):
            anchor.check()
            for change in ({m.BLKGETDISKSEQ: 8}, {m.BLKGETSIZE64: 999}, {m.BLKROGET: 1}):
                saved = dict(values)
                values.update(change)
                with self.subTest(change), self.assertRaises(m.DeviceGone):
                    anchor.check()
                values.clear()
                values.update(saved)
        with patch.object(m.fcntl, 'ioctl', side_effect=OSError(19, 'No such device')):
            with self.assertRaises(m.DeviceGone):
                anchor.check()

    def test_new_table_must_match_what_was_written(self):
        big = 100 * GB // 512
        last = 2099200 + big + 100
        good = {'label': 'gpt', 'id': 'dg', 'sector': 512, 'first': 2048, 'last': last, 'extents': [
            {'start': 2048, 'size': 2097152, 'uuid': 'e', 'type': m.ESP_TYPE},
            {'start': 2099200, 'size': big + 100, 'uuid': 'r', 'type': m.LINUX_TYPE}]}
        kids = [{'start': 2048, 'size': 2097152}, {'start': 2099200, 'size': big + 100}]
        self.assertEqual(m.check_new_table(good, kids, 'DG', 'E', 'R', 512), [])
        broken = {
            'wrong id': {**good, 'id': 'other'},
            'extra entry': {**good, 'extents': good['extents'] + [dict(good['extents'][0], uuid='x')]},
            'esp start': {**good, 'extents': [dict(good['extents'][0], start=4096), good['extents'][1]]},
            'esp type': {**good, 'extents': [dict(good['extents'][0], type=m.LINUX_TYPE), good['extents'][1]]},
            'root gap': {**good, 'extents': [good['extents'][0], dict(good['extents'][1], start=3000000)]},
            'root past the end': {**good, 'last': 100},
            'one sector root': {**good, 'extents': [good['extents'][0], dict(good['extents'][1], size=1)]},
            'root short of the end': {**good, 'last': last + 10000},
            'sector size': {**good, 'sector': 4096},
        }
        for name, table in broken.items():
            with self.subTest(name):
                kids_now = [kids[0], {'start': kids[1]['start'], 'size': table['extents'][1]['size']}]
                self.assertTrue(m.check_new_table(table, kids_now, 'DG', 'E', 'R', 512))
        self.assertTrue(m.check_new_table(good, kids[:1], 'DG', 'E', 'R', 512))
        self.assertTrue(m.check_new_table(None, kids, 'DG', 'E', 'R', 512))

    def test_uuid_must_be_carried_by_exactly_one_device(self):
        with patch.object(m, 'uuid_owners', return_value=['8:2']), patch.object(m.os, 'stat') as stat_:
            stat_.return_value.st_rdev = m.os.makedev(8, 2)
            m.verify_uuid_binding('AAAA-BBBB', (8, 2))
            stat_.return_value.st_rdev = m.os.makedev(8, 3)
            with patch.object(m.time, 'sleep'), self.assertRaises(m.PlanError):
                m.verify_uuid_binding('AAAA-BBBB', (8, 2))
        for owners in ([], ['8:2', '8:9'], ['8:9']):
            with self.subTest(owners), patch.object(m, 'uuid_owners', return_value=owners), self.assertRaises(m.PlanError):
                m.verify_uuid_binding('AAAA-BBBB', (8, 2))

    def test_mount_must_come_from_the_verified_device(self):
        info = unittest.mock.Mock(st_mode=0o60660, st_rdev=m.os.makedev(8, 2))
        line = '36 29 0:30 /@ /run/t rw,noatime - btrfs /dev/vda2 rw'
        with patch.object(Path, 'read_text', return_value=line), patch.object(m.os, 'stat', return_value=info):
            self.assertEqual(m.mount_source_devt('/run/t'), (8, 2))
            m.verify_mount('/run/t', (8, 2))
            with self.assertRaises(m.PlanError):
                m.verify_mount('/run/t', (8, 3))
            self.assertIsNone(m.mount_source_devt('/run/other'))

    def test_dm_mapping_must_be_bound_to_the_verified_partition(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'dm/slaves').mkdir(parents=True)
            (root / 'dm/dm').mkdir()
            (root / 'dm/slaves/vda2').write_text('')
            (root / 'dm/dm/uuid').write_text('CRYPT-LUKS2-aabbccdd-oninix-1234')
            (root / 'dm/dm/name').write_text('oninix-1234')
            sess = self.sess()
            sess.luks_uuid, sess.mapping = 'aabbccdd', 'oninix-1234'
            with patch.object(m, 'block_sysfs', side_effect=[root / 'dm', root / 'sda/vda2']), \
                    patch.object(m.os.path, 'realpath', return_value='/sys/block/vda/vda2'):
                m.verify_dm_mapping(sess, FakeAnchor(), 5)
            (root / 'dm/dm/uuid').write_text('CRYPT-LUKS2-other-oninix-1234')
            with patch.object(m, 'block_sysfs', side_effect=[root / 'dm', root / 'sda/vda2']), \
                    patch.object(m.os.path, 'realpath', return_value='/sys/block/vda/vda2'), \
                    self.assertRaises(m.PlanError):
                m.verify_dm_mapping(sess, FakeAnchor(), 5)

    def test_cross_disk_choice_is_refused_in_the_plan(self):
        d1 = disk('/dev/vda', diskseq=7, serial='A1', partitions=[
            part('/dev/vda1', 100 * 10**6, 'vfat', 'SYSTEM', ESP, uuid='AAAA-BBBB', esp=dict(GOOD_ESP))])
        d2 = disk('/dev/vdb', diskseq=9, serial='B2', partitions=[part('/dev/vdb1', 100 * GB, parent='/dev/vdb')])
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan({'mode': 'prepared', 'root_partition': '/dev/vdb1', 'esp_partition': '/dev/vda1',
                          'confirm_format_root': True}, inventory(d1, d2))
        self.assertIn('same disk', str(caught.exception))
        self.assertIn('planned for later', str(caught.exception))

    def test_prepared_verifies_each_partition_against_its_own_disk(self):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        plan['esp_target'] = dict(plan['esp_target'], diskseq=9, path='/dev/vdb')
        plan['devices'] = dict(plan['devices'], esp_disk='/dev/disk/by-diskseq/9', esp='/dev/disk/by-diskseq/9-part1')
        seen = []
        def fake_open(path, label, seq=None, size=None):
            seen.append((path, seq))
            return FakeAnchor(len(seen))
        def verify_partition(fd, seq, expect):
            seen.append(('partition', fd, seq))
            if len([item for item in seen if item[0] == 'partition']) == 2:
                raise m.PlanError('stop')
        with patch.object(m, 'open_anchor', side_effect=fake_open), patch.object(m, 'verify_disk_handle'), \
                patch.object(m, 'verify_partition_handle', side_effect=verify_partition):
            with self.assertRaises(m.PlanError):
                m.prepare_prepared(plan, self.sess(), lambda skip: None)
        self.assertEqual(seen[0], ('/dev/disk/by-diskseq/7', 7))
        self.assertEqual(seen[1], ('/dev/disk/by-diskseq/9', 9))
        partitions = [item for item in seen if item[0] == 'partition']
        self.assertEqual([item[2] for item in partitions], [7, 9])

    def precheck_env(self, sess, entries, free=10**9, outputs=None):
        outputs = outputs or ['/dev/vda1\n', 'AAAA-BBBB\n']
        patches = [patch.object(m, 'verify_mount'), patch.object(subprocess, 'run'), patch.object(m.os, 'statvfs'),
                   patch.object(m, 'firmware_entries', return_value=entries), patch.object(m, 'partuuid_unique')]
        started = [item.start() for item in patches]
        for item in patches:
            self.addCleanup(item.stop)
        run, statvfs = started[1], started[2]
        statvfs.return_value.f_bavail = free
        statvfs.return_value.f_frsize = 4096
        run.side_effect = lambda *a, **k: unittest.mock.Mock(stdout=outputs[0 if a[0][0] == 'findmnt' else 1])
        return started

    def test_boot_loader_precheck(self):
        sess = self.sess()
        sess.esp_uuid, sess.esp_partuuid, sess.loader, sess.esp_devt = 'AAAA-BBBB', 'guid-1', 'OniNix-abcd1234', (8, 1)
        started = self.precheck_env(sess, [])
        m.bootloader_precheck(sess)
        started[2].return_value.f_bavail = 10
        with self.assertRaises(m.PlanError):
            m.bootloader_precheck(sess)
        started[2].return_value.f_bavail = 10**9
        started[1].side_effect = lambda *a, **k: unittest.mock.Mock(stdout='/dev/vda1\n' if a[0][0] == 'findmnt' else 'OTHER\n')
        with self.assertRaises(m.PlanError):
            m.bootloader_precheck(sess)

    def test_firmware_label_collision_on_another_esp_is_refused(self):
        entries = [{'num': '0004', 'label': 'oninix-ABCD1234 (old)', 'partuuid': 'other', 'path': '', 'active': True, 'loader': ''},
                   {'num': '0005', 'label': 'Windows Boot Manager', 'partuuid': 'win', 'path': '', 'active': True, 'loader': ''}]
        bad = m.firmware_conflicts(entries, 'OniNix-abcd1234', 'guid-1')
        self.assertEqual([entry['num'] for entry in bad], ['0004'])
        self.assertEqual(m.firmware_conflicts([dict(entries[0], partuuid='guid-1')], 'OniNix-abcd1234', 'guid-1'), [])
        sess = self.sess()
        sess.esp_uuid, sess.esp_partuuid, sess.loader, sess.esp_devt = 'AAAA-BBBB', 'guid-1', 'OniNix-abcd1234', (8, 1)
        self.precheck_env(sess, entries)
        with self.assertRaises(m.PlanError) as caught:
            m.bootloader_precheck(sess)
        self.assertIn('Boot0004', str(caught.exception))

    def test_foreign_loader_with_our_label_on_the_same_esp_is_not_overwritten(self):
        sess = self.sess()
        sess.esp_uuid, sess.esp_partuuid, sess.loader, sess.esp_devt = 'AAAA-BBBB', 'guid-1', 'OniNix-abcd1234', (8, 1)
        entry = dict(num='0001', label=sess.loader, partuuid='guid-1', loader=r'\efi\other\boot.efi')
        self.precheck_env(sess, [entry])
        with patch.object(m, 'verify_session_mounts'), patch.object(m, 'install_bootloader') as install, \
                patch.object(m, 'register_firmware') as register:
            with self.assertRaisesRegex(m.BootloaderFailed, 'another loader'):
                m.run_bootloader(sess)
            install.assert_not_called()
            register.assert_not_called()
            entry['loader'] = r'\efi\oninix-abcd1234\grubx64.efi'
            m.run_bootloader(sess)
            install.assert_called_once()

    def test_ambiguous_esp_partuuid_is_refused(self):
        for listing, ok in (('guid-1\nother\n', True), ('guid-1\nGUID-1\n', False), ('other\n', False)):
            with patch.object(subprocess, 'run') as run:
                run.return_value.returncode = 0
                run.return_value.stdout = listing
                if ok:
                    m.partuuid_unique('guid-1')
                else:
                    with self.assertRaises(m.PlanError):
                        m.partuuid_unique('guid-1')

    def registration(self, **entry_change):
        sess = self.sess()
        sess.esp_partuuid, sess.loader, sess.esp_number, sess.esp_disk_node = 'guid-1', 'OniNix-abcd1234', 1, '/dev/vda'
        entry = {'num': '0005', 'active': True, 'label': 'OniNix-abcd1234', 'partuuid': 'guid-1',
                 'path': 'HD(1,GPT,guid-1)/\\EFI\\OniNix-abcd1234\\grubx64.efi', 'loader': '\\efi\\oninix-abcd1234\\grubx64.efi'}
        entry.update(entry_change)
        return sess, entry

    def test_registration_is_verified_for_path_partuuid_active_bit_and_order(self):
        sess, entry = self.registration()
        self.assertEqual(m.check_registration(sess, {'entries': [entry], 'order': ['0005']}), entry)
        for change in ({'loader': '\\efi\\other\\grubx64.efi'}, {'partuuid': 'other'}, {'active': False}):
            with self.subTest(change):
                sess, bad = self.registration(**change)
                with self.assertRaises(m.PlanError) as caught:
                    m.check_registration(sess, {'entries': [bad], 'order': ['0005']})
                self.assertIn('efibootmgr -B -b 0005', str(caught.exception))
        with self.assertRaises(m.PlanError):
            m.check_registration(sess, {'entries': [entry, dict(entry, num='0006')], 'order': ['0005']})
        with self.assertRaises(m.PlanError):
            m.check_registration(sess, {'entries': [], 'order': []})

    def test_registration_creates_once_and_puts_ours_first(self):
        sess, entry = self.registration()
        states = [{'entries': [], 'order': ['0001']}, {'entries': [entry], 'order': ['0001', '0005']},
                  {'entries': [entry], 'order': ['0005', '0001']}, {'entries': [entry], 'order': ['0005', '0001']},
                  {'entries': [entry], 'order': ['0005', '0001']}]
        calls = []
        with patch.object(m, 'firmware_state', side_effect=states), patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)), \
                patch.object(Path, 'exists', return_value=True):
            m.register_firmware(sess)
        self.assertEqual(calls[0][:2], ['efibootmgr', '--create'])
        self.assertIn('\\EFI\\OniNix-abcd1234\\grubx64.efi', calls[0])
        self.assertEqual(calls[1], ['efibootmgr', '--bootorder', '0005,0001'])
        sess, entry = self.registration()
        calls.clear()
        with patch.object(m, 'firmware_state', return_value={'entries': [entry], 'order': ['0005']}), \
                patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)):
            m.register_firmware(sess)
        self.assertEqual(calls, [])

    def test_efibootmgr_output_is_parsed(self):
        text = ('BootCurrent: 0001\nBootOrder: 0005,0004\n'
                'Boot0004* NixOS-boot-efi\tHD(1,GPT,8877dfc4-4b78-4f31-a34c-d1ec87856df2,0x800,0x1ff7df)/\\EFI\\NixOS-boot-efi\\grubx64.efi\n'
                'Boot0005* OniNix-127440fb\tHD(1,GPT,66088d37-183e-4d84-a307-85f7853a6498,0x800,0x32000)/File(\\EFI\\OniNix-127440fb\\grubx64.efi)\n')
        with patch.object(subprocess, 'run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = text
            entries = m.firmware_entries()
        self.assertEqual([(entry['num'], entry['label'], entry['partuuid'][:8]) for entry in entries],
                         [('0004', 'NixOS-boot-efi', '8877dfc4'), ('0005', 'OniNix-127440fb', '66088d37')])

    def test_session_mounts_and_record_are_verified_before_the_boot_loader(self):
        sess = self.sess()
        sess.root_uuid, sess.esp_uuid, sess.root_devt, sess.esp_devt, sess.esp_mount = 'r', 'e', (8, 2), (8, 1), '/boot/efi'
        facts = {str(sess.target): {'id': '10', 'root': '/@', 'devt': (8, 2)},
                 str(sess.target / 'nix'): {'id': '11', 'root': '/@nix', 'devt': (8, 2)},
                 str(sess.target / 'boot/efi'): {'id': '12', 'root': '/', 'devt': (8, 1)}}
        sess.mounts = {key: dict(value) for key, value in facts.items()}
        def run_with(current, record):
            with patch.object(m, 'mount_facts', side_effect=lambda path: current.get(str(path))), \
                    patch.object(m, 'read_record', return_value=record):
                m.verify_session_mounts(sess)
        run_with(facts, sess.identity())
        bad = {
            'wrong subvolume': {**facts, str(sess.target / 'nix'): dict(facts[str(sess.target / 'nix')], root='/@home')},
            'wrong device': {**facts, str(sess.target): dict(facts[str(sess.target)], devt=(8, 9))},
            'remounted': {**facts, str(sess.target): dict(facts[str(sess.target)], id='99')},
            'missing esp': {key: value for key, value in facts.items() if 'efi' not in key},
        }
        for name, current in bad.items():
            with self.subTest(name), self.assertRaises(m.PlanError):
                run_with(current, sess.identity())
        with self.assertRaises(m.PlanError):
            run_with(facts, dict(sess.identity(), root_uuid='x'))

    def test_mount_facts_read_id_root_and_device(self):
        line = '36 29 0:30 /@nix /run/t/nix rw,noatime - btrfs /dev/vda2 rw'
        info = unittest.mock.Mock(st_mode=0o60660, st_rdev=m.os.makedev(8, 2))
        with patch.object(Path, 'read_text', return_value=line), patch.object(m.os, 'stat', return_value=info):
            self.assertEqual(m.mount_facts('/run/t/nix'), {'id': '36', 'root': '/@nix', 'devt': (8, 2)})
            self.assertIsNone(m.mount_facts('/run/other'))

def errno_busy():
    return 16

class BootloaderRecovery(unittest.TestCase):
    def make(self):
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        return m.build_plan(answers, inventory(disk())), answers

    def execute(self, side_effect):
        plan, answers = self.make()
        with tempfile.TemporaryDirectory() as folder, patch.object(m, 'wait_for_network'), \
                patch.object(m, 'read_inventory', return_value=inventory(disk())), \
                patch.object(m, 'make_target', return_value=Path(folder) / 't'), patch.object(m, 'work_directory', return_value=FakeWork()), patch.object(m, 'install_to', side_effect=side_effect), \
                patch.object(m, 'release_target') as release:
            Path(folder, 't').mkdir()
            try:
                m.execute(plan, answers)
            except BaseException as error:
                return error, release
        return None, release

    def test_boot_loader_failure_keeps_the_target(self):
        error, release = self.execute(lambda *a: (_ for _ in ()).throw(m.BootloaderFailed(m.Session(Path('/t'), False), 'x')))
        self.assertIsInstance(error, m.BootloaderFailed)
        release.assert_not_called()

    def test_other_failures_release_the_target(self):
        error, release = self.execute(lambda *a: (_ for _ in ()).throw(m.PlanError('no')))
        self.assertIsInstance(error, m.PreflightExit)
        release.assert_called_once()

    def test_run_bootloader_wraps_failures(self):
        sess = m.Session(Path('/t'), False)
        with patch.object(m, 'verify_session_mounts'), patch.object(m, 'bootloader_precheck', side_effect=m.PlanError('full')):
            with self.assertRaises(m.BootloaderFailed):
                m.run_bootloader(sess)
        with patch.object(m, 'verify_session_mounts'), patch.object(m, 'bootloader_precheck'), patch.object(m, 'install_bootloader',
                                                                  side_effect=subprocess.CalledProcessError(1, ['nixos-enter'])):
            with self.assertRaises(m.BootloaderFailed) as caught:
                m.run_bootloader(sess)
        self.assertIn('nixos-enter', str(caught.exception))

    def test_retry_message_names_the_repair_command_and_no_reformat(self):
        sess = m.Session(Path('/t'), False)
        sess.root_uuid = 'u-u-i-d'
        text = m.retry_message(sess)
        self.assertIn('--repair-boot u-u-i-d', text)
        self.assertIn('No reformatting', text)
        self.assertNotIn('delete', text.lower())

    def test_repair_boot_arguments(self):
        for bad in ('', 'not-a-uuid', '1234', 'g' * 36):
            with self.subTest(bad), self.assertRaises(m.PlanError):
                m.repair_boot(bad)
        good = '12345678-1234-1234-1234-123456789abc'
        with patch.object(m, 'device_names', return_value=[]):
            with self.assertRaises(m.PlanError):
                m.repair_boot(good)

    def test_main_usage(self):
        for args in (['--repair-boot'], ['--apply', 'x.json'], ['--bogus'], ['--repair-boot', 'a', 'b']):
            with self.subTest(args), patch.object(sys, 'argv', ['x', *args]), patch.object(m.os, 'geteuid', return_value=0), \
                    self.assertRaises(SystemExit) as caught:
                m.main()
            self.assertIn('Usage', str(caught.exception))

    def test_main_repair_dispatch(self):
        good = '12345678-1234-1234-1234-123456789abc'
        with patch.object(sys, 'argv', ['x', '--repair-boot', good]), patch.object(m.os, 'geteuid', return_value=0), \
                patch('builtins.open', unittest.mock.mock_open()), patch.object(m.fcntl, 'flock'), \
                patch.object(m, 'repair_boot') as repair, patch('builtins.print'):
            m.main()
        repair.assert_called_once_with(good)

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

    def test_settings_turn_agent_instructions_on_with_the_ai_set(self):
        with_ai = m.settings({**self.ANSWERS, 'features': ['ai']})
        self.assertIn('agents.instructions.enable = true;', with_ai)
        self.parse(with_ai)
        without = m.settings({**self.ANSWERS, 'features': ['gaming']})
        self.assertIn('agents.instructions.enable = false;', without)
        self.parse(without)

    def test_prepared_settings(self):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        text = m.settings(self.ANSWERS, plan)
        for line in ('boot.loader.efi.efiSysMountPoint = "/boot/efi";', 'boot.loader.grub.useOSProber = true;',
                     'boot.loader.efi.canTouchEfiVariables = false;', 'boot.loader.grub.efiInstallAsRemovable = false;'):
            self.assertIn(line, text)
        self.parse(text)

    def test_filesystems_module(self):
        text = m.filesystems_module('1111-2222-3333', 'AAAA-BBBB', '/boot/efi')
        self.parse(text)
        for mount in ('"/"', '"/home"', '"/nix"', '"/boot/efi"'):
            self.assertIn(f'fileSystems.{mount}', text)
        self.assertEqual(text.count('fileSystems.'), 4)
        self.assertIn('swapDevices = [ ];', text)
        self.assertNotIn('luks', text)
        self.assertIn('/dev/disk/by-uuid/AAAA-BBBB', text)
        with self.assertRaises(m.PlanError):
            m.filesystems_module('"; evil', 'AAAA-BBBB', '/boot')

    def test_filesystems_module_with_luks(self):
        text = m.filesystems_module('1111-2222-3333', 'AAAA-BBBB', '/boot', 'cccc-dddd-eeee')
        self.parse(text)
        self.assertIn('boot.initrd.luks.devices."cryptroot"', text)
        self.assertIn('/dev/disk/by-uuid/cccc-dddd-eeee', text)
        self.assertIn('fileSystems."/boot"', text)

    def test_settings_carry_the_loader_id(self):
        plan = m.build_plan(whole(), inventory(disk()))
        text = m.settings(self.ANSWERS, plan)
        self.assertIn(f'efiBootloaderId = "{plan["loader"]}"', text)
        self.assertIn('lib.mkForce', text)
        self.parse(text)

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
        for value in ('line\nbreak', 'tab\t', 'nul\0', '', 'lone \ud800 surrogate'):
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

    def test_secret_is_read(self):
        path = self.secret()
        self.assertEqual(m.read_secret(path), 'hunter2')
        self.assertTrue(path.exists())

    def test_both_secrets_are_validated_before_either_is_consumed(self):
        password, luks = self.secret('pass1234\n', name='pw'), self.secret('x\ny\n', name='luks')
        answers = {'password_file': str(password), 'luks_file': str(luks), 'encrypt': True}
        with self.assertRaises(m.PlanError):
            m.load_secrets(answers)
        self.assertTrue(password.exists())
        self.assertTrue(luks.exists())
        os.truncate(luks, 0)
        luks.write_text('goodpass\n')
        m.load_secrets(answers)
        self.assertEqual((answers['password'], answers['luks']), ('pass1234', 'goodpass'))
        self.assertTrue(password.exists() and luks.exists())
        m.delete_secrets(answers)
        self.assertFalse(password.exists())
        self.assertFalse(luks.exists())

    def test_failed_cleanup_is_reported(self):
        password = self.secret('pass1234\n', name='pw')
        answers = {'password_file': str(password), 'encrypt': False}
        m.load_secrets(answers)
        with patch.object(m, 'delete_secret', return_value='Could not delete secret file x: busy.'), \
                patch('builtins.print') as printed:
            m.delete_secrets(answers)
        self.assertIn('Could not delete', printed.call_args[0][0])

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
                m.read_secret(path)

    def test_symlinks_and_fifo_are_refused(self):
        real = self.secret(name='real')
        (self.root / 'link').symlink_to(real)
        with self.assertRaises(m.PlanError):
            m.read_secret(self.root / 'link')
        (self.root / 'realdir').mkdir()
        (self.root / 'realdir' / 'secret').write_text('abcdef\n')
        os.chmod(self.root / 'realdir' / 'secret', 0o600)
        (self.root / 'linkdir').symlink_to(self.root / 'realdir')
        with self.assertRaises(m.PlanError):
            m.read_secret(self.root / 'linkdir' / 'secret')
        os.mkfifo(self.root / 'fifo', 0o600)
        with self.assertRaises(m.PlanError):
            m.read_secret(self.root / 'fifo')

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
        self.assertTrue(password.exists())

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

class WriterReservation(unittest.TestCase):
    def test_no_signature_may_be_present_before_a_formatter(self):
        anchor = FakeAnchor(5)
        for output, ok in (('', True), ('\n', True), ('btrfs\n', False), ('ntfs\nvfat\n', False)):
            with self.subTest(output), patch.object(subprocess, 'run') as run:
                run.return_value.returncode = 0
                run.return_value.stdout = output
                if ok:
                    m.assert_no_signatures(anchor, 'x')
                else:
                    with self.assertRaises(m.PlanError) as caught:
                        m.assert_no_signatures(anchor, 'x')
                    self.assertIn('did not write', str(caught.exception))
        with patch.object(subprocess, 'run') as run, self.assertRaises(m.PlanError):
            run.return_value.returncode = 1
            run.return_value.stdout = ''
            m.assert_no_signatures(anchor, 'x')

    def test_prepared_root_is_formatted_without_force_after_a_clean_signature_check(self):
        plan = m.build_plan(prepared(), inventory(windows_disk()))
        calls, sess = [], m.Session(Path('/nonexistent-session'), False)
        with patch.object(m, 'open_anchor', side_effect=lambda *a, **k: FakeAnchor(len(calls) + 3)), patch.object(m, 'verify_disk_handle'), \
                patch.object(m, 'verify_partition_handle'), patch.object(m, 'partition_children', return_value=(Path('/x'), [])), \
                patch.object(m, 'kernel_extents', return_value=[]), patch.object(m, 'read_table_fd', return_value=None), \
                patch.object(m, 'geometry_problems', return_value=[]), patch.object(m, 'assert_no_signatures') as clean, \
                patch.object(m, 'block_sysfs', return_value=Path('/x')), patch.object(m, 'devt_path', return_value='/dev/x'), \
                patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)), \
                patch.object(m, 'checked_run', side_effect=lambda s, a, an, **k: calls.append(a)), \
                patch.object(m, 'check_filesystem'), patch.object(m, 'blkid_probe', return_value={'UUID': 'AAAA-BBBB'}), \
                patch.object(m, 'verify_uuid_binding'), patch.object(m, 'fd_devt', return_value=(8, 1)):
            consumed = []
            m.prepare_prepared(plan, sess, lambda skip: calls.append('guard'), lambda: consumed.append(True))
        mkfs = [call for call in calls if call[0] == 'mkfs.btrfs'][0]
        self.assertNotIn('-f', mkfs)
        clean.assert_called_once()
        self.assertEqual(consumed, [True])
        self.assertEqual(calls[0], 'guard')

    def test_partition_editors_are_found_in_proc(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for pid, name in (('101', 'gparted'), ('102', 'bash'), ('103', '.gparted-wrapped'), ('104', 'cfdisk')):
                (root / pid).mkdir()
                (root / pid / 'comm').write_text(name + '\n')
            (root / 'self').mkdir()
            self.assertEqual(REAL_EDITOR_SCAN(root), ['cfdisk', 'gparted'])
            for pid in ('101', '103', '104'):
                (root / pid / 'comm').write_text('bash\n')
            self.assertEqual(REAL_EDITOR_SCAN(root), [])

    def test_the_packaged_gparted_is_found_by_its_executable_not_its_comm(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '201').mkdir()
            (root / '201' / 'comm').write_text('GThread\n')
            (root / '201' / 'exe').symlink_to('/nix/store/abc-gparted-1.8.1/bin/gpartedbin')
            (root / '202').mkdir()
            (root / '202' / 'comm').write_text('bash\n')
            (root / '202' / 'cmdline').write_bytes(b'/bin/bash\0/nix/store/x/bin/oninix-gparted\0')
            (root / '203').mkdir()
            (root / '203' / 'comm').write_text('x\n')
            (root / '203' / 'exe').symlink_to('/nix/store/abc-util-linux/bin/.sfdisk-wrapped')
            self.assertEqual(REAL_EDITOR_SCAN(root), ['gpartedbin', 'oninix-gparted', 'sfdisk'])
            self.assertTrue({'gpartedbin', 'gparted-pkexec', 'cfdisk', 'parted', 'gdisk', 'fdisk', 'sfdisk'} <= m.PARTITION_EDITORS)

    def test_execute_refuses_while_an_editor_runs(self):
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        plan = m.build_plan(answers, inventory(disk()))
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', return_value=inventory(disk())), \
                patch.object(m, 'running_partition_editors', return_value=['gparted']), patch.object(m, 'install_to') as install:
            with self.assertRaises(SystemExit) as caught:
                m.execute(plan, answers)
        self.assertIn('gparted', str(caught.exception))
        install.assert_not_called()

    def automount_run(self, load='masked', active='inactive'):
        calls = []
        def run(args, **kwargs):
            calls.append(args)
            result = unittest.mock.Mock(returncode=0, stdout='')
            if args[:2] == ['systemctl', 'show']:
                result.stdout = (load if args[3] == 'LoadState' else active) + '\n'
            return result
        return calls, run

    def inhibit(self, folder):
        class Inhibit(REAL_INHIBIT):
            CONTROL = Path(folder) / 'system.control'
        return Inhibit

    def test_automount_is_masked_through_the_control_directory_verified_and_restored(self):
        calls, run = self.automount_run()
        with tempfile.TemporaryDirectory() as folder, patch.object(subprocess, 'run', side_effect=run):
            inhibit = self.inhibit(folder)
            link = Path(folder) / 'system.control' / m.AUTOMOUNT_UNIT
            with inhibit():
                calls.append(['work'])
                self.assertEqual(os.readlink(link), '/dev/null')
            self.assertFalse(link.is_symlink())
        kinds = [call[1] if call[0] == 'systemctl' else call[0] for call in calls]
        self.assertEqual(kinds, ['daemon-reload', 'stop', 'show', 'show', 'work', 'daemon-reload'])

    def test_automount_that_is_not_blocked_stops_the_install(self):
        for load, active in (('loaded', 'inactive'), ('masked', 'active'), ('masked', 'activating')):
            calls, run = self.automount_run(load, active)
            with self.subTest(load=load, active=active), tempfile.TemporaryDirectory() as folder, \
                    patch.object(subprocess, 'run', side_effect=run):
                with self.assertRaises(m.PlanError) as caught:
                    with self.inhibit(folder)():
                        calls.append(['work'])
                self.assertIn('not blocked', str(caught.exception))
                self.assertNotIn(['work'], calls)
                self.assertEqual(calls[-1][1], 'daemon-reload')
                self.assertFalse((Path(folder) / 'system.control' / m.AUTOMOUNT_UNIT).is_symlink())
        calls, run = self.automount_run('not-found', '')
        with tempfile.TemporaryDirectory() as folder, patch.object(subprocess, 'run', side_effect=run):
            with self.inhibit(folder)():
                calls.append(['work'])

    def test_automount_failure_to_run_systemctl_refuses(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(subprocess, 'run', side_effect=OSError('no systemctl')):
            with self.assertRaises(m.PlanError):
                with self.inhibit(folder)():
                    pass
            self.assertFalse((Path(folder) / 'system.control' / m.AUTOMOUNT_UNIT).is_symlink())

    def test_inhibition_is_held_through_retry_and_released_on_completion_or_abandon(self):
        sess = m.Session(Path('/nonexistent-session'), False)
        released = []
        sess.inhibit = unittest.mock.Mock(__exit__=lambda *a: released.append(True))
        with patch.object(m, 'run_bootloader', side_effect=m.BootloaderFailed(sess, 'x')), patch.object(m, 'release_target'):
            with self.assertRaises(m.BootloaderFailed):
                m.retry_bootloader(sess)
        self.assertEqual(released, [])
        with patch.object(m, 'run_bootloader'), patch.object(m, 'release_target'):
            m.retry_bootloader(sess)
        self.assertEqual(released, [True])
        released.clear()
        m.close_session(sess)
        self.assertEqual(released, [True])

    def test_scope_is_stated_in_every_plan(self):
        for answers, inv in ((whole(), inventory(disk())), (prepared(), inventory(windows_disk()))):
            plan = m.build_plan(answers, inv)
            self.assertTrue(any('unplugged or replaced' in note for note in plan['notes']))

class RoundFour(unittest.TestCase):
    def test_whole_device_btrfs_member_is_refused(self):
        for members in (2, None):
            d = disk()
            d['fstype'] = 'btrfs'
            d['members'] = members
            with self.subTest(members), self.assertRaises(m.PlanError) as caught:
                m.build_plan(whole(), inventory(d))
            self.assertIn('member', str(caught.exception))
        d = disk()
        d['signatures'] = ['btrfs']
        d['members'] = 2
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(), inventory(d))
        d['members'] = 1
        m.build_plan(whole(), inventory(d))
        part_sig = disk(partitions=[dict(part('/dev/vda1', 100 * GB), signatures=['btrfs'], members=3)])
        with self.assertRaises(m.PlanError):
            m.build_plan(whole(), inventory(part_sig))

    def test_inventory_probes_every_node_that_says_btrfs(self):
        probed = []
        data = {'blockdevices': [{'name': 'vda', 'path': '/dev/vda', 'size': str(100 * GB), 'type': 'disk',
                                  'mountpoints': [None], 'fstype': None, 'children': [
                                      {'path': '/dev/vda1', 'size': '1000', 'type': 'part', 'mountpoints': [None], 'fstype': ''}]}]}
        inv = m.inventory_from_lsblk(data, lambda p: 1, signatures=lambda p: ['btrfs'])
        with patch.object(m, 'btrfs_members', side_effect=lambda path: probed.append(path) or 2), \
                patch.object(m, 'inventory_from_lsblk', return_value=inv), patch.object(m, 'read_table', return_value=None), \
                patch.object(m, 'medium_state', return_value=(set(), 'resolved', [])), \
                patch.object(subprocess, 'check_output', return_value='{"blockdevices": []}'), \
                patch.object(Path, 'read_text', return_value='boot-1'):
            result = m.read_inventory(with_esp=False)
        self.assertEqual(sorted(probed), ['/dev/vda', '/dev/vda1'])
        self.assertEqual(result['disks'][0]['members'], 2)
        self.assertEqual(result['disks'][0]['partitions'][0]['members'], 2)

    def test_unresolved_normal_boot_refuses_destructive_modes(self):
        inv = inventory(disk())
        inv['live_state'] = 'boot_unresolved'
        for answers, i in ((whole(), inv), (prepared(), dict(inventory(windows_disk()), live_state='boot_unresolved'))):
            with self.assertRaises(m.PlanError) as caught:
                m.build_plan(answers, i)
            self.assertIn('running installer', str(caught.exception))

    def test_unresolved_copy_to_ram_needs_the_typed_serial_and_says_so(self):
        inv = inventory(disk(serial='SN1234567'))
        inv['live_state'] = 'ram_unresolved'
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(whole(), inv)
        self.assertIn('even if the ISO file lives on it', str(caught.exception))
        plan = m.build_plan(whole(confirm_serial_tail='4567'), inv)
        self.assertTrue(any('even if the ISO file lives on it' in note for note in plan['notes']))
        inv2 = dict(inventory(windows_disk(serial='SN1234567')), live_state='ram_unresolved')
        with self.assertRaises(m.PlanError):
            m.build_plan(prepared(), inv2)
        self.assertTrue(m.build_plan(prepared(confirm_serial_tail='4567'), inv2)['serial_confirmed'])

    def test_resolved_boot_asks_nothing(self):
        inv = inventory(disk())
        inv['live_state'] = 'resolved'
        self.assertFalse(m.build_plan(whole(), inv)['serial_confirmed'])

    def test_duplicate_esp_partuuid_is_refused_in_the_plan(self):
        other = disk('/dev/vdb', diskseq=8, partitions=[dict(part('/dev/vdb1', GB, parent='/dev/vdb'), partuuid='partuuid-vda1')])
        with self.assertRaises(m.PlanError) as caught:
            m.build_plan(prepared(), inventory(windows_disk(), other))
        self.assertIn('PARTUUID', str(caught.exception))

    def test_ancestry_check_covers_root_luks_and_esp(self):
        record = {'root_uuid': 'r-1', 'root_partuuid': 'rp', 'luks_uuid': '', 'esp_uuid': 'AAAA-BBBB', 'esp_partuuid': 'ep'}
        root = {'TYPE': 'btrfs', 'UUID': 'r-1', 'PART_ENTRY_UUID': 'RP'}
        esp = {'PART_ENTRY_TYPE': m.ESP_TYPE.upper(), 'TYPE': 'vfat', 'UUID': 'aaaa-bbbb', 'PART_ENTRY_UUID': 'EP'}
        self.assertEqual(m.check_ancestry(record, root, '', {}, esp), [])
        cases = {'root fs': ({**root, 'UUID': 'x'}, esp), 'root partuuid': ({**root, 'PART_ENTRY_UUID': 'zz'}, esp),
                 'root type': ({**root, 'TYPE': 'ext4'}, esp), 'esp partuuid': (root, {**esp, 'PART_ENTRY_UUID': 'zz'}),
                 'esp uuid': (root, {**esp, 'UUID': 'CCCC-DDDD'}), 'esp type guid': (root, {**esp, 'PART_ENTRY_TYPE': m.LINUX_TYPE}),
                 'esp fs': (root, {**esp, 'TYPE': 'ntfs'})}
        for name, (r, e) in cases.items():
            with self.subTest(name):
                self.assertTrue(m.check_ancestry(record, r, '', {}, e))
        luks = dict(record, luks_uuid='aaaa-bbbb-cccc')
        slave = {'TYPE': 'crypto_LUKS', 'UUID': 'aaaa-bbbb-cccc', 'PART_ENTRY_UUID': 'rp'}
        fs = {'TYPE': 'btrfs', 'UUID': 'r-1'}
        self.assertEqual(m.check_ancestry(luks, fs, 'CRYPT-LUKS2-aaaabbbbcccc-oninix-1', slave, esp), [])
        bad = {'mapping': ('CRYPT-LUKS2-other-x', slave), 'slave uuid': ('CRYPT-LUKS2-aaaabbbbcccc-x', {**slave, 'UUID': 'q'}),
               'slave partuuid': ('CRYPT-LUKS2-aaaabbbbcccc-x', {**slave, 'PART_ENTRY_UUID': 'q'}),
               'slave type': ('CRYPT-LUKS2-aaaabbbbcccc-x', {**slave, 'TYPE': 'btrfs'})}
        for name, (mapping, slave_probe) in bad.items():
            with self.subTest(name):
                self.assertTrue(m.check_ancestry(luks, fs, mapping, slave_probe, esp))

    def test_repair_inspects_without_log_replay_and_refuses_mismatching_ancestry_before_any_rw_mount(self):
        good = '12345678-1234-1234-1234-123456789abc'
        record = {'version': 1, 'root_uuid': good, 'root_partuuid': 'rp', 'luks_uuid': '', 'esp_uuid': 'AAAA-BBBB',
                  'esp_partuuid': 'ep', 'esp_mount': '/boot/efi', 'loader': 'OniNix-abcd1234'}
        root_probe = {'TYPE': 'btrfs', 'UUID': good, 'PART_ENTRY_UUID': 'DIFFERENT'}
        esp_probe = {'PART_ENTRY_TYPE': m.ESP_TYPE, 'TYPE': 'vfat', 'UUID': 'AAAA-BBBB', 'PART_ENTRY_UUID': 'ep'}
        calls = []
        with tempfile.TemporaryDirectory() as folder, patch.object(m, 'uuid_owners', side_effect=[['8:2'], ['8:1']]), \
                patch.object(Path, 'read_text', return_value=''), patch.object(m, 'make_target', return_value=Path(folder)), \
                patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)), patch.object(m, 'read_record', return_value=record), \
                patch.object(m, 'blkid_probe', side_effect=[root_probe, esp_probe]), patch.object(m, 'release_target'), \
                patch.object(m, 'open_anchor', return_value=FakeAnchor()) as anchors, patch.object(m, 'close_session'):
            with self.assertRaises(m.PlanError) as caught:
                m.repair_boot(good)
        self.assertIn('do not match the install record', str(caught.exception))
        self.assertEqual(calls[0][:3], ['mount', '-o', 'ro,rescue=nologreplay,subvol=@'])
        self.assertEqual(calls[1][0], 'umount')
        self.assertEqual(len(calls), 2)
        self.assertEqual(anchors.call_count, 2)

    def test_retry_keeps_the_anchors_until_it_completes_or_is_abandoned(self):
        sess = m.Session(Path('/nonexistent-session'), False)
        sess.anchors = [FakeAnchor(41), FakeAnchor(42)]
        closed = []
        def checks(session):
            self.assertEqual(closed, [])
        with patch.object(m.os, 'close', side_effect=closed.append), patch.object(m, 'run_bootloader', side_effect=checks), \
                patch.object(m, 'release_target'):
            m.retry_bootloader(sess)
        self.assertEqual(closed, [41, 42])
        sess.anchors = [FakeAnchor(43)]
        closed.clear()
        with patch.object(m.os, 'close', side_effect=closed.append), \
                patch.object(m, 'run_bootloader', side_effect=m.BootloaderFailed(sess, 'x')), patch.object(m, 'release_target'):
            with self.assertRaises(m.BootloaderFailed):
                m.retry_bootloader(sess)
        self.assertEqual(closed, [])
        with patch.object(m.os, 'close', side_effect=closed.append):
            m.close_session(sess)
        self.assertEqual(closed, [43])

    def test_boot_loader_step_checks_the_anchors(self):
        sess = m.Session(Path('/nonexistent-session'), False)
        sess.anchors = [FakeAnchor(41, fail=1)]
        with self.assertRaises(m.BootloaderFailed):
            m.run_bootloader(sess)

    def test_record_lives_under_var_lib_oninix_with_private_modes(self):
        self.assertEqual(m.INSTALL_RECORD, 'var/lib/oninix/install.json')
        with tempfile.TemporaryDirectory() as folder:
            sess = m.Session(Path(folder), False)
            sess.root_uuid, sess.esp_uuid, sess.esp_partuuid, sess.root_partuuid, sess.loader = 'r', 'e', 'ep', 'rp', 'OniNix-x'
            m.write_record(sess)
            record = Path(folder) / m.INSTALL_RECORD
            self.assertEqual(record.stat().st_mode & 0o777, 0o600)
            self.assertEqual(record.parent.stat().st_mode & 0o777, 0o755)
            self.assertEqual(record.parent.parent.stat().st_mode & 0o777, 0o755)
            self.assertEqual(m.read_record(Path(folder)), sess.identity())
            self.assertFalse((Path(folder) / 'etc/nixos/.oninix-install.json').exists())

    def test_luks_mapping_is_closed_only_when_this_run_verified_it(self):
        sess = m.Session(Path('/nonexistent-session'), True)
        sess.mapping = 'oninix-abcd'
        calls = []
        with patch.object(subprocess, 'run') as sub, patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)), \
                patch.object(Path, 'exists', return_value=True), patch.object(Path, 'rmdir'):
            sub.return_value.returncode = 1
            m.release_target(sess)
            self.assertFalse(any(call[0] == 'cryptsetup' for call in calls))
            sess.mapping_verified = True
            m.release_target(sess)
            self.assertTrue(any(call[:2] == ['cryptsetup', 'close'] for call in calls))

    def test_consume_happens_after_the_claim_and_before_the_first_write(self):
        plan = m.build_plan(whole(), inventory(disk()))
        events = []
        with patch.object(m, 'open_anchor', return_value=FakeAnchor()), patch.object(m, 'verify_disk_handle'), \
                patch.object(m.os, 'open', side_effect=lambda *a, **k: events.append('claim') or 9), patch.object(m.os, 'close'), \
                patch.object(m, 'fd_devt', return_value=(8, 0)), patch.object(m.fcntl, 'ioctl', side_effect=OSError(5, 'x')), \
                patch.object(m, 'run', side_effect=lambda args, **k: events.append(args[0])):
            with self.assertRaises(m.PlanError):
                m.write_whole_disk(plan, m.Session(Path('/nonexistent-session'), False), lambda skip: events.append('guard'),
                                   lambda: events.append('consume'))
        self.assertEqual(events, ['guard', 'claim', 'consume', 'sfdisk'])

class IntegrationFixes(unittest.TestCase):
    def test_member_count_is_part_of_the_identity(self):
        d = disk(partitions=[part('/dev/vda1', 100 * GB, 'btrfs', uuid='solo')])
        plan = m.build_plan(whole(), inventory(d))
        later = copy.deepcopy(inventory(d))
        later['disks'][0]['partitions'][0]['members'] = 2
        self.assertTrue(any('members' in change for change in m.plan_changes(plan, later)))
        e = disk()
        e['fstype'] = 'btrfs'
        plan = m.build_plan(whole(), inventory(e))
        later = copy.deepcopy(inventory(e))
        later['disks'][0]['members'] = 2
        self.assertTrue(any('members' in change for change in m.plan_changes(plan, later)))

    def test_the_final_guard_reruns_the_whole_eligibility_check(self):
        answers = dict(whole(), fullname='A', user='a', hostname='h', timezone='UTC', layout='us', gpu='none',
                       laptop=False, features=[], virt='', wired_profiles=[], password='abcd', luks='')
        plan = m.build_plan(answers, inventory(disk()))
        later = inventory(disk())
        seen = {}
        def fake_install(plan_, answers_, work, sess, guard, consume):
            seen['inventory'] = later
            guard(None)
        inventories = [inventory(disk()), later]
        later['live_state'] = 'boot_unresolved'
        with patch.object(m, 'wait_for_network'), patch.object(m, 'read_inventory', side_effect=inventories), \
                patch.object(m, 'release_target'), patch.object(m, 'close_session'), \
                patch.object(m, 'make_target', return_value=Path('/nonexistent-target')), patch.object(m, 'work_directory', return_value=FakeWork()), \
                patch.object(m, 'install_to', side_effect=fake_install):
            with self.assertRaises(m.PreflightExit) as caught:
                m.execute(plan, answers)
        self.assertIn('running installer', str(caught.exception))

    def test_a_recorded_disk_is_excluded_by_sequence_even_if_the_size_differs(self):
        data = {'blockdevices': [{'name': 'sda', 'path': '/dev/sda', 'size': str(512 * 9000), 'type': 'disk',
                                  'mountpoints': [None], 'children': []}]}
        inv = m.inventory_from_lsblk(data, lambda path: 7, recorded=[{'seq': 7, 'size': 4000}])
        self.assertTrue(inv[0]['live'])

    def test_an_inconsistent_record_makes_the_boot_state_unresolved(self):
        data = {'blockdevices': [{'name': 'sda', 'path': '/dev/sda', 'size': str(512 * 9000), 'type': 'disk',
                                  'mountpoints': [None], 'children': []}]}
        disks = m.inventory_from_lsblk(data, lambda path: 7, recorded=[{'seq': 7, 'size': 4000}])
        for ram, state in ((True, 'ram_unresolved'), (False, 'boot_unresolved')):
            with self.subTest(state), patch.object(m, 'inventory_from_lsblk', return_value=copy.deepcopy(disks)), \
                    patch.object(m, 'read_table', return_value=None), patch.object(m, 'copytoram_requested', return_value=ram), \
                    patch.object(m, 'medium_state', return_value=(set(), 'resolved', [{'seq': 7, 'size': 4000}])), \
                    patch.object(subprocess, 'check_output', return_value='{"blockdevices": []}'), \
                    patch.object(Path, 'read_text', return_value='boot-1'):
                result = m.read_inventory(with_esp=False)
            self.assertEqual(result['live_state'], state)
            self.assertTrue(result['disks'][0]['live'])
        with patch.object(m, 'inventory_from_lsblk', return_value=copy.deepcopy(disks)), patch.object(m, 'read_table', return_value=None), \
                patch.object(m, 'medium_state', return_value=(set(), 'resolved', [{'seq': 7, 'size': 9000}])), \
                patch.object(subprocess, 'check_output', return_value='{"blockdevices": []}'), patch.object(Path, 'read_text', return_value='boot-1'):
            self.assertEqual(m.read_inventory(with_esp=False)['live_state'], 'resolved')

    def test_a_malformed_record_is_unresolved(self):
        with tempfile.TemporaryDirectory() as folder:
            record = Path(folder) / 'rec'
            record.write_text('10\\t7234656\\t\\t\\ngarbage\\n')
            with patch.object(m, 'BOOT_RECORD', record), patch.object(subprocess, 'run') as run, \
                    patch.object(m, 'copytoram_requested', return_value=True):
                run.return_value.stdout = ''
                self.assertEqual(m.medium_state()[1:], ('ram_unresolved', []))

    def test_modes_do_not_depend_on_the_umask(self):
        old = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as folder:
                target = Path(folder)
                etc = target / 'etc/nixos'
                m.make_public_dirs(etc, target)
                for name in m.CONFIG_FILES:
                    (etc / name).write_text('x')
                (etc / 'unrelated.nix').write_text('y')
                m.set_config_modes(etc)
                self.assertEqual((target / 'etc').stat().st_mode & 0o777, 0o755)
                self.assertEqual(etc.stat().st_mode & 0o777, 0o755)
                for name in m.CONFIG_FILES:
                    self.assertEqual((etc / name).stat().st_mode & 0o777, 0o644, name)
                sess = m.Session(target, False)
                sess.root_uuid = 'r'
                m.write_record(sess)
                record = target / m.INSTALL_RECORD
                self.assertEqual(record.stat().st_mode & 0o777, 0o600)
                for directory in (record.parent, record.parent.parent, record.parent.parent.parent):
                    self.assertEqual(directory.stat().st_mode & 0o777, 0o755, str(directory))
        finally:
            os.umask(old)

    def test_every_config_file_the_installer_or_the_update_worker_reads_is_listed(self):
        for name in ('flake.nix', 'flake.lock', 'disko.nix', 'settings.nix', 'hardware-configuration.nix', 'AGENTS.md', 'CLAUDE.md'):
            self.assertIn(name, m.CONFIG_FILES)

    def test_repair_opens_anchors_first_and_checks_esp_partuuid_before_any_rw_mount(self):
        good = '12345678-1234-1234-1234-123456789abc'
        record = {'version': 1, 'root_uuid': good, 'root_partuuid': 'rp', 'luks_uuid': '', 'esp_uuid': 'AAAA-BBBB',
                  'esp_partuuid': 'ep', 'esp_mount': '/boot/efi', 'loader': 'OniNix-abcd1234'}
        root_probe = {'TYPE': 'btrfs', 'UUID': good, 'PART_ENTRY_UUID': 'rp'}
        esp_probe = {'PART_ENTRY_TYPE': m.ESP_TYPE, 'TYPE': 'vfat', 'UUID': 'AAAA-BBBB', 'PART_ENTRY_UUID': 'ep'}
        events = []
        def fake_run(args, **kwargs):
            events.append(('mount-ro' if 'ro,rescue=nologreplay,subvol=@' in args else 'mount-rw') if args[0] == 'mount' else args[0])
        def anchor(path, label, seq=None, size=None):
            events.append('anchor ' + label)
            return FakeAnchor(60 + len(events))
        with tempfile.TemporaryDirectory() as folder, patch.object(m, 'uuid_owners', side_effect=[['8:2'], ['8:1']]), \
                patch.object(Path, 'read_text', return_value=''), patch.object(m, 'make_target', return_value=Path(folder)), \
                patch.object(m, 'run', side_effect=fake_run), patch.object(m, 'read_record', return_value=record), \
                patch.object(m, 'open_anchor', side_effect=anchor), patch.object(m, 'close_session'), patch.object(m, 'release_target'), \
                patch.object(m, 'blkid_probe', side_effect=lambda fd: root_probe if fd == 61 else esp_probe), \
                patch.object(m, 'partuuid_unique', side_effect=lambda value: events.append('partuuid_unique')), \
                patch.object(m, 'sys_read', return_value='1'), patch.object(m.os.path, 'realpath', return_value='/sys/block/vda/vda1'), \
                patch.object(m, 'remember_mounts'), patch.object(m, 'run_bootloader', side_effect=lambda sess: events.append('bootloader')), \
                patch.object(m, 'progress'):
            m.repair_boot(good)
        self.assertEqual(events[0], 'anchor the root device')
        self.assertLess(events.index('anchor the root device'), events.index('mount-ro'))
        self.assertLess(events.index('anchor the EFI partition'), events.index('mount-rw'))
        self.assertLess(events.index('partuuid_unique'), events.index('mount-rw'))
        self.assertLess(events.index('umount'), events.index('mount-rw'))

    def test_repair_refuses_ambiguous_esp_partuuid_before_any_rw_mount(self):
        good = '12345678-1234-1234-1234-123456789abc'
        record = {'version': 1, 'root_uuid': good, 'root_partuuid': 'rp', 'luks_uuid': '', 'esp_uuid': 'AAAA-BBBB',
                  'esp_partuuid': 'ep', 'esp_mount': '/boot/efi', 'loader': 'OniNix-abcd1234'}
        root_probe = {'TYPE': 'btrfs', 'UUID': good, 'PART_ENTRY_UUID': 'rp'}
        esp_probe = {'PART_ENTRY_TYPE': m.ESP_TYPE, 'TYPE': 'vfat', 'UUID': 'AAAA-BBBB', 'PART_ENTRY_UUID': 'ep'}
        calls = []
        with tempfile.TemporaryDirectory() as folder, patch.object(m, 'uuid_owners', side_effect=[['8:2'], ['8:1']]), \
                patch.object(Path, 'read_text', return_value=''), patch.object(m, 'make_target', return_value=Path(folder)), \
                patch.object(m, 'run', side_effect=lambda args, **k: calls.append(args)), patch.object(m, 'read_record', return_value=record), \
                patch.object(m, 'open_anchor', side_effect=lambda *a, **k: FakeAnchor(70)), patch.object(m, 'close_session'), \
                patch.object(m, 'release_target'), patch.object(m, 'blkid_probe', side_effect=[root_probe, esp_probe]), \
                patch.object(subprocess, 'run') as sub:
            sub.return_value.returncode = 0
            sub.return_value.stdout = 'ep\\nEP\\n'
            with self.assertRaises(m.PlanError) as caught:
                m.repair_boot(good)
        self.assertIn('ambiguous', str(caught.exception))
        self.assertEqual([call[0] for call in calls], ['mount', 'umount'])

    def test_write_applied_matches_oninix_system_current_state(self):
        repo = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(repo / 'desktop/lib'))
        try:
            import oninix_system
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            etc = root / 'etc/nixos'
            etc.mkdir(parents=True)
            (etc / 'flake.nix').write_text('{}\n')
            (etc / 'settings.nix').write_text('{ oninix.enable = true; }\n')
            (etc / 'empty-dir').mkdir()
            (etc / 'result').symlink_to('/nix/store/ignored')
            store_target = '/nix/store/0123456789abcdef0123456789abcdef-nixos-system-oninix-26.11'
            profiles = root / 'nix/var/nix/profiles'
            profiles.mkdir(parents=True)
            (profiles / 'system-1-link').symlink_to(store_target)
            (profiles / 'system').symlink_to('system-1-link')
            self.assertTrue(m.write_applied(root, etc))
            applied = root / 'var/lib/oninix/applied.json'
            self.assertTrue(applied.is_file())
            self.assertEqual(stat.S_IMODE(applied.stat().st_mode), 0o644)
            data = json.loads(applied.read_text())
            self.assertEqual(data['target'], store_target)
            self.assertEqual(data['tree'], oninix_system.tree_digest(etc))
            fake_link = root / 'current'
            fake_link.symlink_to(store_target)
            with patch.object(oninix_system, 'STATE_DIR', root / 'var/lib/oninix'), \
                    patch.object(oninix_system, 'CURRENT', fake_link), \
                    patch.object(oninix_system, 'PROFILE', fake_link):
                self.assertEqual(oninix_system.configuration_state(etc), 'same')

    def test_write_applied_returns_false_without_profile_link(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            etc = root / 'etc/nixos'
            etc.mkdir(parents=True)
            (etc / 'flake.nix').write_text('{}\n')
            self.assertFalse(m.write_applied(root, etc))
            self.assertFalse((root / 'var/lib/oninix/applied.json').exists())

class PreparedFailurePaths(unittest.TestCase):
    """Run the GUI backend against a directory-backed GPT model. Never launch external commands."""

    root_uuid = '12345678-1234-1234-1234-123456789abc'

    def setUp(self):
        self.image = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.image / 'vda4'
        self.esp = self.root / 'boot/efi'
        self.inv = inventory(windows_disk())
        table = self.inv['disks'][0]['table']
        self.root.mkdir()
        (self.image / 'gpt').write_text(json.dumps(table))
        for marker in (self.image / 'vda3/documents/keep.txt', self.esp / 'EFI/Microsoft/Boot/bootmgfw.efi',
                       self.esp / 'EFI/BOOT/BOOTX64.EFI'):
            marker.parent.mkdir(parents=True)
            marker.write_bytes(b'preserve ' + marker.name.encode())
        self.before = self.hashes()
        self.commands = []
        self.fail_at = None
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))
        self.network = self.enterContext(patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)))
        self.enterContext(patch.object(m.pwd, 'getpwall', return_value=[]))
        self.enterContext(patch.object(m, 'detect_virt', return_value='kvm'))
        self.inventory = self.enterContext(patch.object(m, 'read_inventory', return_value=self.inv))
        self.enterContext(patch.object(m, 'make_target', return_value=self.root))
        self.enterContext(patch.object(m, 'work_directory', return_value=FakeWork()))
        self.enterContext(patch.object(m, 'run', side_effect=self.command))
        self.enterContext(patch.object(m, 'new_uuid', return_value=self.root_uuid))
        self.enterContext(patch.object(m, 'partition_children', return_value=(self.image, [])))
        self.enterContext(patch.object(m, 'kernel_extents', return_value=table['extents']))
        self.enterContext(patch.object(m, 'read_table_fd', return_value=table))
        # Synthetic descriptor numbers are also the partition numbers, with zero for the disk.
        handles = {'/dev/disk/by-diskseq/7': 0, '/dev/disk/by-diskseq/7-part1': 1,
                   '/dev/disk/by-diskseq/7-part4': 4, '/dev/block/8:4': 4, '/dev/block/8:1': 1}
        self.enterContext(patch.object(m, 'open_anchor', side_effect=lambda path, *args: FakeAnchor(handles[path])))
        self.enterContext(patch.object(m, 'fd_devt', side_effect=lambda fd: (8, fd)))
        self.enterContext(patch.object(m, 'devt_path', side_effect=lambda fd: f'/dev/block/8:{fd}'))
        probes = {1: dict(TYPE='vfat', UUID='AAAA-BBBB', PART_ENTRY_UUID='partuuid-vda1', PART_ENTRY_TYPE=ESP),
                  4: dict(TYPE='btrfs', UUID=self.root_uuid, PART_ENTRY_UUID='partuuid-vda4')}
        self.enterContext(patch.object(m, 'blkid_probe', side_effect=probes.__getitem__))
        for name in ('close_session', 'release_target', 'verify_disk_handle', 'verify_partition_handle',
                     'assert_no_signatures', 'verify_uuid_binding', 'mount_layout', 'verify_session_mounts',
                     'bootloader_precheck', 'register_firmware', 'set_config_modes'):
            self.enterContext(patch.object(m, name))
        answers = dict(Validation.GOOD, **prepared())
        del answers['device']
        self.request = {'answers': answers, 'password': 'test-only'}
        self.request['digest'] = m.gui_request('plan', self.request)['digest']

    def hashes(self):
        return {p.relative_to(self.image): hashlib.sha256(p.read_bytes()).digest()
                for p in self.image.rglob('*') if p.is_file()}

    def assert_only_root_changed(self):
        outside = {name: digest for name, digest in self.hashes().items()
                   if not name.is_relative_to('vda4') or name.is_relative_to('vda4/boot/efi')}
        self.assertEqual(outside, self.before)

    def command(self, args, **kwargs):
        command = args[0]
        self.commands.append(command)
        if command == 'mkfs.btrfs':
            self.assertEqual(args[-1], m.fd_path(4))
            self.assertEqual(kwargs['pass_fds'], (4,))
            (self.root / 'filesystem').write_text(self.root_uuid)
        elif command == 'nixos-generate-config':
            (self.root / 'etc/nixos/hardware-configuration.nix').write_text('{}')
        elif command == 'nixos-enter' and '-c' in args:
            if self.fail_at == 'boot':
                raise subprocess.CalledProcessError(1, args)
            loader = self.esp / 'EFI' / m.read_record(self.root)['loader']
            loader.mkdir()
            (loader / 'grubx64.efi').write_bytes(b'test EFI')
        elif command == self.fail_at:
            self.assertEqual(command, 'nix')
            self.assertIn('lock', args)
            raise subprocess.CalledProcessError(1, args)
        else:
            self.assertIn(command, ('udevadm', 'nix', 'nixos-install', 'nixos-enter', 'ln', 'mount', 'umount'))

    def refusal(self):
        data = io.BytesIO(json.dumps(self.request).encode())
        with patch('sys.stdin', buffer=data), patch('sys.stdout', new_callable=io.StringIO) as out:
            try:
                m.gui_main('apply')
            except SystemExit as error:
                self.assertNotEqual(error.code, 0)
        text = out.getvalue()
        self.assertNotIn('result: ok', text)
        self.assertNotIn('"installed": true', text)
        self.assertNotIn(self.request['password'], text)
        return text

    def assert_preflight(self):
        result = json.loads(self.refusal().split('oninix: ')[-1])
        self.assertTrue(result['preflight'])
        self.assertTrue(result['error'])
        self.assertEqual(self.hashes(), self.before)
        self.assertEqual(self.commands, [])
        return result['error']

    def test_missing_and_wrong_targets(self):
        for target in ('', '/dev/vda3', '/dev/vda9', None):
            with self.subTest(target=target):
                if target is None:
                    del self.request['answers']['root_partition']
                else:
                    self.request['answers']['root_partition'] = target
                self.assert_preflight()

    def test_stale_plan_id(self):
        self.request['digest'] = '0' * 64
        self.assertIn('Plan ID', self.assert_preflight())

    def test_disk_or_esp_replaced_at_last_check(self):
        for field in ('diskseq', 'uuid'):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.inv)
                disk = changed['disks'][0]
                if field == 'diskseq':
                    disk[field] += 1
                else:
                    disk['partitions'][0][field] = 'EEEE-FFFF'
                self.inventory.side_effect = [self.inv, self.inv, changed]
                self.assertIn(field, self.assert_preflight())

    def test_no_network_before_first_write(self):
        for successful_checks in (0, 1):
            with self.subTest(successful_checks=successful_checks):
                self.network.side_effect = [subprocess.CompletedProcess([], 0)] * successful_checks + [
                    subprocess.CompletedProcess([], 7)]
                self.assertIn('binary cache', self.assert_preflight())
                self.assertEqual(self.network.call_args.args[0][0], 'curl')

    def test_failed_probe_before_format_is_retryable(self):
        with patch.object(m, 'read_table_fd', side_effect=OSError('probe failed')):
            self.assertIn('probe failed', self.assert_preflight())

    def test_network_loss_after_format(self):
        self.fail_at = 'nix'
        error = self.refusal()
        self.assertIn('already changed', error)
        self.assertIn('installing the system', error)
        self.assertIn('empty root partition', error)
        self.assertNotIn('preflight', error)
        self.assertNotIn('nixos-install', self.commands)
        self.assertEqual((self.root / 'filesystem').read_text(), self.root_uuid)
        self.assert_only_root_changed()

    def repair(self):
        # Keep record reads real while isolating the mount and sysfs views.
        read = Path.read_text
        def contents(path, *args, **kwargs):
            return '' if str(path) == '/proc/self/mountinfo' else read(path, *args, **kwargs)
        devices = {self.root_uuid: ['8:4'], 'AAAA-BBBB': ['8:1']}
        with patch.object(Path, 'read_text', contents), patch.object(m, 'partuuid_unique'), \
                patch.object(m, 'uuid_owners', side_effect=devices.__getitem__), \
                patch.object(m, 'sys_read', return_value='1'), patch.object(m, 'remember_mounts'), \
                patch.object(m.os.path, 'realpath', return_value='/sys/block/vda/vda1'), patch.object(m, 'progress'):
            m.repair_boot(self.root_uuid)

    def test_boot_failure_then_repair_only_adds_our_efi_file(self):
        self.fail_at = 'boot'
        self.assertIn('--repair-boot ' + self.root_uuid, self.refusal())
        installed = self.hashes()
        self.assert_only_root_changed()
        self.fail_at = None
        self.commands.clear()
        self.repair()
        self.assertNotIn('mkfs.btrfs', self.commands)
        self.assertNotIn('nixos-install', self.commands)
        loader = self.esp / 'EFI' / m.read_record(self.root)['loader'] / 'grubx64.efi'
        self.assertEqual(self.hashes(), {**installed, loader.relative_to(self.image): hashlib.sha256(b'test EFI').digest()})

    def test_foreign_install_record_refused_before_writable_mount(self):
        self.fail_at = 'boot'
        self.assertIn('--repair-boot', self.refusal())
        path = self.root / m.INSTALL_RECORD
        record = m.read_record(self.root)
        for fields, reason in (({'loader': 'Microsoft'}, 'record'), ({'esp_partuuid': 'foreign'}, 'EFI partition')):
            with self.subTest(fields=fields):
                path.write_text(json.dumps({**record, **fields}))
                before = self.hashes()
                self.commands.clear()
                with self.assertRaisesRegex(m.PlanError, reason):
                    self.repair()
                self.assertEqual(self.commands, ['mount', 'umount'])
                self.assertEqual(self.hashes(), before)

class GraphicalInstaller(unittest.TestCase):
    def setUp(self):
        for name, result in [('known_timezones', {'UTC'}), ('detect_virt', 'kvm'),
                             ('static_wired_profiles', []), ('read_inventory', inventory(windows_disk()))]:
            self.enterContext(patch.object(m, name, return_value=result))
        self.answers = dict(Validation.GOOD, user='tester')
        self.execute = self.enterContext(patch.object(m, 'execute'))
        self.enterContext(patch.object(m, 'wait_for_network'))

    def request(self, **changes):
        request = {'answers': self.answers, 'password': 'test-only'}
        request.update(m.gui_request('plan', request))
        request.update(changes)
        return request

    def test_inventory_excludes_live_disk(self):
        inv = inventory(windows_disk(), disk(path='/dev/vdb', diskseq=8))
        inv['disks'][1]['live'] = True
        items = m.gui_inventory(dict(inv, gpu='none', laptop=False))
        self.assertEqual([x['path'] for x in items['whole']], ['/dev/vda'])
        self.assertEqual([x['path'] for x in items['roots']], ['/dev/vda4'])
        self.assertEqual([x['path'] for x in items['efi']], ['/dev/vda1'])

    def test_inventory_survives_network_manager_restart(self):
        inv = inventory(windows_disk(mounted=True))
        with patch.object(m, 'static_wired_profiles', side_effect=OSError()):
            items = m.gui_inventory(dict(inv, gpu='none', laptop=False))
        self.assertFalse(items['wired'])
        self.assertFalse(items['whole'])
        self.assertTrue(items['excluded'])
        self.assertFalse(items['prepared_excluded'])
        self.assertNotIn('delete', str(items['excluded']))

    def test_welcome_waits_for_panel_and_has_command_path(self):
        unit = (ROOT / 'nix/modules/welcome.nix').read_text()
        self.assertIn('wantedBy = [ "oninix-panel.service" ]', unit)
        self.assertIn('ConditionEnvironment = "WAYLAND_DISPLAY"', unit)
        self.assertIn('path = [ "/run/current-system/sw" ]', unit)

    def test_cancel_after_review_has_no_writes(self):
        plan = m.gui_request('plan', {'answers': self.answers})
        self.assertIn('Windows', str(plan['lines']))
        self.assertNotIn('password', plan)
        self.execute.assert_not_called()

    def test_changed_disk_refused(self):
        request = self.request()
        with patch.object(m, 'read_inventory', return_value=inventory(windows_disk(diskseq=22))):
            with self.assertRaises(SystemExit):
                m.gui_request('apply', request)
        self.execute.assert_not_called()

    def test_changed_answers_refused(self):
        request = self.request()
        request['answers']['hostname'] = 'another'
        with self.assertRaises(SystemExit):
            m.gui_request('apply', request)
        self.execute.assert_not_called()

    def test_no_secret_files_or_extra_fields(self):
        for key in ('password_file', 'luks_file', 'wired_profiles', 'virt', 'password', 'luks'):
            with self.assertRaises(m.PlanError):
                m.gui_answers(dict(self.answers, **{key: 'invalid'}), True)

    def test_encrypted_plan_and_apply(self):
        self.answers.update(encrypt=True)
        request = self.request()
        with self.assertRaises(m.PlanError):
            m.gui_request('apply', request)
        self.execute.assert_not_called()
        result = m.gui_request('apply', dict(request, luks='test-only'))
        self.assertTrue(result['installed'])
        self.assertEqual(self.execute.call_args.args[0]['digest'], request['digest'])
        self.assertEqual(self.execute.call_args.args[1]['luks'], 'test-only')

    def test_editor_refusal_returns_to_preflight(self):
        self.execute.side_effect = m.PreflightExit('Close the partition editor.')
        with patch('sys.stdout', new_callable=io.StringIO) as out, self.assertRaises(m.PreflightExit):
            m.gui_request('apply', self.request())
        response = json.loads(out.getvalue().split('oninix: ')[-1])
        self.assertTrue(response['preflight'])
        self.assertIn('editor', response['error'])

    def test_prepared_requires_confirmation(self):
        del self.answers['device']
        self.answers.update(prepared(confirm_format_root=False))
        with self.assertRaises(m.PlanError):
            m.gui_request('apply', self.request())
        self.execute.assert_not_called()
        self.answers['confirm_format_root'] = True
        request = self.request()
        self.assertIn('untouched: /dev/vda3', str(request['lines']))
        self.assertTrue(m.gui_request('apply', request)['installed'])

if __name__ == '__main__':
    unittest.main()
