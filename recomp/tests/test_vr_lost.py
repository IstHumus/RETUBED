"""The game ended itself because the VR session was lost (RecompXrLossGuard in the game; rl_play.vr_lost in the
launcher): the marker beside the engine log, the exit code, the window's line, the play log, and the logs zip.
Nothing here starts the game."""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import rl_play as RP  # noqa: E402

# what RecompXrLossGuard writes (RecompXrLossGuard.cs, Fire)
MARKER = """RETUBED: the VR session was lost and the game ended itself
kind: error
time: 2026-12-14 01:58:50
openxr_shutdown_seen: 2026-12-14 01:58:41.998 (frame 21632)
main_thread_stopped_seconds: 8.0
openxr_state: XrInstanceLossPending
runtime: 'VirtualDesktopXR' 1.1.0
last_xr_error: xrEndFrame: XR_ERROR_RUNTIME_FAILURE
exit_code: 22610
line: [Recomp] VR session lost: OpenXR shut down without a quit after the VR runtime reported an error (xrEndFrame: XR_ERROR_RUNTIME_FAILURE) (OpenXR state XrInstanceLossPending, runtime 'VirtualDesktopXR' 1.1.0), and the main thread has not moved for 8.0 s (since 01:58:42.003, frame 21633); the game ends now (exit code 22610)
"""
ADVICE = ('try', 'Try', 'turn off', 'Steam', 'please', 'should', 'restart', 'switch', 'update')

# a stand-in for the game folder's launch.py: "the game" writes its engine log and the guard's marker, ends with 22610
FAKE_LAUNCH = """import os, sys
logs = os.environ['RETUBED_LOGS']
os.makedirs(logs, exist_ok=True)
log = os.path.join(logs, 'player_20261214_015512.log')
with open(log, 'w') as f:
    f.write('[XR] [18736] [01:58:41.995][Error  ] xrEndFrame: XR_ERROR_RUNTIME_FAILURE\\nShutting down OpenXR.\\n')
with open(os.path.join(os.path.dirname(__file__), 'marker.txt')) as f, open(log + '.vrlost.txt', 'w') as g:
    g.write(f.read())
sys.exit(22610)
"""


def put(path, text, when=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    if when is not None:
        os.utime(path, (when, when))


class VrLostTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = os.path.join(self.tmp, 'recompdata')
        self.engine = os.path.join(self.data, 'logs', 'game', 'player_20261214_015512.log')

    def test_codes_and_names_match_the_game(self):
        with open(os.path.join(HERE, '..', '..', 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game',
                               'RecompXrLossGuard.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn(f'public const int ExitCode = {RP.EXIT_VR_LOST};', cs)
        self.assertIn(f'public const string MarkerSuffix = "{RP.VR_LOST_SUFFIX}";', cs)
        for key in ('kind', 'last_xr_error', 'exit_code', 'runtime', 'openxr_state', 'main_thread_stopped_seconds'):
            self.assertIn(f'"{key}: "', cs, 'the marker key the launcher reads is the one the game writes')

    def test_marker_and_exit_code_give_the_line_with_the_runtime_error(self):
        began = time.time()
        put(self.engine, 'engine log\n')
        put(self.engine + RP.VR_LOST_SUFFIX, MARKER)
        line, details = RP.vr_lost(self.data, began, RP.EXIT_VR_LOST)
        self.assertEqual(line, 'The VR session was lost: the VR runtime reported an error and stopped '
                               '(xrEndFrame: XR_ERROR_RUNTIME_FAILURE), and the game was closed.')
        for advice in ADVICE:
            self.assertNotIn(advice, line)                           # what happened only
        self.assertEqual(len(details), 1)
        self.assertIn('exit code 22610', details[0])
        self.assertIn('last_xr_error xrEndFrame: XR_ERROR_RUNTIME_FAILURE', details[0])
        self.assertIn("runtime 'VirtualDesktopXR' 1.1.0", details[0])
        self.assertNotIn('RETUBED', details[0], 'the marker\'s title line is not a key')

    def test_the_exit_code_alone_still_says_it(self):
        began = time.time()
        put(self.engine, 'engine log\n')
        line, details = RP.vr_lost(self.data, began, RP.EXIT_VR_LOST)
        self.assertEqual(line, 'The VR session was lost: the VR runtime stopped, and the game was closed.')
        self.assertIn('no marker', details[0])
        line, _ = RP.vr_lost(os.path.join(self.tmp, 'nothing'), began, RP.EXIT_VR_LOST)    # no engine log at all
        self.assertTrue(line.startswith('The VR session was lost'))

    def test_the_marker_alone_says_it_whatever_the_code(self):
        """the guard wrote its marker, then the process ended another way (the player closed it, the backstop)"""
        began = time.time()
        put(self.engine, 'engine log\n')
        put(self.engine + RP.VR_LOST_SUFFIX, MARKER)
        for code in (1, 4294967295, 3489660927):
            line, _ = RP.vr_lost(self.data, began, code)
            self.assertIn('reported an error and stopped', line)

    def test_a_marker_without_an_error_says_the_runtime_stopped(self):
        began = time.time()
        put(self.engine, 'engine log\n')
        put(self.engine + RP.VR_LOST_SUFFIX, MARKER.replace('kind: error', 'kind: ended').replace(
            'last_xr_error: xrEndFrame: XR_ERROR_RUNTIME_FAILURE', 'last_xr_error: '))
        line, _ = RP.vr_lost(self.data, began, RP.EXIT_VR_LOST)
        self.assertEqual(line, 'The VR session was lost: the VR runtime stopped, and the game was closed.')

    def test_nothing_to_say_otherwise(self):
        began = time.time()
        put(self.engine, 'engine log\n')
        self.assertIsNone(RP.vr_lost(self.data, began, 0))           # a normal end
        self.assertIsNone(RP.vr_lost(self.data, began, 1))           # another failure: no guess
        self.assertIsNone(RP.vr_lost(self.data, began, 4294967295))  # killed by the player, no marker
        # a marker of an earlier start: its engine log is older than this start
        put(self.engine + RP.VR_LOST_SUFFIX, MARKER)
        os.utime(self.engine, (began - 3600, began - 3600))
        self.assertIsNone(RP.vr_lost(self.data, began, 1))

    def test_read_vr_lost_takes_keys_only(self):
        p = os.path.join(self.tmp, 'm.txt')
        put(p, MARKER)
        m = RP.read_vr_lost(p)
        self.assertEqual(m['exit_code'], '22610')
        self.assertEqual(m['openxr_shutdown_seen'], '2026-12-14 01:58:41.998 (frame 21632)')
        self.assertTrue(m['line'].startswith('[Recomp] VR session lost'))
        self.assertNotIn('RETUBED', m)
        self.assertIsNone(RP.read_vr_lost(os.path.join(self.tmp, 'missing.txt')))

    def test_logs_zip_carries_the_marker(self):
        st = '20261214_015512'
        logs = os.path.join(self.data, 'logs')
        put(os.path.join(logs, f'play_{st}.log'), 'play')
        put(os.path.join(logs, 'game', f'player_{st}.log'), 'engine')
        put(os.path.join(logs, 'game', f'player_{st}.log' + RP.VR_LOST_SUFFIX), MARKER)
        sessions = G.log_sessions(self.data, game_logs=os.path.join(self.tmp, 'no_game_logs'), crashes=[])
        names = [z for _, z in sessions[0]['files']]
        self.assertIn(f'engine/player_{st}.log' + RP.VR_LOST_SUFFIX, names)


class PlayTests(unittest.TestCase):
    """rl_play.main: the game ends with the guard's exit code; the window gets one line on stderr, the play log the
    marker"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = os.path.join(self.tmp, 'recompdata', 'game')
        os.makedirs(self.game)
        put(os.path.join(self.game, RP.STAMP), '{}')
        put(os.path.join(self.game, 'recomp_player.json'), json.dumps({'exe': 'RETUBED.exe', 'content': 'Content', 'env': {}}))
        put(os.path.join(self.game, 'launch.py'), FAKE_LAUNCH)
        put(os.path.join(self.game, 'marker.txt'), MARKER)
        for p in (mock.patch.object(RP, 'openxr_runtime', lambda: r'C:\runtime\openxr.json'),
                  mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(sys, 'argv', list(sys.argv))):
            p.start()
            self.addCleanup(p.stop)
        for k in ('RETUBED_LOGS', 'RECOMPLAUNCHER_DATA'):
            os.environ.pop(k, None)

    def tearDown(self):
        if RP._log:
            RP._log.close()
            RP._log = None

    def test_play_says_the_vr_session_was_lost(self):
        err = io.StringIO()
        with mock.patch.object(sys, 'stderr', err):
            code = RP.main(['--game', self.game])
        self.tearDown()
        self.assertEqual(code, RP.EXIT_VR_LOST)
        said = err.getvalue().strip().splitlines()
        self.assertIn('The VR session was lost: the VR runtime reported an error and stopped '
                      '(xrEndFrame: XR_ERROR_RUNTIME_FAILURE), and the game was closed.', said)
        self.assertFalse(any('graphics card' in s for s in said), 'not the start failure as well')
        logs = os.path.join(self.tmp, 'recompdata', 'logs')
        play = [n for n in os.listdir(logs) if n.startswith('play_')][0]
        with open(os.path.join(logs, play), encoding='utf-8') as f:
            text = f.read()
        self.assertIn('game finished with exit code 22610', text)
        self.assertIn('VR session lost (exit code 22610): kind error;', text)
        self.assertIn('The VR session was lost', text)


if __name__ == '__main__':
    unittest.main()
