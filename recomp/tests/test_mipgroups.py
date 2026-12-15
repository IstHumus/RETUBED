"""recomp/player/mipgroups.py: the texture quality options (world textures in the RecompWorld group). Made-up containers
and bundles only: the bundle reader and writer are replaced by a table, so these tests check the rule, the container
rewrite, the records, the stamp, and when the options count as built in an install."""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'player'))
sys.path.insert(0, os.path.join(HERE, '..', 'release'))
import mipgroups as MG  # noqa: E402


def str7(s):
    return MG._str7(s)


def write_hdog(path, entries):
    """entries: [(name, fourcc, bytes)] -> a container in the game's format (INFO first)"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'HDOG\0')
        table = []
        for name, cc, data in entries:
            table.append((f.tell(), len(data), name, cc))
            f.write(data)
        moff = f.tell()
        for off, size, name, cc in table:
            f.write(struct.pack('<II', off, size) + str7(name) + cc.encode('latin1'))
        f.write(struct.pack('<II', len(table), moff))


def entry_bytes(path, name):
    for e in MG.hdog.manifest(path):
        if e['name'] == name:
            with open(path, 'rb') as f:
                f.seek(e['off'])
                return f.read(e['size'])
    return None


def tex(name='Wall_BC', w=1024, h=1024, mips=11, ignore=False, group=''):
    return dict(name=name, width=w, height=h, mips=mips, ignore=ignore, group=group)


# what each made-up bundle holds: its bytes start with its name
TABLE = {
    # a world texture used by a material in another bundle (references cross bundles by CAB)
    'b_world': {'tex': [[['CAB-w', 1], tex('Wall_BC')], [['CAB-w', 2], tex('Wall_N')]], 'mat': [], 'spr': []},
    'b_mats': {'tex': [], 'mat': [['CAB-w', 1], ['CAB-w', 2], ['CAB-u', 7], ['CAB-r', 3], ['CAB-s', 4]], 'spr': []},
    # a UI texture that a sprite uses (and a material too): stays out
    'b_ui': {'tex': [[['CAB-u', 7], tex('Atlas')]], 'mat': [], 'spr': [['CAB-u', 7]]},
    # a reticle and a small texture, both used by materials: stay out
    'b_scope': {'tex': [[['CAB-r', 3], tex('ACOG_Reticle_Dot')], [['CAB-s', 4], tex('Gradient', 128, 4)]], 'mat': [], 'spr': []},
    # an icon only scripts reference: stays out
    'b_icon': {'tex': [[['CAB-i', 9], tex('BayonetMosin', 512, 512, 10)]], 'mat': [], 'spr': []},
}


def fake_scan(data):
    name = data.split(b'|')[0].decode()
    t = TABLE[name]
    return {'tex': [[list(k), dict(v)] for k, v in t['tex']], 'mat': [list(x) for x in t['mat']], 'spr': [list(x) for x in t['spr']]}


def fake_tag(data, keys, group=MG.GROUP):
    name = data.split(b'|')[0].decode()
    hits = [k for k, _ in TABLE[name]['tex'] if tuple(k) in keys and b'|tagged' not in data]
    if not hits:
        return data, 0
    for k, v in TABLE[name]['tex']:
        if tuple(k) in keys:
            v['group'] = group
    return data + b'|tagged', len(hits)


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def wr(path, data, mode='wb'):
    with open(path, mode) as f:
        f.write(data)


def jload(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def jdump(obj, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def sha(path):
    return hashlib.sha256(rd(path)).hexdigest()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_mipgroups_')
        self.work = os.path.join(self.tmp, 'cache', 'work', 'content')
        self.game = os.path.join(self.tmp, 'game', 'Content')
        self.saved = json.loads(json.dumps(TABLE))
        write_hdog(os.path.join(self.work, 'footlong.base.hdog'), [
            ('manifest', 'INFO', b'info'), ('b_mats', 'UABR', b'b_mats|' + b'm' * 50), ('b_world', 'UABR', b'b_world|' + b'w' * 80),
            ('bank', 'FMBK', b'sound bank')])
        write_hdog(os.path.join(self.work, 'footlong.base.1.hdog'), [
            ('manifest', 'INFO', b'info1'), ('b_ui', 'UABR', b'b_ui|' + b'u' * 30), ('b_scope', 'UABR', b'b_scope|s'),
            ('b_icon', 'UABR', b'b_icon|i')])
        first = MG.hdog.manifest(os.path.join(self.work, 'footlong.base.hdog'))
        jdump({'bundles': [{'name': e['name'], 'offset': e['off'], 'size': e['size']} for e in first if e['fourcc'] == 'UABR']}, os.path.join(self.work, MG.INDEX))
        outs = {n: {'size': os.path.getsize(os.path.join(self.work, n)), 'sha256': sha(os.path.join(self.work, n))}
                for n in ('footlong.base.hdog', 'footlong.base.1.hdog', MG.INDEX)}
        jdump({'version': 1, 'stages': {'bundles': {'stage': 'bundles', 'tool': 'x', 'outputs': outs},
                                            'addons': {'stage': 'addons', 'outputs': {}}}}, os.path.join(self.work, MG.RECORD))
        # the game folder: hard links, as assemble.py makes them
        os.makedirs(self.game)
        for n in os.listdir(self.work):
            MG.place(os.path.join(self.work, n), os.path.join(self.game, n))
        self.patches = [mock.patch.object(MG, 'scan_bundle', fake_scan), mock.patch.object(MG, 'tag_bundle', fake_tag)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        TABLE.clear()
        TABLE.update(json.loads(json.dumps(self.saved)))
        for k, v in TABLE.items():
            v['tex'] = [[tuple(x[0]), x[1]] for x in v['tex']]
        shutil.rmtree(self.tmp, ignore_errors=True)

    def say(self, *a, **k):
        pass


class RuleTests(unittest.TestCase):
    def test_the_rule(self):
        self.assertTrue(MG.is_world(tex(), True, False))
        self.assertFalse(MG.is_world(tex(), False, False))                     # no material uses it (an icon)
        self.assertFalse(MG.is_world(tex(), True, True))                       # a sprite uses it (the UI)
        self.assertFalse(MG.is_world(tex(mips=1), True, False))                # no mips: the limit never reaches it
        self.assertFalse(MG.is_world(tex(w=256, h=256), True, False))          # small: data, icons, gradients
        self.assertTrue(MG.is_world(tex(w=257, h=64), True, False))
        for n in ('Reticle_1MOADot', 'noise_perlin', 'ColorLut'):
            self.assertFalse(MG.is_world(tex(n), True, False), n)
        self.assertFalse(MG.is_world(tex(ignore=True), True, False))
        self.assertFalse(MG.is_world(tex(group='Characters'), True, False))    # in a group already
        self.assertFalse(MG.is_world(tex(group=MG.GROUP), True, False))        # tagged already

    def test_references_cross_bundles(self):
        w = MG.world_set([fake_scan(n.encode() + b'|') for n in TABLE])
        self.assertEqual(w, {('CAB-w', 1), ('CAB-w', 2)})


class TagTests(Fixture):
    def test_tags_only_the_world_bundles_and_keeps_every_other_byte(self):
        before = {n: entry_bytes(os.path.join(self.work, f), n) for f, n in
                  (('footlong.base.hdog', 'b_mats'), ('footlong.base.hdog', 'bank'), ('footlong.base.1.hdog', 'b_ui'),
                   ('footlong.base.1.hdog', 'b_scope'), ('footlong.base.1.hdog', 'b_icon'))}
        one = os.path.join(self.work, 'footlong.base.1.hdog')
        one_sha = sha(one)
        st = MG.tag(self.work, jobs=1, progress=self.say)
        base = os.path.join(self.work, 'footlong.base.hdog')
        self.assertTrue(entry_bytes(base, 'b_world').endswith(b'|tagged'))
        for (f, n), b in zip((('footlong.base.hdog', 'b_mats'), ('footlong.base.hdog', 'bank'), ('footlong.base.1.hdog', 'b_ui'),
                              ('footlong.base.1.hdog', 'b_scope'), ('footlong.base.1.hdog', 'b_icon')), before.values()):
            self.assertEqual(entry_bytes(os.path.join(self.work, f), n), b, n)
        self.assertEqual(sha(one), one_sha)                                 # a file with nothing to tag is not rewritten
        self.assertEqual([e['name'] for e in MG.hdog.manifest(base)], ['manifest', 'b_mats', 'b_world', 'bank'])
        self.assertEqual((st['tagged'], st['world'], st['partial']), (2, 2, False))
        # the converter's record follows, so its stages stay up to date; the index has the new offsets
        rec = jload(os.path.join(self.work, MG.RECORD))['stages']['bundles']['outputs']
        for n in ('footlong.base.hdog', 'footlong.base.1.hdog', MG.INDEX):
            p = os.path.join(self.work, n)
            self.assertEqual(rec[n], {'size': os.path.getsize(p), 'sha256': sha(p)}, n)
        idx = {b['name']: b for b in jload(os.path.join(self.work, MG.INDEX))['bundles']}
        for e in MG.hdog.manifest(base):
            if e['fourcc'] == 'UABR':
                self.assertEqual((idx[e['name']]['offset'], idx[e['name']]['size']), (e['off'], e['size']))
        self.assertTrue(MG.up_to_date(self.work))
        self.assertTrue(MG.up_to_date(self.work, verify=True))
        # the stamp's list form, as the game reads it
        self.assertEqual(sorted(e['name'] for e in st['entries']), ['footlong.base.1.hdog', 'footlong.base.hdog'])
        # again: nothing left to do, nothing rewritten
        b_sha = sha(base)
        st2 = MG.tag(self.work, jobs=1, progress=self.say)
        self.assertEqual(sha(base), b_sha)
        self.assertEqual(st2['tagged'], 2)                                    # the ones in the group already count

    def test_partial_runs_are_never_up_to_date(self):
        MG.tag(self.work, jobs=1, bundles={'b_world'}, progress=self.say)
        self.assertFalse(MG.up_to_date(self.work))

    def test_what_makes_the_stamp_stale(self):
        MG.tag(self.work, jobs=1, progress=self.say)
        self.assertTrue(MG.up_to_date(self.work))
        st = MG.read_stamp(self.work)
        # another rule (an edit of the tool that tags the same textures keeps the stamp)
        with mock.patch.object(MG, 'RULE', MG.RULE + 1):
            self.assertFalse(MG.up_to_date(self.work))
        with mock.patch.object(MG, 'tool_hash', lambda: 'another'):
            self.assertTrue(MG.up_to_date(self.work))
        # a new conversion rewrote a file (another size)
        p = os.path.join(self.work, 'footlong.base.1.hdog')
        raw = rd(p)
        wr(p, raw + b'\0')
        self.assertFalse(MG.up_to_date(self.work))
        wr(p, raw)
        self.assertTrue(MG.up_to_date(self.work))
        # the pre-order DLC: one more module file in the converter's record
        write_hdog(os.path.join(self.work, 'footlong.preorder_meta.hdog'), [('manifest', 'INFO', b'i'), ('b_icon', 'UABR', b'b_icon|x')])
        rec = jload(os.path.join(self.work, MG.RECORD))
        rec['stages']['addons']['outputs']['footlong.preorder_meta.hdog'] = {'size': 1, 'sha256': 'x'}
        jdump(rec, os.path.join(self.work, MG.RECORD))
        self.assertFalse(MG.up_to_date(self.work))
        self.assertEqual(st['version'], MG.VERSION)

    def test_a_stopped_run_leaves_whole_files_and_goes_on(self):
        base = os.path.join(self.work, 'footlong.base.hdog')
        before = rd(base)
        real = MG.rewrite_container

        def stopped(path, *a, **k):
            wr(path + '.part', b'half written')
            raise KeyboardInterrupt('stopped')
        with mock.patch.object(MG, 'rewrite_container', stopped):
            with self.assertRaises(KeyboardInterrupt):
                MG.tag(self.work, jobs=1, progress=self.say)
        self.assertEqual(rd(base), before)                   # the file is as it was
        self.assertIsNone(MG.read_stamp(self.work))
        self.assertTrue(os.path.exists(base + '.part'))
        MG.tag(self.work, jobs=1, progress=self.say)
        self.assertFalse(os.path.exists(base + '.part'))                    # the leftover is cleaned up
        self.assertTrue(MG.up_to_date(self.work))
        self.assertIs(MG.rewrite_container, real)

    def test_not_enough_space_changes_nothing(self):
        base = os.path.join(self.work, 'footlong.base.hdog')
        before = rd(base)
        with mock.patch.object(MG.shutil, 'disk_usage', lambda p: types.SimpleNamespace(free=10, total=100, used=90)):
            with self.assertRaises(OSError):
                MG.tag(self.work, jobs=1, progress=self.say)
        self.assertEqual(rd(base), before)
        self.assertIsNone(MG.read_stamp(self.work))


class InstallTests(Fixture):
    def test_build_links_into_the_game_folder(self):
        self.assertFalse(MG.game_built(self.game))
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        for n in ('footlong.base.hdog', 'footlong.base.1.hdog', MG.STAMP, MG.RECORD, MG.INDEX):
            self.assertTrue(os.path.samefile(os.path.join(self.work, n), os.path.join(self.game, n)), n)
        self.assertTrue(MG.game_built(self.game))
        self.assertTrue(MG.up_to_date(self.work))

    def test_a_first_setup_has_no_game_folder_yet(self):
        shutil.rmtree(os.path.dirname(self.game))
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)   # assemble.py links it all next
        self.assertTrue(MG.up_to_date(self.work))
        self.assertFalse(os.path.exists(os.path.dirname(self.game)))

    def test_room_for_the_largest_file_until_it_is_tagged(self):
        self.assertEqual(MG.need_bytes(os.path.join(self.tmp, 'nothing yet')), MG.LARGEST_FILE + MG.MARGIN)
        largest = max(os.path.getsize(os.path.join(self.work, n)) for n in ('footlong.base.hdog', 'footlong.base.1.hdog'))
        self.assertEqual(MG.need_bytes(self.work), largest + MG.MARGIN)
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        self.assertEqual(MG.need_bytes(self.work), 0)
        import rl_build as RB                                               # the setup's own space check adds it
        fake = types.SimpleNamespace(work=os.path.dirname(self.work))
        self.assertEqual(RB.Build.texture_room(fake), 0)
        fake.work = os.path.join(self.tmp, 'fresh')
        self.assertEqual(RB.Build.texture_room(fake), MG.LARGEST_FILE + MG.MARGIN)
        self.assertGreaterEqual(RB.TEXTURE_ROOM_BYTES, MG.LARGEST_FILE + MG.MARGIN)

    def test_the_game_never_sees_it_built_while_files_change(self):
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        seen = []

        def watch(path, *a, **k):
            seen.append(MG.game_built(self.game))
            raise OSError('disk full')
        # a later conversion rewrote a file: the next run takes the game folder's stamp away first
        p = os.path.join(self.work, 'footlong.base.hdog')
        write_hdog(p, [('manifest', 'INFO', b'info'), ('b_mats', 'UABR', b'b_mats|' + b'm' * 50),
                       ('b_world', 'UABR', b'b_world|' + b'w' * 81)])
        TABLE['b_world']['tex'] = [[('CAB-w', 1), tex('Wall_BC')], [('CAB-w', 2), tex('Wall_N')]]
        MG.place(p, os.path.join(self.game, 'footlong.base.hdog'))
        self.assertFalse(MG.up_to_date(self.work))
        self.assertFalse(MG.game_built(self.game))                         # the row greys out until the stage runs
        with mock.patch.object(MG, 'rewrite_container', watch):
            with self.assertRaises(OSError):
                MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        self.assertEqual(seen, [False])
        self.assertFalse(MG.game_built(self.game))
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        self.assertTrue(MG.up_to_date(self.work) and MG.game_built(self.game))

    def test_a_stale_stamp_in_the_game_folder_does_not_count(self):
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        # a re-assembly linked other files (an untagged conversion) but left the stamp: the sizes say no
        g = os.path.join(self.game, 'footlong.base.1.hdog')
        os.remove(g)
        wr(g, b'HDOG\0other')
        self.assertFalse(MG.game_built(self.game))

    def test_clean_parts(self):
        p = os.path.join(self.work, 'footlong.base.hdog.part')
        wr(p, b'x')
        MG.clean_parts(self.work)
        self.assertFalse(os.path.exists(p))


# convert.py's texture stage runs `python mipgroups.py <content> --game <Content>`: here the same command line through
# a stand-in that puts the table's bundle reader and writer in place first
DRIVER = '''import sys
sys.path[:0] = [{tests!r}, {player!r}]
import mipgroups as MG, test_mipgroups as T
MG.scan_bundle, MG.tag_bundle = T.fake_scan, T.fake_tag
if {fail!r}:
    raise SystemExit('{fail}')
sys.argv = ['mipgroups.py'] + sys.argv[1:] + ['--jobs', '1']
MG.main()
'''


class StageTests(Fixture):
    """the build's texture stage (convert.py textures): in every build, after the content, before assemble"""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, os.path.join(HERE, '..'))
        import convert
        from recomplib.manifest import Manifest
        import convert_content
        self.CV, self.CC = convert, convert_content
        root = os.path.dirname(self.work)
        self.c = types.SimpleNamespace(m=Manifest(root), p=lambda *x: os.path.join(root, *x),
                                       out=os.path.dirname(self.game), root=self.tmp)
        # the content stage as convert.py recorded it when the content was converted
        self.c.m.set_stage('content', {'input': 'CONTENT-IN', 'output': convert.content_out(self.c)})
        self.record = jload(os.path.join(self.work, MG.RECORD))
        self.driver(None)

    def driver(self, fail):
        p = os.path.join(self.tmp, 'driver.py')
        wr(p, DRIVER.format(tests=HERE, player=os.path.join(HERE, '..', 'player'), fail=fail).encode())
        real = self.CV.player_script
        self.addCleanup(lambda: setattr(self.CV, 'player_script', real))
        self.CV.player_script = lambda c, name: p if name == 'mipgroups.py' else real(c, name)

    def run_stage(self):
        with mock.patch('builtins.print'):
            return self.CV.textures_run(self.c)

    def assert_converter_up_to_date(self):
        """convert_content.py finds every stage of its record up to date (by size and by hash), as it recorded them:
        the same tools, the same inputs, so nothing is converted again"""
        rec = jload(os.path.join(self.work, MG.RECORD))
        for name, st in rec['stages'].items():
            self.assertEqual((st.get('tool'), st.get('inputs')), (self.record['stages'][name].get('tool'),
                                                                 self.record['stages'][name].get('inputs')), name)
            self.assertTrue(self.CC.outputs_ok(self.work, st, True) or not st.get('outputs'), name)
        idx = {b['name']: b for b in jload(os.path.join(self.work, MG.INDEX))['bundles']}
        for e in MG.hdog.manifest(os.path.join(self.work, 'footlong.base.hdog')):
            if e['fourcc'] == 'UABR':
                self.assertEqual((idx[e['name']]['offset'], idx[e['name']]['size']), (e['off'], e['size']))

    def assert_playable(self, content):
        """every module file whole, and the index names the offsets of the base file next to it"""
        for n in ('footlong.base.hdog', 'footlong.base.1.hdog'):
            self.assertTrue(MG.hdog.manifest(os.path.join(content, n)), n)
        idx = {b['name']: b for b in jload(os.path.join(content, MG.INDEX))['bundles']}
        for e in MG.hdog.manifest(os.path.join(content, 'footlong.base.hdog')):
            if e['fourcc'] == 'UABR':
                self.assertEqual((idx[e['name']]['offset'], idx[e['name']]['size']), (e['off'], e['size']))

    def test_the_stage_sits_between_content_and_assemble(self):
        st = self.CV.STAGES
        self.assertEqual(st.index('textures'), st.index('content') + 1)
        self.assertEqual(st.index('assemble'), st.index('textures') + 1)

    def test_an_install_without_them_gets_them_once_and_the_content_stays(self):
        fp = self.CV.textures_fp(self.c)
        rec = self.run_stage()
        self.assertNotIn(rec['output'], ('failed', 'not tagged'))
        self.assertEqual(rec['output'], self.CV.textures_out(self.c))
        self.assertTrue(MG.up_to_date(self.work) and MG.game_built(self.game))
        self.assertTrue(entry_bytes(os.path.join(self.game, 'footlong.base.hdog'), 'b_world').endswith(b'|tagged'))
        self.assertFalse(os.path.exists(self.c.p(self.CV.TEXTURES_RUNNING)))
        # the content stage: the same input, its output follows the record; convert_content.py's stages up to date
        content = self.c.m.stage('content')
        self.assertEqual(content['input'], 'CONTENT-IN')
        self.assertEqual(content['output'], self.CV.content_out(self.c))
        self.assertTrue(self.CV.content_current(self.c, content))
        self.assert_converter_up_to_date()
        # the next build: the same fingerprint and output, so the stage is up to date (and assemble with it)
        self.assertEqual(self.CV.textures_fp(self.c), fp)
        self.assertEqual(self.CV.textures_out(self.c), rec['output'])
        shas = {n: sha(os.path.join(self.work, n)) for n in os.listdir(self.work)}
        self.run_stage()                                                    # and run again, it changes nothing
        self.assertEqual({n: sha(os.path.join(self.work, n)) for n in os.listdir(self.work)}, shas)

    def test_an_install_tagged_by_0_2_13_is_done(self):
        # 0.2.13's Options button: tagged after the build, outside convert.py's manifest; its stamp has no rule and no
        # record, and another tool hash
        MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        p = os.path.join(self.work, MG.STAMP)
        old = jload(p)
        for k in ('rule', 'record'):
            old.pop(k)
        old['tool'] = '3b3163146c8f392ab6aa8fc78a1d04aeb4873d3218f399823cd3f0656a2e4ee1'
        jdump(old, p)
        shas = {n: sha(os.path.join(self.work, n)) for n in os.listdir(self.work)}
        # the content stage's record hash is behind (the button changed the record): its record counts as current
        content = self.c.m.stage('content')
        self.assertNotEqual(content['output'], self.CV.content_out(self.c))
        with mock.patch('builtins.print'):
            self.assertTrue(self.CV.content_current(self.c, content))
        self.assertEqual(self.c.m.stage('content')['output'], self.CV.content_out(self.c))
        self.run_stage()
        self.assertEqual({n: sha(os.path.join(self.work, n)) for n in os.listdir(self.work)}, shas)   # the same stamp
        self.assertTrue(MG.game_built(self.game))
        self.assert_converter_up_to_date()

    def test_a_stopped_stage_leaves_the_game_playable_and_the_row_greyed(self):
        # stopped right after footlong.base.hdog was put in place and its record followed, before the index's record
        # did (RecompLauncher's Stop ends the whole process tree: no clean-up runs)
        self.stopped_at(2)

    def test_a_stage_stopped_before_the_record_followed(self):
        # stopped right after footlong.base.hdog was put in place, before its record and the index followed
        self.stopped_at(1)

    def stopped_at(self, n):
        open(self.c.p(self.CV.TEXTURES_RUNNING), 'w').close()
        real, calls = MG._update_record, []

        def stop(*a):
            calls.append(a)
            if len(calls) == n:
                raise KeyboardInterrupt('stopped')
            real(*a)
        with mock.patch.object(MG, '_update_record', stop):
            with self.assertRaises(KeyboardInterrupt):
                MG.build_for_install(self.work, self.game, jobs=1, progress=self.say)
        self.assertFalse(MG.game_built(self.game))                         # the row is greyed out
        self.assert_playable(self.game)                                    # the game folder: whole files that agree
        if n > 1:
            self.assert_playable(self.work)
        # the next build: the content stays as converted (the record changed with the texture stage only) ...
        content = self.c.m.stage('content')
        with mock.patch('builtins.print'):
            self.assertTrue(self.CV.content_current(self.c, content))
        # ... and the stage goes on where it was, and repairs the record
        self.run_stage()
        self.assertTrue(MG.up_to_date(self.work) and MG.game_built(self.game))
        self.assert_converter_up_to_date()
        self.assert_playable(self.game)

    def test_a_record_changed_by_anything_else_is_not_current(self):
        rec = jload(os.path.join(self.work, MG.RECORD))
        rec['note'] = 'changed by hand'
        jdump(rec, os.path.join(self.work, MG.RECORD))
        self.assertFalse(self.CV.content_current(self.c, self.c.m.stage('content')))   # the content stage runs again

    def test_a_failed_stage_does_not_fail_the_build(self):
        self.driver('no room')
        rec = self.run_stage()
        self.assertEqual(rec['output'], 'failed')
        self.assertNotEqual(self.CV.textures_out(self.c), rec['output'])   # the next build runs it again
        self.assertTrue(os.path.exists(self.c.p(self.CV.TEXTURES_RUNNING)))
        self.assertFalse(MG.game_built(self.game))
        self.assert_playable(self.game)

    def test_a_failed_stage_leaves_no_stale_stamp_for_assemble(self):
        self.run_stage()
        # the pre-order DLC: one more module file, then the stage fails
        write_hdog(os.path.join(self.work, 'footlong.preorder_meta.hdog'), [('manifest', 'INFO', b'i'), ('b_icon', 'UABR', b'b_icon|x')])
        rec = jload(os.path.join(self.work, MG.RECORD))
        rec['stages']['addons']['outputs']['footlong.preorder_meta.hdog'] = {'size': 1, 'sha256': 'x'}
        jdump(rec, os.path.join(self.work, MG.RECORD))
        self.driver('no room')
        self.assertEqual(self.run_stage()['output'], 'failed')
        self.assertIsNone(MG.read_stamp(self.work))                        # assemble links no stamp: the row greys out


class QuestModTests(unittest.TestCase):
    """h3mod.py: a Quest mod's new textures follow the same rule, and only when the game's content is built for it"""

    class FakeFile:
        def __init__(self, objs):
            # objs: {path: (class id, tree)}
            self.types = {}
            self.objects = {}
            self.order = list(objs)
            for i, (p, (cid, tree)) in enumerate(objs.items()):
                self.types[i] = types.SimpleNamespace(class_id=cid)
                self.objects[p] = types.SimpleNamespace(type_index=i, tree=tree)
            self.written = []

        def read_tree(self, o, whole=False):
            return json.loads(json.dumps(o.tree))

        def write_tree(self, o, tree):
            o.tree = tree
            self.written.append(tree.get('m_Name'))

    def tree(self, name, w=1024, mips=11, group=True):
        t = {'m_Name': name, 'm_Width': w, 'm_Height': w, 'm_MipCount': mips, 'm_IgnoreMipmapLimit': False}
        if group:
            t['m_MipmapLimitGroupName'] = ''
        return t

    def test_new_world_textures_join_the_group(self):
        sys.path.insert(0, os.path.join(HERE, '..'))
        import h3mod
        ref = lambda p: {'m_FileID': 0, 'm_PathID': p}
        sf = self.FakeFile({
            10: (28, self.tree('ModGun_BC')), 11: (28, self.tree('ModGun_Icon')), 12: (28, self.tree('ModReticle')),
            13: (28, self.tree('ModGun_Small', 128)), 14: (28, self.tree('OldUnity', group=False)),
            15: (28, self.tree('NotNew_BC')),
            20: (21, {'m_SavedProperties': {'m_TexEnvs': [{'first': '_BaseMap', 'second': {'m_Texture': ref(10)}},
                                                          {'first': '_Ret', 'second': {'m_Texture': ref(12)}},
                                                          {'first': '_Small', 'second': {'m_Texture': ref(13)}},
                                                          {'first': '_Old', 'second': {'m_Texture': ref(14)}},
                                                          {'first': '_Other', 'second': {'m_Texture': ref(15)}}]}}),
            21: (213, {'m_RD': {'texture': ref(11)}}),
        })
        notes = {}
        h3mod._world_textures_to_group(sf, [10, 11, 12, 13, 14], notes)
        self.assertEqual(sf.written, ['ModGun_BC'])
        self.assertEqual(sf.objects[10].tree['m_MipmapLimitGroupName'], MG.GROUP)
        self.assertEqual(notes, {'texture_group': 1})

    def test_only_when_the_game_content_is_built(self):
        sys.path.insert(0, os.path.join(HERE, '..'))
        import h3mod
        tmp = tempfile.mkdtemp(prefix='retubed_h3modtex_')
        try:
            h3mod._TEXTURE_OPTIONS.clear()
            self.assertFalse(h3mod.texture_options_built(tmp))
            write_hdog(os.path.join(tmp, 'footlong.base.hdog'), [('manifest', 'INFO', b'i')])
            size = os.path.getsize(os.path.join(tmp, 'footlong.base.hdog'))
            jdump({'version': MG.VERSION, 'group': MG.GROUP, 'entries': [{'name': 'footlong.base.hdog', 'size': size}]},
                  os.path.join(tmp, MG.STAMP))
            h3mod._TEXTURE_OPTIONS.clear()
            self.assertTrue(h3mod.texture_options_built(tmp))
        finally:
            h3mod._TEXTURE_OPTIONS.clear()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
