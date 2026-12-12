"""Pass 1: make Rewind's compiler-generated identifiers legal C#.

Reads  <gamever.REWIND_OUT>/src/**.cs  (never modified; _analysis/rewind_out or _analysis/<version>/rewind_out)
Writes _analysis/compile_gate/src_fixed/**.cs

Renames, only in code (string/char literals and comments are copied verbatim):
  <Name>d__12, <>1__state, <>c__DisplayClass5_0, <Start>g__Helper|3_0, <x>k__BackingField ...
      -> CG_Name_d__12, CG__1__state, CG__c__DisplayClass5_0, CG_Start_g__Helper_3_0, CG_x_k__BackingField
  <PrivateImplementationDetails>, <Module>          -> CG_PrivateImplementationDetails, CG_Module
  __StaticArrayInitTypeSize=151                     -> __StaticArrayInitTypeSize_151
  Foo$PostfixBurstDelegate, $BurstDirectCall        -> Foo_PostfixBurstDelegate, _BurstDirectCall
The mapping is deterministic, so declarations and uses in different files stay consistent.
"""
import os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'port')); import gamever  # game build (port/gamever.py)
SRC = os.path.join(gamever.REWIND_OUT, 'src')
DST = os.path.join(HERE, 'src_fixed')

# '<' not preceded by an identifier char (so List<int> is safe), contents an identifier or empty,
# '>' immediately followed by an identifier char (generic args are followed by space ( ) , ; . [ > etc.)
CG = re.compile(r'(?<![A-Za-z0-9_])<([A-Za-z0-9_]*)>([A-Za-z0-9_][A-Za-z0-9_|]*)')
BARE = re.compile(r'(?<![A-Za-z0-9_])<(PrivateImplementationDetails|Module)>')
SAIT = re.compile(r'(__StaticArrayInitTypeSize)=(\d+)')
HASH = re.compile(r'(?<![A-Za-z0-9_])([0-9][0-9A-F]{63})(?![A-Za-z0-9_])')   # <PrivateImplementationDetails> fields
DOLLAR = re.compile(r'(?<=[A-Za-z0-9_])\$(?=[A-Za-z_])|(?<![A-Za-z0-9_"@])\$(?=[A-Za-z_])')

stats = collections.Counter()

# compiler-generated names with '-' or '.' inside the brackets, optionally one nested <..> (Sirenix, 2026-12-07):
# explicit-interface iterators <System-Collections-Generic-IEnumerable<System-Object>-GetEnumerator>d__25, lambdas of a
# static constructor <.cctor>b__0. None occur in the studio's or DOTween's code, so their output is unchanged.
CG_DOTTED = re.compile(r'(?<![A-Za-z0-9_])<([^<>\s]*[-.][^<>\s]*(?:<[^<>\s]*>[^<>\s]*)?|[^<>\s]*<[^<>\s]*>[^<>\s]*[-.][^<>\s]*)>([A-Za-z0-9_][A-Za-z0-9_|]*)')


# Parse-level shapes (Sirenix, 2026-12-07; none occur in the studio's or DOTween's code):
#  * a struct returning itself through an Unsafe.As to its OPEN generic type (no C# syntax) -> `this` (Unsafe.As<T, T>);
#  * byte-ref arithmetic `(ref *(byte*)A) + (ref B)` (a `fixed` block's lowering) -> pointer arithmetic on B's address.
SELF_AS = re.compile(r'\((?P<t>[\w.]+<[\w, .]+>)\)System\.Runtime\.CompilerServices\.Unsafe\.As<(?P=t), [\w.]+<[, ]*>>\(ref this\)')
REF_ADD = re.compile(r'\(ref \*\(byte\*\)(?P<a>\w+)\) \+ \(ref (?P<b>\w+)\)')


# `using Unity.IL2CPP.Metadata;` (IL2CPP's fully shared generic placeholder types): no such namespace outside the IL2CPP
# runtime, and an unresolved using is a declaration-level error that hides every body-level error from the
# compiler-guided patches (#028 ...). Dropped here; the fully qualified placeholder uses are re-lifted by patches
# (#026 FootlongAI, #133 Sirenix).
IL2CPP_USING = re.compile(r'(?m)^using Unity\.IL2CPP\.Metadata;\r?\n')


def fix_code(s):
    s, n = IL2CPP_USING.subn('', s); stats['using Unity.IL2CPP.Metadata'] += n
    s, n = SELF_AS.subn('this', s); stats['Unsafe.As(ref this) to an open generic'] += n
    s, n = REF_ADD.subn(lambda m: f'(byte*)System.Runtime.CompilerServices.Unsafe.AsPointer(ref {m.group("b")}) + {m.group("a")}', s)
    stats['byte-ref arithmetic'] += n
    def cg_dotted(m):
        stats['compiler-generated (dotted)'] += 1
        return 'CG_' + re.sub(r'[^A-Za-z0-9_]', '_', m.group(1)) + '_' + m.group(2).replace('|', '_')
    s = CG_DOTTED.sub(cg_dotted, s)
    def cg(m):
        stats['compiler-generated'] += 1
        return 'CG_' + m.group(1) + '_' + m.group(2).replace('|', '_')
    while True:                      # nested names: <<Outer>g__Inner|3_0>d needs two rounds
        s2 = CG.sub(cg, s)
        if s2 == s: break
        s = s2
    s, n = BARE.subn(lambda m: 'CG_' + m.group(1), s); stats['bare <Name>'] += n
    s, n = SAIT.subn(r'\1_\2', s); stats['StaticArrayInitTypeSize'] += n
    s, n = DOLLAR.subn('_', s); stats['$ in identifier'] += n
    s, n = HASH.subn(lambda m: 'H_' + m.group(1), s); stats['digit-leading hash field'] += n
    return s

def split_code(text):
    """Yield (is_code, chunk). Handles // and /* */ comments, "..", @"..", $"..", $@"..", '..'.
    Interpolation holes in $"" strings are treated as part of the string (rarely contain CG names)."""
    i, n, start = 0, len(text), 0
    out = []
    while i < n:
        c = text[i]
        nxt = text[i+1] if i + 1 < n else ''
        if c == '/' and nxt == '/':
            j = text.find('\n', i); j = n if j < 0 else j
        elif c == '/' and nxt == '*':
            j = text.find('*/', i + 2); j = n if j < 0 else j + 2
        elif c == '"' or (c in '@$' and nxt == '"') or (c in '@$' and nxt in '@$' and i + 2 < n and text[i+2] == '"'):
            q = text.index('"', i)
            verbatim = '@' in text[i:q]
            j = q + 1
            while j < n:
                if verbatim:
                    if text[j] == '"':
                        if j + 1 < n and text[j+1] == '"': j += 2; continue
                        j += 1; break
                else:
                    if text[j] == '\\': j += 2; continue
                    if text[j] == '"' or text[j] == '\n': j += 1; break
                j += 1
        elif c == "'":
            j = i + 1
            while j < n and text[j] != "'" and text[j] != '\n':
                j += 2 if text[j] == '\\' else 1
            j += 1
        else:
            i += 1; continue
        if start < i: out.append((True, text[start:i]))
        out.append((False, text[i:j]))
        i = start = j
    if start < n: out.append((True, text[start:]))
    return out

def main():
    files = 0
    # start from an empty DST: a file of another game build (or one Rewind no longer writes) must not survive
    # (2026-12-06: v200551's TwoHandedAimingFirearm.cs / RecyclR/ResourcePooper.cs were left in on v200584)
    removed = 0
    for dp, _, fns in os.walk(DST, topdown=False):
        for fn in fns:
            os.remove(os.path.join(dp, fn)); removed += 1
        if dp != DST:
            try: os.rmdir(dp)
            except OSError: pass
    for dp, _, fns in os.walk(SRC):
        for fn in fns:
            if not fn.endswith('.cs'): continue
            p = os.path.join(dp, fn)
            text = open(p, encoding='utf-8', errors='surrogateescape').read()
            res = ''.join(fix_code(ch) if code else ch for code, ch in split_code(text))
            q = os.path.join(DST, os.path.relpath(p, SRC))
            os.makedirs(os.path.dirname(q), exist_ok=True)
            open(q, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(res)
            files += 1
    print(f'{files} files ->', os.path.normpath(DST))
    for k, v in stats.most_common(): print(f'  {v:7d}  {k}')

if __name__ == '__main__':
    main()
