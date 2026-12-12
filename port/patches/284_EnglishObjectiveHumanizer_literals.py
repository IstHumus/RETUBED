"""EnglishObjectiveHumanizer: the work-order objective / reset / constraint texts (see port/REPAIRS.md #284). RUNTIME.

The humanizer writes the text of every work order objective (HumanizeObjective), its reset clauses
(HumanizeResetClause -> HumanizeResetAction, GetDefaultResetObject) and constraints (Append*Constraint, AppendItem*,
GetFormattedDistance, GetSecondsText). In 16 methods IL2CPP selects a string-literal slot by a switch / condition and
loads the string once at the join; Rewind kept the slot numbers (`long num = 174126400L;`) and left the load at the
join as `__Rewind.Opaque<string>("__load8(mN)")`, so every work order description threw.

Two kinds of selected values:
 - string-literal slots: decoded from the build (_analysis/work/weapons/tools/slot.py: v200551 numbers from patch 000
   mapped back through 000_build_map, then lit.slot on v200584's libil2cpp.so + metadata). Every text was checked to be
   one of the literals the same function's machine code loads (dtdis `literal '...'` annotations; the two not
   annotated, 'North Macedonia' and 'the Republic of Türkiye', checked through relocs.py on their GOT slots
   0xA3F3000 / 0xA3F3098). Table: 284_humanizer_literals.<build>.tsv (slot <TAB> JSON text);
 - `__Rewind.Opaque<long>("__statics()")`: every such site is `ldr x8, [0xA3C3508] (-> il2cpp_defaults);
   ldr x8, [x8, #0x90] (string_class); ldr x8, [x8, #0xB8] (statics); ldr x?, [x8]` - String.Empty.
Switch case groupings are Rewind's and were checked against the jump table for HumanizeAction (0x1A11FB0, base
0x4EB7B4C). Each selection variable becomes a string (s_<name>), the join loads read it. Also:
 - GetObjectOrItemDescription (0x4EB8CD8): the set prefix is `csel x8, table + 8 * (_set - 1), &String.Empty, lo`
   with (_set - 1) < 4 unsigned; table 0x9DA1D10 holds four literal-slot pointers (relocs.py): 'real ',
   'grounded-fictional ', 'science fiction ', 'meme ' (TagItemSet Real..Meme).
 - AppendRefIDConstraint (0x4EB9CA0): a GameModeDef or AreaDef asset (class-hierarchy checks 0xA5BA8E8 / 0xA5B6848)
   appends `[asset + 0x38]`, which is _displayName in both classes (dump.cs) -> DisplayName.
"""
import os, sys, re, json
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end, build_table_path

P = 'Footlong/Footlong/EnglishObjectiveHumanizer.cs'
if not os.path.exists(path(P)):
    print('284: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #284)'
if TAG in s:
    print('284: already applied'); sys.exit(0)

tbl = build_table_path('284_humanizer_literals', 'tsv')   # derived from the player's APK (recomp/derive)
SLOTS = {}
for l in open(tbl, encoding='utf-8'):
    a, t = l.rstrip('\n').split('\t')
    SLOTS[int(a)] = json.loads(t)


def cs(text):
    return json.dumps(text, ensure_ascii=False)


EMPTY = '__Rewind.Opaque<long>("__statics()")'


def rhs(expr, where):
    """Rewrite a selection expression: slot numbers -> literals, statics -> string.Empty."""
    def lit(m):
        n = int(m.group(1))
        if n not in SLOTS: raise SystemExit(f'284: {where}: slot {n} not in the table')
        return cs(SLOTS[n])
    out = re.sub(r'(?<![\w."])(1[67]\d{7})L?\b', lit, expr)
    return out.replace(EMPTY, 'string.Empty')


# (signature regex, selection variables, [(exact old, new)] use sites)
SPECS = [
    (r'public string HumanizeAction\(', ['num'],
     [('return __Rewind.Opaque<string>("__load8(m0)");', 'return s_num;')]),
    (r'private string HumanizeResetAction\(', ['num'],
     [('return __Rewind.Opaque<string>("__load8(conv.u8(m0))");', 'return s_num;')]),
    (r'public string HumanizeObjective\(', ['num', 'num3', 'num4'],
     [('value = __Rewind.Opaque<string>("__load8(m0)");', 'value = s_num;'),
      ('string item = __Rewind.Opaque<string>("__load8(m3)") + objectOrItemDescription;', 'string item = s_num3 + objectOrItemDescription;'),
      ('value2 = __Rewind.Opaque<string>("__load8(m13)");', 'value2 = s_num4;')]),
    (r'private string HumanizeResetClause\(', ['num'],
     [('long bits = __Rewind.Opaque<long>("__load8(m0)");', 'string resetObject = s_num;'),
      ('__Rewind.Reference<string>(bits)', 'resetObject')]),
    (r'private static void AppendRefIDConstraint\(', ['num', 'num2'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(m1)"));', 'sb.Append(s_num);'),
      ('sb.Append(__Rewind.Opaque<string>("__load8(m3)"));', 'sb.Append(s_num2);'),
      ('value = __Rewind.Opaque<string>("__load8(__address(__reference_arithmetic((t11 + 56L))))");',
       f'value = ((asset is GameModeDef gameModeDef) ? gameModeDef.DisplayName : ((AreaDef)asset).DisplayName); {TAG}: [asset + 0x38] = _displayName of both')]),
    (r'private static void AppendMovementConstraint\(', ['num'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(m0)"));', 'sb.Append(s_num);')]),
    (r'private static void AppendStatusEffectConstraint\(', ['num'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(m0)"));', 'sb.Append(s_num);')]),
    (r'static string GetFormattedDistance\(', ['num7'],
     [('return text17 + " meter" + __Rewind.Opaque<string>("__load8(m0)");', 'return text17 + " meter" + s_num7;')]),
    (r'static string GetSecondsText\(', ['num6'],
     [('__Rewind.Opaque<object>("__load8(m0)")', 's_num6')]),
    (r'private static void AppendAreaConstraint\(', ['num'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(m0)"));', 'sb.Append(s_num);')]),
    (r'private static void AppendSosigConstraint\(', ['num', 'num2'],
     [('long bits = __Rewind.Opaque<long>("__load8(m0)");', 'string verb = s_num;'),
      ('__Rewind.Reference<string>(bits)', 'verb'),
      ('sb.Append(__Rewind.Opaque<string>("__load8(m1)"));', 'sb.Append(s_num2);')]),
    (r'private static void AppendObjectOrItemEquippedConstraint\(', ['num', 'num2'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(m0)"));', 'sb.Append(s_num);'),
      ('sb.Append(__Rewind.Opaque<string>("__load8(m1)")).Append(objectOrItemDescription);', 'sb.Append(s_num2).Append(objectOrItemDescription);')]),
    (r'private static string GetDefaultResetObject\(', ['num'],
     [('return __Rewind.Opaque<string>("__load8(m0)");', 'return s_num;')]),
    (r'private static void AppendItemCategory\(', ['num'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(conv.u8(m0))"));', 'sb.Append(s_num);')]),
    (r'private static void AppendItemEra\(', ['num'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(conv.u8(m0))"));', 'sb.Append(s_num);')]),
    (r'private static void AppendItemCountry\(', ['num'],
     [('sb.Append(__Rewind.Opaque<string>("__load8(conv.u8(m0))"));', 'sb.Append(s_num);')]),
]

for sig, vars_, uses in SPECS:
    ms = list(re.finditer(sig, s))
    if len(ms) != 1: raise SystemExit(f'284: {sig} x{len(ms)}')
    open_brace = s.index('{', ms[0].end())
    end = _block_end(s, open_brace)
    body = s[open_brace + 1:end - 1]
    lines = body.split('\n')
    changed = 0
    out = []
    k = 0
    while k < len(lines):
        line = lines[k]
        hit = False
        for v in vars_:
            m = re.match(r'^(\s*)(?:long |int )?' + v + r' = (.*)$', line)
            if not m: continue
            ind, rest = m.group(1), m.group(2)
            # collect a multi-line switch expression up to its `};`
            stmt = rest
            while not stmt.rstrip().endswith(';'):
                k += 1
                stmt += '\n' + lines[k]
            if not re.search(r'1[67]\d{7}|__statics', stmt):
                break   # not a selection (e.g. a loop counter of the same name): leave it
            out.append(ind + f's_{v} = ' + rhs(stmt, sig) + f' {TAG}')
            changed += 1
            hit = True
            break
        if not hit:
            out.append(line)
        k += 1
    body = '\n'.join(out)
    if changed == 0: raise SystemExit(f'284: {sig}: no selection assignments found')
    for old, new in uses:
        n = body.count(old)
        if n < 1: raise SystemExit(f'284: {sig}: use site {old!r} x0')
        body = body.replace(old, new)
    if re.search(r'__Rewind\.(Opaque|Effect|Reference)', body):
        raise SystemExit(f'284: {sig}: placeholders left: ' + ', '.join(sorted(set(re.findall(r'__Rewind\.\w+<?\w*>?\("[^"]*"', body)))))
    body = re.sub(r'\n\s*__Rewind\.Note\("[^\n]*"\);', '', body)
    first_nl = body.index('\n')
    ind = re.match(r'\n(\s*)', body[first_nl:]).group(1)
    decl = ind + 'string ' + ', '.join(f's_{v} = null' for v in vars_) + f'; {TAG}: the selected literal (was a slot number)'
    body = body[:first_nl] + '\n' + decl + body[first_nl:]
    s = s[:open_brace + 1] + body + s[end - 1:]
old = '''stringBuilder.Append(__Rewind.Opaque<string>("__load8(__load8(((t67 <u 4) ? ((conv.i8(t67) << 3) + 165289232L) : __undefined())))"));'''
if s.count(old) != 1: raise SystemExit(f'284: item set prefix x{s.count(old)}')
s = s.replace(old, f'''stringBuilder.Append(((uint)num < 4u) ? new string[4] {{ "real ", "grounded-fictional ", "science fiction ", "meme " }}[num] : string.Empty); {TAG}: table 0x9DA1D10[_set - 1] (relocs: 4 literal slots), else String.Empty''')
old = '''			__Rewind.Note("2 part(s) of this method were not recovered: load: address without a typed base");
			if ((bool)constraint.itemDef)'''
if s.count(old) != 1: raise SystemExit(f'284: description note x{s.count(old)}')
s = s.replace(old, '''			if ((bool)constraint.itemDef)''')
write(P, s)
print('284: EnglishObjectiveHumanizer selected literals in 17 methods')
