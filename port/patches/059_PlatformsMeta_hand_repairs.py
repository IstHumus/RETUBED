"""Footlong.Platforms.Meta hand repairs (see port/REPAIRS.md #059). The Quest platform layer (entitlements, DLC,
asset files, hand-tracking fallback) - to be replaced by a PC implementation, but it has to compile meanwhile.

* MetaPlatform.<InitializeAsync>d__8.MoveNext: every `referenceN` ref local aliases the state machine itself
  (`ref this`, or a ref local that is `ref this`, kept in a long through `Unsafe.AsPointer`): `ref *(T*)numN` (CS0208;
  v200596 has three: two after the purchases loop, one in the asset-files loop's catch) and the ref-to-ref copies
  across scopes (CS8374) -> `ref this`. Found by name (no anchor): the state machine's type and `\\w+` temporaries.
* The hand-tracking fallback reads FallbackHandState's curls through the struct's address and Rewind appended the
  field at offset 0: `state.indexCurlSmooth.thumbTouchSmooth` -> `state.indexCurlSmooth` (same for gripCurlSmooth).
* An awaiter copied through its private `_coroutine` -> the whole awaiter.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write

TAG = '// REPAIRED (port/REPAIRS.md #059)'
REL = 'Footlong.Platforms.Meta/Footlong/Platforms/Meta/MetaPlatform.cs'
s = read(REL); o = s
# ref locals re-pointed at the state machine through its address kept in a long
SM_PTR = r'(?m)^(?P<i>[ \t]*)(?P<r>reference\d*) = ref \*\(CG_InitializeAsync_d__\d+\*\)\w+;'
s = re.sub(SM_PTR, r'\g<i>\g<r> = ref this; ' + TAG, s)
s = re.sub(r'\b(reference[35]) = ref (reference[34]);', r'\1 = ref this; ' + TAG + ': alias of the state machine', s)
s = s.replace('.indexCurlSmooth.thumbTouchSmooth', '.indexCurlSmooth').replace('.gripCurlSmooth.thumbTouchSmooth', '.gripCurlSmooth')
s = re.sub(r'(?m)^(?P<i>[ \t]*)(?P<a>\w+)\._coroutine = (?P<b>[^;\n]+)\._coroutine;', r'\g<i>\g<a> = \g<b>; ' + TAG, s)
left = re.findall(SM_PTR, s)
if left:
    raise SystemExit(f'059: {len(left)} ref local(s) still re-pointed through a pointer to the state machine')
if 'ref this; ' + TAG not in s:
    raise SystemExit('059: MetaPlatform.InitializeAsync - no ref local of the state machine found (state machine renamed?)')
if s != o:
    write(REL, s); print('059: MetaPlatform repaired')
else:
    print('059: already applied')
