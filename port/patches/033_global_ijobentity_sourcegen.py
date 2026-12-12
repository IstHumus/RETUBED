"""Global (see port/REPAIRS.md #033): IJobEntity jobs - hand the source generator's members back to Unity.

Like #021 for systems: the recovered IJobEntity structs contain the Entities IJobEntity generator's output
(nested InternalCompilerQueryAndHandleData / InternalCompiler, the IJobChunk chunk loop, the Run/Schedule*
placeholders, [CompilerGenerated], IJobChunk in the base list). Unity's generator re-creates all of it from the
user's Execute(...) (EA0007 "Missing partial on IJobEntity" in the real compile). Kept: fields and the user Execute.
The systems' expanded scheduling code keeps referring to <Job>.InternalCompilerQueryAndHandleData, which the
generator emits again with the same members.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

DECL = re.compile(r'^(?P<attrs>(?:[ \t]*\[[^\n]*\]\n)*)(?P<ind>[ \t]*)(?P<mods>(?:(?:public|internal|private|protected|unsafe)\s+)*)struct\s+(?P<name>\w+)\s*:\s*(?P<bases>[^\n{]*\bIJobEntity\b[^\n{]*)\n', re.M)
GEN_TYPES = ('InternalCompilerQueryAndHandleData', 'InternalCompiler')
GEN_METHOD = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\n(?P=ind))*(?:public |private |internal )?(?:unsafe )?(?:void|JobHandle) '
                        r'(?:IJobChunk\.Execute|Execute(?=\(in ArchetypeChunk)|__ThrowCodeGenException|Run|RunByRef|Schedule|ScheduleByRef|ScheduleParallel|ScheduleParallelByRef)\([^\n]*\)\n(?P=ind)\{', re.M)

def remove_block(body, m):
    end = _block_end(body, m.end() - 1)
    while end < len(body) and body[end] in ' \t': end += 1
    if body.startswith('\n', end): end += 1
    if body.startswith('\n', end): end += 1
    start = m.start()
    return body[:start] + body[end:]

stats = dict(jobs=0, types=0, methods=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'IJobEntity' not in s: continue
    orig = s
    for m in reversed(list(DECL.finditer(s))):
        o = s.index('{', m.end() - 1); z = _block_end(s, o)
        body = s[o:z]
        inner = m['ind'] + '\t'
        for t in GEN_TYPES:
            while True:
                tm = re.search(r'^(?:' + re.escape(inner) + r'\[[^\n]*\]\n)*' + re.escape(inner) + r'(?:public |private |internal )?struct ' + t + r'\b[^\n]*\n' + re.escape(inner) + r'\{', body, re.M)
                if not tm: break
                body = remove_block(body, tm); stats['types'] += 1
        while True:
            gm = GEN_METHOD.search(body)
            if not gm: break
            body = remove_block(body, gm); stats['methods'] += 1
        # generator-owned fields (with their attribute lines and the blank line after)
        body, k = re.subn(r'(?m)^(?:' + re.escape(inner) + r'\[[^\n]*\]\n)*' + re.escape(inner) +
                          r'(?:public |private |internal )?[\w.<>]+ (?:__TypeHandle|__ChunkBaseEntityIndices);\n\n?', '', body)
        stats['fields'] = stats.get('fields', 0) + k
        # the systems' scheduling code is the generator's ScheduleParallel helper inlined by IL2CPP: it sets the job's
        # (generator-private) fields from outside the job -> setters in our half of the partial job
        setters = (f'\n{inner}// Port-added (port/REPAIRS.md #033): the inlined generator scheduling code sets these.\n'
                   f'{inner}internal void __PortSetTypeHandle(InternalCompilerQueryAndHandleData.TypeHandle value)\n{inner}{{\n{inner}\t__TypeHandle = value;\n{inner}}}\n')
        if '__ChunkBaseEntityIndices' in s[m.start():z]:
            setters += (f'\n{inner}internal void __PortSetChunkBaseEntityIndices(Unity.Collections.NativeArray<int> value)\n{inner}{{\n{inner}\t__ChunkBaseEntityIndices = value;\n{inner}}}\n')
        body = body[:1] + setters + body[1:]
        attrs = re.sub(r'^[ \t]*\[CompilerGenerated\]\n', '', m['attrs'], flags=re.M)
        bases = ', '.join(b.strip() for b in m['bases'].split(',') if b.strip() != 'IJobChunk')
        mods = m['mods'] + ('partial ' if 'partial' not in m['mods'] else '')
        s = s[:m.start()] + f"{attrs}{m['ind']}{mods}struct {m['name']} : {bases}\n{m['ind']}" + body + s[z:]
        stats['jobs'] += 1
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('033:', stats)

# compiler-guided: `job.__TypeHandle = X;` / `job.__ChunkBaseEntityIndices = X;` outside the job -> setter calls
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
if os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
    import tempfile, shutil
    sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
    import ugate
    out = os.path.join(tempfile.gettempdir(), 'port033_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dag = ugate.dag_dir(); ok = set(); sites = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for fn, ln, col, code, msg in errs:
            if code == 'CS0122' and re.search(r"\.(__TypeHandle|__ChunkBaseEntityIndices)' is inaccessible", msg):
                sites.setdefault(fn, set()).add(int(ln))
    n = 0
    for fn, lines in sites.items():
        L = open(fn, encoding='utf-8').read().split('\n')
        for ln in lines:
            new, k = re.subn(r'\b([\w.@]+)\.__(TypeHandle|ChunkBaseEntityIndices) = (.+);', r'\1.__PortSet\2(\3);', L[ln - 1])
            if k: L[ln - 1] = new; n += k
        open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
    print(f'033: generator-private job field stores -> setters {n}')
