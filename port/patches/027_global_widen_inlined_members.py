"""Global (see port/REPAIRS.md #027): studio members read by inlined code -> `internal`; studio assemblies see each other.

IL2CPP inlines small methods and property accessors, so recovered code reads private members of OTHER studio types
directly: ExternalReference<T>._cachedAsset/_moduleName/_objectPath (inlined GetAsset/ModuleName/...), BoolTimer,
GridBounds, nested helper types of systems (the IFE_*/TypeHandle structs the Entities generator makes public, Rewind
wrote as private), ... (CS0122 in the real compile). Widening the access is exact (no behavior change); re-sugaring
each site to the property/method it inlined is optional clean-up.

* members: 027_members.txt (Type[.Nested].Member, one per line; taken from the Unity gate's CS0122 list)
* each listed member: private / no modifier -> internal; protected -> protected internal
* every studio assembly gets Port.InternalsVisibleTo.cs naming the others (port-added file, not recovered code)
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, report_path

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = ['Footlong', 'FootlongAI', 'Footlong.Ballistics', 'Footlong.Content.Definitions', 'Footlong.Content.System',
          'Footlong.Damage', 'Footlong.Save', 'Footlong.Platforms.Meta', 'Assembly-CSharp']
MODS = r'(?:public|private|protected|internal|static|readonly|override|virtual|abstract|sealed|unsafe|extern|new|const|volatile|async|partial|ref|fixed)'
TYPEDECL = re.compile(r'\b(?:class|struct|interface|enum|record)\s+(\w+)')

members = [l.strip() for l in open(os.path.join(HERE, '027_members.txt'), encoding='utf-8') if l.strip()]
files = {f: None for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True)}
def text(f):
    if files[f] is None: files[f] = open(f, encoding='utf-8').read()
    return files[f]

def type_spans(s, name):
    """(body_open, body_end, member_indent) for every declaration of type `name` in s."""
    out = []
    for m in TYPEDECL.finditer(s):
        if m.group(1) != name: continue
        ls = s.rfind('\n', 0, m.start()) + 1
        line = s[ls:s.find('\n', m.start())]
        if line.lstrip().startswith('//'): continue
        ind = line[:len(line) - len(line.lstrip('\t'))]
        try:
            o = s.index('{', m.end()); out.append((o, _block_end(s, o), ind + '\t'))
        except ValueError: pass
    return out

def widen_in(s, o, z, ind, member):
    """Widen the declaration of `member` directly inside the type body s[o:z]. Returns (s, changed)."""
    body = s[o:z]
    # a declaration: exactly the member indentation, optional attributes/modifiers, then a TYPE (non-empty, no
    # leading whitespace - deeper lines are statements) and the name. Calls like `Rescale();` have no type.
    pat = re.compile(r'^(' + ind + r')(?![ \t])((?:\[[^\n]*\]\s*)*)((?:' + MODS + r' +)*)([^\s;=(){}][^\n;=(){}]*? )' + re.escape(member) + r'\b(\s*(?:[;={(<\[:]|$))', re.M)
    for m in pat.finditer(body):
        mods = m.group(3).split()
        decl_type = m.group(4).strip()
        if decl_type.startswith(('return ', 'if ', 'else')) or '.' in decl_type and not decl_type: continue
        if 'public' in mods or 'internal' in mods: return s, False      # already visible enough
        if 'private' in mods: mods = ['internal' if x == 'private' else x for x in mods]
        elif 'protected' in mods: mods = ['protected', 'internal'] + [x for x in mods if x != 'protected']
        else: mods = ['internal'] + mods
        new = m.group(1) + m.group(2) + ' '.join(mods) + ' ' + m.group(4) + member + m.group(5)
        a = o + m.start(); b = o + m.end()
        s = s[:a] + new + s[b:]
        # a member cannot be more visible than its type (CS0052): widen private nested types it uses
        for t in set(re.findall(r'\b([A-Z]\w*)\b', m.group(4))):
            # `private struct T` or plain `struct T` (nested: private by default); public/internal/protected lines don't match
            s = re.sub(r'(?m)^([ \t]*)(?:private )?((?:sealed |static |abstract |readonly |unsafe |partial )*(?:class|struct|enum|interface) ' + re.escape(t) + r'\b)',
                       r'\1internal \2', s)
        return s, True
    return s, None

done, missing = 0, []
for spec in members:
    parts = spec.split('.')
    tname, member = parts[-2], parts[-1]
    hit = False
    for f in files:
        s = text(f)
        if tname not in s: continue
        for o, z, ind in reversed(type_spans(s, tname)):
            s2, ch = widen_in(s, o, z, ind, member)
            if ch is not None:
                hit = True
                if ch: files[f] = s2; s = s2; done += 1
    if not hit: missing.append(spec)

for f, s in files.items():
    if s is not None and s != open(f, encoding='utf-8').read():
        open(f, 'w', encoding='utf-8', newline='').write(s)

ivt = '// Port-added (port/REPAIRS.md #027): IL2CPP inlined accessors across the studio assemblies, so the recovered\n' \
      '// code reads members of other studio assemblies directly.\nusing System.Runtime.CompilerServices;\n\n'
for asm in STUDIO:
    d = os.path.join(SRC, asm)
    if not os.path.isdir(d): continue
    open(os.path.join(d, 'Port.InternalsVisibleTo.cs'), 'w', encoding='utf-8').write(
        ivt + ''.join(f'[assembly: InternalsVisibleTo("{o}")]\n' for o in STUDIO if o != asm))
open(report_path('027_missing.txt'), 'w', encoding='utf-8').write('\n'.join(missing) + '\n')
print(f'027: widened {done} member declarations, not found {len(missing)} (-> 027_missing.txt), IVT files written')
