"""FMOD event GUIDs with Data4 = Data3 (see REPAIRS.md #083).

IL2CPP copied an EventReference's GUID Data3/Data4 as one 64-bit value; Rewind typed it as the int Data3 and wrote
`X.Guid.Data4 = (int)((uint)data >> 32);` - in C# a 32-bit shift by 32 is a shift by 0, so Data4 got Data3. The event
then does not exist ("[Audio] Could not play sound, event was not found", GUIDs ending in a repeated 8-hex-digit
group): magazine, chamber, bolt, fire-control, sosig sounds... 34 sites. Data4 is taken from the GUID the same
statement group copies Data1 from (`X.Guid.Data1 = SRC.Guid.Data1;` just above).
RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

D4 = re.compile(r'^(?P<ind>\t+)(?P<x>[\w.]+)\.Guid\.Data4 = \(int\)\(\(uint\)\w+ >> 32\);$', re.M)

n = files = 0
missed = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '>> 32);' not in s or 'Guid.Data4' not in s:
        continue
    out = []; last = 0; k = 0
    for m in D4.finditer(s):
        before = s[max(0, m.start() - 600):m.start()]
        d1 = list(re.finditer(re.escape(m['x']) + r'\.Guid\.Data1 = (?P<src>[^;\n]+)\.Guid\.Data1;', before))
        if not d1:
            # X.Guid.Data1 = local; ... local = SRC.Guid.Data1 (further up)
            v = list(re.finditer(re.escape(m['x']) + r'\.Guid\.Data1 = (?P<v>\w+);', before))
            if v:
                wide = s[max(0, m.start() - 4000):m.start()]
                d1 = list(re.finditer(r'\b' + v[-1]['v'] + r' = (?P<src>[^;\n]+)\.Guid\.Data1;', wide))
        if not d1:
            missed.append(f'{os.path.relpath(f, SRC)}:{s.count(chr(10), 0, m.start()) + 1}')
            continue
        src = d1[-1]['src']
        out.append(s[last:m.start()])
        out.append(f'{m["ind"]}{m["x"]}.Guid.Data4 = {src}.Guid.Data4; // REPAIRED (port/REPAIRS.md #083): was Data3 (a 32-bit shift by 32)')
        last = m.end(); k += 1
    if k:
        out.append(s[last:])
        open(f, 'w', encoding='utf-8', newline='').write(''.join(out))
        n += k; files += 1
print(f'083: FMOD GUID Data4 restored {n} in {files} files' + (f'; no Data1 source for {len(missed)}: ' + ', '.join(missed) if missed else ''))
