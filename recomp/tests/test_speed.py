"""The build-speed work of 2026-12-10 must not change what is built: the compile cache of the guided patches, the
compile stage's dependency-ordered parallel compiles, the number of Rewind runs at a time.

    python -m unittest recomp.tests.test_speed        (standard library only; no compiler is run)
"""
import hashlib
import importlib
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, RECOMP)
from recomplib import compile as C  # noqa: E402


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


class FakeCsc:
    """Stands in for compile.run_csc: the "DLL" is a hash of the response file's sources and referenced files, an
    `ERROR` line in a source is reported as a diagnostic at that file."""

    def __init__(self):
        self.calls = []

    def __call__(self, csc, rsp_path, log_path, cwd):
        opts = [ln.strip() for ln in open(rsp_path, encoding='utf-8').read().splitlines()]
        out = next(o for o in opts if o.startswith('-out:'))[6:-1]
        h, errs = hashlib.sha256(), []
        for o in opts:
            if o.startswith('-r:"'):
                h.update(open(o[4:-1], 'rb').read())
            elif o.startswith('"') and o.endswith('.cs"'):
                p = o[1:-1] if os.path.isabs(o[1:-1]) else os.path.join(cwd, o[1:-1])
                text = open(p, encoding='utf-8').read()
                h.update(text.encode())
                if 'ERROR' in text:
                    errs.append((p, '1', '1', 'CS0001', 'made-up error'))
        self.calls.append(os.path.basename(out))
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(''.join(f'{e[0]}({e[1]},{e[2]}): error {e[3]}: {e[4]}\n' for e in errs) + f'out {out}\n')
        if not errs:
            with open(out, 'wb') as f:
                f.write(h.digest())
        return (1 if errs else 0), sorted(errs)


class GateCacheTests(unittest.TestCase):
    ORDER = ['DOTween', 'DOTween.Modules']   # two real names of recomp/assemblies.json; Modules references DOTween

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        t = self.t.name
        self.src, self.tmp = os.path.join(t, 'src'), os.path.join(t, 'tmp')
        os.makedirs(self.tmp)
        for asm in self.ORDER:
            put(os.path.join(self.src, asm, 'A.cs'), f'class A_{asm.replace(".", "_")} {{}}')
            put(os.path.join(self.src, asm, 'B.cs'), 'class B {}')
        refs = os.path.join(t, 'refs')
        os.makedirs(refs)
        for asm in self.ORDER:   # Rewind's rebuilt DLLs: what a reference that did not compile falls back to
            put(os.path.join(refs, asm + '.dll'), 'rebuilt ' + asm)
        env = {'PORT_SRC': self.src, 'RECOMP_GUIDED_ORDER': ','.join(self.ORDER), 'RECOMP_CSC': 'csc.dll',
               'RECOMP_PLAYER': refs, 'RECOMP_FALLBACK': refs, 'RECOMP_EXTRA_REFS': '', 'RECOMP_CORE_REFS': '',
               'RECOMP_GEN_UNITY': '', 'RECOMP_GEN_ENTITIES': '', 'RECOMP_GATE_CACHE': '1', 'RECOMP_GATE_JOBS': '4'}
        self.patches = [mock.patch.dict(os.environ, env), mock.patch('tempfile.gettempdir', lambda: self.tmp)]
        for p in self.patches:
            p.start()
        sys.modules.pop('recomplib.ugate_shim', None)
        self.shim = importlib.import_module('recomplib.ugate_shim')
        self.csc = FakeCsc()
        self.patches.append(mock.patch.object(C, 'run_csc', self.csc))
        self.patches[-1].start()
        self.assertIn('DOTween', C.load_description()['by_name']['DOTween.Modules']['references'])

    def tearDown(self):
        for f in list(self.shim._ahead.values()):
            f.exception()
        if self.shim._pool:
            self.shim._pool.shutdown()
        for p in reversed(self.patches):
            p.stop()
        sys.modules.pop('recomplib.ugate_shim', None)   # the next importer gets the real order again
        import recomplib
        if hasattr(recomplib, 'ugate_shim'):
            del recomplib.ugate_shim
        self.t.cleanup()

    def run_pass(self, name):
        """a guided patch's loop: every assembly in order, an assembly without errors joins `ok`"""
        out = os.path.join(self.tmp, name)
        ok, res = set(), {}
        for asm in self.shim.ORDER:
            rc, errs, fallback = self.shim.compile_asm(asm, out, self.shim.dag_dir(), ok)
            if rc == 0 and not errs:
                ok.add(asm)
            res[asm] = (rc, errs, fallback)
        return out, res

    def test_a_pass_over_an_unchanged_tree_is_not_compiled_again(self):
        out1, r1 = self.run_pass('port001_gate')
        self.assertEqual(sorted(self.csc.calls), ['DOTween.Modules.dll', 'DOTween.dll'])
        dlls = {a: open(os.path.join(out1, a + '.dll'), 'rb').read() for a in self.ORDER}
        out2, r2 = self.run_pass('port002_gate')
        self.assertEqual(len(self.csc.calls), 2, 'the second pass came from the cache')
        self.assertEqual(r1, r2)
        for a in self.ORDER:   # the DLL and the log are where a compile would have left them
            self.assertEqual(open(os.path.join(out2, a + '.dll'), 'rb').read(), dlls[a])
            self.assertIn(out2, open(os.path.join(out2, a + '.log'), encoding='utf-8').read())
            self.assertTrue(os.path.isdir(os.path.join(out2, 'generated', a)))

    def test_an_edit_is_compiled_and_so_is_what_references_it(self):
        self.run_pass('port001_gate')
        put(os.path.join(self.src, 'DOTween', 'B.cs'), 'class B { int changed; }')
        self.run_pass('port002_gate')
        self.assertEqual(sorted(self.csc.calls[2:]), ['DOTween.Modules.dll', 'DOTween.dll'])
        put(os.path.join(self.src, 'DOTween.Modules', 'B.cs'), 'class B { int other; }')
        self.run_pass('port003_gate')
        self.assertEqual(self.csc.calls[4:], ['DOTween.Modules.dll'], 'DOTween itself was unchanged')

    def test_errors_are_the_same_from_the_cache_and_name_the_same_files(self):
        bad = os.path.join(self.src, 'DOTween', 'B.cs')
        put(bad, 'ERROR')
        _, r1 = self.run_pass('port001_gate')
        self.assertEqual(r1['DOTween'][0], 1)
        self.assertEqual(r1['DOTween'][1], [(bad, '1', '1', 'CS0001', 'made-up error')])
        self.assertEqual(r1['DOTween.Modules'][2], ['DOTween'], 'a failed reference comes from the fallback folder')
        out2, r2 = self.run_pass('port002_gate')
        self.assertEqual(r1, r2)
        self.assertEqual(len(self.csc.calls), 2)
        self.assertFalse(os.path.exists(os.path.join(out2, 'DOTween.dll')))

    def test_an_edit_between_two_compiles_of_a_pass_is_seen(self):
        """the compile-ahead has already compiled Modules when the patch edits it: the patch's own call compiles"""
        out = os.path.join(self.tmp, 'port001_gate')
        ok = set()
        self.shim.compile_asm('DOTween', out, self.shim.dag_dir(), ok)
        ok.add('DOTween')
        self.shim._ahead[(out, 'DOTween.Modules')].result()
        put(os.path.join(self.src, 'DOTween.Modules', 'B.cs'), 'ERROR')
        rc, errs, _ = self.shim.compile_asm('DOTween.Modules', out, self.shim.dag_dir(), ok)
        self.assertEqual((rc, len(errs)), (1, 1))
        self.assertEqual(self.csc.calls.count('DOTween.Modules.dll'), 2)

    def test_cache_off_compiles_every_time(self):
        self.shim._CACHE_ON = False
        self.run_pass('port001_gate')
        self.run_pass('port002_gate')
        self.assertEqual(len(self.csc.calls), 4)
        self.assertFalse(os.path.isdir(os.path.join(self.tmp, 'gc')))


class CompileTreeTests(unittest.TestCase):
    DESC = {'defines': [], 'options': [], 'assemblies': [
        {'name': 'A', 'references': []}, {'name': 'B', 'references': ['A']},
        {'name': 'C', 'references': ['A', 'B']}, {'name': 'D', 'references': []}]}

    def build(self, t, jobs, bad=None):
        tree, out, player = os.path.join(t, 'tree'), os.path.join(t, f'out{jobs}{bad}'), os.path.join(t, 'player')
        for d in (out, player):
            os.makedirs(d, exist_ok=True)
        for e in self.DESC['assemblies']:
            put(os.path.join(tree, e['name'], 'X.cs'), 'ERROR' if e['name'] == bad else f'class {e["name"]} {{}}')
        desc = dict(self.DESC, by_name={e['name']: e for e in self.DESC['assemblies']})
        logs = []
        with mock.patch.object(C, 'run_csc', FakeCsc()):
            compiled, results = C.compile_tree(tree, out, 'csc.dll', player, [], {}, logs.append, desc=desc,
                                               stop_on_error=False, jobs=jobs)
        dlls = {a: open(p, 'rb').read() for a, p in compiled.items()}
        rsps = {e['name']: open(os.path.join(out, e['name'] + '.rsp'), encoding='utf-8').read().replace(out, '<out>')
                for e in self.DESC['assemblies']}
        return dlls, rsps, results, logs

    def test_parallel_gives_what_one_after_another_gives(self):
        with tempfile.TemporaryDirectory() as t:
            one, many = self.build(t, 1), self.build(t, 8)
            self.assertEqual(one[0], many[0])
            self.assertEqual(one[1], many[1])
            self.assertEqual(sorted(one[0]), ['A', 'B', 'C', 'D'])
            self.assertIn('-r:"<out>' + os.sep + 'B.dll"', many[1]['C'])
            self.assertEqual([ln.split()[1] for ln in many[3]], ['A', 'B', 'C', 'D'], 'reported in the description order')

    def test_a_failed_assembly_is_not_referenced(self):
        with tempfile.TemporaryDirectory() as t:
            for jobs in (1, 8):
                dlls, rsps, results, _ = self.build(t, jobs, bad='B')
                # C references B, which failed and is in no folder: the fake still "compiles" C, without B
                self.assertEqual(sorted(dlls), ['A', 'C', 'D'])
                self.assertEqual(results['B']['errors'], 1)
                self.assertNotIn('B.dll', rsps['C'])
                self.assertEqual(results['C']['missing_refs'], ['B'])


class RecoverJobsTests(unittest.TestCase):
    def jobs(self, free_gb, asked=None, cpus=16):
        sys.modules.pop('convert', None)
        with mock.patch.object(sys, 'argv', ['convert.py']):
            conv = importlib.import_module('convert')
        c = types.SimpleNamespace(a=types.SimpleNamespace(recover_jobs=asked))
        with mock.patch('os.cpu_count', lambda: cpus):
            return conv.recover_jobs(c, 10, int(free_gb * 2**30))

    def test_by_memory_and_processors(self):
        self.assertEqual(self.jobs(84), 10)
        self.assertEqual(self.jobs(84, cpus=8), 6)
        self.assertEqual(self.jobs(16), 2)
        self.assertEqual(self.jobs(9), 1)
        self.assertEqual(self.jobs(3), 1)
        self.assertEqual(self.jobs(0), 1, 'memory unknown: one at a time, as before')
        self.assertEqual(self.jobs(84, asked=3), 3)
        self.assertEqual(self.jobs(84, asked=50), 10)


if __name__ == '__main__':
    unittest.main()
