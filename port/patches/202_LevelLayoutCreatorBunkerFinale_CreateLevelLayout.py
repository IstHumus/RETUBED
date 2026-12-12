"""LevelLayoutCreatorBunkerFinale.CreateLevelLayout: the Bridge (finale) level's layout (see port/REPAIRS.md #202).
RUNTIME. After 069 (which moved the CreateHall kick-off into the display class) and 108.

Used by FLevel_Bunker6_Bridge (the campaign's last level; availableInLevelSelect = false). The layout is three rooms
in a line - start at (0, 0), lounge at Vector2.up * roomSpacing, end at Vector2.up * roomSpacing * 2, both rotated 2 -
pushed apart, compressed, then joined by two halls. Two gaps stopped it:
* the end room's vertical position (MoveNext 0x4F978C4, at 0x4F98188..0x4F981BC): this.layout (+0x118) .layers (+0x18)
  element Length - 1 (`add x9, -1<<32, len<<32; add x8, x8, x9 asr #29`, +0x20) .verticalPosition (+0x18), the fourth
  argument (w2) of LevelLayoutUtils.CreateRoomPlan - the last layer's vertical position, as in Stilts (#200).
* the CreateHall local function's completion (<>c__DisplayClass16_0.<<CreateLevelLayout>g__CreateHall|0>d.MoveNext
  0x4F975BC): `state = -2; builder.SetResult()` (bl 0x4BEFBB0 at 0x4F97764, the non-generic
  AwaitableAsyncMethodBuilder's SetResult - Rewind's `__native_0x4BDFB20`, #004) and the catch's
  `state = -2; builder.SetException(e)` (bl 0x4BEFAE0 at 0x4F97880, `__native_0x4BDFA50`). #004 resolves these
  globally but skipped this state machine (#069 moved it into the display class, and its catch has no variable).
  Both were __Rewind.Effect calls that throw: the first hall threw on completion, so no Bridge layout finished.
The rest of the state machine (already inside Roslyn's try/catch) was checked: the values carried across awaits are
fields (<layer>5__3, <roomBufferSize>5__4, <random>5__2, <>8__1), progress 0 / 0.625 / 1, DepenetrateRooms /
CompressRooms with roomPadding * 2 + 1, CreateHall(start, lounge) then CreateHall(lounge, end); CreateHall itself
ignores CreateHallway's result (no patrol halls in the finale), as compiled.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LevelLayoutCreatorBunkerFinale.cs')
if not os.path.exists(path(P.replace(os.sep, '/'))):
    print('202: LevelLayoutCreatorBunkerFinale not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #202)'
if TAG in s:
    print('202: already applied'); sys.exit(0)


def one(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'202: {what}: {s.count(old)} matches')
    s = s.replace(old, new)


one('''levelLayoutCreatorBunkerFinale.endRoom = LevelLayoutUtils.CreateRoomPlan(profile3, worldPosition2, level, __Rewind.Opaque<int>("__load4((__load8(__address((__address(__reference_arithmetic((t165 + (((conv.u8(t165.Length) << 32) + -4294967296L) >> 29)))) + 32L))) + 24L))"), 2);''',
    f'''levelLayoutCreatorBunkerFinale.endRoom = LevelLayoutUtils.CreateRoomPlan(profile3, worldPosition2, level, layers[layers.Length - 1].verticalPosition, 2); {TAG}: the last layer's verticalPosition''',
    'end room vertical position')

# CreateHall's completion (inside the display class's nested state machine)
d = s.find(_resolve(s, _anchor('A1:37:1:3:57:0e20d8f6defaf4db:0e20d8f6defaf4db4742936b:6ad0072fb03255481a5e2fe8')))  # anchor: 1 line(s) of LevelLayoutCreatorBunkerFinale.cs, CG_CG_CreateLevelLayout_g__CreateHall_0_d
if d < 0: raise SystemExit('202: CreateHall state machine not found')
old_catch = '''					catch (System.Exception)
					{
						CG__1__state = -2;
						__Rewind.Effect("__native_0x4BDFA50(&this.<>t__builder, 0d, e26, 0d, 0L, 0d, 0L, 0d)");
						return;
					}
					CG__1__state = -2;
					__Rewind.Effect("__native_0x4BDFB20(&this.<>t__builder, '''
i = s.find(old_catch, d)
if i < 0 or s.count(old_catch) != 1: raise SystemExit('202: CreateHall completion not found')
j = s.find('\n', i + len(old_catch)) + 1
s = s[:i] + f'''					catch (System.Exception CG_ex)
					{{
						CG__1__state = -2;
						CG__t__builder.SetException(CG_ex); {TAG}: 0x4BEFAE0 (Rewind __native_0x4BDFA50)
						return;
					}}
					CG__1__state = -2;
					CG__t__builder.SetResult(); {TAG}: 0x4BEFBB0 (Rewind __native_0x4BDFB20)
''' + s[j:]
write(P, s)
print('202: LevelLayoutCreatorBunkerFinale.CreateLevelLayout (end room layer, CreateHall completion)')
