"""Play (Debug): the start's arguments and environment (rl_play.py --debug, launch.py), and what rl_debug.py reads of
this PC, parsed from canned answers. Nothing here starts the game, PowerShell, or typeperf."""
import json
import os
import runpy
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import rl_debug as D  # noqa: E402
import rl_play as RP  # noqa: E402

LAUNCHER = os.path.normpath(os.path.join(HERE, '..', 'player', 'launcher.py'))
SWITCHES = ['-recomp-debug', '-recomp-debug-log']        # then the path, then D.ENGINE_ARGS

# a stand-in for the game folder's launch.py: it writes down what it was given, and "the game" ends with code 3
FAKE_LAUNCH = """import json, os, sys
with open(os.path.join(os.path.dirname(__file__), 'seen.json'), 'w') as f:
    json.dump({'argv': sys.argv[1:], 'env': dict(os.environ)}, f)
sys.exit(3)
"""


class FakeSession:
    def __init__(self, data, stamp, game, args, runtime, exe, app):
        self.data, self.stamp, self.args, self.exe, self.runtime = data, stamp, args, exe, runtime
        p = D.paths(data, stamp)
        self.log, self.system = p['log'], p['system']
        self.finished = None

    def finish(self, code):
        self.finished = code


class StartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = os.path.join(self.tmp, 'recompdata', 'game')
        os.makedirs(self.game)
        with open(os.path.join(self.game, RP.STAMP), 'w') as f:
            f.write('{}')
        with open(os.path.join(self.game, 'recomp_player.json'), 'w') as f:
            json.dump({'exe': 'RETUBED.exe', 'content': 'Content', 'env': {}}, f)
        with open(os.path.join(self.game, 'launch.py'), 'w') as f:
            f.write(FAKE_LAUNCH)
        for p in (mock.patch.object(RP, 'openxr_runtime', lambda: r'C:\runtime\openxr.json'),
                  mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(sys, 'argv', list(sys.argv))):
            p.start()
            self.addCleanup(p.stop)
        for k in ('RETUBED_LOGS', D.STAMP_ENV, 'RECOMPLAUNCHER_DATA'):
            os.environ.pop(k, None)
        self.sessions = []

    def tearDown(self):
        if RP._log:
            RP._log.close()
            RP._log = None

    def play(self, *argv):
        def begin(*a, **kw):
            s = FakeSession(*a, exe=kw.get('exe'), app=kw.get('app'))
            self.sessions.append(s)
            return s
        before = dict(os.environ)
        with mock.patch.object(D, 'begin', begin):
            code = RP.main(['--game', self.game] + list(argv))
        self.tearDown()
        with open(os.path.join(self.game, 'seen.json')) as f:
            seen = json.load(f)
        return code, seen, before

    def stamp(self):
        logs = os.path.join(self.tmp, 'recompdata', 'logs')
        return [n[5:-4] for n in os.listdir(logs) if n.startswith('play_')][0]

    def test_normal_play_is_unchanged(self):
        code, seen, before = self.play()
        self.assertEqual(code, 3)
        self.assertEqual(seen['argv'], [], 'launch.py gets exactly what it got before')
        self.assertEqual(self.sessions, [], 'no debug record')
        want = dict(before, RETUBED_LOGS=os.path.join(self.tmp, 'recompdata', 'logs', 'game'))
        want['RECOMP_CONTAINER'] = seen['env'].get('RECOMP_CONTAINER')      # hdog.install, as before
        want[D.STAMP_ENV] = self.stamp()      # every start (0.2.14): the engine log is named with the play log's stamp
        self.assertEqual(seen['env'], want, 'the same environment as before, and the stamp')
        code, seen, _ = self.play('--hub', '--', '-x')
        self.assertEqual(seen['argv'], ['--hub', '--', '-x'])

    def test_a_normal_start_passes_the_play_logs_stamp_after_a_slow_hand_over(self):
        """mods on: placing winhttp.dll took seconds, and launch.py named the engine log by its own clock (0.2.13)"""
        def slow(data, game, argv):
            time.sleep(1.2)
            return argv
        with mock.patch.object(RP, 'mods_start', slow):
            code, seen, _ = self.play()
        self.assertEqual(code, 3)
        self.assertEqual(seen['env'].get(D.STAMP_ENV), self.stamp(), 'the engine log takes the play log\'s stamp')
        self.assertEqual(self.sessions, [], 'still no debug record')

    def test_debug_play_passes_the_switches_after_the_separator(self):
        code, seen, before = self.play('--debug')
        self.assertEqual(code, 3)
        st = self.stamp()
        log = os.path.join(self.tmp, 'recompdata', 'logs', 'debug', f'debug_{st}.log')
        self.assertEqual(seen['argv'], ['--'] + SWITCHES + [log] + D.ENGINE_ARGS)
        self.assertEqual(seen['env'].get(D.STAMP_ENV), st, 'launch.py names the engine log with the same stamp')
        extra = set(seen['env']) - set(before)
        self.assertEqual(extra - {'RETUBED_LOGS', 'RECOMP_CONTAINER'}, {D.STAMP_ENV}, 'only the stamp is added')
        s = self.sessions[0]
        self.assertEqual((s.finished, s.exe, s.runtime), (3, 'RETUBED.exe', r'C:\runtime\openxr.json'))
        # with the window's own flags and the player's
        code, seen, _ = self.play('--hub', '--debug', '--', '-porttest-x')
        self.assertEqual(seen['argv'][:4], ['--hub', '--', '-porttest-x', SWITCHES[0]])
        self.assertNotIn('--debug', seen['argv'])

    def test_debug_play_still_starts_when_the_record_fails(self):
        def broken(*a, **kw):
            raise OSError('no room')
        with mock.patch.object(D, 'begin', broken):
            code = RP.main(['--game', self.game, '--debug'])
        with open(os.path.join(self.game, 'seen.json')) as f:
            seen = json.load(f)
        self.assertEqual(code, 3)
        self.assertEqual(seen['argv'][:2], ['--', SWITCHES[0]], 'the game still gets its debug log')

    def test_an_earlier_launch_py_passes_the_switches_to_the_game(self):
        """launch.py of every release: everything after -- goes to the player as it is; nothing is refused"""
        ns = runpy.run_path(LAUNCHER)
        args = D.launch_argv(['--hub'], r'C:\d\logs\debug\debug_20261213_101500.log')
        opts, values, extra, unknown = ns['parse'](args)
        self.assertEqual((opts, unknown), ({'--hub'}, []))
        self.assertEqual(extra, SWITCHES + [r'C:\d\logs\debug\debug_20261213_101500.log'] + D.ENGINE_ARGS)

    def test_launch_py_names_the_engine_log_with_the_debug_stamp(self):
        ns = runpy.run_path(LAUNCHER, run_name='not_main')
        g = os.path.join(self.tmp, 'g')
        content = os.path.join(g, 'Content')
        for p in ('RETUBED.exe', 'Content/footlong.base.hdog', 'RETUBED_Data/Managed/FMODUnity.dll',
                  'RETUBED_Data/Plugins/x86_64/fmodstudio.dll'):
            os.makedirs(os.path.dirname(os.path.join(g, p)), exist_ok=True)
            open(os.path.join(g, p), 'w').close()
        with open(os.path.join(g, 'recomp_player.json'), 'w') as f:
            json.dump({'exe': 'RETUBED.exe', 'content': 'Content'}, f)
        ran = []
        logs = os.path.join(self.tmp, 'logs')

        class Done:
            returncode = 0

        def fake_run(cmd, **kw):
            ran.append(cmd)
            return Done()
        main = ns['main']
        main.__globals__['HERE'] = g
        for stamp, debug in (('20261213_101500', True), ('../../evil', False), ('', False)):
            ran.clear()
            os.environ[D.STAMP_ENV] = stamp
            os.environ['RETUBED_LOGS'] = logs
            sys.argv = ['launch.py', '--no-sound'] + (['--', '-recomp-debug'] if debug else [])
            with mock.patch.object(main.__globals__['subprocess'], 'run', fake_run), self.assertRaises(SystemExit):
                main()
            log = ran[0][ran[0].index('-logFile') + 1]
            self.assertEqual(os.path.dirname(log), logs)
            if debug:
                self.assertEqual(os.path.basename(log), f'player_{stamp}.log')
                self.assertEqual(ran[0][-1], '-recomp-debug')
                self.assertTrue(os.path.isdir(content))
            else:
                self.assertRegex(os.path.basename(log), r'^player_\d{8}_\d{6}\.log$', 'a stamp that is not one is ignored')
        os.environ.pop(D.STAMP_ENV, None)


class ParseTests(unittest.TestCase):
    EXE = 'RETUBED.exe'

    def test_video_controllers(self):
        one = json.dumps({'Name': 'AMD Radeon RX 5700 XT', 'DriverVersion': '32.0.12033.1030', 'DriverDate': '2024-10-30',
                          'Status': 'OK', 'Width': 2560, 'Height': 1440, 'Refresh': 144,
                          'Pnp': 'PCI\\VEN_1002&DEV_731F&SUBSYS_E4111DA2&REV_C1\\6&2A4C3B1&0&00000019'})
        lines = D.parse_video_controllers(one)
        self.assertEqual(lines, ['  AMD Radeon RX 5700 XT: driver 32.0.12033.1030 of 2024-10-30, status OK, 2560x1440 @ 144 Hz '
                                 '(PCI\\VEN_1002&DEV_731F&SUBSYS_E4111DA2&REV_C1)'], 'the instance number of this PC is cut')
        two = json.dumps([json.loads(one), {'Name': 'Virtual Desktop Monitor', 'DriverVersion': '9.39', 'DriverDate': '',
                                            'Status': 'Error', 'Width': None, 'Height': None, 'Refresh': None, 'Pnp': 'ROOT\\DISPLAY\\0000'}])
        lines = D.parse_video_controllers(two)
        self.assertEqual(len(lines), 2)
        self.assertIn('no picture', lines[1])
        self.assertEqual(D.parse_video_controllers(''), [])
        self.assertEqual(D.parse_video_controllers('not json'), [])

    def test_gpu_registry_lines(self):
        lines = D.format_gpu_registry([{'DriverDesc': 'AMD Radeon RX 5700 XT', 'DriverVersion': '32.0.12033.1030',
                                        'DriverDate': '10-30-2024', 'ProviderName': 'Advanced Micro Devices, Inc.',
                                        'HardwareInformation.qwMemorySize': 8573157376, 'RadeonSoftwareVersion': '24.10.1',
                                        'RadeonSoftwareEdition': 'Adrenalin', 'MatchingDeviceId': 'pci\\ven_1002&dev_731f'},
                                       {'DriverDesc': 'Old', 'HardwareInformation.MemorySize': (4 << 30).to_bytes(8, 'little')}])
        self.assertIn('memory 8176 MB, AMD Software 24.10.1 Adrenalin', lines[0])
        self.assertIn('memory 4096 MB', lines[1])

    def event(self, provider, eid, msg, log='Application', level='Error'):
        return {'Time': '2026-12-12 19:39:51', 'Log': log, 'Provider': provider, 'Id': eid, 'Level': level, 'Message': msg}

    def test_events_keep_the_game_and_the_drivers_only(self):
        doc = {'events': [
            self.event('Display', 4101, 'Display driver amdkmdag stopped responding and has successfully recovered.', 'System', 'Warning'),
            self.event('Application Error', 1000, 'Faulting application name: RETUBED.exe, version: 6000.3.3.1049\r\n'
                                                  'Faulting module name: amdvlk64.dll'),
            self.event('Application Error', 1000, 'Faulting application name: chrome.exe, version: 1.0'),
            self.event('Application Hang', 1002, 'The program RETUBED.exe version 6000.3.3.1049 stopped interacting with Windows'),
            self.event('Windows Error Reporting', 1001, 'Fault bucket , type 0 Event Name: LiveKernelEvent Response: Not available P1: 141'),
            self.event('Windows Error Reporting', 1001, 'Fault bucket 1, type 5 Event Name: APPCRASH P1: Discord.exe'),
            self.event('Microsoft-Windows-Kernel-Power', 41, 'The system has rebooted without cleanly shutting down first.', 'System', 'Critical'),
            self.event('Microsoft-Windows-Kernel-Power', 109, 'The kernel power manager has initiated a shutdown transition.', 'System', 'Information'),
            self.event('Microsoft-Windows-Resource-Exhaustion-Detector', 2004,
                       'Windows successfully diagnosed a low virtual memory condition. The following programs consumed the most '
                       'virtual memory: chrome.exe (1234) consumed 9000000000 bytes, RETUBED.exe (4321) consumed 7000000000 bytes, '
                       'and Discord.exe (99) consumed 100 bytes.', 'System', 'Warning'),
            self.event('nvlddmkm', 153, 'The description for Event ID 153 from source nvlddmkm cannot be found.', 'System'),
        ], 'errors': ['Microsoft-Windows-DxgKrnl: access denied']}
        lines, errors, dropped = D.parse_events(json.dumps(doc), self.EXE)
        text = '\n'.join(lines)
        self.assertEqual(dropped, 3, 'chrome, Discord, and the ordinary shutdown are left out')
        self.assertEqual(len(lines), 7)
        for want in ('"Display" 4101 Warning: Display driver amdkmdag stopped responding', 'Faulting module name: amdvlk64.dll',
                     '"Application Hang" 1002', 'LiveKernelEvent', '"Microsoft-Windows-Kernel-Power" 41', '"nvlddmkm" 153',
                     'RETUBED.exe (4321) consumed 7000000000 bytes'):
            self.assertIn(want, text)
        self.assertNotIn('chrome', text)
        self.assertNotIn('Discord', text)
        self.assertNotIn('\r', text)
        self.assertEqual(errors, ['Microsoft-Windows-DxgKrnl: access denied'])
        # a refused or broken answer
        self.assertEqual(D.parse_events('', self.EXE), ([], ['the event query gave no answer'], 0))
        self.assertEqual(D.parse_events(json.dumps({'events': None, 'errors': None}), self.EXE), ([], [], 0))
        low = self.event('Microsoft-Windows-Resource-Exhaustion-Detector', 2004,
                         'Windows successfully diagnosed a low virtual memory condition. The following programs: a.exe (1) consumed 5 bytes.')
        self.assertTrue(D.event_message(low, self.EXE).endswith('(RETUBED.exe is not among the programs it names)'))

    def test_events_script_names_the_window_and_every_provider(self):
        t0 = time.mktime((2026, 12, 12, 19, 0, 0, 0, 0, -1))
        s = D.events_script(t0, t0 + 3600)
        self.assertIn('"2026-12-12T19:00:00"', s)
        self.assertIn('"2026-12-12T20:00:00"', s)
        for p in D.SYSTEM_PROVIDERS + D.APP_PROVIDERS:
            self.assertIn(f'"{p}")', s)
        self.assertNotIn('PAIRS', s)
        self.assertEqual(s.count('{'), s.count('}'))

    def test_the_pc_name_is_taken_out_of_the_samples(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'g.csv')
            with open(p, 'w', encoding='utf-8') as f:
                f.write('"(PDH-CSV 4.0)","\\\\MYPC\\GPU Adapter Memory(luid_0x1_phys_0)\\Dedicated Usage","\\\\mypc\\Memory\\Available MBytes"\n'
                        '"12/13/2026 00:35:41.378","2513256448","77970"\n')
            with mock.patch.dict(os.environ, {'COMPUTERNAME': 'MYPC'}):
                D.redact_pc_name(p)
            text = open(p, encoding='utf-8').read()
            self.assertNotIn('MYPC', text.upper())
            self.assertEqual(text.count('\\\\PC\\'), 2)


class SessionTests(unittest.TestCase):
    def test_a_session_file_ends_and_an_unfinished_one_is_finished_later(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(D, 'event_lines', lambda s, e, exe, title, newest=None, answer=None: [f'{title}: 1', '  2026-12-12 Display 4101']), \
                mock.patch.object(D, 'crash_lines', lambda s, e, exe: ['crash reports of the session: 0']), \
                mock.patch.object(D, 'powershell', lambda script, timeout=60: None), \
                mock.patch.object(D, 'start_sampler', lambda path: None):
            debug = os.path.join(t, 'logs', 'debug')
            os.makedirs(debug)
            with open(os.path.join(debug, 'debug_20261212_190558_system.txt'), 'w') as f:
                f.write('--- before the start ---\n')                       # the PC went down: no end
            with open(os.path.join(debug, 'debug_20261211_190558_system.txt'), 'w') as f:
                f.write(D.END_MARK + '\n')
            s = D.Session(t, time.strftime('%Y%m%d_%H%M%S'), os.path.join(t, 'game'), ['--', '-recomp-debug'], None,
                          started=time.mktime(time.strptime('20261213_101500', '%Y%m%d_%H%M%S'))).start()
            s.finish(-805306369)
            text = open(s.system, encoding='utf-8').read()
            self.assertIn('--- before the start', text)
            self.assertIn('exit code -805306369 (0xCFFFFFFF)', text)
            self.assertIn('display-driver, crash, and hang events during the session: 1', text)
            self.assertIn('earlier debug sessions that had not ended, finished now: 1', text)
            self.assertTrue(text.rstrip().endswith(D.END_MARK))
            old = open(os.path.join(debug, 'debug_20261212_190558_system.txt'), encoding='utf-8').read()
            self.assertIn('did not end normally', old)
            self.assertTrue(old.rstrip().endswith(D.END_MARK))
            self.assertEqual(open(os.path.join(debug, 'debug_20261211_190558_system.txt')).read(), D.END_MARK + '\n')
            for secret in ('PORTTEST_FMOD_KEY', 'COMPUTERNAME', 'USERNAME='):
                self.assertNotIn(secret, text)


class StallSnapshotTest(unittest.TestCase):
    def test_the_watchdog_lines_say_how_long_the_game_has_stood_still(self):
        m = D.STALL_LINE.search('14:10:15.405 f906 STALL main thread stopped since 14:10:15.134 (271 ms ago), frame 906, in: x')
        self.assertEqual(m.group(1), '271')
        m = D.STALL_LINE.search('14:10:16.160 f906 STALL still stopped: 5.0 s (frame 906, in: x)')
        self.assertEqual(m.group(2), '5.0')
        self.assertEqual(D.STALL_LINE.search('14:10:17.317 f907 STALL over after 2174 ms (stopped at frame 906').group(3), 'over')
        self.assertIsNone(D.STALL_LINE.search('14:10:17.307 f907 SLOW frame 906: 2181.2 ms'))

    def test_a_secret_in_a_snapshot_is_blanked(self):
        d = tempfile.mkdtemp(prefix='retubed_stall_')
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, 'x.dmp')
        with open(path, 'wb') as f:
            f.write(b'head' + 'the-key-123'.encode('utf-8') + b'mid' + 'the-key-123'.encode('utf-16-le') + b'tail')
        self.assertEqual(D.blank_in_file(path, ['the-key-123', '', 'tiny']), 2)
        with open(path, 'rb') as f:
            data = f.read()
        self.assertNotIn(b'the-key-123', data)
        self.assertNotIn('the-key-123'.encode('utf-16-le'), data)
        self.assertTrue(data.startswith(b'head') and data.endswith(b'tail'))
        self.assertEqual(D.blank_in_file(path, None), 0)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows minidumps')
    def test_a_snapshot_of_a_running_program_lists_its_threads(self):
        import subprocess
        d = tempfile.mkdtemp(prefix='retubed_stall_')
        self.addCleanup(shutil.rmtree, d, True)
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        self.addCleanup(p.kill)
        time.sleep(1.0)
        path = os.path.join(d, 'x.dmp')
        self.assertTrue(D.write_minidump(p.pid, path))
        lines = D.minidump_threads(path)
        self.assertIn('modules loaded', lines[0])
        self.assertTrue(any('the first thread' in ln and '.dll+0x' in ln for ln in lines), lines[:5])
        self.assertIn('threads;', lines[-1])
        self.assertEqual(D.minidump_threads(__file__), ['  (not a minidump)'])


if __name__ == '__main__':
    unittest.main()
