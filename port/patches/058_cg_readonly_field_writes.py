"""Compiler-guided (see port/REPAIRS.md #058): writes into `readonly` studio fields outside their constructor.

IL2CPP inlines constructors and struct copies, so the recovered code assigns readonly fields of studio types from
other methods (CS0191). #035 turned the field-by-field writes into constructor calls where a matching constructor
exists; for the rest the field's `readonly` modifier is removed (and `readonly` from its struct if that is a
`readonly struct`, CS8340). `readonly` is a compile-time rule only: the shipped code wrote these fields exactly so.
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
TYPE = re.compile(r'(?m)^(?P<p>[ \t]*(?:\[[^\n]*\]\s*)*(?:(?:public|private|internal|protected|unsafe|partial)\s+)*)(?P<ro>readonly )?(?P<k>(?:partial )?(?:struct|class|record struct) )\w+')


def deread(s, name):
    n = 0
    while True:
        m = re.search(r'(?m)^(?P<p>[ \t]*(?:\[[^\n]*\]\s*)*(?:(?:public|private|internal|protected)\s+)*)readonly\s+(?P<t>[\w.<>\[\],? ]+?\s+' + re.escape(name) + r'\s*[;=])', s)
        if not m: return s, n
        pos = m.start()
        s = s[:m.start()] + m['p'] + m['t'] + s[m.end():]; n += 1
        # the innermost type around the field: drop `readonly` from a readonly struct
        best = None
        for t in TYPE.finditer(s, 0, pos):
            try: end = _block_end(s, s.index('{', t.end()))
            except ValueError: continue
            if t.start() < pos < end: best = t
        if best and best['ro']:
            s = s[:best.start('ro')] + s[best.end('ro'):]


def main():
    if not os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        print('058: SKIPPED - needs unity/PortT3'); return
    import ugate
    total = 0
    for rnd in range(3):
        out = os.path.join(tempfile.gettempdir(), 'port058_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
        dag = ugate.dag_dir(); ok = set(); names = set()
        for asm in ugate.ORDER:
            rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
            if rc == 0 and not errs: ok.add(asm)
            for fn, ln, col, code, msg in errs:
                if code not in ('CS0191', 'CS1648', 'CS1604') or not os.path.exists(fn): continue
                line = open(fn, encoding='utf-8').read().split('\n')[int(ln) - 1]
                m = re.compile(r'(?:[\w@]+\.)*(?P<f>[\w@]+)').match(line, int(col) - 1)
                if m: names.add(m['f'])
        if not names: break
        n = 0
        for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
            s = open(f, encoding='utf-8').read(); orig = s
            for name in names:
                s, k = deread(s, name); n += k
            if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
        total += n
        if n == 0: break
    print(f'058: readonly modifiers removed {total}')


if __name__ == '__main__':
    main()
