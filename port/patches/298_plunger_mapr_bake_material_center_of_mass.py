"""Four small lifts: certification plunger dead zone, Mapr display sprite, baking material swap, CenterOfMass
(see port/REPAIRS.md #298). RUNTIME.

1. CertificationPlungerInteraction.Update (0x4CCD2B4; 0x4CCD5E8..0x4CCD610): the plunger travel `t` gets a 0.2 dead
   zone: `s7 = 0 - t; cset w8, lt; ldr s16, [0x19ADD60 + w8 * 4]` with the table {0.2f, -0.2f} (0x3E4CCCCD,
   0xBE4CCCCD), `fcsel hi` on |0 - t| > 0.2 (0x19AE5B8). Rewind left the table load as an opaque. Repaired:
   `(!(0f <= 0f - t)) ? -0.2f : 0.2f` (`lt` / `!(<=)` are both true for NaN, like the original).
2. Mapr.UpdateDisplay (0x4EACE5C): the noise and loading frames are `noiseSprites[Math.Mod(...)]` (0x4EAD140..
   0x4EAD158: bounds check against [array+0x18], element at array + i * 8 + 0x20) and `loadingSprites[n % len]`
   (0x4EAD1E8..0x4EAD1FC, joins at 0x4EAD158). Rewind indexed `ref array[i + -4]` and loaded +32 as an opaque.
3. MaterialSwapWhenBaking.UpdateMat (0x4D9B4D8): sharedMaterials[materialIndex] = the field at this + 0x38 / 0x30 /
   0x20 by bakingReflections / baking, i.e. reflectionBakeMaterial (0x38), bakeMaterial (0x30), defaultMaterial
   (0x20) (field offsets from the dump). Rewind left the field select as an address opaque.
4. PhysicsUtility.CenterOfMass(Pose, IEnumerable<Collider>) (0x4E02534): `__store1(m45, 1)` is IL2CPP's lazy
   metadata-initialization flag (0x4E028EC: ldrb [x19+0x45E]; cbnz; bl 0x48A1130; strb w29 (1), [x19+0x45E]) - the
   same bookkeeping as at 0x4E025D4 - with no C# counterpart. Removed.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #298)'


def patch(P, subs, note_prefixes, what):
    if not os.path.exists(path(P)):
        print(f'298: {P} not in this tree'); return
    s = read(P)
    if TAG in s:
        print(f'298: {P} already applied'); return
    for old, new in subs:
        if isinstance(old, re.Pattern):      # found by shape: (regex, function of the match)
            n = len(old.findall(s))
            if n != 1: raise SystemExit(f'298: {P} x{n}: {old.pattern[:70]}')
            s = old.sub(new, s)
            continue
        if s.count(old) != 1: raise SystemExit(f'298: {P} x{s.count(old)}: {old.strip()[:70]}')
        s = s.replace(old, new)
    lines = s.split('\n')
    for pre in note_prefixes:
        k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(pre)]
        if len(k) != 1: raise SystemExit(f'298: {P} note x{len(k)}: {pre[:60]}')
        del lines[k[0]]
    write(P, '\n'.join(lines))
    print(f'298: {what}')


# The table's address is read-only data: it moves with every build and is not in the build map (000 maps code
# addresses and metadata slots only), and the temporaries renumber, so the load is found by its shape; `t` is the
# local of the |0 - t| <= 0.2 test in front of it. (v200596: the table is at 0x19B0D48, same contents.)
patch('Footlong/Footlong/CertificationPlungerInteraction.cs', [(
    re.compile(r'\(System\.Math\.Abs\(0f - (\w+)\) <= 0\.2f\) \? 0f : \(\1 \+ BitConverter\.Int32BitsToSingle\('
               r'__Rewind\.Opaque<int>\("__load4\(\(\(conv\.u8\(!\(\(0f <= \(0f - \w+\)\)\)\) << 2\) \+ (\d+)L\)\)"\)\)\)\);\n'),
    lambda m: (f'(System.Math.Abs(0f - {m[1]}) <= 0.2f) ? 0f : ({m[1]} + ((!(0f <= 0f - {m[1]})) ? -0.2f : 0.2f))); '
               f'{TAG}: table 0x{int(m[2]):X} = {{0.2f, -0.2f}}, index (0 - t < 0)\n'))],
    ['__Rewind.Note("1 part(s) of this method were not recovered: load: address without a typed base");'],
    'CertificationPlungerInteraction.Update dead zone')

# Mapr: found by shape (temporaries, locals and IL labels renumber); the sprite local is the one the opaque wrote.
_mapr = {}


def _mapr_join(m):
    _mapr['sprite'] = m[2]
    return f'{m[1]}goto {m[3]}; {TAG}: the element load (array + i * 8 + 0x20) is in the two branches\n'


patch('Footlong/Footlong/Mapr.cs', [(
    re.compile(r'(\t+)(\w+) = __Rewind\.Opaque<Sprite>\("__load8\(\(\w+ \+ 32L\)\)"\);\n\t+goto (IL_\w+);\n'), _mapr_join), (
    re.compile(r'ref Sprite (\w+) = ref (\w+)\[(Math\.Mod\(\(int\)\w+, noiseSprites\.Length\)) \+ -4\];\n'),
    lambda m: f'{_mapr["sprite"]} = {m[2]}[{m[3]}]; {TAG}: 0x4EAD140..0x4EAD158\n'), (
    re.compile(r'(?<=\t)\w+ = ref (\w+)\[((\w+) - \3 / (\w+) \* \4) \+ -4\];\n'),
    lambda m: f'{_mapr["sprite"]} = {m[1]}[{m[2]}]; {TAG}: 0x4EAD1E8..0x4EAD1FC\n')], ['__Rewind.Note("2 part(s) of this method were not recovered: load: indexed access through a ref; address computation: indexed access through a ref");'],
    'Mapr.UpdateDisplay sprites')

patch('Footlong/Footlong/MaterialSwapWhenBaking.cs', [(
    '''					sharedMaterials[materialIndex] = __Rewind.Opaque<Material>("__load8(__address(__reference_arithmetic((this + (!(this.bakingReflections) ? (!(this.baking) ? 32L : 48L) : 56L)))))");
''', f'''					sharedMaterials[materialIndex] = ((!bakingReflections) ? ((!baking) ? defaultMaterial : bakeMaterial) : reflectionBakeMaterial); {TAG}: this + 0x20 / 0x30 / 0x38
''')], ['__Rewind.Note("3 part(s) of this method were not recovered: load: indexed access into Footlong.MaterialSwapWhenBaking;'],
    'MaterialSwapWhenBaking.UpdateMat')

patch('Footlong/Footlong/PhysicsUtility.cs', [(
    re.compile(r'(\t+)__Rewind\.Effect\("__store1\(conv\.u8\(m\d+\), 1\)"\);\n\t+(\w+ = \w+;)\n'),
    lambda m: f'{m[1]}{m[2]} {TAG}: the removed store was IL2CPP\'s metadata-init flag (0x4E028EC..0x4E028FC)\n')],
    ['__Rewind.Note("4 part(s) of this method were not recovered: load: absolute address 0x'],
    'PhysicsUtility.CenterOfMass metadata flag')
