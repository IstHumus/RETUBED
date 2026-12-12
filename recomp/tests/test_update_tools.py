"""The tools for moving to a new game build: the record of what each patch did, its comparison, the pin check.

    python -m unittest recomp.tests.test_update_tools        (standard library only)
"""
import importlib.util
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, RECOMP)
from recomplib.effects import PatchEffects  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(RECOMP, 'dev', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PE = load('patch_effects')
CP = load('check_pins')


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


class EffectsTests(unittest.TestCase):
    def record(self, t, gone=False):
        """three made-up patches over a small tree; gone: the file the second one repairs is not there"""
        tree = os.path.join(t, 'gone' if gone else 'here')
        put(os.path.join(tree, 'A', 'One.cs'), 'a\nb\n')
        put(os.path.join(tree, 'A', 'Three.cs'), 'x\n')
        if not gone:
            put(os.path.join(tree, 'A', 'Two.cs'), 'a\n')
        e = PatchEffects(tree)
        put(os.path.join(tree, 'A', 'One.cs'), 'a\nb\nc\n')
        e.after('001_grow.py', 0, ['== 001_grow.py', '001: 1 file'])
        if gone:
            e.after('002_two.py', 0, ['002: Two not in this tree'])
        else:
            put(os.path.join(tree, 'A', 'Two.cs'), 'b\n')
            e.after('002_two.py', 0, ['002: fixed 1'])
        os.remove(os.path.join(tree, 'A', 'Three.cs'))
        put(os.path.join(tree, 'B', 'New.cs'), 'n\n')
        e.after('003_move.py', 0, ['003: moved ' + ('7' if gone else '9')])
        path = os.path.join(t, ('gone' if gone else 'here') + '.json')
        e.save(path, 'vTEST')
        return PE.load(path)

    def test_record(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.record(t)
            self.assertEqual(r['build'], 'vTEST')
            p = r['patches']
            self.assertEqual(p['001_grow.py'], {'rc': 0, 'changed': {'A/One.cs': 1}, 'added': [], 'removed': [],
                                                'said': ['001: 1 file']})
            self.assertEqual(p['002_two.py']['changed'], {'A/Two.cs': 0}, 'same line count, other bytes: still a change')
            self.assertEqual((p['003_move.py']['added'], p['003_move.py']['removed']), (['B/New.cs'], ['A/Three.cs']))

    def test_comparison_finds_the_quiet_patch(self):
        with tempfile.TemporaryDirectory() as t:
            old, new = self.record(t), self.record(t, gone=True)
            res = {name: label for _, label, name, _ in PE.compare(old, new)}
            self.assertEqual(res, {'001_grow.py': 'same', '002_two.py': 'DID NOTHING', '003_move.py': 'COUNTS'})
            self.assertEqual({label for _, label, _, _ in PE.compare(old, old)}, {'same'})

    def test_failed_skipped_and_fewer_files(self):
        base = {'rc': 0, 'changed': {'a.cs': 1, 'b.cs': 2}, 'added': [], 'removed': [], 'said': ['n: 2']}
        old = {'patches': {'1.py': base, '2.py': base, '3.py': base, '4.py': base, 'old.py': base}}
        new = {'patches': {'1.py': dict(base, rc=1),
                           '2.py': dict(base, said=['n: SKIPPED - needs x']),
                           '3.py': dict(base, changed={'a.cs': 1}),
                           '4.py': dict(base, changed={'a.cs': 5, 'b.cs': 2}),
                           'new.py': base}}
        res = {name: label for _, label, name, _ in PE.compare(old, new)}
        self.assertEqual(res, {'1.py': 'FAILED', '2.py': 'SKIPPED', '3.py': 'FEWER FILES', '4.py': 'LINES',
                               'old.py': 'gone', 'new.py': 'new'})
        self.assertEqual(PE.compare(old, new)[0][1], 'FAILED', 'worst first')


class PinTests(unittest.TestCase):
    def test_the_pins_in_the_repository_agree(self):
        build, rows = CP.pins()
        by = {}
        for what, where, value in rows:
            by.setdefault(what, set()).add(value)
        self.assertEqual({w: len(v) for w, v in by.items() if len(v) != 1}, {}, by)
        self.assertNotIn(None, {v for vs in by.values() for v in vs}, 'a pin was not found where it is expected')
        missing = [p for p, present in CP.per_build_files(build) if not present]
        self.assertEqual(missing, [])

    def test_another_build_is_out_of_step(self):
        self.assertTrue(any(not present for _, present in CP.per_build_files('v999999')))
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()) as out:
            old = sys.argv
            sys.argv = ['check_pins.py', '--build', 'v999999']
            try:
                with self.assertRaises(SystemExit) as cm:
                    CP.main()
            finally:
                sys.argv = old
        self.assertEqual(cm.exception.code, 1)
        self.assertIn('OUT OF STEP', out.getvalue())
        self.assertIn('MISSING', out.getvalue())


if __name__ == '__main__':
    unittest.main()
