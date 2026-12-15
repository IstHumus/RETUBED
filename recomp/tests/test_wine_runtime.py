"""The runtime check under Wine or Proton (rl_play.py): Proton's OpenXR bridge counts as a runtime when the registry
names none, the window does not say "no headset" there, and the play log says what the check saw. No game is started."""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'release'))
import rl_play as RP  # noqa: E402


def no_registry(*a, **k):
    raise OSError('no such key')


@unittest.skipUnless(sys.platform == 'win32', 'the check reads the Windows registry')
class WineRuntime(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='wine_rt_')
        self.bridge = os.path.join(self.tmp, 'system32', RP.WINE_BRIDGE)
        self.env = {k: v for k, v in os.environ.items() if k != 'XR_RUNTIME_JSON'}
        self.env['SystemRoot'] = self.tmp

    def patches(self, wine):
        import winreg
        return (mock.patch.object(RP, 'wine', lambda: wine), mock.patch.object(winreg, 'OpenKey', no_registry),
                mock.patch.dict(os.environ, self.env, clear=True))

    def run_with(self, wine, f):
        a, b, c = self.patches(wine)
        with a, b, c:
            return f()

    def test_windows_without_a_runtime_is_still_no_runtime(self):
        self.assertIsNone(self.run_with(None, RP.openxr_runtime))
        self.assertFalse(self.run_with(None, RP.runtime_or_wine))

    def test_the_bridge_counts_under_wine_only(self):
        os.makedirs(os.path.dirname(self.bridge))
        open(self.bridge, 'w').close()
        self.assertEqual(self.run_with('9.0', RP.openxr_runtime), self.bridge)
        self.assertIsNone(self.run_with(None, RP.openxr_runtime))       # the same file on Windows names no runtime

    def test_under_wine_without_the_bridge_the_window_still_lets_play(self):
        self.assertIsNone(self.run_with('9.0', RP.openxr_runtime))
        self.assertTrue(self.run_with('9.0', RP.runtime_or_wine))

    def test_the_record_says_what_was_seen(self):
        text = '\n'.join(self.run_with('9.0', RP.runtime_record))
        self.assertIn('Wine 9.0', text)
        self.assertIn('not there', text)                                # the bridge
        self.assertIn('XR_RUNTIME_JSON not set', text)
        self.assertIn('registry (machine) has no ActiveRuntime', text)
        self.assertNotIn(os.path.expanduser('~'), text.replace(self.tmp, ''))
        plain = '\n'.join(self.run_with(None, RP.runtime_record))
        self.assertNotIn('Wine', plain)
        self.assertIn('registry (user) has no ActiveRuntime', plain)


if __name__ == '__main__':
    unittest.main()
