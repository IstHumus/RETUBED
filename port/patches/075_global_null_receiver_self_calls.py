"""`((OwnClass)null).Member` -> `this.Member` (see port/REPAIRS.md #075). A RUNTIME fix.

Rewind: "an instance method called on an object the code did not keep" - the receiver register was not tracked and
it printed a null of the method's declaring type. When that type is the class the code is in, the receiver is the
instance itself (IL2CPP keeps `this` in a callee-saved register across the call): Player.Update_Hitboxes ->
UpdateHandHitbox (a NullReferenceException every frame), GravityStormWeather.SetParticlesActive, Magazine.ColumnShape,
... Only rewritten where it is certain:
* the innermost enclosing type IS that class and the enclosing member is not static -> `this.`
* the innermost enclosing type is a compiler-made nested type of it (state machine / closure) declaring
  `CG__4__this` of that class -> `CG__4__this.`
Everything else stays for a hand repair.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

# any member (call, property, field); also the `__Rewind.Opaque<T>("__klass()")` spelling of an untracked receiver
CALL = re.compile(r'(?:\(\(([A-Za-z_][A-Za-z0-9_.]*)\)null\)|__Rewind\.Opaque<([A-Za-z_][A-Za-z0-9_.]*)>\("__klass\(\)"\))\.(?=[A-Za-z_])')
TYPE = re.compile(r'(?m)^[ \t]*(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|sealed|abstract|partial|readonly|unsafe|ref|new)\s+)*(?:class|struct|record)\s+(\w+)[^\n{;]*\n[ \t]*\{')
MEMBER = re.compile(r'(?m)^[ \t]*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|async|extern|new|readonly)\s+)+[^\n;=]*\([^\n;]*\)\s*(?:where [^\n]*)?\n[ \t]*\{')

stats = {'this': 0, 'CG__4__this': 0, 'left': 0}
files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if ')null).' not in s and '("__klass()").' not in s: continue
    spans = []
    for m in TYPE.finditer(s):
        try:
            spans.append((m.start(), _block_end(s, m.end() - 1), m.group(1)))
        except ValueError:
            pass
    out, last = [], 0
    for m in CALL.finditer(s):
        cls = (m.group(1) or m.group(2)).split('.')[-1]
        inner = [sp for sp in spans if sp[0] < m.start() < sp[1]]
        rep = None
        if inner:
            st, en, name = max(inner, key=lambda sp: sp[0])
            body = s[st:en]
            members = [mm for mm in MEMBER.finditer(s, st, m.start())]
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
print(f'075: null-receiver self calls {stats} in {files} files')
