"""Float values that the decompiler left as integer VALUES: six places. RUNTIME (four of them), systematic.

The machine code moves a float's bit pattern through an integer register (a select, a mask, a 64-bit move) and then
into a float register. Rewind kept the integer and C# converts it to float BY VALUE: pi (bits 0x40490FDB) becomes
1078530011.0. ILSpy marks such places with "Expected F4, but got I4" (58 comment lines in 20 files of this build);
52 were already repaired by earlier patches or are not defects (audit 2026-12-10, every site read). The rest:

  GrabPoint.AlignShapeOffset           the 180 degree flip of a flippable grab shape (reverse grip): the hand pose
                                       was turned by 1078530011 rad, about 148 degrees, so a knife held blade down sat
                                       crooked in the hand (player report 2026-12-10)
  RoomProfile.Entrance.Rotation        the yaw of a room entrance facing right / down / left (pi/2, pi, 3pi/2): used
                                       for the entrance's offset and the door hole cut into the room
  WearableMenuSlot.GetRotationAndFlatAxis   the +-90 degree turn of a wearable shown in a wearable menu slot
  Throwable (multi-grab sort)          the nearest-first comparison compared a bit pattern with a distance
  AABB3.GetEdges                       one corner of the twelfth edge (debug drawing only)
  MeleeBlade.OnDrawGizmosSelected      editor gizmo only

Nothing is quoted from the recovered code: the constants are found by their value, the declarations by name next to
them. Each replacement must match exactly the expected number of times.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #557)'
done = []


def load(rel):
    if not os.path.exists(path(rel)):
        print(f'557: {rel} not in the tree - skipped')
        return None
    s = read(rel)
    if TAG in s:
        print(f'557: {rel} already repaired')
        return None
    return s


def sub(s, rel, pattern, repl, count):
    out, n = re.subn(pattern, repl, s)
    if n != count:
        raise SystemExit(f'557: {rel}: {pattern!r}: expected {count}, found {n}')
    return out


def retype(s, rel, name, before):
    """the last `int <name>;` declaration before the position of `before` becomes float"""
    at = s.index(before)
    ms = [m for m in re.finditer(r'\bint ' + re.escape(name) + r';', s[:at])]
    if not ms:
        raise SystemExit(f'557: {rel}: no declaration of {name} before {before!r}')
    m = ms[-1]
    return s[:m.start()] + 'float ' + name + f'; {TAG}: a float all along (its bit patterns were kept as integer values)' + s[m.end():]


# ---- GrabPoint.AlignShapeOffset: the two masked pi bit patterns of the flip rotation
rel = 'Footlong/Footlong/GrabPoint.cs'
s = load(rel)
if s is not None:
    s = sub(s, rel, r'new Vector3\(([^\n;]+?) & 0x40490FDB, ([^\n;]+?) & 0x40490FDB\)\);',
            lambda m: f'new Vector3(System.BitConverter.Int32BitsToSingle({m.group(1)} & 0x40490FDB), '
                      f'System.BitConverter.Int32BitsToSingle({m.group(2)} & 0x40490FDB))); {TAG}: the masks select the BITS of pi (a 180 degree flip) or 0', 1)
    write(rel, s); done.append('GrabPoint flip')

# ---- RoomProfile.Entrance.Rotation: 3pi/2, pi, pi/2
rel = 'Footlong/Footlong/PCG/RoomProfile.cs'
s = load(rel)
if s is not None:
    s = retype(s, rel, 'num', 'num = 1083624420;')
    s = sub(s, rel, r'\bnum = 1083624420;', 'num = 4.712389f;', 1)
    s = sub(s, rel, r'\bnum = 1078530011;', 'num = 3.1415927f;', 1)
    s = sub(s, rel, r'\bnum = 1070141403;', 'num = 1.5707964f;', 1)
    write(rel, s); done.append('RoomProfile entrance yaw')

# ---- WearableMenuSlot.GetRotationAndFlatAxis: +-pi/2 in two locals
rel = 'Footlong/Footlong/WearableMenuSlot.cs'
s = load(rel)
if s is not None:
    s = retype(s, rel, 'num', 'num = 1070141403;')
    s = retype(s, rel, 'num2', 'num2 = -1077342245;')
    s = sub(s, rel, r'\bnum = 1070141403;', 'num = 1.5707964f;', 1)
    s = sub(s, rel, r'\bnum = -1077342245;', 'num = -1.5707964f;', 1)
    s = sub(s, rel, r'\bnum2 = 1070141403;', 'num2 = 1.5707964f;', 1)
    s = sub(s, rel, r'\bnum2 = -1077342245;', 'num2 = -1.5707964f;', 1)
    write(rel, s); done.append('WearableMenuSlot turn')

# ---- Throwable: the multi-grab distance comparison
rel = 'Footlong/Footlong/Throwable.cs'
s = load(rel)
if s is not None:
    s = sub(s, rel, r'\(\(float\)\(long\)\(uint\)BitConverter\.SingleToInt32Bits\((\w+\.distSqr)\)\)\.CompareTo\(([^\n;]+?)\);',
            lambda m: f'{m.group(1)}.CompareTo({m.group(2)}); {TAG}: the distance itself (it only passed through an integer register)', 1)
    write(rel, s); done.append('Throwable multi-grab sort')

# ---- AABB3.GetEdges: the twelfth edge's first corner
rel = 'Footlong/Habrador_Computational_Geometry/AABB3.cs'
s = load(rel)
if s is not None:
    s = sub(s, rel, r'(\.p1 = new MyVector3\(x, y, )num5\);', lambda m: f'{m.group(1)}BitConverter.Int32BitsToSingle(num5)); {TAG}', 1)
    write(rel, s); done.append('AABB3 edge')

# ---- MeleeBlade.OnDrawGizmosSelected (editor only)
rel = 'Footlong/Footlong/MeleeBlade.cs'
s = load(rel)
if s is not None:
    s = retype(s, rel, 'num8', 'num8 = 1070141403;')
    s = sub(s, rel, r'\bnum8 = 1070141403;', 'num8 = 1.5707964f;', 1)
    s = sub(s, rel, r'\bnum8 = -1077342245;', 'num8 = -1.5707964f;', 1)
    write(rel, s); done.append('MeleeBlade gizmo')

print('557: float constants kept as integer values: ' + (', '.join(done) if done else 'nothing to do'))
