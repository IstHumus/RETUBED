"""`((OwnClass)(object)x).Member` -> `this.Member` (see port/REPAIRS.md #100). A RUNTIME fix. Runs AFTER the hand edits.

The same lost receiver as #075, spelled differently: Rewind printed the register's last typed value cast through
object to the method's declaring type - `((SimpleItemSpawner)(object)doNotAutoStore2).InitializeSpawnedItem(...)`,
an InvalidCastException at run time (the Hub's item spawners). When the type is the class the code is in, the
receiver is the instance itself: rewritten under #075's rules (innermost enclosing type is that class and the member
is not static -> `this.`; a compiler-made nested type declaring `CG__4__this` of it -> `CG__4__this.`); 17 sites
(DeathTrigger, Facility, AutoStoreLooseItems, MuzzleDevice, StripperClip, SosigLink, LootPoint, TippyTerminal, ...).
Numbered 100 so it runs after 099 (the hand edits): their OLD texts quote such casts at sites they rewrite by hand
(ConfiguR.CommitChange, Magazine), which a pre-099 rewrite would make unmatchable.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

CALL = re.compile(r'\(\(([A-Za-z_][A-Za-z0-9_.]*)\)\(object\)\w+\)\.(?=[A-Za-z_])')
TYPE = re.compile(r'(?m)^[ \t]*(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|sealed|abstract|partial|readonly|unsafe|ref|new)\s+)*(?:class|struct|record)\s+(\w+)[^\n{;]*\n[ \t]*\{')
MEMBER = re.compile(r'(?m)^[ \t]*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|async|extern|new|readonly)\s+)+[^\n;=]*\([^\n;]*\)\s*(?:where [^\n]*)?\n[ \t]*\{')

stats = {'this': 0, 'CG__4__this': 0, 'left': 0}
files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if ')(object)' not in s: continue
    spans = []
    for m in TYPE.finditer(s):
        try:
            spans.append((m.start(), _block_end(s, m.end() - 1), m.group(1)))
        except ValueError:
            pass
    out, last = [], 0
    for m in CALL.finditer(s):
        cls = m.group(1).split('.')[-1]
        inner = [sp for sp in spans if sp[0] < m.start() < sp[1]]
        rep = None
        if inner:
            st, en, name = max(inner, key=lambda sp: sp[0])
            body = s[st:en]
            members = list(MEMBER.finditer(s, st, m.start()))
            member_sig = members[-1].group(0) if members else ''
            if name == cls and ' static ' not in ' ' + member_sig.split('(')[0] + ' ':
                rep = 'this.'
            elif name != cls and re.search(r'\b(?:public|internal|private)\s+' + re.escape(cls) + r'\s+CG__4__this\s*;', body):
                rep = 'CG__4__this.'
        if rep is None:
            stats['left'] += 1; continue
        out.append(s[last:m.start()]); out.append(rep); last = m.end()
        stats['this' if rep == 'this.' else 'CG__4__this'] += 1
    if out:
        out.append(s[last:])
        open(f, 'w', encoding='utf-8', newline='').write(''.join(out)); files += 1
print(f'100: object-cast self receivers {stats} in {files} files')
