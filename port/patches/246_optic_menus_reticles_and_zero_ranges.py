"""Optic menus: the reticle list elements and the zeroing ranges (see port/REPAIRS.md #246). RUNTIME.

1. LinkedObjectMenuField_ReflexReticle.UpdateUI (0x4D5D718) and LinkedObjectMenuField_ScopeReticle.UpdateUI
   (0x4D5E470), the loop that spawns the missing reticle elements (0x4D5DBC4..0x4D5DBFC / 0x4D5E928..0x4D5E96C):
   x8 = the menu's data (+0x58), x9 = data.Reticles (+0x28), bounds check x26 < Length, element at
   x9 + (x24 asr 27) + 0x20 with x24 = index << 32 (32-byte ExternalReference<T>: _refId, _cachedAsset, _moduleName,
   _objectPath), copied with `ldp q0, q1` and passed by reference to SetData. Rewind rebuilt the copy from four opaque
   loads; the element is data.Reticles[index] with index = count + k (the num9 >> 32 counter). Both threw as soon as
   a reflex sight's or scope's reticle menu had to add an entry.
2. BaseZeroData ranges (ItemRoundDef.BaseZeroData returns the struct in x0 / x1; x1 = Ranges, float[]):
   `ldr w8, [x1, #0x18]` is Ranges.Length and `add x8, x1, wN, sxtw #2; ldr s0, [x8, #0x20]` (after `cmp; b.hs`) is
   Ranges[N]: IMenuLinkableObject.BaseZeroData.RangeIndex setter (0x4D59D44: Length - 1 clamp, UserSelectedRange =
   Ranges[clamped index]), Range getter (0x4D5A798: Length, _rangeIndex = Length - 1, Ranges[_rangeIndex]), SetRound
   (closest range to UserSelectedRange over Ranges[i], then the Length - 1 clamp - same shape), and
   LinkedObjectMenuField_BaseZero.UpdateRanges (slider count = Length + 1). Rewind left each array access as an opaque
   load, so the zeroing menu of a scope threw whenever it read or changed a range.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #246)'
NL = chr(10)


def lines_sub(s, needle, new, what, label):
    """Replace the run of lines whose stripped text equals `needle` (lines separated by NL) by `new`, each new line
    taking the indentation of the first matched line."""
    nl = needle.split(NL)
    nw = new.split(NL) if new else []
    L = s.split(NL)
    hits = [k for k in range(len(L) - len(nl) + 1) if all(L[k + m].strip() == nl[m] for m in range(len(nl)))]
    if len(hits) != 1: raise SystemExit(f'246: {label} {what} x{len(hits)}')
    k = hits[0]
    ind = L[k][:len(L[k]) - len(L[k].lstrip())]
    L[k:k + len(nl)] = [ind + x for x in nw]
    return NL.join(L)


def patch(P, subs, label):
    if not os.path.exists(path(P)):
        print(f'246: {P} not in this tree'); return
    s = read(P)
    if TAG in s:
        print(f'246: {label} already applied'); return
    for needle, new, what in subs:
        s = lines_sub(s, needle, new, what, label)
    write(P, s)
    print(f'246: {label}')


NOTE10 = '__Rewind.Note("10 part(s) of this method were not recovered: address computation: array index scale 1 does not match element size 32; a reference used as a number; load: array index scale 1 does not match element size 32");'

patch('Footlong/Footlong/LinkedObjectMenuField_ReflexReticle.cs', [
    ('long num11 = __Rewind.Opaque<long>("__address(__reference_arithmetic((t92.Reticles + (m48 >> 27))))");', '', 'element address'),
    (NL.join([
        'long bits = __Rewind.Opaque<long>("__load8(__address((t93 + 40L)))");',
        'long bits2 = __Rewind.Opaque<long>("__load8(__address((t93 + 48L)))");',
        'long bits3 = __Rewind.Opaque<long>("__load8(__address((t93 + 56L)))");',
        'ExternalReference<ReflexSightReticle> reticle2 = new ExternalReference<ReflexSightReticle>(__Rewind.Opaque<string>("__load8(__address((t93 + 32L)))"), __Rewind.Reference<string>(bits2), __Rewind.Reference<string>(bits3), __Rewind.Reference<ReflexSightReticle>(bits));']),
     f'ExternalReference<ReflexSightReticle> reticle2 = reflexReticleData3.Reticles[(int)(num9 >> 32)]; {TAG}: 32-byte element at Reticles + 0x20 + 32 * index',
     'element copy'),
    (NOTE10, '', 'note'),
], 'LinkedObjectMenuField_ReflexReticle.UpdateUI reticle element')

patch('Footlong/Footlong/LinkedObjectMenuField_ScopeReticle.cs', [
    ('long num11 = __Rewind.Opaque<long>("__address(__reference_arithmetic((t99.Reticles + (m48 >> 27))))");', '', 'element address'),
    (NL.join([
        'long bits = __Rewind.Opaque<long>("__load8(__address((t100 + 40L)))");',
        'long bits2 = __Rewind.Opaque<long>("__load8(__address((t100 + 48L)))");',
        'long bits3 = __Rewind.Opaque<long>("__load8(__address((t100 + 56L)))");',
        'ExternalReference<ScopeReticle> reticle2 = new ExternalReference<ScopeReticle>(__Rewind.Opaque<string>("__load8(__address((t100 + 32L)))"), __Rewind.Reference<string>(bits2), __Rewind.Reference<string>(bits3), __Rewind.Reference<ScopeReticle>(bits));']),
     f'ExternalReference<ScopeReticle> reticle2 = scopeReticleData3.Reticles[(int)(num9 >> 32)]; {TAG}: 32-byte element at Reticles + 0x20 + 32 * index',
     'element copy'),
    (NOTE10, '', 'note'),
], 'LinkedObjectMenuField_ScopeReticle.UpdateUI reticle element')

NOTE4 = '__Rewind.Note("4 part(s) of this method were not recovered: load: address without a typed base; a reference used as a number; load: address with several index terms");'
NOTE6 = '__Rewind.Note("6 part(s) of this method were not recovered: load: address without a typed base; a reference used as a number; load: address with several index terms");'

patch('Footlong/Footlong/IMenuLinkableObject.cs', [
    ('int num2 = __Rewind.Opaque<int>("__load4(__reference_arithmetic((t52.Ranges + 24L)))") + -1;',
     f'int num2 = baseZeroData.Ranges.Length + -1; {TAG}: [Ranges + 0x18]', 'setter length'),
    ('int value2 = __Rewind.Opaque<int>("__load4((__reference_arithmetic((t55.Ranges + (conv.i8(t54) << 2))) + 32L))");',
     f'int value2 = BitConverter.SingleToInt32Bits(baseZeroData2.Ranges[num3]); {TAG}: Ranges[clamped index] (0x4D59E8C)', 'setter element'),
    ('if (rangeIndex2 >= __Rewind.Opaque<int>("__load4(__reference_arithmetic((t9.Ranges + 24L)))"))',
     f'if (rangeIndex2 >= baseZeroData.Ranges.Length) {TAG}', 'Range length 1'),
    ('int num = __Rewind.Opaque<int>("__load4(__reference_arithmetic((t10.Ranges + 24L)))");',
     f'int num = baseZeroData2.Ranges.Length; {TAG}', 'Range length 2'),
    ('int value = __Rewind.Opaque<int>("__load4((__reference_arithmetic((t12.Ranges + (conv.i8(this._rangeIndex) << 2))) + 32L))");',
     f'int value = BitConverter.SingleToInt32Bits(baseZeroData3.Ranges[_rangeIndex]); {TAG}: Ranges[_rangeIndex] (0x4D5A8BC)', 'Range element'),
    ('if (__Rewind.Opaque<int>("__load4(__reference_arithmetic((t97.Ranges + 24L)))") <= num)',
     f'if (baseZeroData.Ranges.Length <= num) {TAG}', 'SetRound length'),
    ('float num3 = System.Math.Abs(userSelectedRange - BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((__reference_arithmetic((t99.Ranges + (m2 << 2))) + 32L))")));',
     f'float num3 = System.Math.Abs(userSelectedRange - baseZeroData2.Ranges[num]); {TAG}', 'SetRound element'),
    ('int num5 = __Rewind.Opaque<int>("__load4(__reference_arithmetic((t103.Ranges + 24L)))") + -1;',
     f'int num5 = baseZeroData3.Ranges.Length + -1; {TAG}', 'SetRound clamp'),
    (NOTE4, '', 'setter note'),
    (NL.join([NOTE6, 'int rangeIndex = _rangeIndex;']), 'int rangeIndex = _rangeIndex;', 'Range note'),
    (NL.join([NOTE6, 'ItemRoundDef property = null;', '_roundIndex = index;']), NL.join(['ItemRoundDef property = null;', '_roundIndex = index;']), 'SetRound note'),
], 'IMenuLinkableObject.BaseZeroData ranges')

patch('Footlong/Footlong/LinkedObjectMenuField_BaseZero.cs', [
    ('int num = __Rewind.Opaque<int>("__load4(__reference_arithmetic((t20.Ranges + 24L)))") + 1;',
     f'int num = baseZeroData2.Ranges.Length + 1; {TAG}: [Ranges + 0x18] + 1', 'UpdateRanges length'),
    (NL.join(['__Rewind.Note("2 part(s) of this method were not recovered: load: address without a typed base; a reference used as a number");', 'bool isBeingDestroyed = _isBeingDestroyed;']),
     'bool isBeingDestroyed = _isBeingDestroyed;', 'note'),
], 'LinkedObjectMenuField_BaseZero.UpdateRanges')
