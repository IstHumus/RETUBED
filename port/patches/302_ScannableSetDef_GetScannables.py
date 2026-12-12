"""ScannableSetDef.GetScannables re-lifted from its iterator's MoveNext. RUNTIME.

Rewind's body was a broken iterator: its state variable (`num2`) is a local that is never set, so after the first
`yield return` the loop restarts at element 0; and the element is boxed (`object obj = externalReference`) and cast
to UnityEngine.Object - an InvalidCastException on the first element (the ExternalReference<T> -> T conversion,
op_Implicit, was not identified). Used by ScannableExtensions.AnyScanned / AllScanned / GetScanProgress on scan
sets (the WienRpedia wiki's scan progress).

<GetScannables>d__5.MoveNext (0x4BF054C); fields +0x10 state, +0x18 current, +0x28 this, +0x30 array, +0x38 index:
  state 0: state = -1; array = this.scannables (+0x38 of ScannableSetDef; null -> NRE at 0x4BF069C); index = 0
  state 1: state = -1; index++                                                   (0x4BF05DC -> 0x4BF0638)
  loop:    index < array.Length (0x4BF0654) ? element = array[index] (32-byte ExternalReference, 0x4BF05FC),
           asset = op_Implicit<T>(element) (bl 0x65C62D8, method slot 0xA3E3198 - shared generic: the
           ExternalReference<T> -> T conversion, i.e. GetAsset()); if (asset == null) (Object.op_Equality) index++
           and loop; else current = asset, state = 1, return true (0x4BF0670)
           : array = null, return false (0x4BF065C)
= foreach over the array, skipping assets that do not resolve.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #302)'
P = 'Footlong.Content.Definitions/Footlong/Content/ScannableSetDef.cs'
if not os.path.exists(path(P)):
    print('302: no Footlong.Content.Definitions in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('302: already applied'); sys.exit(0)
if s.count(_resolve(s, _anchor('A1:64:1:5:31:4af8e260ff080142:4af8e260ff080142ed26595e:da643ae327cd41639b050e34'))) != 1:  # anchor: 1 line(s) of ScannableSetDef.cs, ScannableSetDef.GetScannables
    raise SystemExit('302: the broken iterator body is not there as expected')
NEW = f'''		public IEnumerable<ScannableDef> GetScannables()
		{{
			{TAG}: re-lifted from <GetScannables>d__5.MoveNext (0x4BF054C)
			ExternalReference<ScannableDef>[] array = scannables;
			foreach (ExternalReference<ScannableDef> externalReference in array)
			{{
				ScannableDef scannableDef = externalReference;
				if (!(scannableDef == null))
				{{
					yield return scannableDef;
				}}
			}}
		}}
'''
try:
    s = replace_method(s, r'public IEnumerable<ScannableDef> GetScannables\(\)', NEW)
except KeyError as e:
    raise SystemExit(f'302: {e}')
write(P, s)
print('302: ScannableSetDef.GetScannables - foreach over the scannables, skipping unresolved assets')
