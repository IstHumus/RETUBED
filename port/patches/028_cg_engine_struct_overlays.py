"""Compiler-guided (see port/REPAIRS.md #028): private fields of Unity ENGINE structs -> layout overlays.

IL2CPP inlined engine code into the game (NativeArray indexers / enumerators / field-wise copies, RaycastHit, Ray,
CombineInstance, EntityId, JobHandle and SphericalHarmonicsL2 accessors), so the recovered code touches private
fields of those structs (CS0122). The engine is not ours to open up, so each access `X.m_F` is rewritten to go through
a mirror struct with the same layout (028_portraw_template.cs.txt, one copy per assembly as PortRaw_<asm>):
    X.m_F  ->  PortRaw_<asm>.Of(ref X).m_F      X a variable/field (reads and writes)
    X.m_F  ->  PortRaw_<asm>.Get(X).m_F         X a value (call/cast result; reads only)
Exact behavior, no pattern guessing. Folding the field-wise copies back into `a = b` is optional clean-up.

COMPILER-GUIDED: the sites come from the Unity gate (_analysis/compile_gate/ugate.py, needs unity/PortT3). The
patch compiles, rewrites the reported sites (non-overlapping, right to left), and repeats until nothing changes:
nested accesses (enumerator.m_Array.m_Buffer) surface one level per round. Without the T3 project it is skipped.
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
import ugate

HERE = os.path.dirname(os.path.abspath(__file__))
TYPES = {'NativeArray', 'NativeArray.Enumerator', 'NativeSlice', 'NativeSlice.Enumerator', 'RaycastHit', 'Ray',
         'CombineInstance', 'EntityId', 'JobHandle', 'SphericalHarmonicsL2',
         # BCL collections: private members are missing from reference assemblies, so these come as CS1061
         'List', 'List.Enumerator', 'HashSet.Enumerator', 'Dictionary.Enumerator', 'Dictionary.KeyCollection.Enumerator',
         # #049: more engine/BCL structs (field lists read from the engine assemblies), and package structs (Footlong)
         'RenderTargetIdentifier', 'RenderTextureDescriptor', 'Color32', 'ParticleSystem.MinMaxCurve', 'KeyValuePair',
         'Nullable', 'InternedString', 'TMP_LinkInfo'}
CLASS_TYPES = {'List'}          # reference types: the mirror is reached through the same reference, no `ref`
MSG = re.compile(r"'(?P<sym>[^']+)' is inaccessible due to its protection level")
MSG1061 = re.compile(r"'(?P<type>[^']+)' does not contain a definition for '(?P<member>\w+)'")
TAG = 'REPAIRED (port/REPAIRS.md #028)'


def class_name(asm):
    return 'PortRaw_' + re.sub(r'\W', '_', asm)


def cls_for(asm):
    return 'global::Footlong.PortCompat.' + class_name(asm)


def strip_generics(sym):
    while True:
        t = re.sub(r'<[^<>]*>', '', sym)
        if t == sym: return t
        sym = t


def receiver_start(line, dot):
    """Index where the receiver expression ending just before line[dot] (a '.') starts (incl. a `global::` prefix)."""
    s = _receiver_start(line, dot)
    return s - 8 if s >= 8 and line[s - 8:s] == 'global::' else s


def _receiver_start(line, dot):
    i = dot - 1
    while i >= 0:
        c = line[i]
        if c.isalnum() or c in '_@':
            while i >= 0 and (line[i].isalnum() or line[i] in '_@'): i -= 1
            if i >= 0 and line[i] == '.': i -= 1; continue
            return i + 1
        if c in ')]':
            close, open_ = c, '(' if c == ')' else '['
            depth = 0
            while i >= 0:
                if line[i] == close: depth += 1
                elif line[i] == open_:
                    depth -= 1
                    if depth == 0: break
                i -= 1
            # i at the opener; a call/indexer continues with its callee, a generic call with <...>
            j = i - 1
            if j >= 0 and line[j] == '>':
                d = 0
                while j >= 0:
                    if line[j] == '>': d += 1
                    elif line[j] == '<':
                        d -= 1
                        if d == 0: break
                    j -= 1
                j -= 1
            if j >= 0 and (line[j].isalnum() or line[j] in '_@]'):
                i = j; continue
            return i
        return i + 1
    return 0


def is_write(line, end):
    rest = line[end:]
    return bool(re.match(r'\s*(=(?!=)|\+=|-=|\*=|/=|\|=|&=|\^=|<<=|>>=|\+\+|--)', rest))


# `ref` on something read-only (readonly field, `in` parameter, foreach variable, ...): reads go through Get(x) instead
READONLY_REF = {'CS8330', 'CS8329', 'CS0192', 'CS0199', 'CS1605', 'CS8331', 'CS1657', 'CS0206', 'CS1510'}
OFREF = re.compile(r'(global::Footlong\.PortCompat\.PortRaw_\w+)\.Of\(ref ')


def fix_readonly(ro):
    n = 0
    for f, items in ro.items():
        if not os.path.isabs(f) or not os.path.exists(f): continue
        L = open(f, encoding='utf-8').read().split('\n'); touched = False
        for ln, col in sorted(set(items), reverse=True):
            line = L[ln - 1]
            for m in reversed(list(OFREF.finditer(line))):
                a = m.end(); depth = 1; i = a                      # find the closing paren of Of(ref ...)
                while i < len(line) and depth:
                    depth += line[i] == '('; depth -= line[i] == ')'; i += 1
                if not (m.start() <= col - 1 <= i): continue
                arg = line[a:i - 1]
                mm = re.match(r'\.(\w+)', line[i:])
                if not mm or is_write(line, i + mm.end()): break    # a write through a read-only value: leave it
                line = line[:m.start()] + f'{m.group(1)}.Get({arg})' + line[i:]
                n += 1; touched = True
                break
            L[ln - 1] = line
        if touched: open(f, 'w', encoding='utf-8', newline='').write('\n'.join(L))
    return n


def sites_by_file():
    out = os.path.join(tempfile.gettempdir(), 'port028_gate')
    if os.path.isdir(out): shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    dag = ugate.dag_dir()
    ok, res, ro = set(), {}, {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for f, ln, col, code, msg in errs:
            if code in READONLY_REF:
                ro.setdefault(f, []).append((int(ln), int(col))); continue
            if code == 'CS1061':
                m = MSG1061.search(msg)
                if not m: continue
                tname, member = strip_generics(m['type']), m['member']
                if tname.endswith('?'): tname = 'Nullable'     # int?.hasValue: Nullable<T>'s private field
            elif code == 'CS0122':
                m = MSG.search(msg)
                if not m: continue
                sym = strip_generics(m['sym'])
                if '.' not in sym: continue
                tname, member = sym.rsplit('.', 1)
                if tname.endswith('?'): tname = 'Nullable'     # `Currencies?.value`: Nullable<T>'s private field
            else: continue
            if tname not in TYPES: continue
            res.setdefault(f, []).append((int(ln), int(col), member, asm, tname in CLASS_TYPES))
    return res, ro


def apply_round():
    changed = 0
    res, ro = sites_by_file()
    changed += fix_readonly(ro)
    for f, sites in res.items():
        if not os.path.isabs(f) or not os.path.exists(f): continue
        L = open(f, encoding='utf-8').read().split('\n')
        by_line = {}
        for ln, col, member, asm, is_cls in sites: by_line.setdefault(ln, []).append((col, member, asm, is_cls))
        for ln, items in by_line.items():
            line = L[ln - 1]; taken = []
            for col, member, asm, is_cls in sorted(set(items), reverse=True):
                mi = col - 1
                if line[mi:mi + len(member)] != member or mi < 1 or line[mi - 1] != '.': continue
                start = receiver_start(line, mi - 1)
                end = mi + len(member)
                if any(not (end <= a or start >= b) for a, b in taken): continue
                recv = line[start:mi - 1]
                if not recv.strip(): continue   # nested receivers (Of(ref e).m_Array) are legitimate
                c = cls_for(asm)
                if is_cls:   # reference type: same object, mirror class; reads and writes
                    new = f'{c}.Of({recv}).{member}'
                else:
                    byval = recv.rstrip().endswith(')')
                    if byval and is_write(line, end): continue
                    new = (f'{c}.Get({recv}).{member}' if byval else f'{c}.Of(ref {recv}).{member}')
                line = line[:start] + new + line[end:]
                taken = [(a + (len(new) - (end - start)) if a >= end else a, b + (len(new) - (end - start)) if b >= end else b) for a, b in taken]
                taken.append((start, start + len(new)))
                changed += 1
            L[ln - 1] = line
        open(f, 'w', encoding='utf-8', newline='').write('\n'.join(L))
    return changed


def main():
    if not os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        print('028: SKIPPED - needs the Unity T3 project (unity/PortT3) for compiler-guided rewriting'); return
    tpl = open(os.path.join(HERE, '028_portraw_template.cs.txt'), encoding='utf-8').read()
    for asm in ugate.ORDER:
        d = os.path.join(SRC, asm)
        if os.path.isdir(d) and asm != 'Assembly-CSharp':   # no engine-struct accesses there, and no /unsafe
            os.makedirs(os.path.join(d, 'Footlong', 'PortCompat'), exist_ok=True)
            open(os.path.join(d, 'Footlong', 'PortCompat', 'PortRaw.cs'), 'w', encoding='utf-8').write(tpl.replace('__CLASS__', class_name(asm)))
            if asm == 'Footlong':   # package structs (Input System, TextMeshPro): only Footlong references them
                extra = open(os.path.join(HERE, '028_portraw_footlong.cs.txt'), encoding='utf-8').read()
                open(os.path.join(d, 'Footlong', 'PortCompat', 'PortRawFootlong.cs'), 'w', encoding='utf-8').write(extra.replace('__CLASS__', class_name(asm)))
    # List<T>.AddWithResize (private) is Add's slow path: the inlined Add already bumped _version, so calling Add
    # here bumps it once more - unobservable (only enumerator invalidation compares versions)
    n_awr = 0
    for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
        s = open(f, encoding='utf-8').read()
        if '.AddWithResize(' in s:
            n_awr += s.count('.AddWithResize(')
            open(f, 'w', encoding='utf-8', newline='').write(s.replace('.AddWithResize(', '.Add('))
    print(f'028: List.AddWithResize -> Add: {n_awr}')
    total = 0
    for rnd in range(1, 8):
        n = apply_round(); total += n
        print(f'028: round {rnd}: {n} accesses rewritten')
        if n == 0: break
    print(f'028: engine-struct private field accesses rewritten {total}')


if __name__ == '__main__':
    main()
