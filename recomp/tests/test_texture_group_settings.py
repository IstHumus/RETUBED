"""game_settings.py: the texture mipmap limit group Texture Quality moves (RecompWorld), added to the player's
QualitySettings at assembly; and compare_settings.py's view of it as the one intended difference."""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'player'))
sys.path.insert(0, os.path.join(HERE, '..', 'dev'))
import game_settings as G  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
EMPTY_GGM = os.path.join(ROOT, 'unity', 'RecompEmpty', 'Builds', 'RETUBED', 'RETUBED_Data', 'globalgamemanagers')


def quality(levels=1, names=None, entries=None):
    lv = []
    for i in range(levels):
        lv.append({'name': f'L{i}', 'globalTextureMipmapLimit': 0,
                   'textureMipmapLimitSettings': [dict(e) for e in (entries or [])]})
    return {'m_CurrentQuality': 0, 'm_QualitySettings': lv, 'm_TextureMipmapLimitGroupNames': list(names or []),
            'm_StrippedMaximumLODLevel': 0}


class EnsureGroupTests(unittest.TestCase):
    def test_adds_the_group_with_offset_zero_in_every_level(self):
        q = quality(levels=3)
        self.assertTrue(G.ensure_texture_groups(q))
        self.assertEqual(q['m_TextureMipmapLimitGroupNames'], ['RecompWorld'])
        for lv in q['m_QualitySettings']:
            self.assertEqual(lv['textureMipmapLimitSettings'], [{'limitBiasMode': 0, 'limitBias': 0}])
        self.assertEqual(G.texture_groups(q), {'RecompWorld': [(0, 0)] * 3})

    def test_second_run_changes_nothing(self):
        q = quality(levels=2)
        G.ensure_texture_groups(q)
        before = repr(q)
        self.assertFalse(G.ensure_texture_groups(q))
        self.assertEqual(repr(q), before)

    def test_keeps_an_existing_group_and_its_settings(self):
        q = quality(levels=1, names=['Characters'], entries=[{'limitBiasMode': 1, 'limitBias': 2}])
        self.assertTrue(G.ensure_texture_groups(q))
        self.assertEqual(q['m_TextureMipmapLimitGroupNames'], ['Characters', 'RecompWorld'])
        self.assertEqual(q['m_QualitySettings'][0]['textureMipmapLimitSettings'],
                         [{'limitBiasMode': 1, 'limitBias': 2}, {'limitBiasMode': 0, 'limitBias': 0}])

    def test_group_already_there_is_left_alone(self):
        q = quality(levels=1, names=['RecompWorld'], entries=[{'limitBiasMode': 0, 'limitBias': 0}])
        self.assertFalse(G.ensure_texture_groups(q))

    def test_no_groups_asked_changes_nothing(self):
        q = quality(levels=1)
        self.assertFalse(G.ensure_texture_groups(q, ()))
        self.assertEqual(q['m_TextureMipmapLimitGroupNames'], [])

    def test_compare_settings_strips_only_the_intended_group(self):
        import compare_settings as C
        a = quality(levels=1, names=['Characters'], entries=[{'limitBiasMode': 0, 'limitBias': 1}])
        b = quality(levels=1, names=['Characters'], entries=[{'limitBiasMode': 0, 'limitBias': 1}])
        G.ensure_texture_groups(a)
        self.assertEqual(C.without_groups(a), C.without_groups(b))
        b['m_QualitySettings'][0]['globalTextureMipmapLimit'] = 1
        self.assertNotEqual(C.without_groups(a), C.without_groups(b))


@unittest.skipUnless(os.path.isfile(EMPTY_GGM), 'the empty player is not built on this machine')
class EmptyPlayerTests(unittest.TestCase):
    """the real empty player's globalgamemanagers (a copy): the group goes in, every other object stays byte for byte"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='retubed_texgroup_')
        self.data = os.path.join(self.tmp, 'RETUBED_Data')
        os.makedirs(self.data)
        shutil.copy2(EMPTY_GGM, self.data)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def raw_objects(self):
        _, _, _, sf = G._load(self.data)
        return {pid: (o.type.name, o.get_raw_data()) for pid, o in sf.objects.items()}

    def test_apply_adds_the_group_and_keeps_the_rest(self):
        before = self.raw_objects()
        self.assertEqual(G.apply(self.data, {}, keep_orig=False), ['QualitySettings'])
        after = self.raw_objects()
        self.assertEqual(set(before), set(after))
        for pid, (name, raw) in before.items():
            if name != 'QualitySettings':
                self.assertEqual(after[pid][1], raw, name)
        groups = G.current(self.data)['textureGroups']
        self.assertIn('RecompWorld', groups)
        self.assertTrue(all(e == (0, 0) for e in groups['RecompWorld']))
        self.assertEqual(G.apply(self.data, {}, keep_orig=False), [])

    def test_neutral_leaves_quality_settings_alone(self):
        before = self.raw_objects()
        G.apply(self.data, {}, keep_orig=False, texture_groups=())
        self.assertEqual(self.raw_objects(), before)


if __name__ == '__main__':
    unittest.main()
