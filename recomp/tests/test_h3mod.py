"""recomp/h3mod.py: Quest mods (.h3mod recipes, ready-made .hdog modules) compiled for the PC game.

    python -m unittest recomp/tests/test_h3mod.py -v

Synthetic tests need nothing. The others run only where their files are:
  * the seven test mods (RECOMP_TEST_MODS, default "<repo>/mods for testing"): inspect
  * a converted PC content folder (RECOMP_TEST_CONTENT, default the development machine's game folder Content, about
    8 GB; only read): check, compile, the read-back of the compiled modules, place / unplace on a linked copy
  * the Quest pre-order pack (RECOMP_TEST_QUEST_ADDON): a ready-made Quest module converted for PC
Nothing here starts the game.
"""
import gzip
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'recomp'))
sys.path.insert(0, os.path.join(REPO, 'recomp', 'player'))
import h3mod as H  # noqa: E402

MODS = os.environ.get('RECOMP_TEST_MODS') or os.path.join(REPO, 'mods for testing')
CONTENT = os.environ.get('RECOMP_TEST_CONTENT') or os.path.join(REPO, '_analysis', 'work', 'rl', 'dev029e', 'recompdata',
                                                                 'game', 'Content')
QUEST_BASE = os.environ.get('RECOMP_TEST_QUEST_CONTENT') or os.path.join(REPO, '_analysis', 'work', 'icon', 'qfiles',
                                                                       'com.rustltd.h3vr2')
QUEST_ADDON = os.environ.get('RECOMP_TEST_QUEST_ADDON') or os.path.join(REPO, '_analysis', 'work', 'icon', 'qfiles',
                                                                        'com.rustltd.h3vr2', 'footlong.preorder_meta.hdog')
WORKING = ['Mod_NoRepopulation.h3mod', 'M1911_150rdV6.h3mod', 'Mexicattos_Special_Ammunition_Depot.h3mod',
           'Mod_Lightsaber.h3mod', 'Mod_GravityGun.h3mod']
OTHER_VERSION = ['Mod_ArthurFord.h3mod', 'Resource_Coin_Campaign.h3mod']
HAVE_MODS = all(os.path.isfile(os.path.join(MODS, f)) for f in WORKING + OTHER_VERSION)
HAVE_CONTENT = os.path.isfile(os.path.join(CONTENT, 'footlong.base.hdog'))


def mod_zip(path, meta=None, files=None, raw_json=None):
    with zipfile.ZipFile(path, 'w') as z:
        if meta is not None or raw_json is not None:
            z.writestr('mod.json', raw_json if raw_json is not None else json.dumps(meta))
        for k, v in (files or {}).items():
            z.writestr(k, v)
    return path


def put(path, data):
    with open(path, 'wb') as f:
        f.write(data)


def write_hdog(path, entries):
    """entries: [(name, fourcc, bytes)] in the game's container layout"""
    with open(path, 'wb') as f:
        f.write(b'HDOG\0')
        done = []
        for name, cc, data in entries:
            done.append((name, f.tell(), len(data), cc)); f.write(data)
        moff = f.tell()
        for name, off, size, cc in done:
            nb = name.encode()
            f.write(struct.pack('<II', off, size) + bytes([len(nb)]) + nb + cc.encode('latin1'))
        f.write(struct.pack('<II', len(done), moff))


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='h3mod_test_')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def p(self, name):
        return os.path.join(self.tmp, name)


# ================================================================================================= synthetic: inspect
class InspectSynthetic(Tmp):
    def test_format_2_recipe(self):
        p = mod_zip(self.p('a.h3mod'), {'format': 2, 'id': 'Mod_A', 'name': 'A', 'description': 'd\x07escription',
                                        'kind': 'weapon', 'version': 3, 'options': [{'id': 'loot', 'name': 'Loot'}]},
                    {'icon.png': b'\x89PNG\r\n\x1a\n' + b'0' * 10})
        r = H.inspect(p)
        self.assertEqual((r['kind'], r['ok'], r['id'], r['name'], r['version'], r['format']), ('h3mod', True, 'Mod_A', 'A', '3', 2))
        self.assertEqual(r['description'], 'description')          # control characters dropped
        self.assertEqual([(o['id'], o['name'], o['default'], o['available']) for o in r['options']], [('loot', 'Loot', False, False)])
        self.assertTrue(r['icon'])
        self.assertIsNone(r['author'])
        self.assertIsNone(r['game_build'])
        self.assertTrue(H.icon(p).startswith(b'\x89PNG'))

    def test_no_version_is_none(self):
        r = H.inspect(mod_zip(self.p('a.h3mod'), {'format': 2, 'id': 'Mod_A'}))
        self.assertTrue(r['ok'])
        self.assertIsNone(r['version'])
        self.assertEqual(r['name'], 'Mod_A')

    def test_other_format_and_newer_manager(self):
        r = H.inspect(mod_zip(self.p('a.h3mod'), {'format': 3, 'id': 'Mod_A'}))
        self.assertFalse(r['ok'])
        self.assertEqual(r['problems'][0], H._t('other_format', format='3'))
        r = H.inspect(mod_zip(self.p('b.h3mod'), {'format': 2, 'id': 'Mod_B', 'min_app': 9}))
        self.assertFalse(r['ok'])
        self.assertIn(H._t('newer_manager'), r['problems'])

    def test_h3vr1_sideloader(self):
        p = mod_zip(self.p('old.h3mod'), None, {'manifest.json': json.dumps({
            'manifestRevision': '1', 'guid': 'author.oldmod', 'name': 'Old mod', 'version': '1.0.0', 'author': 'someone',
            'assetMappings': [{'type': 'Prefab', 'target': 'ItemSpawnerIDs:Example', 'path': 'example'}]}),
            'example': b'UnityFS\0 stand-in'})
        r = H.inspect(p)
        self.assertEqual(r['kind'], 'h3vr1-sideloader')
        self.assertFalse(r['ok'])
        self.assertEqual(r['problems'], [H._t('h3vr1')])

    def test_not_a_zip_and_damaged(self):
        put(self.p('x.h3mod'), b'just some bytes, not a mod')
        r = H.inspect(self.p('x.h3mod'))
        self.assertEqual((r['kind'], r['ok']), ('unknown', False))
        self.assertTrue(r['problems'])
        put(self.p('y.h3mod'), b'PK\x03\x04 cut short')
        r = H.inspect(self.p('y.h3mod'))
        self.assertFalse(r['ok'])
        r = H.inspect(self.p('missing.h3mod'))
        self.assertFalse(r['ok'])
        r = H.inspect(mod_zip(self.p('bad.h3mod'), raw_json='{"format": 2, "id": '))
        self.assertFalse(r['ok'])
        r = H.inspect(mod_zip(self.p('deep.h3mod'), raw_json='[' * 100000 + ']' * 100000))
        self.assertFalse(r['ok'])

    def test_native_and_other_kinds(self):
        r = H.inspect(mod_zip(self.p('n.qmod'), {'_QPVersion': '0.1.1', 'name': 'Native', 'modFiles': ['libx.so']},
                              {'libx.so': b'\x7fELF'}))
        self.assertEqual(r['detail'], 'quest-native')
        self.assertEqual(r['problems'], [H._t('quest_native')])
        r = H.inspect(mod_zip(self.p('so.zip'), None, {'lib/arm64-v8a/libmod.so': b'\x7fELF'}))
        self.assertEqual(r['detail'], 'quest-native')
        put(self.p('lib.so'), b'\x7fELF\x02\x01\x01')
        self.assertEqual(H.inspect(self.p('lib.so'))['detail'], 'quest-native')
        put(self.p('plugin.dll'), b'MZ\x90\x00')
        self.assertEqual(H.inspect(self.p('plugin.dll'))['detail'], 'windows-program')
        r = H.inspect(mod_zip(self.p('ts.zip'), None, {'manifest.json': json.dumps(
            {'name': 'x', 'version_number': '1.0.0', 'website_url': '', 'description': '', 'dependencies': []}), 'x.dll': b'MZ'}))
        self.assertEqual(r['detail'], 'thunderstore')

    def test_entry_limits(self):
        # a declared size over the limit is refused before reading
        p = self.p('big.h3mod')
        with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('mod.json', json.dumps({'format': 2, 'id': 'Mod_Big'}))
            z.writestr('bundles/x', b'\0' * (2 << 20))
        old = H.MAX_ENTRY
        try:
            H.MAX_ENTRY = 1 << 20
            zf = H.ModFile(p)
            with self.assertRaises(H.BadFile):
                zf.read('bundles/x')
            zf.close()
        finally:
            H.MAX_ENTRY = old
        # names are only ever looked up, never unpacked: a traversal name is just a name
        p2 = mod_zip(self.p('trav.h3mod'), {'format': 2, 'id': 'Mod_T', 'bundles': [{'name': 'footlong.base_T', 'file': '../../evil'}]},
                     {'../../evil': b'UnityFS'})
        r = H.inspect(p2)
        self.assertTrue(r['ok'])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, '..', 'evil')))

    def test_hdog_module(self):
        cat = gzip.compress(json.dumps({'ModuleNamespace': 'mymod', 'FileIndex': 0, 'AssetToBundleMap': {},
                                        'BundleDependencyMap': {}, 'RefIdRemaps': {}}).encode())
        write_hdog(self.p('mymod.hdog'), [('manifest', 'INFO', cat), ('mymod', 'UABP', b'UnityFS\0stand-in')])
        r = H.inspect(self.p('mymod.hdog'))
        self.assertEqual((r['kind'], r['id'], r['ok']), ('hdog', 'mymod', True))
        cat = gzip.compress(json.dumps({'ModuleNamespace': 'footlong.preorder_meta', 'FileIndex': 0}).encode())
        write_hdog(self.p('footlong.preorder_meta.hdog'), [('manifest', 'INFO', cat), ('footlong.preorder_meta', 'UABP', b'x')])
        r = H.inspect(self.p('footlong.preorder_meta.hdog'))
        self.assertFalse(r['ok'])
        self.assertEqual(r['problems'][0], H._t('preorder'))
        put(self.p('broken.hdog'), b'HDOG\0' + b'\xff' * 20)
        self.assertFalse(H.inspect(self.p('broken.hdog'))['ok'])


# ================================================================================================== synthetic: parts
class OpsSynthetic(unittest.TestCase):
    def r(self, spec):
        return H.pptr(0, 7)

    def test_edits(self):
        t = {'a': 1, 'l': [{'x': 'k'}, {'x': 'j'}], 'm': [{'first': 'p', 'second': 1}], 'b': bytearray(b'\1\2')}
        H.ops_apply(t, [{'path': ['a'], 'set': 2.5}, {'path': ['l'], 'append': {'x': 'z'}},
                        {'path': ['l'], 'insert': {'x': 'i'}, 'index': 0}, {'path': ['l'], 'remove': 1},
                        {'path': ['l'], 'remove_match': {'x': 'j'}}, {'path': ['m', {'first': 'p'}], 'set': {'$ref': {'null': 1}}},
                        {'path': ['b', 0], 'set': 9}], self.r)
        self.assertEqual(t['a'], 2.5)
        self.assertEqual(t['l'], [{'x': 'i'}, {'x': 'z'}])
        self.assertEqual(t['m'][0]['second'], {'m_FileID': 0, 'm_PathID': 7})
        self.assertEqual(bytes(t['b']), b'\x09\x02')

    def test_duplicate_where(self):
        t = {'loot': [{'loot': {'_refId': 'extref://footlong.base/A'}, 'p': 1.0}, {'loot': {'_refId': 'extref://footlong.base/B'}, 'p': 1.0}]}
        H.ops_apply(t, [{'path': ['loot'], 'duplicate_where': {'contains': 'extref://footlong.base/A'},
                         'replace': ['extref://footlong.base/A', 'extref://footlong.base/M'], 'with': {'p': 0.25}}], self.r)
        self.assertEqual(len(t['loot']), 3)
        self.assertEqual(t['loot'][2], {'loot': {'_refId': 'extref://footlong.base/M'}, 'p': 0.25})

    def test_missing_fields_are_version_errors(self):
        for e in ([{'path': ['nope'], 'set': 1}], [{'path': ['l', 5], 'set': 1}], [{'path': ['m', {'first': 'q'}], 'set': 1}],
                  [{'path': ['l'], 'remove': 3}]):
            with self.assertRaises(H.VersionError):
                H.ops_apply({'l': [1], 'm': [{'first': 'p', 'second': 1}]}, e, self.r)
        with self.assertRaises(H.ModError):
            H.ops_apply({'l': []}, [{'path': ['l'], 'frobnicate': 1}], self.r)
        with self.assertRaises(H.ModError):
            H.ops_apply({'a': 1}, [{'path': [True], 'set': 1}], self.r)

    def test_list_growth_is_bounded(self):
        t = {'l': [{'s': 'a'}]}
        with self.assertRaises(H.ModError):
            H.ops_apply(t, [{'path': ['l'], 'duplicate_where': {'contains': 'a'}, 'replace': ['a', 'a']}] * 40, self.r)

    def test_java_equality(self):
        self.assertTrue(H._java_equals(1, 1))
        self.assertFalse(H._java_equals(1, 1.0))
        self.assertFalse(H._java_equals(True, 1))
        self.assertTrue(H._deep_eq(1, 1.0))
        self.assertFalse(H._deep_eq(True, 1))


class FormatSynthetic(Tmp):
    def test_bundle_round_trip(self):
        b = H.Bundle(8, '5.x.x', '6000.3.3f1', [H.Node('CAB-x', 4, os.urandom(300000) + b'\0' * 300000), H.Node('CAB-x.resS', 0, b'abc')])
        raw = H.write_bundle(b)
        back = H.read_bundle(raw)
        self.assertEqual([(n.path, n.flags, n.data) for n in back.nodes], [(n.path, n.flags, n.data) for n in b.nodes])
        self.assertEqual(struct.unpack_from('>I', raw, raw.index(b'6000.3.3f1\0') + 11 + 8 + 8)[0], 0xC2)

    def test_path_ids_as_the_quest_manager_makes_them(self):
        h = hashlib.sha256(b'Mod_X:item').digest()
        want = int.from_bytes(h[:8], 'big', signed=True)
        self.assertEqual(H._new_path_id('Mod_X:item', {}), want)
        self.assertEqual(H._new_path_id('Mod_X:item', {want: 1}), want + 1)

    def test_astc_sizes(self):
        t = {'m_Width': 1024, 'm_Height': 512, 'm_MipCount': 1, 'image data': b'\0' * (171 * 86 * 16)}
        self.assertEqual(H.ASTC_LDR[H._guess_astc(t)], 6)
        t['image data'] = b'\0' * (256 * 128 * 16)
        self.assertEqual(H.ASTC_LDR[H._guess_astc(t)], 4)
        t['image data'] = b'\0' * 1000
        self.assertIsNone(H._guess_astc(t))

    def test_format_tables_match_the_converter(self):
        try:
            P = H._kit()
        except ImportError:
            self.skipTest('the converter\'s packages are not installed here')
        self.assertEqual({int(k): v for k, v in P.LDR.items()}, H.ASTC_LDR)
        self.assertEqual({int(k): v for k, v in P.HDR.items()}, H.ASTC_HDR)

    def test_converted_module_names(self):
        self.assertEqual(H._hdog_out_name('mymod'), 'mymod.hdog')
        self.assertEqual(H._hdog_out_name('abc'), 'zzz.abc.hdog')
        self.assertEqual(H._hdog_out_name('Zed'), 'zzz.Zed.hdog')            # 'Z' sorts before 'f' by plain name
        self.assertEqual(H._hdog_out_name('footlong.zeta'), 'footlong.zeta.hdog')
        self.assertIsNone(H._hdog_out_name('footlong.abc'))

    def test_options_as_the_launcher_shows_them(self):
        meta = {'format': 2, 'id': 'Mod_O', 'options': [
            {'id': 'loot', 'name': 'Loot', 'default': True, 'description': 'In \x07shops', 'core': {'edit': []}},
            {'id': 'loot', 'name': 'Loot again', 'core': {}},              # same id: one checkbox, applied together
            {'id': 'odd', 'name': 'Odd', 'core': 'not a recipe'},
            {'id': 'a:b', 'name': 'Bad id', 'core': {}}, {'name': 'No id', 'core': {}}, 'junk']}
        r = H.inspect(mod_zip(self.p('o.h3mod'), meta))
        self.assertTrue(r['ok'])
        self.assertEqual(r['options'], [
            {'id': 'loot', 'name': 'Loot', 'description': 'In shops', 'kind': 'toggle', 'group': None, 'default': False,
             'file_default': True, 'available': True, 'reason': None},
            {'id': 'odd', 'name': 'Odd', 'description': None, 'kind': 'toggle', 'group': None, 'default': False,
             'file_default': False, 'available': False, 'reason': H._t('option_broken')}])

    def test_overlap(self):
        self.assertTrue(H._overlap(['a'], ['a', 'b']))
        self.assertTrue(H._overlap(['a', 0], ['a', 0, 'x']))
        self.assertFalse(H._overlap(['a', 0], ['a', 1]))
        self.assertTrue(H._overlap(['m', {'first': 'k'}], ['m', {'first': 'k'}]))
        self.assertEqual(H._path_text(['_roundContainers', 0, 'Capacity']), '_roundContainers[0].Capacity')

    def test_mod_spec(self):
        self.assertEqual(H._mod_spec('x.h3mod::loot,more'), ('x.h3mod', ['loot', 'more']))
        self.assertEqual(H._mod_spec(('x.h3mod', ['loot'])), ('x.h3mod', ['loot']))
        self.assertEqual(H._mod_spec({'path': 'x.h3mod'}), ('x.h3mod', []))

    def test_compile_without_content_reports(self):
        r = H.compile(self.p('nowhere'), [], self.p('out'))
        self.assertFalse(r['ok'])
        self.assertIn('content', r['error'])


# ============================================================================================ the seven test mods
@unittest.skipUnless(HAVE_MODS, 'needs the test mods (RECOMP_TEST_MODS)')
class InspectTestMods(unittest.TestCase):
    def test_all_seven(self):
        want = {'Mod_NoRepopulation.h3mod': ('Mod_NoRepopulation', '2'), 'M1911_150rdV6.h3mod': ('Mod_Free150rdM1911Mags', '6'),
                'Mexicattos_Special_Ammunition_Depot.h3mod': ('Mod_MexicattosSpecialAmmunitionDepot', '4'),
                'Mod_Lightsaber.h3mod': ('Mod_Lightsaber', '2'), 'Mod_GravityGun.h3mod': ('Mod_GravityGun', '2'),
                'Mod_ArthurFord.h3mod': ('Mod_ArthurFord', '1'), 'Resource_Coin_Campaign.h3mod': ('Mod_ResourceBrick', '15')}
        for f, (mid, ver) in want.items():
            r = H.inspect(os.path.join(MODS, f))
            self.assertEqual((r['kind'], r['ok'], r['id'], r['version'], r['format']), ('h3mod', True, mid, ver, 2), f)
            self.assertTrue(r['name'])
        self.assertEqual([o['id'] for o in H.inspect(os.path.join(MODS, 'Mod_Lightsaber.h3mod'))['options']], ['loot'])


# ============================================================================================== against PC content
def mass_mod(path, mid, grams, option_grams=None, where_rooms=False):
    """a made-up recipe: sets the M1911A1 magazine's mass (an option can set it again), or every room's repopulate"""
    core = {'edit': [{'target': {'key': 'M1911A1_7rd_Magazine'}, 'edits': [{'path': ['_massGrams'], 'set': grams}]}]}
    if where_rooms:
        core = {'edit': [{'target': {'where': {'script': 'RoomProfile'}}, 'edits': [{'path': ['repopulate'], 'set': grams}]}]}
    meta = {'format': 2, 'id': mid, 'name': mid, 'version': 1, 'core': core}
    if option_grams is not None:
        meta['options'] = [{'id': 'heavier', 'name': 'Heavier', 'default': False,
                            'core': {'edit': [{'target': {'key': 'M1911A1_7rd_Magazine'},
                                               'edits': [{'path': ['_massGrams'], 'set': option_grams}]}]}}]
    return mod_zip(path, meta)


def _compiled_value(out, key, field):
    import hdog
    first = os.path.join(out, H.FIRST)
    e = next(x for x in hdog.manifest(first) if x['name'] == 'footlong.base')
    sf = H.SFile.read(H.read_bundle(hdog.read_bundle(e['off'], e['size'], first)).main().data)
    ab = sf.read_tree(next(sf.objects[p] for p in sf.order if sf.types[sf.objects[p].type_index].class_id == 142))
    pid = next(c['second']['asset']['m_PathID'] for c in ab['m_Container'] if c['first'] == key)
    return sf.read_tree(sf.objects[pid])[field]


def _five():
    return [os.path.join(MODS, 'Mod_NoRepopulation.h3mod'), os.path.join(MODS, 'M1911_150rdV6.h3mod'),
            os.path.join(MODS, 'Mexicattos_Special_Ammunition_Depot.h3mod'), os.path.join(MODS, 'Mod_Lightsaber.h3mod') + '::loot',
            os.path.join(MODS, 'Mod_GravityGun.h3mod') + '::loot']


@unittest.skipUnless(HAVE_MODS and HAVE_CONTENT, 'needs the test mods and a converted PC content folder (RECOMP_TEST_CONTENT)')
class AgainstContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='h3mod_content_')
        cls.cache = os.path.join(cls.tmp, 'cache')
        cls.out = os.path.join(cls.tmp, 'out')
        cls.res = H.compile(CONTENT, _five(), cls.out, cache_dir=cls.cache)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_check(self):
        for f in WORKING:
            r = H.check(os.path.join(MODS, f), CONTENT)
            self.assertTrue(r['ok'] and r['fits'], (f, r['problems']))
        for f in OTHER_VERSION:
            r = H.check(os.path.join(MODS, f), CONTENT)
            self.assertFalse(r['ok'], f)
            self.assertIs(r['fits'], False, f)
            self.assertTrue(r['problems'][0].startswith(H._t('other_version', build='200596')), r['problems'])

    def test_order_options_and_conflicts(self):
        """two made-up recipes setting the same field, compiled in both orders: the later one wins, as on the Quest"""
        a = mass_mod(os.path.join(self.tmp, 'a.h3mod'), 'Mod_TestA', 111)
        b = mass_mod(os.path.join(self.tmp, 'b.h3mod'), 'Mod_TestB', 222, option_grams=333)
        out = os.path.join(self.tmp, 'order')
        r = H.compile(CONTENT, [a, b], out, cache_dir=self.cache)
        self.assertTrue(r['ok'], r)
        self.assertEqual(_compiled_value(out, 'M1911A1_7rd_Magazine', '_massGrams'), 222)
        self.assertEqual(len(r['conflicts']), 1)
        c = r['conflicts'][0]
        self.assertEqual((c['kind'], c['first'], c['second'], c['winner'], c['field'], c['objects']),
                         ('field', a, b, b, '_massGrams', ['M1911A1_7rd_Magazine']))
        self.assertEqual(c['text'], H._t('c_field', a='Mod_TestA', b='Mod_TestB', field='mass', what='M1911A1_7rd_Magazine'))

        def mass_checks():
            rec = H._read_json(os.path.join(out, H.RECORD))
            return {m['id']: [x for x in m['checks'] if x['path'] == ['_massGrams']] for m in rec['expect']['mods']}
        # what the probe checks: the value the game holds (the winner's), and for the overridden mod, by whom
        ck = mass_checks()
        self.assertEqual((ck['Mod_TestB'][0]['num'], ck['Mod_TestB'][0].get('overridden_by')), (222.0, None))
        self.assertEqual((ck['Mod_TestA'][0]['num'], ck['Mod_TestA'][0]['overridden_by'], ck['Mod_TestA'][0]['own']),
                         (222.0, 'Mod_TestB', {'kind': 'num', 'num': 111.0}))
        self.assertFalse(any(k.startswith('_') for m in ck.values() for x in m for k in x))
        self.assertFalse(H.up_to_date(CONTENT, [b, a], out))             # the order is part of what was compiled
        r = H.compile(CONTENT, [b, a], out, cache_dir=self.cache)
        self.assertFalse(r['skipped'])
        self.assertEqual(_compiled_value(out, 'M1911A1_7rd_Magazine', '_massGrams'), 111)
        self.assertEqual((r['conflicts'][0]['first'], r['conflicts'][0]['winner']), (b, a))
        ck = mass_checks()
        self.assertEqual((ck['Mod_TestA'][0]['num'], ck['Mod_TestA'][0].get('overridden_by')), (111.0, None))
        self.assertEqual((ck['Mod_TestB'][0]['num'], ck['Mod_TestB'][0]['overridden_by']), (111.0, 'Mod_TestA'))
        # an option on: applied after the mod's own recipe; "path::option" and (path, [options]) both work
        for spec in (b + '::heavier', (b, ['heavier'])):
            r = H.compile(CONTENT, [a, spec], out, cache_dir=self.cache)
            self.assertEqual(r['per_mod'][b]['options_applied'], ['heavier'])
            self.assertEqual(_compiled_value(out, 'M1911A1_7rd_Magazine', '_massGrams'), 333)
        self.assertTrue(H.up_to_date(CONTENT, [a, (b, ['heavier'])], out))
        self.assertFalse(H.up_to_date(CONTENT, [a, b], out))             # an option turned off recompiles
        # an option this version of the mod does not have: left out with a warning, the mod still compiles
        r = H.compile(CONTENT, [a, b + '::nope'], out, cache_dir=self.cache)
        self.assertTrue(r['per_mod'][b]['ok'])
        self.assertEqual(r['per_mod'][b]['options_applied'], [])
        self.assertEqual(r['per_mod'][b]['warnings'], [H._t('option_missing', name='nope')])
        # many objects: one entry with the count; a check of each option on its own
        ra = mass_mod(os.path.join(self.tmp, 'ra.h3mod'), 'Mod_RoomsA', 1, where_rooms=True)
        r = H.compile(CONTENT, [ra, os.path.join(MODS, 'Mod_NoRepopulation.h3mod')], out, cache_dir=self.cache)
        rooms = [x for x in r['conflicts'] if x['field'] == 'repopulate']
        self.assertEqual(len(rooms), 1)
        self.assertGreater(rooms[0]['count'], 200)
        self.assertEqual(rooms[0]['winner'], os.path.join(MODS, 'Mod_NoRepopulation.h3mod'))
        ch = H.check(b, CONTENT)
        self.assertEqual([(o['id'], o['ok']) for o in ch['options']], [('heavier', True)])
        ch = H.check(os.path.join(MODS, 'Resource_Coin_Campaign.h3mod'), CONTENT)
        self.assertEqual(ch['options'][0]['problems'], ['The mod itself does not fit.'])

    def test_the_five_meet_over_the_modded_folder(self):
        five = [p.split('::')[0] for p in _five()]
        shared = [c for c in self.res['conflicts'] if c['kind'] == 'shared']
        self.assertTrue(shared and all(c['field'] == 'ItemSpawnerFolder/Modded' and c['winner'] == five[1] for c in shared), shared)
        self.assertFalse([c for c in self.res['conflicts'] if c['kind'] in ('field', 'list')])
        opts = {os.path.basename(p): m['options_applied'] for p, m in self.res['per_mod'].items()}
        self.assertEqual(opts['Mod_Lightsaber.h3mod'], ['loot'])
        self.assertEqual(opts['M1911_150rdV6.h3mod'], [])

    def test_compile_result(self):
        r = self.res
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['modules'], [H.FIRST, H.LAST])
        self.assertEqual(sorted(os.path.basename(p.split('::')[0]) for p in r['per_mod']), sorted(WORKING))
        notes = {os.path.basename(p.split('::')[0]): m['notes'] for p, m in r['per_mod'].items()}
        self.assertEqual(notes['M1911_150rdV6.h3mod'].get('stream_edits_dropped'), 2)
        self.assertEqual(sum(n.get('astc_overwrites', 0) for n in notes.values()), 4)
        self.assertEqual(sum(n.get('overwrites_kept', 0) for n in notes.values()), 2)        # RGBA32, as they are
        self.assertEqual(sum(n.get('bc7', 0) for n in notes.values()), 25)                   # 21 new + 4 overwrites

    def test_read_back(self):
        import hdog
        import UnityPy
        first, last = os.path.join(self.out, H.FIRST), os.path.join(self.out, H.LAST)
        base_cat, _ = hdog.catalog(os.path.join(CONTENT, 'footlong.base.hdog'))
        for p in (first, last):
            cat, _ = hdog.catalog(p)
            self.assertEqual((cat['ModuleNamespace'], cat['FileIndex']), ('footlong.base', 0))
            self.assertEqual(cat['RefIdRemaps'], base_cat['RefIdRemaps'])
            for k, v in base_cat['AssetToBundleMap'].items():
                self.assertEqual(cat['AssetToBundleMap'][k], v)
        self.assertEqual([e['fourcc'] for e in hdog.manifest(last)], ['INFO'])
        entries = hdog.manifest(first)
        self.assertEqual([(e['name'], e['fourcc']) for e in entries[:2]], [('manifest', 'INFO'), ('footlong.base', 'UABP')])
        names = [e['name'] for e in entries if e['fourcc'] == 'UABR']
        self.assertEqual(names, ['footlong.base_Mod_M1911A1_150rd_Magazine', 'footlong.base_Mod_M1911_150rd_Magazine',
                                 'footlong.base_MexicattosAmmoSpawnerIcon', 'footlong.base_OverkillAmmoSpawnerIcon',
                                 'footlong.base_Mod_Lightsaber', 'footlong.base_Mod_GravityGun'])
        cat, _ = hdog.catalog(first)
        recipes = {}
        for f in WORKING:
            with zipfile.ZipFile(os.path.join(MODS, f)) as z:
                recipes[f] = json.loads(z.read('mod.json'))
        for f, m in recipes.items():
            for b in m.get('bundles') or []:
                for g in b['guids']:
                    self.assertEqual(cat['AssetToBundleMap'][g], b['name'])
                self.assertIn(b['name'], cat['BundleDependencyMap'])
        self.assertEqual(cat['BundleDependencyMap']['footlong.base_Mod_GravityGun'],
                         base_cat['BundleDependencyMap'][base_cat['AssetToBundleMap'][self._prefab_guid('USAS12')]])
        bc7, other = 0, []
        for e in entries:
            if e['fourcc'] not in ('UABP', 'UABR'):
                continue
            env = UnityPy.load(io.BytesIO(hdog.read_bundle(e['off'], e['size'], first)))
            self.assertEqual({int(sf._m_target_platform) for sf in env.assets}, {19}, e['name'])
            if e['fourcc'] == 'UABP':
                ab = next(o for o in env.objects if o.type.name == 'AssetBundle').read_typetree()
                keys = {k for k, _ in ab['m_Container']}
                for k in ('Mod_M1911A1_150rd_Magazine', 'Mod_M1911_150rd_Magazine', 'Mod_Lightsaber', 'Mod_GravityGun',
                          'ItemSpawnerFolder/Modded', 'Round_12GA_2_75_LeadRoundSlug_Cannonball'):
                    self.assertIn(k, keys)
                self.assertEqual([k for k, _ in ab['m_Container']], sorted((k for k, _ in ab['m_Container']), key=lambda s: s.encode()))
                rooms = [o for o in env.objects if o.type.name == 'MonoBehaviour' and o.serialized_type.node is not None]
                n = 0
                for o in rooms:
                    t = o.read_typetree()
                    if 'repopulate' in t and 'RefId' in t and 'repopulateStartTime' not in t:     # rooms, not levels
                        self.assertFalse(t['repopulate'], t.get('m_Name')); n += 1
                self.assertGreater(n, 200)
                continue
            for o in env.objects:
                if o.type.name != 'Texture2D':
                    continue
                d = o.read()
                fmt = int(d.m_TextureFormat)
                if fmt == H.BC7:
                    w, h, size = d.m_Width, d.m_Height, 0
                    for _ in range(d.m_MipCount):
                        size += -(-w // 4) * -(-h // 4) * 16
                        w, h = max(1, w // 2), max(1, h // 2)
                    self.assertEqual(len(d.image_data), size, d.m_Name)
                    self.assertEqual(d.m_CompleteImageSize, size, d.m_Name)
                    self.assertEqual(d.m_StreamData.path, '', d.m_Name)
                    bc7 += 1
                else:
                    other.append((e['name'], d.m_Name, fmt))
                self.assertNotIn(fmt, H.ASTC_LDR, d.m_Name)
                self.assertNotIn(fmt, H.ASTC_HDR, d.m_Name)
        self.assertGreaterEqual(bc7, 25)
        self.assertTrue(all(f == 4 for _, _, f in other), other)          # the RGBA32 sprites, as on the Quest

    def _prefab_guid(self, key):
        c = H.Content(CONTENT)
        core = H.Core(H._core_base(c))
        return core.tree(core.key(key))['_prefab']['_assetGuid']

    def test_compiled_values(self):
        c = H.Content(CONTENT)
        import hdog
        entries = {e['name']: e for e in hdog.manifest(os.path.join(self.out, H.FIRST))}
        e = entries['footlong.base']
        b = H.read_bundle(hdog.read_bundle(e['off'], e['size'], os.path.join(self.out, H.FIRST)))
        sf = H.SFile.read(b.main().data)
        base = H._core_base(c)
        ab = sf.read_tree(next(sf.objects[p] for p in sf.order if sf.types[sf.objects[p].type_index].class_id == 142))
        keys = {e['first']: e['second']['asset']['m_PathID'] for e in ab['m_Container']}
        mag = sf.read_tree(sf.objects[keys['Mod_M1911A1_150rd_Magazine']])
        self.assertEqual(mag['RefId']['_refId'], 'extref://footlong.base/Mod_M1911A1_150rd_Magazine')
        caps = []
        for p in mag['_propertiesList']:
            t = sf.read_tree(sf.objects[p['m_PathID']])
            if '_capacity' in t:
                caps.append(t['_capacity'])
        self.assertEqual(caps, [150])
        # objects the mods do not touch are byte for byte the base's
        same = sum(1 for p, o in base.sf.objects.items() if bytes(sf.data(sf.objects[p])) == bytes(base.sf.data(o)))
        self.assertGreater(same, len(base.sf.objects) - 400)

    def test_expectations_for_the_probe(self):
        rec = H._read_json(os.path.join(self.out, H.RECORD))
        mods = {m['id']: m for m in rec['expect']['mods']}
        self.assertEqual(set(mods), {'Mod_NoRepopulation', 'Mod_Free150rdM1911Mags', 'Mod_MexicattosSpecialAmmunitionDepot',
                                     'Mod_Lightsaber', 'Mod_GravityGun'})
        rooms = [c for c in mods['Mod_NoRepopulation']['checks'] if c['path'] == ['repopulate']]
        self.assertGreater(len(rooms), 200)
        self.assertTrue(all(c['kind'] in ('num', 'bool') and not c.get('flag') and not c.get('num') for c in rooms))
        mag = mods['Mod_Free150rdM1911Mags']
        self.assertIn('extref://footlong.base/Mod_M1911A1_150rd_Magazine', [i['ref'] for i in mag['items'] if i['spawn']])
        caps = [c for c in mag['checks'] if c['path'] == ['_capacity']]
        self.assertTrue(caps and all(c['num'] == 150 and c['prop'] == 'Footlong.Content.ItemRoundContainerDef' for c in caps))
        comp = [c for c in mag['checks'] if c.get('component') and c['path'] == ['_roundContainers', '[0]', 'Capacity']]
        self.assertTrue(comp and all(c['num'] == 150 for c in comp), mag['checks'][-5:])
        self.assertTrue(all(t['format'] in (H.BC7, 4) for m in mods.values() for t in m['textures']))

    def test_deterministic_and_rollback(self):
        out2 = os.path.join(self.tmp, 'out2')
        mods = [os.path.join(MODS, 'Mod_ArthurFord.h3mod')] + _five() + [os.path.join(MODS, 'Resource_Coin_Campaign.h3mod') + '::loot']
        r = H.compile(CONTENT, mods, out2, cache_dir=self.cache)
        self.assertFalse(r['ok'])
        bad = {os.path.basename(p.split('::')[0]): m for p, m in r['per_mod'].items() if not m['ok']}
        self.assertEqual(sorted(bad), sorted(OTHER_VERSION))
        for name in (H.FIRST, H.LAST):
            self.assertEqual(H._read_bytes(os.path.join(out2, name)), H._read_bytes(os.path.join(self.out, name)), name)

    def test_up_to_date_toggle_and_empty(self):
        out3 = os.path.join(self.tmp, 'out3')
        five = _five()
        H.compile(CONTENT, five, out3, cache_dir=self.cache)
        self.assertTrue(H.up_to_date(CONTENT, five, out3))
        self.assertFalse(H.up_to_date(CONTENT, five[:-1] + [five[-1].split('::')[0]], out3))     # an option off
        r = H.compile(CONTENT, five, out3, cache_dir=self.cache)
        self.assertTrue(r['skipped'])
        r = H.compile(CONTENT, five[:2], out3, cache_dir=self.cache)
        self.assertTrue(r['ok'] and not r['skipped'])
        self.assertLess(r['seconds'], 30)
        r = H.compile(CONTENT, [], out3, cache_dir=self.cache)
        self.assertEqual((r['ok'], r['modules']), (True, []))
        self.assertFalse(os.path.exists(os.path.join(out3, H.FIRST)) or os.path.exists(os.path.join(out3, H.LAST)))

    def _m1911_guids(self):
        """the recipe's new GUIDs of the M1911A1 magazine: (prefab, icon, spawner sprite), and the bundle name"""
        with zipfile.ZipFile(os.path.join(MODS, 'M1911_150rdV6.h3mod')) as z:
            b = json.loads(z.read('mod.json'))['bundles'][0]
        to = {tuple(r['from']['path']): r['to'] for r in b['rename']}
        return to[('_prefab', '_assetGuid')], to[('_icon', '_assetGuid')], to[('_spriteRef', '_assetGuid')], b

    def test_short_texture_in_a_recipe_bundle(self):
        p = mod_zip(os.path.join(self.tmp, 'evil.h3mod'), {'format': 2, 'id': 'Mod_Evil', 'bundles': [
            {'name': 'footlong.base_Mod_Evil', 'file': 'b.bundle'}]}, {'b.bundle': tex_bundle(8192, 8192, 48, b'\0' * 16)})
        r = H.check(p, CONTENT)
        self.assertFalse(r['ok'])
        self.assertEqual(r['problems'][0], H._t('tex_short', what='The mod', name='tex'))

    def test_m1911_icons_read_back_by_name(self):
        """the M1911 recipe renames the magazine's texture (the spawner sprite's picture) and the prefab, but not the
        sprite nor the separate icon texture, while its definitions ask for both under the new name: the game's
        sub-asset lookup finds neither, on the Quest as here. The objects are all there, with the PC pixels."""
        import hdog
        _prefab, icon, sprite, b = self._m1911_guids()
        first = os.path.join(self.out, H.FIRST)
        e = next(x for x in hdog.manifest(first) if x['name'] == b['name'])
        bundle = H.read_bundle(hdog.read_bundle(e['off'], e['size'], first))
        sf = H.SFile.read(bundle.main().data)
        ab = sf.read_tree(next(sf.objects[p] for p in sf.order if sf.types[sf.objects[p].type_index].class_id == 142))
        by = {}
        for ce in ab['m_Container']:
            o = sf.objects[ce['second']['asset']['m_PathID']]
            by.setdefault(ce['first'], []).append((sf.types[o.type_index].class_id, sf.read_tree(o)))
        # the spawner sprite's entry: the renamed texture, BC7 and inline on PC, and the sprite under its old name
        tex = [t for c, t in by[sprite] if c == 28]
        spr = [t for c, t in by[sprite] if c == 213]
        self.assertEqual([t['m_Name'] for t in tex], ['Mod_M1911A1_150rd_Magazine'])
        self.assertEqual((tex[0]['m_TextureFormat'], tex[0]['m_Width'], tex[0]['m_Height'], tex[0]['m_StreamData']['path']),
                         (H.BC7, 1024, 512, ''))
        self.assertEqual(len(tex[0]['image data']), tex[0]['m_CompleteImageSize'])
        self.assertEqual([t['m_Name'] for t in spr], ['M1911A1_7rd_Magazine'])
        # the icon's entry: the donor's icon texture, untouched by the recipe, streaming from the clone's own .resS
        ico = [t for c, t in by[icon] if c == 28]
        self.assertEqual([t['m_Name'] for t in ico], ['M1911A1_7rd_Magazine'])
        sd = ico[0]['m_StreamData']
        res = next(n for n in bundle.nodes if n.path.endswith('.resS'))
        self.assertEqual(sd['path'], 'archive:/' + b['cab'] + '/' + res.path)
        self.assertLessEqual(sd['offset'] + sd['size'], len(res.data))
        # the compile step says so, the probe expects exactly those four not to load
        pm = next(m for p, m in self.res['per_mod'].items() if 'M1911' in p)
        self.assertEqual(len(pm['warnings']), 4)
        self.assertEqual(sorted(pm['warnings']), sorted(H._t(k, item=i) for k in ('blank_icon', 'blank_spawner') for i in ('Mod_M1911A1_150rd_Magazine', 'Mod_M1911_150rd_Magazine')))
        rec = H._read_json(os.path.join(self.out, H.RECORD))
        missing = {m['id']: [(r['field'], r['sub']) for it in m['items'] for r in it['refs'] if r['missing']] for m in rec['expect']['mods']}
        self.assertEqual(sorted(missing.pop('Mod_Free150rdM1911Mags')),
                         sorted([('_icon', 'Mod_M1911A1_150rd_Magazine'), ('_spriteRef', 'Mod_M1911A1_150rd_Magazine'),
                                 ('_icon', 'Mod_M1911_150rd_Magazine'), ('_spriteRef', 'Mod_M1911_150rd_Magazine')]))
        self.assertTrue(all(v == [] for v in missing.values()), missing)

    @unittest.skipUnless(os.path.isfile(os.path.join(QUEST_BASE, 'footlong.base.hdog')), 'needs the Quest content')
    def test_m1911_icons_blank_on_the_quest_too(self):
        q = H.Content(QUEST_BASE)
        st = H.State(q, H._core_base(q))
        m = H.Mod(os.path.join(MODS, 'M1911_150rdV6.h3mod'))
        try:
            track = H._apply_mod(st, m, {}, dry=True)
            e = H._expectations(st, m, track)
        finally:
            m.close()
        self.assertEqual(len(e['warnings']), 4)

    def test_no_sound_banks_in_the_mod_modules(self):
        """the launcher takes the game's sound key from the first Content *.hdog (by sorted name) with a sound bank
        entry of 4096 bytes or more (rl_play.bank_container); footlong.aaa_mods.hdog sorts first, so it must have none"""
        import hdog
        for name in (H.FIRST, H.LAST):
            self.assertEqual({e['fourcc'] for e in hdog.manifest(os.path.join(self.out, name))} - {'INFO', 'UABP', 'UABR'}, set())
        sys.path.insert(0, os.path.join(REPO, 'recomp', 'release'))
        try:
            import rl_play
        finally:
            sys.path.pop(0)
        game = os.path.join(self.tmp, 'bankgame')
        os.makedirs(os.path.join(game, 'Content'))
        for name in (H.FIRST, H.LAST):
            shutil.copyfile(os.path.join(self.out, name), os.path.join(game, 'Content', name))
        cat = gzip.compress(json.dumps({'ModuleNamespace': 'footlong.base', 'FileIndex': 0}).encode())
        write_hdog(os.path.join(game, 'Content', 'footlong.base.hdog'), [('manifest', 'INFO', cat), ('footlong.base', 'UABP', b'x')])
        cat2 = gzip.compress(json.dumps({'ModuleNamespace': 'footlong.base', 'FileIndex': 2}).encode())
        write_hdog(os.path.join(game, 'Content', 'footlong.base.2.hdog'), [('manifest', 'INFO', cat2), ('Master.bank', 'FMBK', b'\0' * 4096)])
        # a converted third-party module with its own sound bank, under the name the importer gives it
        cat3 = gzip.compress(json.dumps({'ModuleNamespace': 'abc', 'FileIndex': 0}).encode())
        name = H._hdog_out_name('abc')
        self.assertEqual(name, 'zzz.abc.hdog')
        write_hdog(os.path.join(game, 'Content', name), [('manifest', 'INFO', cat3), ('abc', 'UABP', b'x'), ('abc.bank', 'FMBK', b'\0' * 8192)])
        self.assertEqual(os.path.basename(rl_play.bank_container(game)), 'footlong.base.2.hdog')

    def test_place_and_unplace(self):
        game = os.path.join(self.tmp, 'game_content')
        os.makedirs(game)
        try:
            for f in os.listdir(CONTENT):
                if f in (H.FIRST, H.LAST):
                    continue        # Quest mods a start of that game placed: not part of the game's own content
                if f.endswith('.hdog') or f == 'recomp_content.json':
                    os.link(os.path.join(CONTENT, f), os.path.join(game, f))
        except OSError:
            self.skipTest('the content folder is on another volume (no hard links)')
        r = H.place(self.out, game)
        self.assertTrue(r['ok'], r)
        self.assertEqual(sorted(r['placed']), sorted([H.FIRST, H.LAST]))
        listed = [f for f in os.listdir(game) if f.endswith('.hdog')]
        self.assertEqual(listed[0], H.FIRST)
        self.assertEqual(listed[-1], H.LAST)
        self.assertEqual(H.place(self.out, game)['placed'], [])          # already there
        self.assertEqual(sorted(H.unplace(game)), sorted([H.FIRST, H.LAST]))
        self.assertTrue(os.path.isfile(os.path.join(game, 'footlong.base.hdog')))


@unittest.skipUnless(HAVE_CONTENT and os.path.isfile(QUEST_ADDON), 'needs PC content and a Quest content module')
class ReadyMadeModule(unittest.TestCase):
    def test_quest_module_converted(self):
        tmp = tempfile.mkdtemp(prefix='h3mod_hdog_')
        try:
            # a made-up third-party module: the Quest pre-order pack's bundles under another namespace and names
            toc = H._hdog_toc(QUEST_ADDON)
            cat, _ = H._hdog_info(QUEST_ADDON, toc)
            ren = lambda n: n.replace('footlong.preorder_meta', 'testmod')
            cat = {'ModuleNamespace': 'testmod', 'FileIndex': 0,
                   'AssetToBundleMap': {k: ren(v) for k, v in cat['AssetToBundleMap'].items()},
                   'BundleDependencyMap': {ren(k): [ren(x) for x in v] for k, v in cat['BundleDependencyMap'].items()},
                   'RefIdRemaps': {}}
            ents = [('manifest', 'INFO', gzip.compress(json.dumps(cat).encode()))]
            with open(QUEST_ADDON, 'rb') as f:
                for name, off, size, cc in toc:
                    if cc in ('UABP', 'UABR'):
                        f.seek(off); ents.append((ren(name), cc, f.read(size)))
            src = os.path.join(tmp, 'testmod.hdog')
            write_hdog(src, ents)
            self.assertTrue(H.inspect(src)['ok'])
            self.assertEqual(H.inspect(src)['platform'], 'quest')
            r = H.compile(CONTENT, [src], os.path.join(tmp, 'out'))
            self.assertTrue(r['ok'], r)
            self.assertEqual(r['modules'], ['testmod.hdog'])
            # placed beside the game's content and taken out again with the mods off
            game = os.path.join(tmp, 'game_content')
            os.makedirs(game)
            try:
                for f in os.listdir(CONTENT):
                    if f.endswith('.hdog') or f == 'recomp_content.json':
                        os.link(os.path.join(CONTENT, f), os.path.join(game, f))
                linked = True
            except OSError:
                linked = False
            if linked:
                self.assertTrue(H.place(os.path.join(tmp, 'out'), game)['ok'])
                self.assertTrue(os.path.isfile(os.path.join(game, 'testmod.hdog')))
                self.assertIn('testmod.hdog', H.unplace(game))
                self.assertFalse(os.path.exists(os.path.join(game, 'testmod.hdog')))
            out = os.path.join(tmp, 'out', 'testmod.hdog')
            self.assertEqual(H.inspect(out)['platform'], 'pc')
            import hdog
            import UnityPy
            for e in hdog.manifest(out):
                if e['fourcc'] in ('UABP', 'UABR'):
                    env = UnityPy.load(io.BytesIO(hdog.read_bundle(e['off'], e['size'], out)))
                    for o in env.objects:
                        if o.type.name == 'Texture2D':
                            self.assertNotIn(int(o.read().m_TextureFormat), H.ASTC_LDR)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ======================================================================= hostile files (made here; no game data)
def type_blob(cid, nodes):
    """a type tree blob as a serialized file stores it: nodes [(type, name, level, flags)]"""
    strs = bytearray()

    def at(t):
        o = len(strs); strs.extend(t.encode() + b'\0'); return o
    nb = b''.join(struct.pack('<HBBIIiiiQ', 1, lvl, 0, at(t), at(n), -1, i, fl, 0) for i, (t, n, lvl, fl) in enumerate(nodes))
    return struct.pack('<iBh', cid, 0, -1) + b'\0' * 16 + struct.pack('<ii', len(nodes), len(strs)) + nb + bytes(strs) + \
        struct.pack('<i', 0)


def _string(name, lvl):
    return [('string', name, lvl, 0), ('Array', 'Array', lvl + 1, 0x4000), ('int', 'size', lvl + 2, 0),
            ('char', 'data', lvl + 2, 0)]


TEX_NODES = ([('Texture2D', 'Base', 0, 0)] + _string('m_Name', 1) +
             [('int', f, 1, 0) for f in ('m_Width', 'm_Height', 'm_CompleteImageSize', 'm_TextureFormat', 'm_MipCount',
                                         'm_ImageCount')] +
             [('TypelessData', 'image data', 1, 0x4000), ('int', 'size', 2, 0), ('UInt8', 'data', 2, 0),
              ('StreamingInfo', 'm_StreamData', 1, 0), ('UInt64', 'offset', 2, 0), ('unsigned int', 'size', 2, 0)] +
             _string('path', 2))


def serialized(cid, nodes, values):
    """a serialized file (format 22) with one type and one object per value"""
    t, _ = H._parse_type(type_blob(cid, nodes), 0, '<', True)
    sf = H.SFile.__new__(H.SFile)
    sf.version, sf.little, sf.E, sf.meta_start, sf.data_offset, sf.b = 22, True, '<', 48, 0, b''
    sf.meta_head = b'6000.3.3f1\0' + struct.pack('<i', 13) + b'\x01'
    sf.types, sf.objects, sf.order, sf.scripts, sf.externals = [t], {}, [], [], []
    sf.meta_tail = struct.pack('<i', 0) + b'\0'
    for i, v in enumerate(values):
        out = bytearray()
        H._write_value(t.root, v, out, '<')
        sf.add(100 + i, 0, bytes(out))
    return sf.write()


def tex_bundle(w, h, fmt, data, mips=1, stream=None, res=b''):
    """a Quest-style bundle with one Texture2D: inline pixels, or stream=(offset, size) into its .resS"""
    cab = 'CAB-' + 'ab' * 16
    sd = {'offset': stream[0], 'size': stream[1], 'path': f'archive:/{cab}/{cab}.resS'} if stream else \
        {'offset': 0, 'size': 0, 'path': ''}
    v = {'m_Name': 'tex', 'm_Width': w, 'm_Height': h, 'm_CompleteImageSize': len(data), 'm_TextureFormat': fmt,
         'm_MipCount': mips, 'm_ImageCount': 1, 'image data': data, 'm_StreamData': sd}
    nodes = [H.Node(cab, 4, serialized(28, TEX_NODES, [v]))]
    if stream:
        nodes.append(H.Node(cab + '.resS', 0, res))
    return H.write_bundle(H.Bundle(8, '5.x.x', '6000.3.3f1', nodes))


def fake_content(d):
    """a converted content folder as far as Content() reads it: footlong.base.hdog (+ .1)"""
    os.makedirs(d, exist_ok=True)
    cat = lambda i: gzip.compress(json.dumps({'ModuleNamespace': 'footlong.base', 'FileIndex': i, 'AssetToBundleMap': {},
                                              'BundleDependencyMap': {}, 'RefIdRemaps': {}}).encode())
    write_hdog(os.path.join(d, 'footlong.base.hdog'), [('manifest', 'INFO', cat(0)), ('footlong.base', 'UABP', b'CORE' * 64)])
    write_hdog(os.path.join(d, 'footlong.base.1.hdog'), [('manifest', 'INFO', cat(1)), ('footlong.base_part', 'UABR', b'PART' * 64)])
    return d


def module_hdog(path, ns, bundles=(), banks=()):
    cat = gzip.compress(json.dumps({'ModuleNamespace': ns, 'FileIndex': 0, 'AssetToBundleMap': {}, 'BundleDependencyMap': {},
                                    'RefIdRemaps': {}}).encode())
    write_hdog(path, [('manifest', 'INFO', cat)] + [(n, 'UABP' if i == 0 else 'UABR', b) for i, (n, b) in enumerate(bundles)] +
               [(n, 'FMBK', b) for n, b in banks])
    return path


COPY_CHILD = ('import json, shutil, sys\n'
              'for s, d in json.load(open(sys.argv[1])): shutil.copyfile(s, d)\n')


class TextTable(unittest.TestCase):
    """every sentence the player can read comes from H.TEXT, written to the project's rules"""
    def test_style(self):
        import string
        wheres = {'list', 'fit', 'warning', 'option', 'conflict', 'start'}
        for key, (where, text) in H.TEXT.items():
            self.assertIn(where, wheres, key)
            for bad in (';', ':', '(', ')', '\u2022', ' - ', '  '):
                self.assertNotIn(bad, text, key)
            self.assertTrue(text[0].isupper() or text[0] in '{', key)
            self.assertTrue(text.endswith('.') or key == 'c_many', key)
            fields = {f for _, f, _, _ in string.Formatter().parse(text) if f}
            self.assertEqual(H._t(key, **{f: 'X' for f in fields}).count('{'), 0, key)

    def test_keys_used_and_known(self):
        import re as _re
        src = H._read_bytes(H.__file__).decode('utf-8')
        used = set(_re.findall(r"(?:ModError|VersionError|_t)\('([a-z0-9_]+)'", src))
        self.assertEqual(sorted(used - set(H.TEXT)), [])                       # every key the code asks for exists
        self.assertEqual([k for k in H.TEXT if src.count(f"'{k}'") < 2], [])    # every sentence is used somewhere
        # no exception with a sentence of its own: the text comes from the table
        self.assertEqual(_re.findall(r"(?:ModError|VersionError)\(f?'[^']*\s[^']*'\)", src), [])

    def test_text_file_for_the_user(self):
        lines = H.text_list()
        self.assertEqual(sum(1 for x in lines if x.startswith('New:')), len(H.TEXT))


class Hostile(Tmp):
    # ---- 1: names of the game's own content, in any letter case; placing and removing only what is ours
    def test_module_names(self):
        bad = ['FOOTLONG.BASE.1', 'Footlong.Base', 'footlong.BASE', 'footlong.base.2', 'footlong.basement', 'MyMod',
               'nul', 'con.skins', 'com1', 'footlong.aaa_mods', 'FOOTLONG.PREORDER_META', 'a b', 'x..y', '']
        for ns in bad:
            self.assertIsNotNone(H._ns_problem(ns), ns)
            p = module_hdog(self.p('m.hdog'), ns, [('b', b'UnityFS\0x')])
            self.assertFalse(H.inspect(p)['ok'], ns)
        for ns in ('mymod', 'my.skins_2', 'footlong.extra'):
            self.assertIsNone(H._ns_problem(ns), ns)
        for name in ('FOOTLONG.BASE.1.hdog', 'footlong.base.hdog', 'Footlong.Preorder_Meta.hdog', 'NUL.hdog',
                     'recomp_content.json', '..\\x.hdog', 'Upper.hdog'):
            self.assertTrue(H._protected(name), name)
        self.assertFalse(H._protected('zzz.abc.hdog'))

    def _record(self, out, content, modules):
        os.makedirs(out, exist_ok=True)
        files = {}
        for name, data in modules.items():
            put(os.path.join(out, name), data)
            files[name] = {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        rec = {'format': H.RECORD_FORMAT, 'inputs': {'content': H.Content(content).identity()},
               'modules': list(modules), 'files': files}
        with open(os.path.join(out, H.RECORD), 'w', encoding='utf-8') as f:
            json.dump(rec, f)

    def test_place_never_touches_the_game(self):
        game = fake_content(self.p('Content'))
        base1 = H._read_bytes(os.path.join(game, 'footlong.base.1.hdog'))
        out = self.p('compiled')
        for evil in ('FOOTLONG.BASE.1.hdog', 'footlong.base.1.hdog', 'Footlong.Base.1.hdog'):
            self._record(out, game, {evil: b'HDOG\0evil'})
            r = H.place(out, game)
            self.assertFalse(r['ok'], evil)
            self.assertEqual(H._read_bytes(os.path.join(game, 'footlong.base.1.hdog')), base1)
        # a file of the module's name that RETUBED did not put there: left alone, the mods are not placed
        shutil.rmtree(out)
        self._record(out, game, {'zzz.abc.hdog': b'HDOG\0mine'})
        put(os.path.join(game, 'ZZZ.ABC.hdog'), b'someone else')
        r = H.place(out, game)
        self.assertFalse(r['ok'])
        self.assertEqual(r['problems'][0], H._t('place_foreign', name='ZZZ.ABC.hdog'))
        self.assertEqual(H._read_bytes(os.path.join(game, 'ZZZ.ABC.hdog')), b'someone else')
        os.remove(os.path.join(game, 'ZZZ.ABC.hdog'))
        # ours: placed, replaced by a newer build of it, and taken out again
        self.assertTrue(H.place(out, game)['ok'])
        self._record(out, game, {'zzz.abc.hdog': b'HDOG\0mine, newer'})
        r = H.place(out, game)
        self.assertEqual((r['ok'], r['placed']), (True, ['zzz.abc.hdog']))
        self.assertEqual(H.unplace(game), ['zzz.abc.hdog'])
        self.assertEqual(sorted(os.listdir(game)), ['footlong.base.1.hdog', 'footlong.base.hdog'])

    def test_unplace_only_what_it_placed(self):
        game = fake_content(self.p('Content'))
        put(os.path.join(game, 'zzz.abc.hdog'), b'changed since')
        base1 = os.path.join(game, 'footlong.base.1.hdog')
        marker = {'modules': {'footlong.base.1.hdog': {'size': os.path.getsize(base1), 'sha256': H._sha256_file(base1)},
                              'FOOTLONG.BASE.HDOG': {'size': 1, 'sha256': 'x'},
                              'zzz.abc.hdog': {'size': 5, 'sha256': 'not its hash'}}}
        with open(os.path.join(game, H.PLACED), 'w', encoding='utf-8') as f:
            json.dump(marker, f)
        self.assertEqual(H.unplace(game), [])
        self.assertEqual(sorted(os.listdir(game)), ['footlong.base.1.hdog', 'footlong.base.hdog', 'zzz.abc.hdog'])

    def test_two_modules_one_file(self):
        game = fake_content(self.p('Content'))
        a = module_hdog(self.p('a.hdog'), 'abc', [('abc', tex_bundle(4, 4, 4, b'\0' * 64))])
        b = module_hdog(self.p('b.hdog'), 'zzz.abc', [('zzz.abc', tex_bundle(4, 4, 4, b'\0' * 64))])
        old = H._child_argv
        H._child_argv = lambda: [sys.executable, '-I', '-c', COPY_CHILD]
        try:
            r = H.compile(game, [a, b], self.p('out'))
        finally:
            H._child_argv = old
        self.assertTrue(r['per_mod'][a]['ok'], r['per_mod'][a])
        self.assertEqual(r['per_mod'][b]['problems'], [H._t('pack_same_name')])
        self.assertEqual(r['modules'], ['zzz.abc.hdog'])

    # ---- 2: a texture that claims more pixels than it has never reaches a native decoder
    def test_short_texture_data_refused(self):
        astc4 = 48
        cases = [tex_bundle(8192, 8192, astc4, b'\0' * 16),                                  # inline, one block
                 tex_bundle(64, 64, astc4, b'', stream=(0, 4096), res=b'\0' * 100),            # past its .resS
                 tex_bundle(64, 64, astc4, b'', stream=(10 ** 9, 4096), res=b'\0' * 5000),
                 tex_bundle(16384, 4, astc4, b'\0' * 65536),                                   # beyond the size limit
                 tex_bundle(64, 64, 66, b'\0' * 16, mips=2)]                                   # HDR, short
        for i, data in enumerate(cases):
            with self.assertRaises(H.ModError, msg=i):
                H._check_prebuilt(data, 'the bundle x', [H.MAX_PIXELS])
        H._check_prebuilt(tex_bundle(64, 64, astc4, b'', stream=(16, 4096), res=b'\0' * 5000), 'ok', [H.MAX_PIXELS])
        H._check_prebuilt(tex_bundle(8, 8, astc4, b'\0' * 64), 'ok', [H.MAX_PIXELS])
        with self.assertRaises(H.ModError):          # many large textures: more than one mod may have decoded
            H._check_prebuilt(tex_bundle(8192, 8192, astc4, b'\0' * (2048 * 2048 * 16)), 'x', [100])
        # the recipe path checks its own textures the same way (exact size, texel budget)
        with self.assertRaises(H.ModError):
            H._texture_pixels_fix({'m_Width': 8192, 'm_Height': 8192, 'm_MipCount': 1, 'image data': b'\0' * 16}, astc4, {}, True)

    def test_short_texture_through_check_and_compile(self):
        game = fake_content(self.p('Content'))
        evil = module_hdog(self.p('evil.hdog'), 'evilmod', [('evilmod', tex_bundle(8192, 8192, 48, b'\0' * 16))])
        r = H.check(evil, game)
        self.assertFalse(r['ok'])
        self.assertEqual(r['problems'][0], H._t('tex_short', what='The content pack', name='tex'))
        old = H._child_argv
        H._child_argv = lambda: self.fail('the converter must not be started')
        try:
            r = H.compile(game, [evil], self.p('out'))
        finally:
            H._child_argv = old
        self.assertEqual(r['modules'], [])
        self.assertEqual(r['per_mod'][evil]['problems'][0], H._t('tex_short', what='The content pack', name='tex'))

    def test_converter_crash_is_a_message(self):
        old = H._child_argv
        try:
            # a real access violation in the child, as a decoder reading past its buffer causes
            H._child_argv = lambda: [sys.executable, '-I', '-c', 'import faulthandler; faulthandler.disable(); faulthandler._read_null()']
            with self.assertRaises(H.ModError) as cm:
                H._transcode_in_child([tex_bundle(4, 4, 4, b'\0' * 64)], 'The content pack')
            self.assertEqual(str(cm.exception), H._t('convert_stopped', what='The content pack', code='0xC0000005'))
            H._child_argv = lambda: [sys.executable, '-I', '-c', COPY_CHILD]
            blob = tex_bundle(4, 4, 4, b'\0' * 64)
            self.assertEqual(H._transcode_in_child([blob], 'x'), [blob])
        finally:
            H._child_argv = old

    # ---- 5: a type tree that reads as millions of values from a few bytes
    def test_type_tree_of_empty_values(self):
        nodes = [('Base', 'Base', 0, 0), ('vector', 'outer', 1, 0), ('Array', 'Array', 2, 0), ('int', 'size', 3, 0),
                 ('vector', 'data', 3, 0), ('Array', 'Array', 4, 0), ('int', 'size', 5, 0), ('Empty', 'data', 5, 0)]
        t, _ = H._parse_type(type_blob(9999, nodes), 0, '<', True)
        L = 4096
        with self.assertRaises(H.BadFile):
            H._read_value(t.root, struct.pack('<i', L) * (L // 4), 0, '<')
        # a list of ints longer than the bytes left
        t2, _ = H._parse_type(type_blob(9998, [('Base', 'Base', 0, 0), ('vector', 'v', 1, 0), ('Array', 'Array', 2, 0),
                                                ('int', 'size', 3, 0), ('int', 'data', 3, 0)]), 0, '<', True)
        with self.assertRaises(H.BadFile):
            H._read_value(t2.root, struct.pack('<i', 1000) + b'\0' * 40, 0, '<')

    def test_work_budget(self):
        old = H.WORK_BUDGET
        H.WORK_BUDGET = 1_000_000
        H._budget(True)
        try:
            with self.assertRaises(H.ModError):
                H.ops_apply({'l': list(range(100000))}, [{'path': ['l'], 'remove': 0}] * 1000, lambda s: None)
        finally:
            H._budget(False)
            H.WORK_BUDGET = old
        H.ops_apply({'l': list(range(100000))}, [{'path': ['l'], 'remove': 0}] * 20, lambda s: None)   # no budget: fine

    # ---- 6: a table that lists one region many times
    def test_overlapping_and_duplicate_entries(self):
        blob = b'\0' * 1000
        for dup in (False, True):
            p = self.p(f'bomb{dup}.hdog')
            with open(p, 'wb') as f:
                f.write(b'HDOG\0')
                cat = gzip.compress(json.dumps({'ModuleNamespace': 'bomb', 'FileIndex': 0}).encode())
                ents = [('manifest', 5, len(cat), 'INFO')]; f.write(cat)
                ents.append(('blob', f.tell(), len(blob), 'UABP')); f.write(blob)
                ents += [('blob' if dup else f'j{i}', ents[-1][1] if not dup else f.tell(), len(blob) if not dup else 0, 'UABR')
                         for i in range(3)]
                moff = f.tell()
                for n, o, s_, c in ents:
                    f.write(struct.pack('<II', o, s_) + bytes([len(n)]) + n.encode() + c.encode())
                f.write(struct.pack('<II', len(ents), moff))
            with self.assertRaises(H.BadFile):
                H._hdog_toc(p)
            self.assertFalse(H.inspect(p)['ok'])

    def test_bundle_unpack_bounded_by_its_size(self):
        info = bytearray(16) + struct.pack('>i', 1) + struct.pack('>IIH', 1 << 30, 10, 2) + struct.pack('>i', 1) + \
            struct.pack('>qqI', 0, 1 << 30, 4) + b'CAB-x\0'
        head = b'UnityFS\0' + struct.pack('>I', 8) + b'5.x.x\0' + b'6000.3.3f1\0'
        hl = len(head) + 20
        pad = (hl + 15) // 16 * 16 - hl
        body = b'\0' * pad + bytes(info) + b'\0' * 10
        b = head + struct.pack('>qIII', hl + len(body), len(info), len(info), 0x40) + body
        with self.assertRaises(H.BadFile):
            H.read_bundle(b, ratio=64)

    def test_text_cleaned(self):
        self.assertEqual(H._clean('Evil‮gnp.exe​ \t name\nline', 200), 'Evilgnp.exe name line')
        self.assertEqual(H._clean('a\n\n\n\nb\x07  c', 200, lines=True), 'a\n\nb c')
        self.assertEqual(H._clean('x' * 500, 10), 'x' * 10)
        r = H.inspect(mod_zip(self.p('t.h3mod'), {'format': 2, 'id': 'Mod_‮T', 'name': 'N‮a\u0000me\nx',
                                                   'options': [{'id': 'o', 'name': 'O⁦pt', 'core': {}}]}))
        self.assertEqual((r['id'], r['name'], r['options'][0]['name']), ('Mod_T', 'Name x', 'Opt'))


if __name__ == '__main__':
    unittest.main()
