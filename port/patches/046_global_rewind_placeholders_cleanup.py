"""Global (see port/REPAIRS.md #046): Rewind placeholders that are not real gaps, and Burst-safe placeholders.

* `if (__Rewind.Opaque<long>("__rgctx()") != 0L || __Rewind.Opaque<long>("__rgctx()") == 0L) { }` (and the one-sided
  forms) with an EMPTY body: IL2CPP's lazy generic-context lookup before a generic call; it has no effect in C# (the
  runtime does it itself) -> removed.
* `__Rewind.Opaque<int>("__load4((__struct_bits(this.X) + 8L))")` where X is a NativeList field: the inlined
  NativeList.Length (UnsafeList.m_length at +8 behind the list's pointer) -> `X.Length`.
* __Rewind.cs in the assemblies that use Burst: the placeholder helpers read a static delegate, which Burst refuses
  (BC1042, first real Unity compile with Ballistics). The reporting moves into a [BurstDiscard] method: managed code
  still throws NotSupportedException at an unrecovered site; Burst-compiled code gets default(T).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

stats = dict(rgctx_ifs=0, list_length=0, rewind_burst=0)
RGCTX_IF = re.compile(r'[ \t]*if \((?:__Rewind\.Opaque<long>\("__rgctx\(\)"\) [!=]= 0L(?: \|\| | && )?)+\)\s*\{\s*\}[ \t]*\n')
LEN = re.compile(r'__Rewind\.Opaque<int>\("__load4\(\(__struct_bits\(this\.(\w+)\) \+ 8L\)\)"\)')

BURST_REWIND = '''using System;

internal static class __Rewind
{
	internal static class Unset<T>
	{
		internal static T Value;
	}

	internal static Action<string> Handler;

	// Port (port/REPAIRS.md #046): reporting lives in a [BurstDiscard] method, so Burst-compiled callers compile
	// (and get default(T)); managed callers still throw at an unrecovered site unless a Handler is installed.
	internal static T Opaque<T>(string what)
	{
		Fail(what);
		return default;
	}

	internal static void Effect(string what)
	{
		Fail(what);
	}

	internal static void Note(string what)
	{
	}

	internal static T Reference<T>(long bits)
	{
		Fail("a number used as an object: what object it was is not known");
		return default;
	}

	[Unity.Burst.BurstDiscard]
	private static void Fail(string what)
	{
		if (Handler != null)
		{
			Handler(what);
			return;
		}
		throw new NotSupportedException(what);
	}
}
'''

for asm in sorted(os.listdir(SRC)):
    d = os.path.join(SRC, asm)
    if not os.path.isdir(d): continue
    files = glob.glob(os.path.join(d, '**', '*.cs'), recursive=True)
    uses_burst = False
    for f in files:
        s = open(f, encoding='utf-8').read(); orig = s
        uses_burst = uses_burst or _resolve(s, _anchor('A1:1:1:0:18:0e6e70b675e659dc:0e6e70b675e659dc6c7a0923:0e6e70b675e659dc6c7a0923')) in s  # anchor: 1 line(s) of __UnmanagedPostProcessorOutput__1221673671587648887.cs, ?
        s, n = RGCTX_IF.subn('', s); stats['rgctx_ifs'] += n
        if '__struct_bits(this.' in s:
            def rep(m):
                if re.search(r'\bNativeList<[^;\n]*>\s+' + re.escape(m.group(1)) + r'\s*[;=]', s):
                    stats['list_length'] += 1
                    return m.group(1) + '.Length'
                return m.group(0)
            s = LEN.sub(rep, s)
        if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
    rw = os.path.join(d, '__Rewind.cs')
    if uses_burst and os.path.exists(rw) and 'BurstDiscard' not in open(rw, encoding='utf-8').read():
        open(rw, 'w', encoding='utf-8', newline='').write(BURST_REWIND); stats['rewind_burst'] += 1
print('046:', stats)
