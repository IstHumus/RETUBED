"""Audio FMOD callbacks: inlined GCHandle.Target + unresolved Stream virtual calls (see port/REPAIRS.md #016).

* IL2CPP inlines the `GCHandle.Target` getter: bit 0 of the handle selects weak (GCHandle.GetTarget, internal) vs
  strong (`*(object*)handle`). Both shapes are folded back to `g.Target` (8 sites, all in Audio.cs). The preceding
  `if (!g.IsAllocated) throw new InvalidOperationException("Handle is not allocated")` is the getter's own check;
  it is left in place (same behavior).
* Virtual slots, verified against System.IO.Stream in rewind_dump/dump.cs: slot 21 = Close(),
  slot 33 = Seek(long, SeekOrigin), slot 36 = Read(Span<byte>).
    Close callback: `__call_indirect(__vtable(), m1, …)` before `Dispose()` -> stream.Close()
    Read callback:  `if (0 > (int)numBytes) ThrowArgumentOutOfRange` is the inlined Span<byte>(void*, int) ctor check;
                    `__call_indirect(…, buffer, conv.u8(numBytes), …)` -> stream.Read(new Span<byte>((void*)buffer, (int)numBytes))
    Seek callback:  `__call_indirect(…, conv.u8(pos), 0L, …)` -> stream.Seek(pos, SeekOrigin.Begin)
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

F = 'Footlong/Audio.cs'
s = read(F)
if 'REPAIRED (port/REPAIRS.md #016)' in s:
    print('016: already applied'); sys.exit()

A = re.compile(r'(?P<ind>[ \t]*)if \(\(\(int\)\(nint\)(?P<g>\w+)\.handle & 1\) == 0\)\s*\{\s*(?P<x>\w+) = __Rewind\.Reference<object>\(\*\(long\*\)\(void\*\)(?P=g)\.handle\);\s*\}\s*'
               r'else\s*\{\s*object (?P<t>\w+) = GCHandle\.GetTarget\((?P=g)\.handle\);\s*(?P=x) = (?P=t);\s*\}')
B = re.compile(r'(?P<ind>[ \t]*)if \(\(\(int\)\(nint\)(?P<g>\w+)\.handle & 1\) == 0\)\s*\{\s*long (?P<n>\w+) = \*\(long\*\)\(void\*\)(?P=g)\.handle;\s*'
               r'if \((?P=n) != 0L\)\s*\{\s*(?P<x>\w+) = __Rewind\.Reference<object>\((?P=n)\);\s*goto (?P<L>\w+);\s*\}\s*\}\s*'
               r'else\s*\{\s*object (?P<t>\w+) = GCHandle\.GetTarget\((?P=g)\.handle\);\s*if \((?P=t) != null\)\s*\{\s*(?P=x) = (?P=t);\s*goto (?P=L);\s*\}\s*\}')
s, na = A.subn(lambda m: f"{m['ind']}{m['x']} = {m['g']}.Target;", s)
s, nb = B.subn(lambda m: (f"{m['ind']}object {m['t']} = {m['g']}.Target;\n{m['ind']}if ({m['t']} != null)\n{m['ind']}{{\n"
                          f"{m['ind']}\t{m['x']} = {m['t']};\n{m['ind']}\tgoto {m['L']};\n{m['ind']}}}"), s)
assert na + nb == 8 and 'GCHandle.GetTarget' not in s, f'016: GCHandle folds {na}+{nb}'

def sub1(old, new):
    global s
    assert s.count(old) == 1, '016: anchor ' + old[:60]
    s = s.replace(old, new)

sub1('''			__Rewind.Effect("__call_indirect(__vtable(), m1, __vtable(), 0L, 0L)");
			((Stream)obj2).Dispose();''', '''			((Stream)obj2).Close();
			((Stream)obj2).Dispose();''')
sub1('''			if (0 > (int)numBytes)
			{
				System.ThrowHelper.ThrowArgumentOutOfRangeException();
			}
			num2 = __Rewind.Opaque<long>("__call_indirect(__vtable(), m1, buffer, conv.u8(numBytes), __vtable())");''',
     '''			num2 = ((Stream)obj2).Read(new Span<byte>((void*)buffer, (int)numBytes));''')
sub1('''			__Rewind.Effect("__call_indirect(__vtable(), m1, conv.u8(pos), 0L, __vtable())");''',
     '''			((Stream)obj2).Seek(pos, SeekOrigin.Begin);''')
# Audio.LoadBank: x0 held `bank == null`, then `this`, then GetBankLanguage()'s result -> the receiver/argument got crossed
lb = re.compile(r'\(\(Audio\)(?:__Rewind\.Reference<Audio>\(flag \? 1 : 0\)|this)\.GetBankLanguage\(\)\)\.LoadBankInternal\(bank, FmodBankLanguage\.English\);')
assert len(lb.findall(s)) == 1, '016: LoadBank anchor'
s = lb.sub('LoadBankInternal(bank, GetBankLanguage()); // REPAIRED (port/REPAIRS.md #016): receiver/argument crossed in x0', s)
s = s.replace(_resolve(s, _anchor('A1:313:4:0:81:460b5f4f2f293212:0e2853acf30cf60cb4f164f3:31a643e98e1ee89f5ba430d7')), '''	public void LoadBank(FmodBankDef bank)
	{
''')  # anchor: 4 line(s) of Audio.cs, OcclusionCurves.LoadBank
for note in re.findall(r'[ \t]*__Rewind\.Note\("3 part\(s\) of this method were not recovered: virtual slot \d+ not found on object;[^\n]*\n', s):
    s = s.replace(note, note[:len(note) - len(note.lstrip())] + '// REPAIRED (port/REPAIRS.md #016): Stream virtual call + inlined GCHandle.Target restored.\n')
assert s.count('REPAIRED (port/REPAIRS.md #016)') == 4
write(F, s)
print(f'016: applied (GCHandle.Target folds {na} plain + {nb} null-checked)')
