"""The Saves page's newer parts in recomp/headset.py: saves found in a folder or a backup file the player picks
(found-json, place-found), Venture as a place saves are written to (export-venture, swap and delete there), Export
(export-slot) and Delete (delete-slot) of one slot, and the Delete button's hold timing (HoldFill in SavesView.cs).
Every save here is made up by the test. Nothing outside a temporary folder is read or written.

Run: python -m unittest discover -s recomp/tests
"""
import glob
import gzip
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock

import test_headset as TH
from test_headset import H, put, rd, files_under, set_age

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
QUEST_FILES = ('sdcard', 'Android', 'data', 'com.rustltd.h3vr2', 'files')


def gz(obj):
    return gzip.compress(json.dumps(obj).encode('utf-8'))


def make_slot(folder, xp=1000, seconds=3600.0, extra=b''):
    """a made-up slot as the game lays one out: footlong.base\\<name>.json.gz, gzip-compressed {Version, Data}"""
    for name, data in (('PlayStats', {'PlaytimeSeconds': seconds}), ('Experience', {'Experience': xp}),
                       ('Lessons', {'CompletedLessons': ['a', 'b']}), ('Economy', {'Money': xp, 'Note': extra.hex()})):
        put(os.path.join(folder, 'footlong.base', name + '.json.gz'), gz({'Version': 1, 'Data': data}))


def make_data(root, slots=None, vault=True):
    """a made-up game data folder: SaveData\\Profile<N-1> for each slot N, and a Vault"""
    for n, xp in (slots or {1: 1000, 2: 2500}).items():
        make_slot(os.path.join(root, 'SaveData', f'Profile{n - 1}'), xp=xp)
    if vault:
        put(os.path.join(root, 'Vault', 'Objects', 'MyGun.json.gz'), gz({'Name': 'gun'}))
        put(os.path.join(root, 'Vault', 'Loadouts', 'Kit.json.gz'), gz({'Name': 'kit'}))
    put(os.path.join(root, 'Logs', 'log.txt'), b'not a save')
    put(os.path.join(root, 'SaveData', 'Global', 'footlong.base', 'G.json.gz'), gz({'Version': 1, 'Data': {}}))
    put(os.path.join(root, 'SaveData', 'Profile3', 'footlong.base', 'PlayStats.json.gz'), gz({'Version': 1, 'Data': {}}))


def tar_of(folder, path, mode='w', prefix=''):
    with tarfile.open(path, mode) as t:
        t.add(folder, arcname=prefix or os.path.basename(folder))
    return path


def zip_of(folder, path, inside=''):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, _, fns in os.walk(folder):
            for fn in fns:
                p = os.path.join(dp, fn)
                z.write(p, (inside + '/' if inside else '') + os.path.relpath(p, folder).replace(os.sep, '/'))
    return path


def zipfile_bytes(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def xp_of(folder, n):
    return json.loads(gzip.decompress(rd(os.path.join(folder, 'SaveData', f'Profile{n - 1}', 'footlong.base',
                                                      'Experience.json.gz'))))['Data']['Experience']


TOOL_SLOT_FILES = ('Activities', 'Challenges', 'Cosmetics', 'Economy', 'Experience', 'FacilityRunHistory',
                   'FacilityRunInProgress', 'Flags', 'HubItemsAutosave', 'Inventory', 'Lessons', 'Meatmas2026',
                   'PlayStats', 'PlayerHubState', 'ScanData', 'Settings', 'Stores', 'VendOS', 'WorkOrders')


def tool_backup(folder, stamp, xp=4321, created=946684800.5, sidecar=True):
    """One Quest backup tool's backup, entry for entry (made-up contents): <folder>\\<stamp>.tar.gz, a plain ustar
    stream in gzip with the folders first, the app's external and internal data folders at its top (no
    sdcard\\Android\\data prefix, no "./"), owner 0 with no names, its own manifest last; and <stamp>.json beside it
    naming the game, the backup's time, and the archive. -> (archive, .json or None)"""
    dirs = (('external', 0o775), ('external/files', 0o775), ('external/files/Logs', 0o770),
            ('external/files/SaveData', 0o770), ('external/files/cloud', 0o775),
            ('external/files/SaveData/Profile0', 0o770), ('external/files/SaveData/Profile0/footlong.base', 0o770),
            ('external/files/cloud/data', 0o775), ('internal', 0o700), ('internal/files', 0o771),
            ('internal/shared_prefs', 0o771))
    slot = 'external/files/SaveData/Profile0/footlong.base/'
    data = {'Experience': {'Experience': xp}, 'PlayStats': {'PlaytimeSeconds': 78000.0},
            'FacilityRunInProgress': {'run': None}}
    regular = [('external/files/Logs/log_2000-01-01_00-00-00.txt', b'made-up log', 0o600)]
    regular += [(slot + n + '.json.gz', gz({'Version': 1, 'Data': data.get(n, {})}), 0o600) for n in TOOL_SLOT_FILES]
    regular += [('internal/shared_prefs/com.rustltd.h3vr2.v2.playerprefs.xml', b'<map />', 0o660),
                ('backup-manifest.json', json.dumps({'format': 1, 'roots': ['external', 'internal']}).encode(), 0o644)]
    os.makedirs(folder, exist_ok=True)
    archive = os.path.join(folder, stamp + '.tar.gz')
    with tarfile.open(archive, 'w:gz', format=tarfile.USTAR_FORMAT) as t:
        for name, mode in dirs:
            ti = tarfile.TarInfo(name)
            ti.type, ti.mode, ti.mtime, ti.uname, ti.gname = tarfile.DIRTYPE, mode, int(created), '', ''
            t.addfile(ti)
        for name, body, mode in regular:
            ti = tarfile.TarInfo(name)
            ti.size, ti.mode, ti.mtime, ti.uname, ti.gname = len(body), mode, int(created), '', ''
            t.addfile(ti, io.BytesIO(body))
    if not sidecar:
        return archive, None
    side = os.path.join(folder, stamp + '.json')
    put(side, json.dumps({'package': 'com.rustltd.h3vr2', 'created': created, 'version': '1A',
                          'title': 'Made-up title', 'files': len(regular) - 1, 'bytes': 1, 'skipped': [],
                          'archive': stamp + '.tar.gz', 'agent': 1, 'automatic': False}).encode())
    return archive, side


class FoundBase(TH.HeadsetTest):
    """this PC (as in ExportTests: slots 1 and 3, a Vault), a headset (HeadsetTest: slots 1 and 2), and a work folder"""
    backups = TH.ExportTests.backups
    assert_only_save_writes = TH.ExportTests.assert_only_save_writes

    def setUp(self):
        super().setUp()
        put(self.pc('SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'pc-slot1-economy')
        put(self.pc('SaveData', 'Profile0', 'footlong.base', 'HubItemsAutosave.json.gz'), b'pc-slot1-hub')
        put(self.pc('SaveData', 'Profile2', 'footlong.base', 'Economy.json.gz'), b'pc-slot3-economy')
        put(self.pc('Vault', 'Objects', 'PcOnly.json.gz'), b'pc-vault')
        put(self.pc('Vault', 'Objects', 'MyGun.json.gz'), b'pc-vault-gun')
        set_age(self.dest, 0)
        self.work = os.path.join(self.tmp, 'recompdata', 'saves_import')
        self.src = os.path.join(self.tmp, 'picked')
        os.makedirs(self.src)

    def found(self, path):
        self.assertEqual(self.run_tool('found-json', '--path', path, '--work-dir', self.work, adb=False), H.EXIT_OK)
        self.assertEqual(os.listdir(self.work), [], 'the working folder is removed afterwards')
        return json.loads(self.text)

    def shown(self, doc):
        """{slot: xp} of the found cards"""
        return {c['slot']: c['stats']['xp'] for c in doc['cards'] if not c['empty']}


class SearchTests(FoundBase):
    def test_each_layout_of_a_folder(self):
        data = os.path.join(self.src, 'backup', *QUEST_FILES)
        make_data(data, {1: 1100, 3: 3300})
        for pick in (data, os.path.join(data, 'SaveData'), self.src, os.path.join(self.src, 'backup', 'sdcard')):
            doc = self.found(pick)
            self.assertTrue(doc['found'], pick)
            self.assertEqual(self.shown(doc), {1: 1100, 3: 3300}, pick)
            self.assertEqual(doc['kind'], 'folder')
        self.assertEqual(self.found(data)['vault_files'], 2, 'the Vault beside SaveData comes along')
        self.assertEqual(self.found(os.path.join(data, 'SaveData'))['vault_files'], 0, 'not picked: not there')
        # one slot folder: it keeps its number; a renamed one is slot 1; its footlong.base folder: the slot too
        self.assertEqual(self.shown(self.found(os.path.join(data, 'SaveData', 'Profile2'))), {3: 3300})
        mine = os.path.join(self.tmp, 'My old save')
        make_slot(mine, xp=777)
        self.assertEqual(self.shown(self.found(mine)), {1: 777})
        self.assertEqual(self.shown(self.found(os.path.join(mine, 'footlong.base'))), {1: 777})

    def test_each_kind_of_archive_with_the_saves_at_any_depth(self):
        tree = os.path.join(self.tmp, 'tree')
        make_data(os.path.join(tree, 'data', 'media', '0', 'Android', 'data', 'com.rustltd.h3vr2', 'files'), {2: 2200})
        put(os.path.join(tree, 'data', 'app', 'big.obb'), os.urandom(300_000))    # skipped, never written
        for name, maker in (('b.tar', lambda p: tar_of(tree, p)), ('b.tar.gz', lambda p: tar_of(tree, p, 'w:gz')),
                            ('b.tgz', lambda p: tar_of(tree, p, 'w:gz', prefix='x/y')),
                            ('b.zip', lambda p: zip_of(tree, p)), ('b.bin', lambda p: tar_of(tree, p))):
            doc = self.found(maker(os.path.join(self.tmp, name)))
            self.assertTrue(doc['found'], name)
            self.assertEqual((self.shown(doc), doc['vault_files'], doc['kind']), ({2: 2200}, 2, 'file'), name)
        # the game's own SaveData.zip (SaveManager.AddDebugCaptureData): the slots at its top
        self.assertEqual(self.shown(self.found(zip_of(os.path.join(tree, 'data', 'media', '0', 'Android', 'data',
                                                                   'com.rustltd.h3vr2', 'files', 'SaveData'),
                                                      os.path.join(self.tmp, 'SaveData.zip')))), {2: 2200})

    def test_nothing_usable(self):
        put(os.path.join(self.src, 'readme.txt'), b'hello')
        put(os.path.join(self.src, 'footlong.base', 'x.json'), b'{}')
        self.assertEqual(self.found(self.src), {'found': False, 'why': 'none', 'name': 'picked'})
        self.assertEqual(self.found(os.path.join(self.tmp, 'gone'))['why'], 'missing')
        put(os.path.join(self.tmp, 'notes.zip'), b'PK\x03\x04 not really')
        self.assertEqual(self.found(os.path.join(self.tmp, 'notes.zip'))['why'], 'unreadable')
        put(os.path.join(self.tmp, 'PlayStats.json.gz'), gz({'Version': 1, 'Data': {}}))
        self.assertEqual(self.found(os.path.join(self.tmp, 'PlayStats.json.gz'))['why'], 'unreadable')
        self.assertEqual(self.run_tool('place-found', '--path', self.src, '--to', 'pc', '--from-slot', '1', '--dest',
                                       self.dest, '--yes', '--work-dir', self.work, adb=False), H.EXIT_NOTHING)
        self.assertIn('No saves of the game were found there.', self.text)

    def test_a_quest_backup_tool_archive_and_the_json_beside_it(self):
        folder = os.path.join(self.tmp, 'save-backups', 'com.rustltd.h3vr2')
        archive, side = tool_backup(folder, '20000101-000000')
        for pick in (archive, side):
            doc = self.found(pick)
            self.assertEqual((doc['found'], doc['kind'], doc['name'], doc['vault_files'], doc['more'], doc['damaged']),
                             (True, 'file', '20000101-000000.tar.gz', 0, 0, 0), pick)
            (card,) = [c for c in doc['cards'] if not c['empty']]
            self.assertEqual((card['slot'], card['files'], card['stats']['xp'], card['stats']['playtime']),
                             (1, len(TOOL_SLOT_FILES), 4321, '21:40'), pick)
        # a .json that is not such a file, or names nothing usable beside it, is no backup
        for body in ({'package': 'other.game', 'archive': '20000101-000000.tar.gz'},
                     {'package': 'com.rustltd.h3vr2', 'archive': '../save-backups/com.rustltd.h3vr2/x.tar.gz'},
                     {'package': 'com.rustltd.h3vr2', 'archive': 'gone.tar.gz'},
                     {'package': 'com.rustltd.h3vr2', 'archive': 'odd.json'}, ['not', 'an', 'object']):
            odd = os.path.join(folder, 'odd.json')
            put(odd, json.dumps(body).encode())
            self.assertEqual(self.found(odd)['why'], 'unreadable', body)
        self.assertEqual(self.run_tool('place-found', '--path', side, '--to', 'pc', '--from-slot', '1', '--to-slot', '2',
                                       '--dest', self.dest, '--yes', '--work-dir', self.work, adb=False), H.EXIT_OK)
        self.assertEqual(xp_of(self.dest, 2), 4321)

    def test_a_backup_tools_folder_stands_for_its_newest_backup(self):
        parent = os.path.join(self.tmp, 'save-backups')
        folder = os.path.join(parent, 'com.rustltd.h3vr2')
        tool_backup(folder, '20000102-000000', xp=2222, created=946771200.5)
        old, _ = tool_backup(folder, '20000101-000000', xp=1111, created=946684800.5)
        os.utime(old, None)                       # written last: the .json's time counts, not the file's
        put(os.path.join(parent, 'readme.txt'), b'made-up')
        for pick in (folder, parent):
            doc = self.found(pick)
            self.assertEqual((doc['found'], doc['kind'], doc['name'], doc['more'], doc['damaged'], self.shown(doc)),
                             (True, 'file', '20000102-000000.tar.gz', 1, 0, {1: 2222}), pick)
        self.assertEqual(self.run_tool('place-found', '--path', parent, '--to', 'pc', '--from-slot', '1', '--to-slot',
                                       '2', '--dest', self.dest, '--yes', '--work-dir', self.work, adb=False), H.EXIT_OK)
        self.assertEqual(xp_of(self.dest, 2), 2222)

    def test_a_folder_with_bare_archives(self):
        tree = os.path.join(self.tmp, 'tree')
        make_data(os.path.join(tree, 'files'), {2: 2200}, vault=True)
        z = zip_of(tree, os.path.join(self.src, 'my old phone.zip'))
        put(os.path.join(self.src, 'notes.txt'), b'made-up')
        doc = self.found(self.src)
        self.assertEqual((doc['name'], doc['kind'], doc['more'], self.shown(doc), doc['vault_files']),
                         ('my old phone.zip', 'file', 0, {2: 2200}, 2))
        older = os.path.join(tree, 'older')
        make_data(os.path.join(older, 'files'), {1: 100}, vault=False)
        os.makedirs(os.path.join(self.src, 'sub'))
        t = tar_of(older, os.path.join(self.src, 'sub', 'older.tar'))
        os.utime(t, (os.path.getmtime(z) - 3600,) * 2)
        doc = self.found(self.src)
        self.assertEqual((doc['name'], doc['more'], self.shown(doc)), ('my old phone.zip', 1, {2: 2200}), 'by file time')
        os.utime(t, (os.path.getmtime(z) + 3600,) * 2)
        self.assertEqual(self.shown(self.found(self.src)), {1: 100}, 'the newer one now')

    def test_a_damaged_newest_backup_is_passed_over(self):
        folder = os.path.join(self.tmp, 'save-backups', 'com.rustltd.h3vr2')
        tool_backup(folder, '20000101-000000', xp=1111, created=946684800.5)
        broken, _ = tool_backup(folder, '20000103-000000', xp=3333, created=946857600.5)
        put(broken, b'\x1f\x8b broken')
        put(os.path.join(folder, 'empty.zip'), zipfile_bytes({'readme.txt': b'no saves'}))    # newest of all
        doc = self.found(folder)
        self.assertEqual((doc['name'], doc['more'], doc['damaged'], self.shown(doc)),
                         ('20000101-000000.tar.gz', 0, 2, {1: 1111}))
        os.remove(os.path.join(folder, '20000101-000000.tar.gz'))
        self.assertEqual(self.found(folder), {'found': False, 'why': 'none', 'name': 'com.rustltd.h3vr2'})

    def test_a_damaged_slot_is_left_out_and_the_newest_place_is_shown(self):
        old, new = os.path.join(self.src, 'old', 'files'), os.path.join(self.src, 'new', 'files')
        make_data(old, {1: 10, 2: 20, 3: 30})
        make_data(new, {1: 100, 2: 200})
        set_age(old, 48)
        set_age(new, 1)
        put(os.path.join(new, 'SaveData', 'Profile1', 'footlong.base', 'Flags.json.gz'), b'\x1f\x8b broken')
        doc = self.found(self.src)
        self.assertEqual(self.shown(doc), {1: 100}, 'the newest place; its damaged slot 2 is not offered')
        self.assertEqual((doc['more'], doc['damaged']), (3, 1))


class PlaceTests(FoundBase):
    def place(self, *more, to='pc', path=None):
        return self.run_tool('place-found', '--path', path or self.src, '--to', to, '--dest', self.dest,
                             '--work-dir', self.work, *more, adb=(to == 'headset'))

    def test_into_a_pc_slot_with_a_backup_first_and_undo(self):
        make_data(os.path.join(self.src, 'files'), {2: 4242})
        set_age(self.src, -1)                                        # newer than the PC's saves
        before = files_under(self.pc('SaveData', 'Profile0'))
        self.assertEqual(self.place('--from-slot', '2', '--to-slot', '1', '--yes', '--vault'), H.EXIT_OK)
        self.assertEqual(xp_of(self.dest, 1), 4242)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')),
                         files_under(os.path.join(self.src, 'files', 'SaveData', 'Profile1')), 'the same files')
        self.assertEqual(rd(self.pc('Vault', 'Objects', 'PcOnly.json.gz')), b'pc-vault', 'the Vault is merged')
        (b,) = self.backups()
        self.assertEqual(files_under(os.path.join(self.pc('SaveBackups'), b, 'before', 'SaveData', 'Profile0')), before)
        self.assertEqual(os.listdir(self.work), [])
        self.assertEqual(self.run_tool('import-saves', '--dest', self.dest, '--restore', '--yes', adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), before, 'undone')

    def test_refusals(self):
        make_data(os.path.join(self.src, 'files'), {1: 5})
        set_age(self.src, 30)                                         # older than the PC's slot 1
        pc_before = files_under(self.pc('SaveData'))
        self.running = 'RETUBED.exe'
        self.assertEqual(self.place('--from-slot', '1', '--yes'), H.EXIT_RUNNING)
        self.running = None
        self.assertEqual(self.place('--from-slot', '1', '--yes'), H.EXIT_CANCELED)
        self.assertIn('slot 1 on this PC is NEWER', self.text)
        self.assertEqual(self.place('--from-slot', '2', '--yes'), H.EXIT_NOTHING, 'an empty found slot')
        self.assertEqual(self.place('--from-slot', '1'), H.EXIT_CANCELED, 'an overwrite needs --yes')
        self.assertEqual(files_under(self.pc('SaveData')), pc_before)
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.place('--from-slot', '1', '--yes', '--replace-newer'), H.EXIT_OK)
        self.assertEqual(xp_of(self.dest, 1), 5)

    def test_into_the_headset(self):
        make_data(os.path.join(self.src, 'files'), {1: 9})
        set_age(self.src, -1)
        self.assertEqual(self.place('--from-slot', '1', '--to-slot', '2', '--yes', to='headset'), H.EXIT_OK)
        self.assertEqual(files_under(os.path.join(self.dev, 'SaveData', 'Profile1')),
                         files_under(os.path.join(self.src, 'files', 'SaveData', 'Profile0')))
        self.assert_only_save_writes()
        (b,) = self.backups()
        self.assertEqual(rd(os.path.join(self.pc('SaveBackups'), b, 'headset-before', 'SaveData', 'Profile1',
                                         'footlong.base', 'Economy.json.gz')), b'quest-slot2-economy')
        self.state['running'] = True
        self.assertEqual(self.place('--from-slot', '1', '--to-slot', '3', '--yes', to='headset'), H.EXIT_RUNNING)


class VentureWriteTests(FoundBase):
    """Venture as a place saves go to: only with a backup, and never while it runs the game"""

    def setUp(self):
        super().setUp()
        self.vroot = os.path.join(self.tmp, 'Local', 'Venture')
        self.vfiles = os.path.join(self.vroot, 'data', 'users', 'ab12', 'com.rustltd.h3vr2', 'external-data', 'files')
        make_slot(os.path.join(self.vfiles, 'SaveData', 'Profile1'), xp=61)
        set_age(self.vfiles, 5)
        p = mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': self.vroot})
        p.start()
        self.addCleanup(p.stop)

    def test_pc_to_venture_with_backup_refusal_and_undo(self):
        before = files_under(self.vfiles)
        self.venture_running = True
        self.assertEqual(self.run_tool('export-venture', '--from-slot', '1', '--to-slot', '2', '--dest', self.dest,
                                       '--yes', adb=False), H.EXIT_RUNNING)
        self.assertIn('Venture is running the game', self.text)
        self.assertEqual(files_under(self.vfiles), before)
        self.venture_running = False
        self.assertEqual(self.run_tool('export-venture', '--from-slot', '1', '--to-slot', '2', '--dest', self.dest,
                                       '--yes', '--no-vault', adb=False), H.EXIT_OK)
        self.assertEqual(files_under(os.path.join(self.vfiles, 'SaveData', 'Profile1')),
                         files_under(self.pc('SaveData', 'Profile0')))
        (b,) = self.backups()
        self.assertEqual(files_under(os.path.join(self.pc('SaveBackups'), b, 'venture-before')), before)
        with open(os.path.join(self.pc('SaveBackups'), b, 'backup.json'), encoding='utf-8') as f:
            doc = json.load(f)
        self.assertEqual((doc['side'], doc['folder'], doc['kind']), ('venture', self.vfiles, 'export-venture'))
        self.assertEqual(self.run_tool('saves-json', '--dest', self.dest, adb=False), H.EXIT_OK)
        self.assertEqual(json.loads(self.text)['backups']['venture'], True)
        self.assertEqual(self.run_tool('import-saves', '--restore', '--list-backups', '--dest', self.dest, adb=False),
                         H.EXIT_OK)
        self.assertIn('No backups yet.', self.text, 'Venture backups are not the PC\'s')
        self.assertEqual(self.run_tool('export-venture', '--restore', '--yes', '--dest', self.dest, adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.vfiles), before, 'undone')

    def test_venture_to_pc_is_as_before(self):
        self.assertEqual(self.run_tool('import-venture', '--from-slot', '2', '--to-slot', '2', '--dest', self.dest,
                                       '--yes', adb=False), H.EXIT_OK)
        self.assertEqual(xp_of(self.dest, 2), 61)
        self.assertIn('Venture slot 2 (saved', self.text)

    def test_found_into_venture_before_its_first_save(self):
        shutil.rmtree(os.path.join(self.vfiles, 'SaveData'))         # the game started there once, never saved
        self.assertEqual(H.venture_folders(), [])
        self.assertEqual(H.venture_target(), self.vfiles)
        make_data(os.path.join(self.src, 'files'), {3: 333})
        self.assertEqual(self.run_tool('place-found', '--path', self.src, '--from-slot', '3', '--to', 'venture',
                                       '--dest', self.dest, '--yes', '--work-dir', self.work, adb=False), H.EXIT_OK)
        self.assertEqual(xp_of(self.vfiles, 3), 333)
        self.assertEqual(H.venture_folders(), [self.vfiles])

    def test_no_venture_game_folder(self):
        shutil.rmtree(self.vroot)
        self.assertEqual(self.run_tool('export-venture', '--from-slot', '1', '--dest', self.dest, '--yes', adb=False),
                         H.EXIT_NOTHING)
        self.assertIn('The game was not found in Venture on this PC.', self.text)

    def test_swap_and_delete_in_venture(self):
        make_slot(os.path.join(self.vfiles, 'SaveData', 'Profile2'), xp=63)
        self.assertEqual(self.run_tool('swap-saves', '--side', 'venture', '--a', '2', '--b', '3', '--dest', self.dest,
                                       '--yes', adb=False), H.EXIT_OK)
        self.assertEqual((xp_of(self.vfiles, 2), xp_of(self.vfiles, 3)), (63, 61))
        self.venture_running = True
        self.assertEqual(self.run_tool('delete-slot', '--side', 'venture', '--slot', '2', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_RUNNING)
        self.venture_running = False
        self.assertEqual(self.run_tool('delete-slot', '--side', 'venture', '--slot', '2', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_OK)
        self.assertFalse(os.path.exists(os.path.join(self.vfiles, 'SaveData', 'Profile1')))
        self.assertEqual(self.run_tool('export-venture', '--restore', '--yes', '--dest', self.dest, adb=False), H.EXIT_OK)
        self.assertEqual(xp_of(self.vfiles, 2), 63, 'the deleted slot is back')


class ExportDeleteTests(FoundBase):
    def test_export_then_import_gives_the_identical_slot(self):
        make_slot(self.pc('SaveData', 'Profile1'), xp=8080, extra=os.urandom(64))
        set_age(self.pc('SaveData', 'Profile1'), 3)
        slot2 = files_under(self.pc('SaveData', 'Profile1'))
        out = os.path.join(self.tmp, 'out', 'RETUBED slot 2 2026-11-29.zip')
        os.makedirs(os.path.dirname(out))
        self.assertEqual(self.run_tool('export-slot', '--side', 'pc', '--slot', '2', '--zip', out, '--vault',
                                       '--dest', self.dest, '--work-dir', self.work, adb=False), H.EXIT_OK)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), sorted(['SaveData/Profile1/' + k for k in slot2]
                                                           + ['Vault/Objects/MyGun.json.gz', 'Vault/Objects/PcOnly.json.gz']))
        doc = self.found(out)
        self.assertEqual([c['empty'] for c in doc['cards']], [True, False, True])
        self.assertEqual(doc['cards'][1]['stats']['xp'], 8080)
        self.assertEqual(self.run_tool('place-found', '--path', out, '--from-slot', '2', '--to', 'pc', '--to-slot', '2',
                                       '--dest', self.dest, '--yes', '--replace-newer', '--work-dir', self.work,
                                       adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile1')), slot2, 'byte for byte')
        self.assertLessEqual(abs(H.pc_saves(self.dest)['SaveData/Profile1']['mtime'] - (TH.T0 - 3 * 3600)), 2,
                             'and the time it was saved (zip times: 2 seconds)')
        # without the Vault toggle, no Vault; a headset slot is fetched first
        self.assertEqual(self.run_tool('export-slot', '--side', 'headset', '--slot', '1', '--zip', out, '--dest',
                                       self.dest, '--work-dir', self.work), H.EXIT_OK)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), ['SaveData/Profile0/footlong.base/Economy.json.gz',
                                                    'SaveData/Profile0/footlong.base/Flags.json.gz'])
        self.assert_read_only()
        self.assertEqual(self.run_tool('export-slot', '--side', 'pc', '--slot', '2', '--zip',
                                       os.path.join(self.tmp, 'no', 'such', 'dir.zip'), '--dest', self.dest, adb=False),
                         H.EXIT_COPY)

    def test_delete_on_the_pc_with_a_backup_and_undo(self):
        slot1 = files_under(self.pc('SaveData', 'Profile0'))
        self.running = 'RETUBED.exe'
        self.assertEqual(self.run_tool('delete-slot', '--side', 'pc', '--slot', '1', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_RUNNING)
        self.running = None
        self.assertEqual(self.run_tool('delete-slot', '--side', 'pc', '--slot', '1', '--dest', self.dest, adb=False),
                         H.EXIT_CANCELED, 'needs --yes when it cannot ask')
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), slot1)
        self.assertEqual(self.run_tool('delete-slot', '--side', 'pc', '--slot', '1', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_OK)
        self.assertFalse(os.path.exists(self.pc('SaveData', 'Profile0')))
        (b,) = self.backups()
        self.assertEqual(files_under(os.path.join(self.pc('SaveBackups'), b, 'before', 'SaveData', 'Profile0')), slot1)
        self.assertEqual(self.run_tool('delete-slot', '--side', 'pc', '--slot', '1', '--dest', self.dest, '--yes',
                                       adb=False), H.EXIT_NOTHING)
        self.assertEqual(self.run_tool('import-saves', '--restore', '--yes', '--dest', self.dest, adb=False), H.EXIT_OK)
        self.assertEqual(files_under(self.pc('SaveData', 'Profile0')), slot1, 'back')

    def test_delete_on_the_headset(self):
        self.assertEqual(self.run_tool('delete-slot', '--side', 'headset', '--slot', '2', '--dest', self.dest, '--yes'),
                         H.EXIT_OK)
        self.assertFalse(os.path.exists(os.path.join(self.dev, 'SaveData', 'Profile1')))
        self.assert_only_save_writes()
        self.assertEqual(self.run_tool('export-saves', '--restore', '--yes', '--dest', self.dest), H.EXIT_OK)
        self.assertEqual(rd(os.path.join(self.dev, 'SaveData', 'Profile1', 'footlong.base', 'Economy.json.gz')),
                         b'quest-slot2-economy')
        self.state['devices'] = []
        self.assertEqual(self.run_tool('delete-slot', '--side', 'headset', '--slot', '1', '--dest', self.dest, '--yes'),
                         H.EXIT_NO_DEVICE)


class VentureBuildTests(unittest.TestCase):
    def test_the_build_in_either_folder_name(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': tmp}):
            os.makedirs(os.path.join(tmp, 'games', H.PACKAGE, '200584-29195686896778284'))
            self.assertEqual(H.venture_build(), '200584')
            os.makedirs(os.path.join(tmp, 'games', H.PACKAGE, '200596'))
            self.assertEqual(H.venture_build(), '200596')


HOLD_TEST = r'''
using System;
static class HoldTest
{
    static void Main()
    {
        double f = 0;
        for (int i = 0; i < 150; i++) f = HoldFill.Step(f, true, 1.0 / 60);       // 2.5 s at 60 a second
        Console.WriteLine("half " + f.ToString("R"));
        Console.WriteLine("drain " + HoldFill.Step(f, false, 0.1).ToString("R") + " " + HoldFill.Step(f, false, 1).ToString("R"));
        double g = 0;
        int ticks = 0;
        while (!HoldFill.Complete(g) && ticks < 10000) { g = HoldFill.Step(g, true, 1.0 / 60); ticks++; }
        Console.WriteLine("ticks " + ticks);
        Console.WriteLine("stalled " + HoldFill.Complete(HoldFill.Step(0, true, 4.99)) + " " + HoldFill.Complete(HoldFill.Step(0, true, 5.0)));
        Console.WriteLine("clamp " + HoldFill.Step(0.9, true, 60).ToString("R") + " " + HoldFill.Step(0.2, true, -3).ToString("R"));
        double c = 0;
        for (int i = 0; i < 300; i++) c = HoldFill.Step(c, i < 120 || i >= 125, 1.0 / 60);   // 5 s, let go for 5 ticks
        Console.WriteLine("regrip " + HoldFill.Complete(c));
    }
}
'''


class HoldTimingTests(unittest.TestCase):
    """SavesView.cs's HoldFill, compiled with the launcher's own source (when the developer tools are here)"""

    def test_progress_cancel_and_completion(self):
        csc = glob.glob(os.path.join(ROOT, '_analysis', 'tools', 'roslyn', '**', 'bincore', 'csc.dll'), recursive=True)
        fw = os.path.join(os.environ.get('WINDIR') or os.sep, 'Microsoft.NET', 'Framework64', 'v4.0.30319')
        dotnet = shutil.which('dotnet')
        if not (csc and os.path.isfile(os.path.join(fw, 'mscorlib.dll')) and dotnet):
            self.skipTest('the compiler or the .NET Framework references are not here')
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        src = os.path.join(tmp, 'HoldTest.cs')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(HOLD_TEST)
        exe = os.path.join(tmp, 'HoldTest.exe')
        refs = ('mscorlib.dll', 'System.dll', 'System.Core.dll', 'System.Drawing.dll', 'System.Windows.Forms.dll',
                'System.Web.Extensions.dll')
        r = subprocess.run([dotnet, csc[0], '-nologo', '-noconfig', '-nostdlib+', '-target:exe', '-langversion:7.3',
                            '-out:' + exe] + ['-r:' + os.path.join(fw, n) for n in refs]
                           + [src, os.path.join(ROOT, 'recomp', 'release', 'launcher', 'SavesView.cs')],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = dict(line.split(' ', 1) for line in subprocess.run([exe], capture_output=True, text=True,
                                                                 check=True).stdout.splitlines())
        self.assertAlmostEqual(float(out['half']), 0.5, places=9, msg='2.5 seconds held: half full')
        drained, empty = (float(x) for x in out['drain'].split())
        self.assertTrue(0 < drained < 0.5, 'let go: it empties, not at once')
        self.assertEqual(empty, 0.0)
        self.assertIn(int(out['ticks']), (300, 301), '5 seconds at 60 updates a second')
        self.assertEqual(out['stalled'], 'False True', 'time, not ticks: one late update of 5 s completes it')
        self.assertEqual(out['clamp'], '1 0.2')
        self.assertEqual(out['regrip'], 'False', 'a short let-go costs more than it took to fill')


if __name__ == '__main__':
    unittest.main()
