"""Unit tests of recomp/export (export_public.py, scan_public.py) on synthetic fixtures only.

    python -m unittest recomp/tests/test_export_scan.py -v

This file is itself published and scanned, so every value a rule must catch is assembled at run time (no absolute
path, e-mail address, key-like literal or key assignment appears in the source text).
"""
import base64, contextlib, hashlib, io, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'export')))
import export_public  # noqa: E402
import scan_public  # noqa: E402

VAR = 'PORTTEST_' + 'FMOD_KEY'
SEP = chr(92)                                    # a backslash


def rd(path, mode='rb'):
    with open(path, mode) as f:
        return f.read()


def wr(path, data):
    with open(path, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode('utf-8'))


def random_text(seed, n):
    out = b''
    while len(out) < n:
        out += hashlib.sha512((seed + str(len(out))).encode()).digest()
    return out[:n]


GAME_CS = '\n'.join([
    'namespace Fixture.Game',
    '{',
    '    public class Widget : Base',
    '    {',
    '        private int counter;',
    '        public void Advance(int steps)',
    '        {',
    '            for (int i = 0; i < steps; i++)',
    '            {',
    '                counter += Compute(i, counter);',
    '                if (counter > Limit) counter = Wrap(counter);',
    '            }',
    '            NotifyListeners(counter, steps);',
    '            LogState("advance", counter);',
    '        }',
    '        private static int Wrap(int value) { return value % 977; }',
    '        private static int Compute(int a, int b) { return a * 31 + b; }',
    '    }',
    '}',
    ''])


class ScanCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='scan_')
        self.game = os.path.join(self.tmp, 'game')
        os.makedirs(self.game)
        wr(os.path.join(self.game, 'Widget.cs'), GAME_CS)
        self.tree = os.path.join(self.tmp, 'tree')
        os.makedirs(self.tree)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, rel, content):
        p = os.path.join(self.tree, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        wr(p, content)
        return p

    def scan(self, names=(), exceptions=(), max_bytes=1 << 20, game=True):
        ex = [{'glob': g, 'rule': r, 'sha': s, 'reason': 'test', 'used': 0} for g, r, s in exceptions]
        sc = scan_public.Scanner([self.game] if game else [], list(names), max_bytes, ex)
        for rel in scan_public.walk(self.tree):
            sc.scan_file(self.tree, rel)
        return sc.findings

    def rules(self, findings, path=None):
        return sorted({f['rule'] for f in findings if path is None or f['path'] == path})

    # --- clean -------------------------------------------------------------------------------------------------------
    def test_clean_tree_passes(self):
        self.put('README.md', '# Title\n\nPlain words, a relative path port/patches/001_x.py and https://example.com/x.\n')
        self.put('tool.py', 'import os\n\ndef main():\n    return os.environ.get("' + VAR + '")\n')
        self.assertEqual(self.scan(), [])

    def test_main_exit_codes(self):
        self.put('ok.txt', 'nothing to see\n')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan_public.main([self.tree, '--no-local-identity', '--game-src', self.game,
                                               '--exceptions', '']), 0)
            self.put('bad.dll', b'MZ\0\0')
            self.assertEqual(scan_public.main([self.tree, '--no-local-identity', '--game-src', self.game,
                                               '--exceptions', '']), 1)

    def test_missing_game_source_is_an_error_not_a_skip(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(scan_public.main([self.tree, '--no-local-identity', '--game-src',
                                               os.path.join(self.tmp, 'nope')]), 2)

    # --- recovered-source --------------------------------------------------------------------------------------------
    def test_recovered_whole_file(self):
        self.put('copy.cs', GAME_CS.replace('    ', '\t'))      # whitespace changes do not hide a copy
        self.assertIn('recovered-source', self.rules(self.scan()))

    def test_recovered_partial_copy(self):
        body = GAME_CS.split('\n')[2:18]
        self.put('patch.py', 'OLD = """\n' + '\n'.join(body) + '\n"""\nprint("ours")\n')
        self.assertIn('recovered-source', self.rules(self.scan()))

    def test_recovered_short_anchor_passes(self):
        self.put('patch.py', 'OLD = "' + GAME_CS.split('\n')[9].strip() + '"\n')
        self.assertEqual(self.rules(self.scan()), [])

    def test_patched_tree_counts_only_recovered_files(self):
        patched = os.path.join(self.tmp, 'patched')
        os.makedirs(os.path.join(patched, 'Compat'))
        repaired = GAME_CS.replace('counter += Compute(i, counter);', 'counter += Compute(i, counter) + Repair(i);')
        wr(os.path.join(patched, 'Widget.cs'), repaired)                # the repaired copy of a recovered file
        ours = '\n'.join(f'    public static int PortHelper{i}(int value) {{ return value * {i + 3} - {i}; }}'
                         for i in range(12)) + '\n'
        wr(os.path.join(patched, 'Compat', 'PortHelpers.cs'), ours)     # a file a repair ADDS: not recovered source
        self.put('repair.py', 'NEW = """\n' + repaired + '"""\n')
        self.put('ours.cs.txt', ours)
        sc = scan_public.Scanner([self.game], [], 1 << 20, [], [patched])
        for rel in scan_public.walk(self.tree):
            sc.scan_file(self.tree, rel)
        self.assertIn('recovered-source', self.rules(sc.findings, 'repair.py'))
        self.assertEqual(self.rules(sc.findings, 'ours.cs.txt'), [])

    def test_recovered_exception_is_pinned_to_content(self):
        p = self.put('third_party.cs.txt', GAME_CS)
        sha = hashlib.sha256(rd(p)).hexdigest()
        self.assertEqual(self.scan(exceptions=[('third_party.cs.txt', 'recovered-source', sha)]), [])
        self.assertIn('recovered-source', self.rules(self.scan(exceptions=[('third_party.cs.txt', 'recovered-source', '0' * 64)])))

    # --- binary / vendor / oversized / log ---------------------------------------------------------------------------
    def test_binary(self):
        self.put('blob.dat', b'\x00\x01\x02binary')
        self.put('latin.txt', 'caf\xe9'.encode('latin-1'))
        f = self.scan()
        self.assertEqual(self.rules(f, 'blob.dat'), ['binary'])
        self.assertEqual(self.rules(f, 'latin.txt'), ['binary'])

    def test_vendor_files(self):
        for rel in ('Plugins/fmodstudio.txt', 'x/haptics_sdk.cfg', 'a.dll', 'b.so', 'c.bank', 'd.unity3d', 'e.hdog',
                    'f.apk', 'UnityPlayer.txt', 'atmoky_notes.md'):
            self.put(rel, 'text\n')
        f = self.scan()
        self.assertEqual(len({x['path'] for x in f if x['rule'] == 'vendor-file'}), 10)

    def test_oversized(self):
        self.put('big.txt', 'x\n' * 600)
        self.assertEqual(self.rules(self.scan(max_bytes=1000)), ['oversized'])

    def test_logs(self):
        self.put('build_101.log', 'ok\n')
        self.put('notes.txt', ''.join(f'2026-12-0{1 + i % 9} 10:{i % 60:02d}:00 step {i}\n' for i in range(40)))
        f = self.scan()
        self.assertEqual(self.rules(f, 'build_101.log'), ['log'])
        self.assertEqual(self.rules(f, 'notes.txt'), ['log'])

    # --- secret ------------------------------------------------------------------------------------------------------
    def test_high_entropy_base64_and_hex(self):
        b64 = base64.b64encode(random_text('a', 48)).decode()
        hx = random_text('b', 32).hex()
        self.put('k1.txt', 'value = "' + b64 + '"\n')
        self.put('k2.txt', 'id ' + hx + '\n')
        self.put('lowentropy.txt', 'A' * 80 + '\n' + 'ab' * 40 + '\n')
        f = self.scan()
        self.assertEqual(self.rules(f, 'k1.txt'), ['secret'])
        self.assertEqual(self.rules(f, 'k2.txt'), ['secret'])
        self.assertEqual(self.rules(f, 'lowentropy.txt'), [])

    def test_private_key_block(self):
        self.put('key.pem', '-----BEGIN ' + 'RSA PRIVATE KEY-----\nabc\n')
        self.assertEqual(self.rules(self.scan()), ['secret'])

    def test_fmod_key_assigned_a_literal(self):
        lit = 'q7Zx' + 'Lm2P'
        forms = [
            f'{VAR}={lit}',                                    # shell / .env
            f'set {VAR}={lit}',                                # cmd
            f'$env:{VAR} = "{lit}"',                           # PowerShell
            f"os.environ['{VAR}'] = '{lit}'",                  # Python
            f"env['{VAR}'] = \"{lit}\"",                       # a copied environment
            f'Environment.SetEnvironmentVariable("{VAR}", "{lit}");',   # C#
            f'"{VAR}": "{lit}"',                               # JSON
            f'setx {VAR} "{lit}"',
        ]
        for i, line in enumerate(forms):
            self.put(f'f{i}.txt', line + '\n')
        f = self.scan()
        for i, line in enumerate(forms):
            self.assertIn('secret', self.rules(f, f'f{i}.txt'), line)

    def test_fmod_key_reads_and_placeholders_pass(self):
        lines = [
            f"key = os.environ.get('{VAR}')",
            f"env['{VAR}'] = key",
            f'{VAR}=$(python fmod_key.py)',
            f'{VAR}="<the key>"',
            f'The key is passed in {VAR} and never written.',
            f'string v = Environment.GetEnvironmentVariable("{VAR}");',
        ]
        self.put('reads.txt', '\n'.join(lines) + '\n')
        self.assertEqual(self.scan(), [])

    def test_fmod_key_cannot_be_excepted(self):
        p = self.put('f.txt', f'{VAR}=abcd1234\n')
        sha = hashlib.sha256(rd(p)).hexdigest()
        self.assertIn('secret', self.rules(self.scan(exceptions=[('f.txt', 'secret', sha), ('*', 'secret', '*')])))

    # --- personal / abs-path -----------------------------------------------------------------------------------------
    def test_personal_names_emails_serials_saves(self):
        self.put('a.md', 'built by Exampleuser on WORKSTATION-7\n')
        self.put('b.md', 'mail ' + 'someone' + '@' + 'mail.test' + ' or ' + 'demo' + '@' + 'example.com\n')
        self.put('c.txt', 'List of devices attached\n' + '1WMHH' + '81234567' + '\tdevice\n')
        self.put('d.md', 'saves are in %USERPROFILE%' + SEP + 'AppData' + SEP + 'LocalLow' + SEP + 'Game\n')  # docs: fine
        self.put('slot1.sav', 'x\n')
        self.put('backup/Inventory.json', '{}\n')
        self.put('backup/Anything.json.gz', '{}\n')
        self.put('recomp_settings.json', '{}\n')
        f = self.scan(names=['exampleuser', 'workstation-7'])
        self.assertEqual(len([x for x in f if x['path'] == 'a.md' and x['rule'] == 'personal']), 2)
        self.assertEqual(len([x for x in f if x['path'] == 'b.md' and x['rule'] == 'personal']), 1)   # example.com passes
        for p in ('c.txt', 'slot1.sav', 'backup/Inventory.json', 'backup/Anything.json.gz', 'recomp_settings.json'):
            self.assertEqual(self.rules(f, p), ['personal'], p)
        self.assertEqual(self.rules(f, 'd.md'), [])

    def test_personal_values_are_masked(self):
        self.put('a.md', 'by exampleuser\n')
        f = self.scan(names=['exampleuser'])
        self.assertNotIn('exampleuser', f[0]['detail'])

    def test_absolute_paths(self):
        paths = ['C:' + SEP + 'Users' + SEP + 'someone' + SEP + 'repo',
                 'D:' + '/games/thing',
                 SEP * 2 + 'server' + SEP + 'share',
                 '/' + 'home/someone/repo',
                 '/' + 'mnt/c/work']
        for i, p in enumerate(paths):
            self.put(f'p{i}.txt', 'see ' + p + '\n')
        self.put('ok.txt', 'https://example.com/a/b and port/patches/x.py and ratio 3:4\n')
        f = self.scan()
        for i in range(len(paths)):
            self.assertEqual(self.rules(f, f'p{i}.txt'), ['abs-path'], paths[i])
        self.assertEqual(self.rules(f, 'ok.txt'), [])


class ExportCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='export_')
        self.repo = os.path.join(self.tmp, 'repo')
        os.makedirs(self.repo)
        self.files = {
            '.gitignore': '*.log\nsecret/\n',
            'src/a.py': 'print(1)\n',
            'src/b.py': 'print(2)\n',
            'src/sub/c.py': 'print(3)\n',
            'src/report.txt': 'generated\n',
            'docs/README.md': '# readme\n',
            'docs/LICENSE_x.txt': 'license\n',
            'run.log': 'ignored by git\n',
            'secret/game.bin': 'ignored by git\n',
            'other/untouched.py': 'not listed\n',
        }
        for rel, text in self.files.items():
            p = os.path.join(self.repo, *rel.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            wr(p, text)
        subprocess.run(['git', 'init', '-q'], cwd=self.repo, check=True)
        self.out = os.path.join(self.tmp, 'out')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def export(self, allow, *extra):
        al = os.path.join(self.tmp, 'allow.txt')
        wr(al, allow)
        with contextlib.redirect_stdout(io.StringIO()):
            return export_public.main(['--root', self.repo, '--allowlist', al, '--out', self.out, *extra])

    def tree(self):
        return sorted(scan_public.walk(self.out))

    def test_allowlist_layout_and_manifest(self):
        self.export('!src/report.txt\nsrc/**/*.py => code/\ndocs/README.md => README.md\n'
                    'docs/*.txt\nalso docs/LICENSE_x.txt => LICENSES/x.txt\n')
        self.assertEqual(self.tree(), ['LICENSES/x.txt', 'MANIFEST.tsv', 'README.md', 'code/a.py', 'code/b.py',
                                       'code/sub/c.py', 'docs/LICENSE_x.txt'])
        rows = [l.split('\t') for l in rd(os.path.join(self.out, 'MANIFEST.tsv'), 'r').split('\n')[1:] if l]
        self.assertEqual(len(rows), 6)
        for path, size, sha, src in rows:
            data = rd(os.path.join(self.out, *path.split('/')))
            self.assertEqual(int(size), len(data))
            self.assertEqual(sha, hashlib.sha256(data).hexdigest())
            self.assertEqual(data, rd(os.path.join(self.repo, *src.split('/'))))   # byte for byte

    def test_ignored_files_are_never_candidates(self):
        self.export('**\n')
        t = self.tree()
        self.assertNotIn('run.log', t)
        self.assertNotIn('secret/game.bin', t)
        self.assertIn('other/untouched.py', t)

    def test_unlisted_files_are_not_copied(self):
        self.export('src/a.py\n')
        self.assertEqual(self.tree(), ['MANIFEST.tsv', 'src/a.py'])

    def test_rule_matching_nothing_is_an_error(self):
        with self.assertRaises(export_public.AllowListError):
            self.export('src/a.py\nsrc/missing/*.py\n')

    def test_two_sources_one_destination_is_an_error(self):
        with self.assertRaises(export_public.AllowListError):
            self.export('src/a.py => x.py\nsrc/b.py => x.py\n')

    def test_absolute_or_parent_globs_are_rejected(self):
        for bad in ('/etc/passwd\n', '../outside.py\n', 'src/a.py => ../x.py\n', 'C:' + '/x.py\n'):
            with self.assertRaises(export_public.AllowListError):
                self.export(bad)

    def test_out_must_be_empty_and_clean_needs_a_manifest(self):
        os.makedirs(self.out)
        wr(os.path.join(self.out, 'keep.txt'), 'user data')
        with self.assertRaises(SystemExit):
            self.export('src/a.py\n')
        with self.assertRaises(SystemExit):
            self.export('src/a.py\n', '--clean')
        self.assertTrue(os.path.exists(os.path.join(self.out, 'keep.txt')))   # untouched
        os.remove(os.path.join(self.out, 'keep.txt'))
        self.export('src/a.py\n')
        self.export('src/b.py\n', '--clean')                                   # a previous export may be replaced
        self.assertEqual(self.tree(), ['MANIFEST.tsv', 'src/b.py'])

    def test_out_inside_the_repository_is_refused(self):
        al = os.path.join(self.tmp, 'allow.txt')
        wr(al, 'src/a.py\n')
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            export_public.main(['--root', self.repo, '--allowlist', al, '--out', os.path.join(self.repo, 'pub')])

    def test_first_matching_rule_wins(self):
        self.export('!src/b.py\nsrc/*.py\nsrc/**\n')
        self.assertEqual(self.tree(), ['MANIFEST.tsv', 'src/a.py', 'src/report.txt', 'src/sub/c.py'])

    def test_shadowed_exclusion_is_an_error(self):
        with self.assertRaises(export_public.AllowListError):   # an exclusion after the include that took the file
            self.export('src/*.py\n!src/a.py\n')


if __name__ == '__main__':
    unittest.main()
