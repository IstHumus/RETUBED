"""LevelLayoutCreatorLoop.CreateLevelLayout: the Offices level's layout (see port/REPAIRS.md #201). RUNTIME.
After 069 (hand edits of this state machine) and 108.

Used by FLevel_Bunker2_Offices (campaign level 2, also in the daily-run pool) and two developer levels (FLevel_AntonTest1,
FLevel_Nathan_Test). Its state machine (MoveNext 0x4FA5FA4, <CreateLevelLayout>d__38) builds a ring of loop rooms
and then hangs side paths off it; the side-path loop's call threw on every Offices layout:
* the side path's preferred direction (0x4FA7230..0x4FA723C): `ldr x8, [x26]; ldr x8, [x8, #0xb8]; ldp s1, s2, [x8]`
  - static field +0x0 of the class in slot 0xA3C38B0, the slot the start-room call reads Vector2.down from (+0x18,
  0x4FA6CDC) and the end-room call Vector2.zero (+0x0, 0x4FA6DF8); rewind_dump: Vector2 zeroVector 0x0, downVector
  0x18. So the side paths go `CreateSidePath(profile, sideCheckpointProbability, Vector2.zero, out _)`: no preferred
  direction (the local function then scores every loop room 0 plus noise, -1 if it already has a side path).
* (silent, no marker) the side room's RoomProfile: op_Implicit of ExternalReference<RoomProfile> (0x65C62D8 at
  0x4FA7204, result x21 = the call's endRoomProfile argument) was written `object endRoomProfile = externalReference2`
  and cast back with `(RoomProfile)endRoomProfile` - a boxed ExternalReference cast to RoomProfile: InvalidCastException
  on the first side path even with the placeholder gone.
* the method's catch (Rewind: "exception handling not reconstructed: the landing pads of one try region set up
  registers differently"): the outer landing pads (-> 0x4FA8D28) catch System.Exception, set state -2, null <>8__1
  (+0x40) and call the builder's SetException (0x708C108) - Roslyn's async lowering. The two foreach finally blocks
  (the hallway-grow pass) only dispose the enumerators (no observable effect); they are not rebuilt.
Checked against the machine code as well: <>c__DisplayClass38_0.<CreateLevelLayout>g__CreateSidePath|0 (0x4FA588C:
score = dot(preferredDir, node / loopRadius) (0 when preferredDir is zero), -1 when the room already has a side path,
+ Value * 0.25; the best room gets an optional checkpoint room (Value < checkpointProbability) then the end room,
both one roomSpacing further out along normalize(node + InsideUnitCircle * 0.2)), the loop ring's angle
((i - 0.5) / n * PI * 2), the four progress reports (0, 0.625, 0.75, 1); every value carried across an await is a
field (<s>5__3, <otherSidePathCount>5__2, <>8__1).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LevelLayoutCreatorLoop.cs')
if not os.path.exists(path(P.replace(os.sep, '/'))):
    print('201: LevelLayoutCreatorLoop not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #201)'
if TAG in s:
    print('201: already applied'); sys.exit(0)


def one(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'201: {what}: {s.count(old)} matches')
    s = s.replace(old, new)


# 1. the side path's preferred direction: Vector2.zero
i = s.find(_resolve(s, _anchor('A1:425:1:5:76:8a9d73bc2c9448da:8a9d73bc2c9448da741c517b:c9de56d44deb915de35ced21')))  # anchor: 1 line(s) of LevelLayoutCreatorLoop.cs, CG_CreateLevelLayout_d__38.MoveNext
if i < 0 or s.count(_resolve(s, _anchor('A1:425:1:18:62:8a9d73bc2c9448da:8a9d73bc2c9448da741c517b:5ea8f40439c1c5a6a9401914'))) != 1: raise SystemExit('201: static load not found')  # anchor: 1 line(s) of LevelLayoutCreatorLoop.cs, CG_CreateLevelLayout_d__38.MoveNext
ls = s.rfind('\n', 0, i) + 1
ind = s[ls:i]
old = (ind + 'long num37 = __Rewind.Opaque<long>("__load8((__load8(173627240L) + 184L))");\n'
       + ind + 'Vector2 preferredDir = new Vector2(BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4(t392)")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t392 + 4L))")));\n')
if not s.startswith(old, ls): raise SystemExit('201: preferredDir lines not as expected')
s = s[:ls] + ind + f'Vector2 preferredDir = Vector2.zero; {TAG}: Vector2 static +0x0 (zeroVector)\n' + s[ls + len(old):]

# 2. the side room's profile: ExternalReference<RoomProfile> -> RoomProfile through op_Implicit (0x65C62D8 at
#    0x4FA7204, result x21 = the local function's endRoomProfile). Rewind did not know the instantiation and boxed the
#    struct into `object`; the later `(RoomProfile)` cast of the boxed ExternalReference threw InvalidCastException.
one('''object endRoomProfile = externalReference2;''',
    f'''RoomProfile endRoomProfile = externalReference2; {TAG}: ExternalReference<RoomProfile>.op_Implicit (was boxed into object)''',
    'side room profile')
one('''CreateSidePath((RoomProfile)endRoomProfile, sideCheckpointProbability, preferredDir, out endRoomPlan);''',
    '''CreateSidePath(endRoomProfile, sideCheckpointProbability, preferredDir, out endRoomPlan);''',
    'side path call')

# 3. the outer catch of the async lowering, around everything but the local function
d = s.find(_resolve(s, _anchor('A1:58:1:2:62:9edba78022f36e1b:9edba78022f36e1b3e4b1a9c:17ce34ac62087b867ef11699')))  # anchor: 1 line(s) of LevelLayoutCreatorLoop.cs, CG_CreateLevelLayout_d__38
if d < 0: raise SystemExit('201: state machine not found')
end_sm = _block_end(s, s.index('{', d))
a = s.find('\t\t\t\tAwaitable.Awaiter awaiter2;\n', d)
b_mark = _anchor('A1:690:2:0:42:6818ef90f8457ac3:980b77c54b8540e7c6cfc82c:ad1f33c32d7520ae3ff5885b')  # anchor: 2 line(s) of LevelLayoutCreatorLoop.cs, CG_CreateLevelLayout_d__38.MoveNext
b = s.find(_resolve(s, b_mark), d)
if a < 0 or b < 0 or b > end_sm or s.count(_resolve(s, b_mark)) != 1: raise SystemExit('201: try bounds not found')
b += len('\t\t\t\tgoto IL_07e4;\n')
body = s[a:b].rstrip('\n')
body = '\n'.join(('\t' + l) if l.strip() else l for l in body.split('\n'))
s = s[:a] + f'''				try {TAG}: Roslyn's outer catch (landing pads -> 0x4FA8D28)
				{{
{body}
				}}
				catch (Exception CG_ex)
				{{
					CG__1__state = -2;
					CG__8__1 = null;
					CG__t__builder.SetException(CG_ex);
					return;
				}}
''' + s[b:]
write(P, s)
print('201: LevelLayoutCreatorLoop.CreateLevelLayout (side-path direction, outer catch)')
