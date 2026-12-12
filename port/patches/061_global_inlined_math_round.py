"""Math.Round / Mathf.Round inlined by IL2CPP (round half to even) -> one call (see port/REPAIRS.md #061).

IL2CPP inlines Math.Round(double) as
    double a = x;  double c = Math.Truncate(a);  SLOT = c;  double d = (a is finite) ? a - c : 0/a;
    if (!(0 <= x)) { if (d == -0.5) { tie = SLOT; s = -1; goto TIE; }  r = Math.Ceiling(x - 0.5); }
    else           { if (d ==  0.5) { tie = SLOT; s =  1; goto TIE; }  r = Math.Floor(x + 0.5); }
    TIE: r = ((long)tie & 1) != 0 ? tie + s : tie;           // the even neighbor
and Rewind gave the truncated value a reused stack slot of an unrelated type (`hit = (PaperTarget.Hit)num8;`,
`tuple = ((object, object))num78;` - CS0030). The whole sequence is `r = Math.Round(a)`; the tie block is left
behind, unreachable (its label no longer targeted).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

PAT = re.compile(
    r'(?P<i>[ \t]*)double (?P<a>num\d+) = (?P<x0>[\w.]+);\n'
    r'(?P<mid>(?:[ \t]*[^\n;]*;\n)??)'                                                      # one unrelated line may sit between
    r'(?:(?P=i)double (?P<a2>num\d+) = (?P=a);\n)?'
    r'(?P=i)double (?P<c>num\d+) = System\.Math\.Truncate\((?P<t>num\d+)\);\n'
    r'(?P=i)(?P<decl>[\w.<>\[\], ]+ )?(?P<slot>[\w.]+) = \((?P<T>[^()\n]+)\)(?P=c);\n'
    r'(?P=i)double (?P<d>num\d+) = \(\(!double\.IsInfinity\((?P=t)\)\) \? \((?P=t) - (?P=c)\) : \(0\.0 / (?P=t)\)\);\n'
    r'(?P<decls>(?:(?P=i)[\w.<>\[\], ]+ num\d+;\n|(?P=i)[\w.<>\[\], ]+ \w+;\n)*)'
    r'(?P=i)if \(!\(0f? <= (?P<x>[\w.]+)\)\)\n'
    r'(?P=i)\{\n'
    r'(?P=i)\tif \((?P=d) == -0\.5\)\n(?P=i)\t\{\n(?:(?P=i)\t\t[^\n]*\n)*?(?P=i)\t\tgoto (?P<lbl>IL_\w+);\n(?P=i)\t\}\n'
    r'(?P=i)\t(?P<r>num\d+) = (?P<cast>\(float\))?System\.Math\.Ceiling\([^\n]*\);\n'
    r'(?P=i)\}\n'
    r'(?P=i)else\n'
    r'(?P=i)\{\n'
    r'(?P=i)\tif \((?P=d) == 0\.5\)\n(?P=i)\t\{\n(?:(?P=i)\t\t[^\n]*\n)*?(?P=i)\t\tgoto (?P=lbl);\n(?P=i)\t\}\n'
    r'(?P=i)\t(?P=r) = (?:\(float\))?System\.Math\.Floor\([^\n]*\);\n'
    r'(?P=i)\}\n')


def rep(m):
    i = m['i']
    out = m['mid'] or ''
    if m['decl']:   # the slot was declared here: keep the variable (its other uses are someone else's problem)
        out += f"{i}{m['decl']}{m['slot']} = default;\n"
    out += m['decls']
    cast = m['cast'] or ''
    out += f"{i}{m['r']} = {cast}System.Math.Round((double){m['x0']}); // REPAIRED (port/REPAIRS.md #061): Math.Round inlined (round half to even; the truncated value sat in a reused slot)\n"
    return out


# the orphaned tie block: `IL_x:` + the even-neighbor lines + `goto IL_y;` (its stack slot no longer type-checks)
TIE = re.compile(r'(?m)^(?P<i>[ \t]*)(?P<lbl>IL_\w+):\n(?P<body>(?:(?P=i)(?!IL_\w+:|goto |return)[^\n]*\n){1,6}?)(?P=i)goto IL_\w+;\n')
DECL = re.compile(r'^[ \t]*[\w.<>\[\], ]+ [\w@]+;$')
DECLINIT = re.compile(r'^(?P<i>[ \t]*)(?P<t>(?:float|double|int|long|uint|ulong)) (?P<v>[\w@]+) = ')


def drop_ties(s):
    def tie(m):
        if 'BitConverter.Int64BitsToDouble((long)' not in m['body'] or f"goto {m['lbl']};" in s:
            return m.group(0)
        keep = []
        for l in m['body'].split('\n'):
            if DECL.match(l): keep.append(l)
            else:   # a variable first declared in the tie block keeps its declaration (it is assigned elsewhere too)
                d = DECLINIT.match(l)
                if d: keep.append(f"{d['i']}{d['t']} {d['v']};")
        return ''.join(l + '\n' for l in keep)
    return TIE.subn(tie, s)


n = files = ties = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'System.Math.Truncate(' not in s and 'Math.Round inlined' not in s: continue
    t, k = PAT.subn(rep, s)
    if 'Math.Round inlined' in t:
        t, k2 = drop_ties(t); ties += k2
    if t != s:
        open(f, 'w', encoding='utf-8', newline='').write(t); n += k; files += 1
print(f'061: inlined Math.Round -> call: {n} sites in {files} files; orphaned tie blocks visited: {ties}')
