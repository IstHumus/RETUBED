"""LevelLayoutCreatorBitmap: the "Wishlist" level, a hallway maze drawn from a bitmap (see port/REPAIRS.md #203). RUNTIME.
After 069 and 105.

Used by FLevel_Wishlist ("Wishlist", availableInLevelSelect = true, no unlock flag: a free-play level). Its layout reads
a texture: every pixel with red > 10 is a cell to fill, then random walks (randomWalkLength steps) carve hallways
through those cells; PreBakeHallLighting puts a HallLight on every hall cell whose pixel is not near-black.
* CreateLevelLayout's pixel scan (MoveNext 0x4F95E60, 0x4F962A8..0x4F96348): `if (CreateHall(x, y))
  cellsToFill.Add(new Vector2Int(x, y))` - nothing on the false path. Rewind's `list2 = __Rewind.Reference<List<...>>(
  flag ? 1 : 0)` is a dead register move (list2 is never read) and threw on the first pixel that is not a hall. Both
  loops compare with bitmap.width (+0x10, `ldrsw x9, [x8, #0x10]` at 0x4F962B0 and 0x4F9633C) - kept as compiled.
* the random walk (0x4F96470..0x4F96508): cellsToFill.Remove(current) (List.Remove 0x6DB21BC), then
  RandomWalk(out next, false, ...) / RandomWalk(out next, true, ...). The calls pass no receiver: x0 still holds
  Remove's bool (resp. the first RandomWalk's), which Rewind turned into `__Rewind.Reference<LevelLayoutCreatorBitmap>(
  ... ? 1 : 0)`. RandomWalk (0x4F959F8) never reads its `this`; the receiver is the creator (as for WriteHallway,
  which gets x0 = x20 = <>4__this). Same in CanMove (0x4F95944 -> CreateHall at 0x4F959C4, x0 = Contains' bool).
* PreBakeHallLighting (0x4F96B38, 0x4F96E88..0x4F96EB8): the pixel's Color32 to the HallLight's color (+0x20): the
  four bytes (lane shifts 0 / 8 / 16 / 24 - the d8 constant at 0x19AD9E8 is {-16, -24} for ushl), masked to 0xFF,
  converted and divided by 255f (0x437F0000) - Color32's implicit conversion to Color: `hallLight.color = color`.
  Rewind could not model the two NEON instructions (0x2EA84400 ushl, 0x2F07B7E0 bic) and left three placeholders.
The rest was checked: the scan, the walk (path list created per walk, never filled - CanMove's Contains is always
false, as compiled), the debug-step log ("unfilled: " + count) and await, layout.rooms = new list, progress 1, the
catch (state -2, <>8__1 cleared, SetException); WriteHallway (0x4F95BAC: both cells set to Hallway, tileset
hallProfile, edges |= OffsetToByteDirection(other - this) << 4) and RandomWalk match the source.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LevelLayoutCreatorBitmap.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('203: LevelLayoutCreatorBitmap not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #203)'
if _resolve(s, TAG) in s:
    print('203: already applied'); sys.exit(0)


def one(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'203: {what}: {s.count(_resolve(s, old))} matches')
    s = s.replace(_resolve(s, old), new)


# 1. the pixel scan's false path: a dead register move
one(_anchor('A1:181:5:0:106:32f5664cefd0dfa2:ecc0e3e4e6d3407cd804da70:9c6db21d8afd65e96e35a965'), f'''									{TAG}: the false path does nothing (Rewind's dead `list2 = Reference(flag)` move dropped)
''', 'pixel scan false path')  # anchor: 5 line(s) of LevelLayoutCreatorBitmap.cs, CG_CreateLevelLayout_d__11.MoveNext

# 2. the random walk's receivers
one(_anchor('A1:226:1:0:191:60a9bab4b7e28e9b:60a9bab4b7e28e9bf031ffab:60a9bab4b7e28e9bf031ffab'),  # anchor: 1 line(s) of LevelLayoutCreatorBitmap.cs, CG_CreateLevelLayout_d__11.MoveNext
    f'''									CG__8__1.cellsToFill.Remove(item2); {TAG}: Remove(current), then RandomWalk on the creator
									bool flag2 = levelLayoutCreatorBitmap.CG_CreateLevelLayout_g__RandomWalk_11_2(out next, false, ref CG__8__1, ref obj); {TAG}''',
    'first RandomWalk')
one(_anchor('A1:241:1:0:152:0c7cf14ce139090f:0c7cf14ce139090f911a5d28:0c7cf14ce139090f911a5d28'),  # anchor: 1 line(s) of LevelLayoutCreatorBitmap.cs, CG_CreateLevelLayout_d__11.MoveNext
    f'''									if (levelLayoutCreatorBitmap.CG_CreateLevelLayout_g__RandomWalk_11_2(out next, true, ref CG__8__1, ref obj)) {TAG}: the receiver is the creator''',
    'second RandomWalk')

# 3. CanMove's CreateHall receiver
one(_anchor('A1:608:1:0:166:db6461f25740d76a:db6461f25740d76abe71e2ff:db6461f25740d76abe71e2ff'),  # anchor: 1 line(s) of LevelLayoutCreatorBitmap.cs, CG_PreBakeHallLighting_d__12.CG_CreateLevelLayout_g__CanMove_11_1
    f'''			if (canConnectToExisting && CG_CreateLevelLayout_g__CreateHall_11_0(cell.x, cell.y, ref P_2)) {TAG}: the receiver is this''',
    'CanMove CreateHall')

# 4. PreBakeHallLighting: the light's color is the pixel's
i = s.find(_resolve(s, _anchor('A1:439:1:0:71:9f0bb16eeb48b6d3:9f0bb16eeb48b6d338f2fa2a:9f0bb16eeb48b6d338f2fa2a')))  # anchor: 1 line(s) of LevelLayoutCreatorBitmap.cs, CG_PreBakeHallLighting_d__12.MoveNext
end_line = _anchor('A1:444:1:0:40:99d75f5313e22806:99d75f5313e228060e2d5a85:85c556b5b9845824c38412f6')  # anchor: 1 line(s) of LevelLayoutCreatorBitmap.cs, CG_PreBakeHallLighting_d__12.MoveNext
j = s.find(_resolve(s, end_line), i)
if i < 0 or j < 0 or s.count('__struct_bits(t109)') != 3: raise SystemExit('203: hall light color not found')
j = s.find('\n', j) + 1
block = s[i:j]
if block.count('\n') != 6: raise SystemExit(f'203: hall light color block has {block.count(chr(10))} lines')
s = s[:i] + f'''												hallLight.color = color; {TAG}: Color32 -> Color (bytes / 255f, NEON at 0x4F96E88)
''' + s[j:]
write(P, s)
print('203: LevelLayoutCreatorBitmap (pixel scan, random-walk receivers, CanMove, hall light color)')
