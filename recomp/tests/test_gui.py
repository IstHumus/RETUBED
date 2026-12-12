"""recomp/release/gui.py: the commands behind RETUBED.exe's window, with the fake adb, the fake rl_build.py and the
local release page of the other tests. Nothing here opens a window or starts the game."""
import hashlib
import json
import os
import shutil
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import headset as H  # noqa: E402
import test_first_run as TF  # noqa: E402  (its fixture: a headset, a build step)
import test_headset as TH  # noqa: E402
import test_update_delta as TD  # noqa: E402  (make_release, zip_tree)

FR, U = G.FR, G.U


class GuiTest(TF.FirstRunTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': os.path.join(self.tmp, 'no Venture here')})
        p.start()
        self.addCleanup(p.stop)
        for obj, name in ((H, 'say'), (H, 'progress_line'), (U, 'say'), (U, 'show_progress')):
            p = mock.patch.object(obj, name, getattr(obj, name))        # gui.py replaces them: put back afterwards
            p.start()
            self.addCleanup(p.stop)

    def run_cmd(self, *argv):
        with open(os.path.join(self.tmp, 'adb_state.json'), 'w', encoding='utf-8') as f:
            json.dump(self.dev_state, f)
        calls = self.build_calls() if os.path.exists(self.build_state) else []
        with open(self.build_state, 'w', encoding='utf-8') as f:
            json.dump({'modes': list(self.modes), 'calls': calls}, f)
        if os.path.exists(self.adb_log):
            os.remove(self.adb_log)
        out = []
        with mock.patch.object(G, 'OUT', out):
            code = G.main(list(argv) + ['--data', self.data])
        self.events = out
        self.assertEqual(out[-1]['e'], 'result', out)
        self.assertEqual(out[-1]['code'], code)
        json.dumps(out)                                 # everything said is plain JSON
        return out[-1]

    def texts(self, kind='line'):
        return [e['text'] for e in self.events if e['e'] == kind]

    # ---- status
    def test_status_of_a_new_folder(self):
        os.remove(os.path.join(self.data, 'update', U.SETTINGS))
        r = self.run_cmd('status')
        self.assertTrue(r['ok'])
        self.assertEqual((r['built'], r['stale'], r['files'], r['accepted']), (False, False, None, False))
        self.assertEqual(r['updates'], {'asked': False, 'on': False, 'offer': None})
        self.assertEqual(r['release']['game_build'], 'v200584')
        self.assertIn('need_gb', r['space'])

    def built_by(self, release_id):
        game = os.path.join(self.data, 'game')
        TH.put(os.path.join(game, FR.RB.STAMP), json.dumps({'release_id': release_id}).encode())
        TH.put(os.path.join(game, 'recomp_player.json'), b'{}')

    def test_status_after_an_update(self):
        app = os.path.join(self.tmp, 'app')
        TH.put(os.path.join(app, 'release.json'), json.dumps({'version': '9.9.9', 'build_id': 'new-id'}).encode())
        self.built_by('new-id')
        with mock.patch.object(FR, 'APP', app):
            r = self.run_cmd('status')
            self.assertEqual((r['built'], r['stale'], r['release']['version']), (True, False, '9.9.9'))
            self.built_by('old-id')
            r = self.run_cmd('status')
            self.assertEqual((r['built'], r['stale'], r['files'], r['accepted']), (True, True, None, False))
            # files picked on the PC for the earlier build are not offered for the new one; the copied ones are
            mine = os.path.join(self.tmp, 'mine')
            apk, hdog = self.own_files(mine)
            FR.Setup(self.data).save_state(files={'apk': apk, 'content': hdog})
            self.assertIsNone(self.run_cmd('status')['files'])
            TF.FlowTests.ready_files(self)
            TH.put(os.path.join(self.data, 'update', U.ACCEPTED), json.dumps({'build_id': 'new-id'}).encode())
            r = self.run_cmd('status')
            self.assertEqual((r['files']['how'], r['accepted']), ('copied', True))

    def test_status_names_a_newer_release_and_starts_the_look_when_due(self):
        app = os.path.join(self.tmp, 'app')
        TH.put(os.path.join(app, 'release.json'), json.dumps({'version': '0.2.2', 'build_id': 'a', 'built': '2026-12-01',
                                                               'game_build': 'v200584'}).encode())
        offer = {'version': '0.3.0', 'build_id': 'b', 'built': '2026-12-11', 'game_build': 'v200700',
                 'notes': ['Faster.', 'Nicer.']}
        U.write_json(os.path.join(self.data, 'update', U.OFFER), offer)
        spawned = []
        with mock.patch.object(FR, 'APP', app), mock.patch.object(U, 'spawn_check', spawned.append):
            r = self.run_cmd('status', '--start')
            self.assertEqual(r['updates']['offer'], {'version': '0.3.0', 'have': '0.2.2', 'notes': ['Faster.', 'Nicer.'],
                                                      'game_build': 'v200700', 'needs_quest': True})
            self.assertEqual(len(spawned), 1)
            U.save_settings(self.data, check=False)
            r = self.run_cmd('status', '--start')
            self.assertEqual((r['updates']['on'], r['updates']['offer'], len(spawned)), (False, None, 1))

    # ---- the game files
    def test_quest_copies_the_files_and_the_saves(self):
        r = self.run_cmd('quest', '--saves', '--adb', self.adb, '--updates', 'off')
        self.assertTrue(r['ok'], self.events)
        apk, hdog = self.game_files()
        self.assertEqual((r['apk'], r['content']), (apk, hdog))
        self.assertEqual(TH.rd(hdog), self.hdog)
        self.assertTrue(H.game_files_ready(os.path.join(self.data, 'game_files')))
        self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                         b'quest-slot1')
        self.assertIn('Your saves were brought over from the Quest.', self.texts('note'))
        self.assertTrue(any('Quest 3' in t for t in self.texts()))
        self.assertIs(U.settings(self.data)['check'], False)
        self.assertEqual(self.run_cmd('status')['files']['how'], 'copied')
        self.assertEqual(self.run_cmd('status')['saves'], 'imported')
        self.stop_server.assert_called()
        for c in self.adb_calls():
            c = c[2:] if c[:1] == ['-s'] else c
            self.assertIn(c[0], ('devices', 'shell', 'pull'), c)

    def test_quest_without_saves_option_leaves_the_saves(self):
        r = self.run_cmd('quest', '--adb', self.adb)
        self.assertTrue(r['ok'], self.events)
        self.assertFalse(os.path.exists(self.locallow))

    def test_quest_with_another_game_build_copies_nothing(self):
        self.dev_state['versionCode'] = 210001
        r = self.run_cmd('quest', '--saves', '--adb', self.adb)
        self.assertFalse(r['ok'])
        self.assertEqual((r['why'], r['code']), ('game', H.EXIT_BUILD))
        self.assertIn('NEWER', ' '.join(r['lines']))
        self.assertTrue(r['lines'][0].startswith('The game on your Quest: installed'))
        self.assertEqual([c for c in self.adb_calls() if 'pull' in c], [])
        self.assertFalse(os.path.exists(self.locallow))

    def test_quest_without_a_headset_says_how_to_connect(self):
        self.dev_state['devices'] = []
        r = self.run_cmd('quest', '--adb', self.adb)
        self.assertFalse(r['ok'])
        self.assertEqual(r['why'], 'headset')
        self.assertEqual(r['lines'][0], 'No headset found.')
        self.assertTrue(any('Developer mode' in ln for ln in r['lines']))

    def test_pick_a_folder_or_one_file(self):
        mine = os.path.join(self.tmp, 'my files')
        apk, hdog = self.own_files(mine)
        r = self.run_cmd('pick', '--path', f'"{mine}"')
        self.assertEqual((r['ok'], r['apk'], r['content']), (True, apk, hdog))
        self.assertEqual(self.run_cmd('status')['files'], {'apk': apk, 'content': hdog, 'how': 'picked'})
        r = self.run_cmd('pick', '--path', apk)             # the other file is found beside it
        self.assertEqual((r['ok'], r['content']), (True, hdog))
        empty = os.path.join(self.tmp, 'empty')
        os.makedirs(empty)
        r = self.run_cmd('pick', '--path', empty)
        self.assertFalse(r['ok'])
        self.assertIn('Not found there', r['lines'][0])
        r = self.run_cmd('pick', '--path', os.path.join(self.tmp, 'nothing here'))
        self.assertIn('There is nothing at', r['lines'][0])

    def test_venture_saves_come_over_with_the_setup_into_empty_slots_only(self):
        vroot = os.path.join(self.tmp, 'Venture')
        vfiles = os.path.join(vroot, 'data', 'users', '42', H.PACKAGE, 'external-data', 'files')
        TH.put(os.path.join(vfiles, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz'), b'venture-slot1')
        TH.put(os.path.join(vfiles, 'SaveData', 'Profile2', 'footlong.base', 'Economy.json.gz'), b'venture-slot3')
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': vroot}):
            self.assertTrue(self.run_cmd('status')['venture'])
            # from the Quest: its slot 1 comes first; Venture fills slot 3 and leaves slot 1 alone
            r = self.run_cmd('quest', '--saves', '--adb', self.adb)
            self.assertTrue(r['ok'], self.events)
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                             b'quest-slot1')
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile2', 'footlong.base', 'Economy.json.gz')),
                             b'venture-slot3')
            self.assertIn('Your saves from Venture were brought over.', self.texts('note'))
            # files on the PC, no Quest: the same, when the box is checked
            shutil.rmtree(self.locallow)
            mine = os.path.join(self.tmp, 'mine')
            self.own_files(mine)
            self.run_cmd('pick', '--path', mine)
            self.assertFalse(os.path.exists(self.locallow), 'not without --saves')
            self.run_cmd('pick', '--path', mine, '--saves')
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile0', 'footlong.base', 'Economy.json.gz')),
                             b'venture-slot1')
        self.assertFalse(self.run_cmd('status')['venture'])

    def test_venture_as_the_source_of_the_game_files(self):
        vroot = os.path.join(self.tmp, 'Venture')
        r = self.run_cmd('venture')
        self.assertFalse(r['ok'])
        self.assertIn('Not found in Venture on this PC', r['lines'][0])
        self.assertIn('no Venture here', r['lines'][1])
        game = os.path.join(vroot, 'data', 'games', H.PACKAGE)
        TH.put(os.path.join(game, 'base.apk'), self.apk)
        TH.put(os.path.join(vroot, 'data', 'games', 'another.game', 'base.apk'), b'PK\x03\x04other')
        TH.put(os.path.join(game, 'obb', H.CONTENT_NAME), self.hdog)
        TH.put(os.path.join(vroot, 'data', 'users', '42', H.PACKAGE, 'external-data', 'files', 'SaveData', 'Profile1',
                            'footlong.base', 'Economy.json.gz'), b'venture-slot2')
        with mock.patch.dict(os.environ, {'RETUBED_VENTURE_ROOT': vroot}):
            r = self.run_cmd('venture', '--saves')
            self.assertTrue(r['ok'], self.events)
            self.assertEqual((r['apk'], r['content']), (os.path.join(game, 'base.apk'), os.path.join(game, 'obb', H.CONTENT_NAME)))
            self.assertEqual(self.run_cmd('status')['files']['how'], 'picked')
            self.assertEqual(TH.rd(os.path.join(self.locallow, 'SaveData', 'Profile1', 'footlong.base', 'Economy.json.gz')),
                             b'venture-slot2')
            r = self.run_cmd('build')
            self.assertTrue(r['ok'])
            self.assertEqual(self.arg(self.build_calls()[0], '--apk'), os.path.join(game, 'base.apk'))

    # ---- the build
    def test_build_reports_progress_and_the_outcome(self):
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        self.run_cmd('pick', '--path', mine)
        TH.put(os.path.join(self.data, 'update', U.ACCEPTED), b'{"build_id": "x"}')
        r = self.run_cmd('build')
        self.assertTrue(r['ok'], self.events)
        (call,) = self.build_calls()
        self.assertEqual((self.arg(call, '--apk'), self.arg(call, '--data')), (apk, hdog))
        self.assertEqual(call[call.index('--datadir') + 1], os.path.abspath(self.data))
        prog = [(e['pct'], e['text']) for e in self.events if e['e'] == 'progress']
        self.assertEqual(prog[0], (0, 'Preparing the sound libraries'))
        self.assertEqual(prog[-1], (100, 'Ready to play'))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'update', U.ACCEPTED)))
        self.assertTrue(self.run_cmd('status')['built'])

    def test_build_with_a_wrong_file_asks_for_the_files_again(self):
        mine = os.path.join(self.tmp, 'mine')
        self.own_files(mine)
        self.run_cmd('pick', '--path', mine)
        self.modes = ['wrong']
        r = self.run_cmd('build')
        self.assertEqual((r['ok'], r['code'], r['need_files']), (False, 10, True))
        self.assertIn('The game (APK): This APK is another build', r['lines'][0])
        self.assertIsNone(self.run_cmd('status')['files'])
        r = self.run_cmd('build')
        self.assertTrue(r['need_files'])
        self.assertEqual(len(self.build_calls()), 1, 'no files: the build step is not started')

    def test_build_that_stops_names_the_reason_and_the_log(self):
        mine = os.path.join(self.tmp, 'mine')
        apk, hdog = self.own_files(mine)
        self.modes = ['fail']
        r = self.run_cmd('build', '--apk', apk, '--content', hdog)
        self.assertEqual((r['ok'], r['code']), (False, 14))
        self.assertEqual(r['lines'], ['The conversion stopped: something broke'])
        self.assertIn(os.path.join(self.data, 'logs'), r['log'])
        self.assertNotIn('need_files', r)

    # ---- a newer RETUBED
    def test_set_and_check(self):
        self.assertFalse(self.run_cmd('set', '--updates', 'off')['on'])
        self.assertIs(U.settings(self.data)['check'], False)
        self.assertTrue(self.run_cmd('set', '--updates', 'on')['on'])
        r = self.run_cmd('check', '--feed', 'http://127.0.0.1:9/none.json')
        self.assertFalse(r['ok'])
        self.assertIn('could not be read', r['lines'][0])

    def test_update_from_a_zip_is_staged_without_a_question(self):
        top = os.path.join(self.tmp, 'here')
        common = {'converter/docs/CHANGELOG.md': b'## 0.3.0\n- a\n'}
        TD.make_release(top, '0.2.2', common)
        newtop = os.path.join(self.tmp, 'new', 'RETUBED')
        shutil.copytree(top, newtop)
        app = os.path.join(top, 'app')
        files = {k: TD.rd(os.path.join(app, *k.split('/'))) for k in
                 ('python/python.exe', 'player/RETUBED/big.bin', 'tools/rewind/a.dll')}
        files.update(common)
        files['converter/recomp/new_tool.py'] = b'# new\n'
        new = TD.make_release(newtop, '0.3.0', files)
        z = TD.zip_tree(newtop, os.path.join(self.tmp, 'RETUBED-v0.3.0-Windows-x64.zip'))
        with mock.patch.object(FR, 'APP', app), mock.patch.object(U, 'INPUT', side_effect=AssertionError('asked')):
            r = self.run_cmd('update', '--zip', z)
            self.assertEqual((r['ok'], r['code'], r['staged']), (True, U.EXIT_STAGED, True), self.events)
            self.assertTrue(os.path.isfile(os.path.join(self.data, 'update', 'ready.json')))
            self.assertEqual(TD.rj(os.path.join(self.data, 'update', U.ACCEPTED))['build_id'], new['build_id'])
            staged = os.path.join(self.data, 'update', 'staged')
            self.assertEqual(hashlib.sha256(TD.rd(os.path.join(staged, 'app', 'converter', 'recomp', 'new_tool.py'))).hexdigest(),
                             hashlib.sha256(b'# new\n').hexdigest())
        # the same release again: nothing to do, and said so
        shutil.rmtree(os.path.join(self.data, 'update'))
        with mock.patch.object(FR, 'APP', os.path.join(newtop, 'app')):
            r = self.run_cmd('update', '--zip', z)
        self.assertEqual((r['ok'], r['staged']), (True, False))
        self.assertIn('already here', r['lines'][0])

    def test_something_unexpected_is_said_not_thrown(self):
        with mock.patch.object(G, 'status', side_effect=RuntimeError('boom')):
            r = self.run_cmd('status')
        self.assertFalse(r['ok'])
        self.assertIn('RuntimeError: boom', r['lines'][0])
        self.assertIn('Details:', r['lines'][1])


if __name__ == '__main__':
    unittest.main()
