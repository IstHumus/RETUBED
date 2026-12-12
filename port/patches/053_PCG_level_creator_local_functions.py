"""Footlong PCG level creators: local functions Rewind's source writer dropped (see port/REPAIRS.md #053).

CreateLevelLayout's local functions live in its closure class (`<>c__DisplayClassNN_0.<CreateLevelLayout>g__X|N`).
Rewind recovered their bodies (they are in its rebuilt Footlong.dll), but the C# writer either dropped them
(Habs, Stilts) or re-inlined them as local functions inside the state machine's MoveNext, out of scope of some of the
calls (SimpleBranch, Linear2Layer): CS0103 at every call. They were decompiled from the rebuilt Footlong.dll with
ILSpy's engine (Rewind's own ICSharpCode.Decompiler, local-function/async transforms off) and are written here as
closure-class methods; the state machines call them through their closure field `CG__8__1`.

The async CreateHall (Habs, Stilts) awaits one call only in debug-step mode, an IL2CPP-internal native function that
returns an Awaitable (Rewind: unidentified 0x4BEEDD4, 64 sites, all `debugStep` pauses) -> `Awaitable.NextFrameAsync()`
(inferred: a one-frame pause for the level-generation debugger).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, _block_end, gamever

P = 'Footlong/Footlong/PCG/'
MARK = '// Port (port/REPAIRS.md #053)'

HALL_ASYNC = '''
			{mark}: dropped by the source writer, decompiled from Rewind's rebuilt Footlong.dll
			internal async Awaitable CG_CreateLevelLayout_g__CreateHall_{n}(LevelLayout.Layer layer, RoomPlan roomA, RoomPlan roomB, HallwayTileset tileset)
			{{
				LevelLayoutUtils.HallwayCost costFunction = new LevelLayoutUtils.HallwayCost(layer.grid, CG__4__this.hallShaping.condensatino, tileset);
				if (LevelLayoutUtils.CreateHallway(layer, roomA, roomB, tileset, overwriteTileset: false, out List<Vector2Int> path, costFunction, CG__4__this.hallShaping.straightness))
				{{
					RoomPlan startRoom = CG__4__this.startRoom;
					if (roomA != startRoom && roomB != startRoom)
					{{
						CG__4__this.patrolHalls.Add(new LevelLayoutUtils.PatrolHall(layer, path));
					}}
				}}
				if (debugStep)
				{{
					await Awaitable.NextFrameAsync(); // inferred: IL2CPP-internal native call returning an Awaitable
				}}
			}}
'''

ADD = {
    'LevelLayoutCreatorHabs.cs': ('CG__c__DisplayClass35_0', HALL_ASYNC.format(mark=MARK, n=1) + f'''
			{MARK}
			internal RoomPlan CG_CreateLevelLayout_g__CreateVerticalConnectorRoom_0(Vector2 position, LevelLayout.Layer layer)
			{{
				RoomPool asset = CG__4__this.verticalRoomPool.GetAsset();
				RoomProfile profile = asset.GetRoomLessRepetition(random.Int, CG__4__this.layout.rooms);
				int verticalPosition = LevelLayoutUtils.FindGoodVerticalPosForRoom(profile, new int[2]
				{{
					layer.verticalPosition,
					layer.verticalPosition - CG__4__this.layerSpacing
				}}, random.Int);
				LevelProfile level = CG__4__this.profile;
				RoomPlan roomPlan = LevelLayoutUtils.CreateRoomPlan(profile, position, level, verticalPosition, random.Range(0, 4));
				CG__4__this.layout.rooms.Add(roomPlan);
				return roomPlan;
			}}
''', {'CreateHall': 'CG_CreateLevelLayout_g__CreateHall_1', 'CreateVerticalConnectorRoom': 'CG_CreateLevelLayout_g__CreateVerticalConnectorRoom_0'}),
    'LevelLayoutCreatorStilts.cs': ('CG__c__DisplayClass35_0', HALL_ASYNC.format(mark=MARK, n=0),
                                    {'CreateHall': 'CG_CreateLevelLayout_g__CreateHall_0'}),
    'LevelLayoutCreatorSimpleBranch.cs': ('CG__c__DisplayClass31_0', f'''
			{MARK}
			internal void CG_CreateLevelLayout_g__CreateHall_0(RoomPlan roomA, RoomPlan roomB, bool isStartHall)
			{{
				HallwayTileset tileset = CG__4__this.halls.defaultTileset;
				if (LevelLayoutUtils.CreateHallway(mainLayer, roomA, roomB, tileset, overwriteTileset: true, out List<Vector2Int> path, hallCost, CG__4__this.hallShaping.straightness))
				{{
					if (isStartHall)
					{{
						CG__4__this.startHallCoords.AddRange(path);
						return;
					}}
					CG__4__this.patrolHalls.Add(new LevelLayoutUtils.PatrolHall(mainLayer, path));
				}}
			}}
''', {'CreateHall': 'CG_CreateLevelLayout_g__CreateHall_0'}) if gamever.VERSION == gamever.LEGACY else
    # v200584: closure class renumbered (33_0); a start hall is now also a patrol hall unless noHallEnemiesNearStart
    # (decompiled with _analysis/tools/ilx from v200584's rebuilt Footlong.dll)
    ('CG__c__DisplayClass33_0', f'''
			{MARK}
			internal void CG_CreateLevelLayout_g__CreateHall_0(RoomPlan roomA, RoomPlan roomB, bool isStartHall)
			{{
				HallwayTileset tileset = CG__4__this.halls.defaultTileset;
				if (!LevelLayoutUtils.CreateHallway(mainLayer, roomA, roomB, tileset, overwriteTileset: true, out List<Vector2Int> path, hallCost, CG__4__this.hallShaping.straightness))
				{{
					return;
				}}
				if (isStartHall)
				{{
					CG__4__this.startHallCoords.AddRange(path);
					if (CG__4__this.noHallEnemiesNearStart)
					{{
						return;
					}}
				}}
				CG__4__this.patrolHalls.Add(new LevelLayoutUtils.PatrolHall(mainLayer, path));
			}}
''', {'CreateHall': 'CG_CreateLevelLayout_g__CreateHall_0'}),
    'LevelLayoutCreatorLinear2Layer.cs': ('CG__c__DisplayClass44_0', f'''
			{MARK}
			internal void CG_CreateLevelLayout_g__CreateLinearRooms_0(RoomPool pool, LevelLayout.Layer layer, List<RoomPlan> roomPlans)
			{{
				for (int i = 0; CG__4__this.linearRoomCount > i; i++)
				{{
					float linearLateralRandom = CG__4__this.linearLateralRandom;
					float x = random.Range(linearLateralRandom * -0.5f, linearLateralRandom * 0.5f);
					float roomSpacing = CG__4__this.roomSpacing;
					RoomProfile profile = pool.GetRoomLessRepetition(random.Int, CG__4__this.layout.rooms);
					LevelProfile level = CG__4__this.profile;
					RoomPlan item = LevelLayoutUtils.CreateRoomPlan(profile, new Vector2(x, roomSpacing * (float)i), level, layer.verticalPosition, random.Range(0, 4));
					roomPlans.Add(item);
					CG__4__this.layout.rooms.Add(item);
				}}
			}}

			{MARK}
			internal RoomPlan CG_CreateLevelLayout_g__CreateLayerConnectionRoom_1(int linearIndex, int direction)
			{{
				if (linearIndex >= 0 && CG__4__this.linearRoomCount > linearIndex)
				{{
					Vector2Int position = CG__4__this.upperRooms[linearIndex].position;
					Vector2 vector = LevelLayoutUtils.GridCoordToWorldPos2D(position, CG__4__this.layout.cellSize);
					Vector2Int offset = LevelLayoutUtils.DirectionToOffset(direction);
					Vector2 insideUnitCircle = random.InsideUnitCircle;
					float roomSpacing = CG__4__this.roomSpacing;
					RoomPool asset = CG__4__this.levelConnectRoomPool.GetAsset();
					RoomProfile profile = asset.GetRoomLessRepetition(random.Int, CG__4__this.layout.rooms);
					int[] array = new int[2];
					array[1] = CG__4__this.lowerLayerHeight;
					int verticalPosition = LevelLayoutUtils.FindGoodVerticalPosForRoom(profile, array, random.Int);
					Vector2 worldPosition = new Vector2(vector.x + (insideUnitCircle.x * 0.25f + (float)offset.x) * roomSpacing, vector.y + (insideUnitCircle.y * 0.25f + (float)offset.y) * roomSpacing);
					RoomPlan roomPlan = LevelLayoutUtils.CreateRoomPlan(profile, worldPosition, levelProfile, verticalPosition, random.Range(0, 4));
					CG__4__this.layout.rooms.Add(roomPlan);
					return roomPlan;
				}}
				throw new ArgumentOutOfRangeException("linearIndex");
			}}

			{MARK}
			internal void CG_CreateLevelLayout_g__CreateHall_2(LevelLayout.Layer layer, RoomPlan roomA, RoomPlan roomB, HallwayTileset tileset)
			{{
				LevelLayoutUtils.HallwayCost costFunction = new LevelLayoutUtils.HallwayCost(layer.grid, CG__4__this.hallShaping.condensatino, tileset);
				if (LevelLayoutUtils.CreateHallway(layer, roomA, roomB, tileset, overwriteTileset: false, out List<Vector2Int> path, costFunction, CG__4__this.hallShaping.straightness))
				{{
					RoomPlan startRoom = CG__4__this.startRoom;
					if (startRoom != roomA && startRoom != roomB)
					{{
						CG__4__this.patrolHalls.Add(new LevelLayoutUtils.PatrolHall(layer, path));
					}}
				}}
			}}
''', {'CreateHall': 'CG_CreateLevelLayout_g__CreateHall_2', 'CreateLinearRooms': 'CG_CreateLevelLayout_g__CreateLinearRooms_0',
      'CreateLayerConnectionRoom': 'CG_CreateLevelLayout_g__CreateLayerConnectionRoom_1'}),
}

n = 0
for fn, (dc, members, calls) in ADD.items():
    s = read(P + fn)
    if MARK in s:
        print(f'053: {fn} already applied'); continue
    # 1. drop the re-inlined local function definitions (they are replaced by the closure methods)
    for name in calls:
        while True:
            m = re.search(r'(?m)^[ \t]*(?:\[[^\n]*\]\s*)*(?:void|RoomPlan|Awaitable) ' + name + r'\([^\n]*\)\s*\n[ \t]*\{', s)
            if not m: break
            line0 = s.rfind('\n', 0, m.start()) + 1
            # attribute lines right above ([AsyncStateMachine(...)])
            while True:
                p = s.rfind('\n', 0, line0 - 1) + 1
                if s[p:line0].strip().startswith('['): line0 = p
                else: break
            end = _block_end(s, m.end() - 1)
            if s.startswith('\n', end): end += 1
            s = s[:line0] + s[end:]
            # a label that only had the local function after it needs an (empty) statement
            s = re.sub(r'(?m)^([ \t]*\w+:)\n([ \t]*\})', r'\1;\n\2', s)
    # 2. bare calls -> through the closure field
    for name, target in calls.items():
        s, k = re.subn(r'(?<![\w.])' + name + r'\(', f'CG__8__1.{target}(', s); n += k
    # 3. the closure methods
    m = re.search(r'private sealed class ' + dc + r'\s*\{', s)
    if not m: raise SystemExit(f'053: {fn}: closure class {dc} not found (renumbered in this game build?)')
    end = _block_end(s, m.end() - 1)
    s = s[:end - 1].rstrip('\t') + members.lstrip('\n').rstrip() + '\n\t\t}' + s[end:]
    write(P + fn, s)
    print(f'053: {fn}: closure methods added')
print(f'053: {n} calls redirected')
