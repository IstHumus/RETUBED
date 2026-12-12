"""SerializableTypeUtility.ReadFromString re-lifted (its pooled-buffer finally was a placeholder on every path). RUNTIME.

SerializableType<T>.type reads a Type back from its base64 string through ReadFromString. Rewind's body ends every
path at `__Rewind.Effect("__native_0x40EE798(...)")` - the finally that returns the rented buffer to the pool - so
the method always threw NotSupportedException. The one shipped user: PowerupCapsule (used by shipped assets) passes
`(Type)statusEffectBehavior` to StatusEffects.AddEffect when the player takes a status-effect power-up, so on PC those
power-ups threw instead of applying their effect. Rewind also invented an outer `catch (Exception) { return null; }`
that the machine code does not have.

ReadFromString (0x4C0B9A4..0x4C0BDC8):
  0x4C0BA30  string.IsNullOrWhiteSpace(text) -> return null
  0x4C0BA48..0x4C0BAF4  buffer = ArrayPool<byte>.Shared.Rent(text.Length * 3 / 4) (vtable 0x178 = slot 4, Rent;
             `add x8, x9, x9, lsl #1` then +3 if negative, `lsr #2`) - before the try (no landing pad)
  0x4C0BB48  Convert.TryFromBase64String(text, buffer (as Span), out bytesWritten); false -> result null (0x4C0BC18)
  0x4C0BB7C  new MemoryStream(buffer, 0, bytesWritten)   - disposed last  (using; IDisposable dispatch 0x4C0BC48..)
  0x4C0BBA8  new BinaryReader(stream)                    - disposed first (using; 0x4C0BBD0..)
  0x4C0BBBC  result = Read(reader)
  0x4C0BCB4 / 0x4C0BDB8  bl 0x40FD668 on every exit: ArrayPool<byte>.Shared.Return(buffer, false) (vtable 0x188 =
             slot 5, w2 = 0), then re-raise the pending exception if there is one (`ldr x0, [x19]; cbnz -> raise`).
  The handlers (0x4C0BCE0, 0x4C0BD54, 0x4C0BD90) all take the C++ wrapper (selector 1) and re-raise after the
  dispose / Return: using + finally, no managed catch.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #313)'
P = 'Footlong.Content.System/Footlong/Content/SerializableTypeUtility.cs'
if not os.path.exists(path(P)):
    print('313: no Footlong.Content.System in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('313: already applied'); sys.exit(0)
if s.count(_resolve(s, _anchor('A1:225:1:20:18:75a40e0662ec7ef9:75a40e0662ec7ef9e8f08aae:c980956b0b7c02bf3c9668f6'))) != 1:  # anchor: 1 line(s) of SerializableTypeUtility.cs, SerializableTypeUtility.ReadFromString
    raise SystemExit('313: the ReadFromString body is not there as expected')
NEW = f'''		public static Type ReadFromString(string text)
		{{
			{TAG}: re-lifted from ReadFromString (0x4C0B9A4): rented buffer, two usings, Return in a finally (0x40FD668)
			if (string.IsNullOrWhiteSpace(text))
			{{
				return null;
			}}
			byte[] buffer = System.Buffers.ArrayPool<byte>.Shared.Rent(text.Length * 3 / 4);
			try
			{{
				if (!Convert.TryFromBase64String(text, buffer, out int bytesWritten))
				{{
					return null;
				}}
				using MemoryStream stream = new MemoryStream(buffer, 0, bytesWritten);
				using BinaryReader reader = new BinaryReader(stream);
				return Read(reader);
			}}
			finally
			{{
				System.Buffers.ArrayPool<byte>.Shared.Return(buffer);
			}}
		}}
'''
try:
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:54:1:2:46:cdbcdfdd699cb87d:cdbcdfdd699cb87dbf12d429:e8002d1b97da5df62c704c8b'))), NEW)  # anchor: 1 line(s) of SerializableTypeUtility.cs, SerializableTypeUtility.ReadFromString
except KeyError as e:
    raise SystemExit(f'313: {e}')
write(P, s)
print('313: SerializableTypeUtility.ReadFromString re-lifted')
