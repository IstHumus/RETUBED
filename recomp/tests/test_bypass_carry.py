"""rl_build.py's input check: a bypass of the build check carries over to later builds (an update's rebuild) of the same
files while the APK is the game version the release converts, and to nothing else.

    python -m unittest recomp.tests.test_bypass_carry
"""
import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
RELEASE = os.path.join(os.path.dirname(HERE), 'release')
if RELEASE not in sys.path:
    sys.path.insert(0, RELEASE)
import rl_build as RB      # noqa: E402

GAME = RB.load_json(os.path.join(RB.RECOMP, 'supported.json'))['game']
OUR_CODE = int(GAME['build'].lstrip('v'))
OUR_NAME = GAME.get('version_name')
OUR_APK = GAME['apk_sha256']
OTHER_APK = 'FCD17DFF9130' + 'A' * 52
OTHER_DATA = 'b' * 64


class Proto:
    def __init__(self):
        self.notes = []

    def note(self, line):
        self.notes.append(line)

    def progress(self, *a, **k):
        pass


class BypassCarry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.apk = os.path.join(d, 'com.rustltd.h3vr2.apk')
        with zipfile.ZipFile(self.apk, 'w') as z:
            z.writestr('x', 'x')
        self.content = os.path.join(d, 'footlong.base.hdog')
        with open(self.content, 'wb') as f:
            f.write(b'HDOG\x00rest')
        self.datadir = os.path.join(d, 'recompdata')
        self.saved = (RB.known_hash, RB.apk_version, RB.supported_container_sha256)
        self.our_data = 'c' * 64
        self.hashes = {self.apk: OTHER_APK, self.content: self.our_data}
        self.version = (OUR_CODE, OUR_NAME)
        RB.known_hash = lambda path, previous: (self.hashes[path], {'path': path})
        RB.apk_version = lambda path: self.version
        RB.supported_container_sha256 = lambda: self.our_data

    def tearDown(self):
        RB.known_hash, RB.apk_version, RB.supported_container_sha256 = self.saved
        self.tmp.cleanup()

    def build(self, any_build=False):
        b = object.__new__(RB.Build)
        b.a = argparse.Namespace(apk=self.apk, data=self.content, any_build=any_build)
        b.p = Proto()
        b.data = self.datadir
        b.release = {'version': '0.0.0'}
        return b

    def check(self, any_build=False, stamp=None):
        """(the build, None) when the check lets the files through, (the build, the Stop) when it refuses"""
        b = self.build(any_build)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                b.check_inputs(stamp)
        except RB.Stop as e:
            b.said = out.getvalue()
            return b, e
        b.said = out.getvalue()
        return b, None

    def record(self):
        return RB.load_json(os.path.join(self.datadir, RB.BYPASS))

    def test_refused_without_a_bypass(self):
        b, stop = self.check()
        self.assertIsNotNone(stop)
        self.assertEqual(stop.code, RB.EXIT['wrong_input'])
        self.assertIn('wrong-build', b.said)
        self.assertIsNone(self.record())

    def test_bypass_is_remembered(self):
        b, stop = self.check(any_build=True)
        self.assertIsNone(stop)
        rec = self.record()
        self.assertEqual(rec['apk_sha256'], OTHER_APK)
        self.assertEqual(rec['data_sha256'], self.our_data)
        self.assertEqual(rec['version_code'], OUR_CODE)

    def test_carries_over_to_the_next_build_of_the_same_files(self):
        self.check(any_build=True)
        b, stop = self.check()                      # an update's rebuild: no --any-build
        self.assertIsNone(stop)
        self.assertTrue(b.a.any_build)              # the conversion is told, as with the switch
        self.assertNotIn('wrong-build', b.said)
        self.assertTrue(any('earlier bypass carried over' in n for n in b.p.notes), b.p.notes)

    def test_does_not_carry_to_another_apk(self):
        self.check(any_build=True)
        self.hashes[self.apk] = 'D' * 64
        b, stop = self.check()
        self.assertIsNotNone(stop)
        self.assertIn('wrong-build', b.said)

    def test_does_not_carry_to_another_content_file(self):
        self.check(any_build=True)
        self.hashes[self.content] = OTHER_DATA
        b, stop = self.check()
        self.assertIsNotNone(stop)

    def test_does_not_carry_when_the_game_version_is_not_ours(self):
        self.version = (OUR_CODE - 12, 'OLDER')     # a bypass for another build of the game
        self.check(any_build=True)
        b, stop = self.check()
        self.assertIsNotNone(stop)
        self.assertIn('wrong-build', b.said)
        self.version = (OUR_CODE, 'SOMETHING ELSE')
        if OUR_NAME:
            b, stop = self.check()
            self.assertIsNotNone(stop)

    def test_content_only_bypass_carries_and_is_refused_for_other_files(self):
        self.hashes[self.apk] = OUR_APK             # the supported APK, an unsupported content file
        self.hashes[self.content] = OTHER_DATA
        b, stop = self.check()
        self.assertIsNotNone(stop)                  # refused first
        self.check(any_build=True)
        b, stop = self.check()
        self.assertIsNone(stop)
        self.assertTrue(b.a.any_build)
        self.hashes[self.content] = 'e' * 64
        b, stop = self.check()
        self.assertIsNotNone(stop)

    def test_a_game_built_from_these_files_before_the_record_existed(self):
        # an install bypassed on an earlier release: no record, but the game here was built from these very files
        stamp = {'inputs': {'apk': {'sha256': OTHER_APK}, 'data': {'sha256': self.our_data}}}
        b, stop = self.check(stamp=stamp)
        self.assertIsNone(stop)
        self.assertTrue(b.a.any_build)
        self.assertEqual(self.record()['apk_sha256'], OTHER_APK)      # on record from now on
        b, stop = self.check()                                        # and without the stamp (a build cut short)
        self.assertIsNone(stop)

    def test_a_stamp_of_other_files_is_no_bypass(self):
        stamp = {'inputs': {'apk': {'sha256': 'D' * 64}, 'data': {'sha256': self.our_data}}}
        b, stop = self.check(stamp=stamp)
        self.assertIsNotNone(stop)
        stamp = {'inputs': {'apk': {'sha256': OTHER_APK}, 'data': {'sha256': OTHER_DATA}}}
        b, stop = self.check(stamp=stamp)
        self.assertIsNotNone(stop)
        self.version = (OUR_CODE - 12, 'OLDER')
        stamp = {'inputs': {'apk': {'sha256': OTHER_APK}, 'data': {'sha256': self.our_data}}}
        b, stop = self.check(stamp=stamp)
        self.assertIsNotNone(stop)

    def test_supported_files_leave_no_record(self):
        self.hashes[self.apk] = OUR_APK
        b, stop = self.check()
        self.assertIsNone(stop)
        self.assertFalse(b.a.any_build)
        self.assertIsNone(self.record())

    def test_a_damaged_record_is_no_bypass(self):
        os.makedirs(self.datadir)
        with open(os.path.join(self.datadir, RB.BYPASS), 'w', encoding='utf-8') as f:
            f.write('{not json')
        b, stop = self.check()
        self.assertIsNotNone(stop)
        with open(os.path.join(self.datadir, RB.BYPASS), 'w', encoding='utf-8') as f:
            json.dump({'apk_sha256': OTHER_APK}, f)                # no content hash on record
        b, stop = self.check()
        self.assertIsNotNone(stop)


if __name__ == '__main__':
    unittest.main()
