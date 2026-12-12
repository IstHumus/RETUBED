"""Struct results built and then dropped: `T v = new T(...); return default;` -> `return v;` (see REPAIRS.md #080).

IL2CPP returns larger structs through a hidden result pointer (sret); Rewind recovered the construction into a local
but not the store through that pointer, and closed the method with `return default;`. Every such method returned an
all-zero value:
  * the Entities source generator's IFE ResolvedChunk.Get(index) (ProjectileInit, BallisticFreeze, InfoTrailRender,
    VfxTrailRender, LinkEntities, SelectUpdates, UpdateThinking): every SystemAPI.Query element came back with null
    component pointers and Entity.Null. In Burst, ProjectileInitSystem's guaranteed null dereference was compiled to
    an infinite loop (`jmp $`): the game froze on the first shot fired;
  * Pose-returning helpers of Chamber, CyclicBolt, Magazine, StripperClip; ExternalReference.
Only where the local's type is the enclosing method's return type and the local is the statement just before.
RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

# `T v = <expr>;` directly followed by `return default;` (T a generic, dotted or tuple type)
PAT = re.compile(r'^(?P<ind>\t+)(?P<type>\([^;\n=]*\)|[A-Za-z_][\w.]*(?:<[^;\n=]*>)?) (?P<var>\w+) = (?P<expr>[^;\n]*);\n(?P=ind)return default;', re.M)
HDR = re.compile(r'^\t+(?:(?:public|private|protected|internal|static|readonly|unsafe|override|virtual|new|extern|implicit|explicit)\s+)*'
                 r'(?:operator\s+(?P<opret>[\w.]+(?:<[^()]*>)?)|(?P<ret>\([^()\n]*\)|[\w.<>,\[\] ]+?)\s+(?:\w+|operator\s*\S+)(?:<[^>()]*>)?)\([^)]*\)\s*$', re.M)
# `v = <expr>;` directly followed by `return default;`, v declared earlier in the method with the return type
PAT2 = re.compile(r'^(?P<ind>\t+)(?P<var>\w+) = (?P<expr>[^;\n]*);\n(?P=ind)return default;', re.M)


PROP = re.compile(r'^\t+(?:(?:public|private|protected|internal|static|readonly|unsafe|override|virtual|new)\s+)*'
                  r'(?P<ret>[\w.<>,\[\] ]+?)\s+\w+\s*\n\t+\{\n\t+get\s*\n', re.M)
LAMBDA = re.compile(r'=>\s*\n\t+\{\n', re.M)


def ret_type(s, pos):
    """The return type of the method, property getter or lambda whose body contains pos (the nearest header above
    it); a lambda's is not written - '*' (the compile gate checks it)."""
    best = None
    for rx, kind in ((HDR, 'm'), (PROP, 'p'), (LAMBDA, 'l')):
        for m in rx.finditer(s, 0, pos):
            if best is None or m.start() > best[0].start():
                best = (m, kind)
    if best is None:
        return None
    if best[1] == 'l':
        return '*'
    m = best[0]
    return (m.groupdict().get('opret') or m.group('ret')).strip()


n = files = 0
skipped = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'return default;' not in s:
        continue
    out = []; last = 0; k = 0
    for m in PAT.finditer(s):
        rt = ret_type(s, m.start())
        if rt is None or (rt != '*' and rt.replace(' ', '') != m['type'].replace(' ', '')):
            skipped.append(f'{os.path.relpath(f, SRC)}: {m["type"][:40]} vs {rt}')
            continue
        out.append(s[last:m.start()])
        out.append(f'{m["ind"]}{m["type"]} {m["var"]} = {m["expr"]};\n{m["ind"]}return {m["var"]}; // REPAIRED (port/REPAIRS.md #080): the struct result (was return default)')
        last = m.end(); k += 1
    if k:
        out.append(s[last:])
        s = ''.join(out)
    out = []; last = 0; k2 = 0
    for m in PAT2.finditer(s):
        rt = ret_type(s, m.start())
        hdr_start = max(s.rfind('\n\t\t{\n', 0, m.start()), 0)
        decl = re.search(r'(?P<type>\([^;\n=]*\)|[A-Za-z_][\w.]*(?:<[^;\n=]*>)?) ' + m['var'] + r' = ', s[hdr_start:m.start()])
        if rt is None or rt == '*' or decl is None or decl['type'].replace(' ', '') != rt.replace(' ', ''):
            continue
        out.append(s[last:m.start()])
        out.append(f'{m["ind"]}{m["var"]} = {m["expr"]};\n{m["ind"]}return {m["var"]}; // REPAIRED (port/REPAIRS.md #080): the struct result (was return default)')
        last = m.end(); k2 += 1
    if k2:
        out.append(s[last:])
        s = ''.join(out)
        k += k2
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(s)
        n += k; files += 1
print(f'080: struct results returned {n} in {files} files' + (f'; skipped {len(skipped)}: ' + '; '.join(skipped) if skipped else ''))
