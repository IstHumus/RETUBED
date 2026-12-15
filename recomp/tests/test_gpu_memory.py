"""The log zip's line about the graphics card's memory (gui.py graphics_memory_facts / graphics_memory_about, from
the engine log: the game's start line and one-time "Graphics memory is full" line of RecompGpuMemory, and the
engine's own card size and low-memory messages). Nothing here starts the game."""
import argparse
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'release')))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..')))
import gui as G  # noqa: E402
import headset as H  # noqa: E402

# an engine log of a release with the lines (as RecompGpuMemory writes them)
NEW = """[D3D12 Device Filter] Graphics Memory: 3962 MB
[Recomp] Graphics memory: Some GPU with 4096 MB. The game's budget is 3600 MB. It uses 150 MB now.
Vulkan - Suboptimal memory type used for buffer because of low memory
Vulkan - Suboptimal memory type used for image because of low memory
[Recomp] Graphics memory is full. The game uses 3500 MB of its 3600 MB budget on this 4096 MB card. The picture may slow down or freeze.
"""
# an earlier release: only the engine's own lines
OLD = """[D3D12 Device Filter] Graphics Memory: 3962 MB
Vulkan - Suboptimal memory type used for buffer because of low memory
Vulkan - Suboptimal memory type used for buffer because of low memory
Vulkan - Suboptimal memory type used for image because of low memory
"""


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


class GpuMemoryAboutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_facts_of_a_release_with_the_lines(self):
        p = os.path.join(self.tmp, 'new.log')
        put(p, NEW)
        f = G.graphics_memory_facts(p)
        self.assertEqual(f, {'card_mb': 4096, 'start': True, 'full': (3500, 3600), 'low': 2})
        line = G.graphics_memory_about([(p, 'engine/player_20261215_120000.log')])
        self.assertEqual(line, '    Graphics memory: 4096 MB card. The game said it was full: yes, at 3500 of 3600 MB. '
                               'Engine low-memory messages: 2.')
        self.assertNotIn(';', line)

    def test_the_lines_the_game_writes_are_the_ones_read_here(self):
        with open(os.path.join(HERE, '..', '..', 'port', 'unity_test_kit', 'Assets', 'PortTest', 'Game',
                               'RecompGpuMemory.cs'), encoding='utf-8') as f:
            cs = f.read()
        self.assertIn('public const string StartPrefix = "[Recomp] Graphics memory: ";', cs)
        self.assertIn('public const string FullPrefix = "[Recomp] Graphics memory is full. ";', cs)
        self.assertIn('{StartPrefix}{(string.IsNullOrEmpty(card) ? "a card" : card)} with {cardMB} MB. ', cs)
        self.assertIn('"[Recomp] Graphics memory: a card with {unityMB} MB. ', cs)
        self.assertIn('{FullPrefix}The game uses {usedMB} MB of its {budgetMB} MB budget on this {cardMB} MB card.', cs)
        # as the game writes them, with the numbers filled in
        self.assertEqual(G.GPU_MEM_START.search('[Recomp] Graphics memory: a card with 3962 MB. The game cannot measure its use.').group(1), '3962')
        m = G.GPU_MEM_FULL.search('[Recomp] Graphics memory is full. The game uses 3890 MB of its 3900 MB budget on this 3962 MB card.')
        self.assertEqual(m.groups(), ('3890', '3900'))

    def test_no_full_line_says_no(self):
        p = os.path.join(self.tmp, 'fine.log')
        put(p, NEW.split('Vulkan')[0])
        self.assertIn('4096 MB card. The game said it was full: no. Engine low-memory messages: 0.',
                      G.graphics_memory_about([(p, 'engine/player_20261215_120000.log')]))

    def test_an_earlier_release_still_gives_the_card_and_the_engine_messages(self):
        p = os.path.join(self.tmp, 'old.log')
        put(p, OLD)
        self.assertEqual(G.graphics_memory_about([(p, 'engine/player_20261214_153110.log')]),
                         '    Graphics memory: 3962 MB card. The game said it was full: not checked by this release. '
                         'Engine low-memory messages: 3.')

    def test_no_engine_log_no_line(self):
        p = os.path.join(self.tmp, 'play.log')
        put(p, 'play')
        self.assertIsNone(G.graphics_memory_about([(p, 'launcher/play_20261214_153110.log')]))
        self.assertIsNone(G.graphics_memory_facts(os.path.join(self.tmp, 'missing.log')))

    def test_the_logs_zip_says_it_in_about_txt(self):
        data = os.path.join(self.tmp, 'recompdata')
        st = '20261214_153110'
        put(os.path.join(data, 'logs', f'play_{st}.log'), 'play')
        put(os.path.join(data, 'logs', 'game', f'player_{st}.log'), OLD)
        out = os.path.join(self.tmp, 'sent', 'logs.zip')
        with mock.patch.object(H, 'locallow_dir', lambda: os.path.join(self.tmp, 'LocalLow')), \
                mock.patch.dict(os.environ, {'RETUBED_CRASHES': os.path.join(self.tmp, 'no_crashes')}), \
                mock.patch.object(sys, 'stdout', io.StringIO()):
            G.cmd_logs(argparse.Namespace(data=data, out=out, max_bytes=None))
        about = zipfile.ZipFile(out).read('about.txt').decode('utf-8').splitlines()
        i = about.index('session 1: started 2026-12-14 15:31:10')
        self.assertEqual(about[i + 1], '    Graphics memory: 3962 MB card. The game said it was full: not checked by this '
                                       'release. Engine low-memory messages: 3.')


if __name__ == '__main__':
    unittest.main()
