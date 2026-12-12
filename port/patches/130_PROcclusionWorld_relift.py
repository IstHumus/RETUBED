"""PROcclusionWorld: the game's portal occlusion culling, re-lifted (see port/REPAIRS.md #130). RUNTIME. After 099.

Every placeholder of PROcclusionWorld re-lifted against the decompiled control flow and the machine code
(_analysis/tools/dtdis.py), as the structs and calls the native-array code implements:
* RoomGraph (Room 32 bytes: min, max, portalStart +24, portalCount +28; Portal 60 bytes: roomA, roomB, closed +8,
  corners from +12): Contains = all(min <= point) && all(point <= max) (inclusive; the vectorized compare packs x / y / z
  into bytes 0 / 8 / 16), PortalAt = roomPortals[rooms[room].portalStart + i], OtherRoom = roomA == room ? roomB : roomA.
* ViewportRect.Clip: min' = max(min(other.min, max), min), max' = min(max(other.max, min'), max) (the selects' NaN
  order is Unity.Mathematics' min / max).
* Traverse (0x4FF0D34): a depth-first walk with an explicit stack of frames (room, prevPortal, cursor, frustum): the
  frame is written back with cursor + 1 before the portal is looked at (0x4FF1018); the portal it came through, a
  closed one (unless forcePortalsOpen), an invalid room and a room already on the stack are skipped; the portal's
  clipped polygon's screen bound clips the frame's frustum; a frustum with area marks the room visible and is pushed;
  an exhausted frame clears its room's on-stack bit and is popped.
* Cull (0x4FEBB38): lazy graph creation (+ OnRoomsChanged / OnPortalsChanged / Application.quitting hooks),
  UpdateGraphInputs, the dynamic occludables (rebuilt when PROccludable.allVersion changes; DynamicMovedJob; a moved
  one's lastPos and rooms updated), the occludees' room bitsets, the portals' closed flags from their components,
  CullJob, then the camera's room, each room's visible flag, PROccludable.CullRenderers and the reflection probes -
  only when the camera is in a room. Every native allocation is disposed in a finally, as compiled.
* UpdateGraphInputs: graph.roomPortals.Length (twice), and each PVS view's View (an 88-byte copy Rewind did not
  translate: every PVS traversal ran with an all-zero view).
CullJob.Execute, ClipPolygon (the closing edge 3 -> 0 handled after the loop) and ScreenBound (#069) were checked and
are unchanged.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = os.path.join('Footlong', 'Footlong', 'PROcclusion', 'PROcclusionWorld.cs')
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #130)'
if _resolve(s, TAG) in s:
    print('130: already applied'); sys.exit(0)

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:136:1:3:44:4964344c09a5403a:4964344c09a5403a8b179dcc:7e135ae86864e731bbc01733'))), f'''			public bool Contains(int room, float3 point)
			{{
				{TAG}
				Room r = rooms[room];
				return math.all((r.min <= point) & (point <= r.max));
			}}
''')  # anchor: 1 line(s) of PROcclusionWorld.cs, RoomGraph.Contains
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:153:1:3:36:37f9dd53081ac596:37f9dd53081ac596200b4316:9fa1ae2c00881bbf68ebc49a'))), f'''			public int PortalAt(int room, int i)
			{{
				{TAG}
				return roomPortals[rooms[room].portalStart + i];
			}}
''')  # anchor: 1 line(s) of PROcclusionWorld.cs, RoomGraph.PortalAt
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:159:1:3:42:37d358f8e8c75a39:37d358f8e8c75a39b121503b:099a3c272b7344e832b38d5e'))), f'''			public int OtherRoom(int portal, int room)
			{{
				{TAG}
				Portal p = portals[portal];
				return (p.roomA == room) ? p.roomB : p.roomA;
			}}
''')  # anchor: 1 line(s) of PROcclusionWorld.cs, RoomGraph.OtherRoom
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:341:1:3:44:93e721f83506bd27:93e721f83506bd2762bf72e7:076a04f8fb703d0ab188533f'))), f'''			public ViewportRect Clip(ViewportRect other)
			{{
				{TAG}
				ViewportRect result = default;
				result.min = math.max(math.min(other.min, max), min);
				result.max = math.min(math.max(other.max, result.min), max);
				return result;
			}}
''')  # anchor: 1 line(s) of PROcclusionWorld.cs, ViewportRect.Clip
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1753:1:2:120:0e656a9a2d5c71a2:0e656a9a2d5c71a25d16d7f2:0890c33345bb65d0dfe1eda6'))), f'''		private static void Traverse(ref RoomGraph graph, int start, in View view, bool forcePortalsOpen, Bitset visible)
		{{
			{TAG}: re-lifted from the machine code (0x4FF0D34)
			visible[start] = true;
			Bitset onStack = new Bitset(graph.rooms.Length, Allocator.Temp);
			NativeList<Frame> stack = new NativeList<Frame>(16, Allocator.Temp);
			onStack[start] = true;
			FixedList128Bytes<float3> clipped = default;
			Frame first = default;
			first.room = start;
			first.prevPortal = -1;
			first.frustum.max = new float2(1f);
			stack.Add(in first);
			while (stack.Length > 0)
			{{
				int top = stack.Length - 1;
				Frame frame = stack[top];
				if (frame.cursor < graph.rooms[frame.room].portalCount)
				{{
					int portalIndex = graph.PortalAt(frame.room, frame.cursor);
					frame.cursor++;
					stack[top] = frame;
					if (portalIndex == frame.prevPortal || (graph.portals[portalIndex].closed && !forcePortalsOpen))
					{{
						continue;
					}}
					int other = graph.OtherRoom(portalIndex, frame.room);
					if (other < 0 || onStack[other])
					{{
						continue;
					}}
					Portal portal = graph.portals[portalIndex];
					ClipPolygon(in portal, in view, ref clipped);
					ViewportRect frustum = frame.frustum.Clip(ScreenBound(in view, in clipped));
					if (frustum.HasArea)
					{{
						visible[other] = true;
						onStack[other] = true;
						Frame next = default;
						next.room = other;
						next.prevPortal = portalIndex;
						next.frustum = frustum;
						stack.Add(in next);
					}}
				}}
				else
				{{
					onStack[frame.room] = false;
					stack.RemoveAt(top);
				}}
			}}
		}}
''')  # anchor: 1 line(s) of PROcclusionWorld.cs, CullJob.Traverse
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:586:1:2:80:2e6d8ca2bd8facc3:2e6d8ca2bd8facc3f1c28cbe:c7795804ce0124592094545d'))), f'''		public static void Cull(PROcclusionCamera occlusionCamera, Camera camera)
		{{
			{TAG}: re-lifted from the machine code (0x4FEBB38)
			if (PROcclusionRoom.rooms.Count == 0)
			{{
				return;
			}}
			using (_cullMarker.Auto())
			{{
				if (!graph.IsCreated)
				{{
					graph = RoomGraph.Create();
					dynamics = DynamicOccludables.Create();
					graphDirty = true;
					PROcclusionRoom.OnRoomsChanged = (Action)Delegate.Combine(PROcclusionRoom.OnRoomsChanged, new Action(OnGraphChanged));
					PROcclusionPortal.OnPortalsChanged = (Action)Delegate.Combine(PROcclusionPortal.OnPortalsChanged, new Action(OnGraphChanged));
					Application.quitting += Dispose;
				}}
				UpdateGraphInputs();
				using (_dynamicMarker.Auto())
				{{
					if (dynamics.version != PROccludable.allVersion)
					{{
						dynamics.version = PROccludable.allVersion;
						dynamics.occludables.Clear();
						dynamics.positions.Clear();
						foreach (PROccludable occludable in PROccludable.All)
						{{
							if (occludable.dynamic)
							{{
								dynamics.occludables.Add(occludable);
								float3 lastPos = occludable.lastPos;
								dynamics.positions.Add(in lastPos);
							}}
						}}
						dynamics.transforms.SetTransforms(dynamics.occludables.ConvertAll((PROccludable o) => o.transform).ToArray());
					}}
					NativeArray<bool> moved = new NativeArray<bool>(dynamics.occludables.Count, Allocator.TempJob);
					try
					{{
						DynamicMovedJob movedJob = default;
						movedJob.lastPositions = dynamics.positions.AsArray();
						movedJob.moved = moved;
						movedJob.RunReadOnly(dynamics.transforms);
						for (int i = 0; i < dynamics.occludables.Count; i++)
						{{
							if (moved[i])
							{{
								dynamics.occludables[i].lastPos = dynamics.positions[i];
								dynamics.occludables[i].CalculateInRooms();
							}}
						}}
					}}
					finally
					{{
						moved.Dispose();
					}}
				}}
				List<PROccludable> all = PROccludable.All;
				List<PROccludableReflectionProbe> probes = PROccludableReflectionProbe.occludables;
				int count = probes.Count + all.Count;
				NativeArray<ulong> occludeeWords = new NativeArray<ulong>(graph.roomWords * count, Allocator.TempJob);
				try
				{{
					int roomWords = graph.roomWords;
					for (int i = 0; i < count; i++)
					{{
						List<PROcclusionRoom> inRooms = (i < all.Count) ? all[i].inRooms : probes[i - all.Count].inRooms;
						if (inRooms == null)
						{{
							continue;
						}}
						for (int j = 0; j < inRooms.Count; j++)
						{{
							PROcclusionRoom room = inRooms[j];
							if ((object)room != null && room.index >= 0)
							{{
								int word = i * roomWords + (int)((uint)room.index >> 6);
								occludeeWords[word] = occludeeWords[word] | (1UL << room.index);
							}}
						}}
					}}
					for (int p = 0; p < portalRefs.Count; p++)
					{{
						Portal portal = graph.portals[p];
						portal.closed = portalRefs[p] != null && portalRefs[p].closed;
						graph.portals[p] = portal;
					}}
					NativeArray<ulong> visibleRoomWords = new NativeArray<ulong>(graph.roomWords, Allocator.TempJob);
					try
					{{
						NativeArray<bool> visible = new NativeArray<bool>(count, Allocator.TempJob);
						try
						{{
							NativeArray<bool> superOccluded = new NativeArray<bool>(count, Allocator.TempJob);
							try
							{{
								NativeReference<int> cameraRoom = new NativeReference<int>(Allocator.TempJob);
								try
								{{
									int visibleWords = graph.roomWords;
									View view = new View(new PROcclusion.View(camera));
									int prevRoom = occlusionCamera.currentRoom ? occlusionCamera.currentRoom.index : -1;
									CullJob cullJob = default;
									cullJob.graph = graph;
									cullJob.view = view;
									cullJob.prevRoom = prevRoom;
									cullJob.cameraRoom = cameraRoom;
									cullJob.occludeeRooms.words = occludeeWords;
									cullJob.occludeeRooms.roomWords = roomWords;
									cullJob.visible = visible;
									cullJob.superOccluded = superOccluded;
									cullJob.visibleRooms = new Bitset(visibleRoomWords, 0, visibleWords);
									cullJob.Run();
									occlusionCamera.currentRoom = (cameraRoom.Value >= 0) ? roomRefs[cameraRoom.Value] : null;
									if (cameraRoom.Value >= 0)
									{{
										for (int r = 0; r < roomRefs.Count; r++)
										{{
											if (roomRefs[r] != null)
											{{
												roomRefs[r].visible = ((visibleRoomWords[(int)((uint)r >> 6)] >> r) & 1UL) != 0;
											}}
										}}
										for (int i = 0; i < all.Count; i++)
										{{
											all[i].CullRenderers(visible[i], superOccluded[i]);
										}}
										for (int i = 0; i < probes.Count; i++)
										{{
											probes[i].Cull(visible[i + all.Count]);
										}}
									}}
								}}
								finally
								{{
									cameraRoom.Dispose();
								}}
							}}
							finally
							{{
								superOccluded.Dispose();
							}}
						}}
						finally
						{{
							visible.Dispose();
						}}
					}}
					finally
					{{
						visibleRoomWords.Dispose();
					}}
				}}
				finally
				{{
					occludeeWords.Dispose();
				}}
			}}
		}}
''')  # anchor: 1 line(s) of PROcclusionWorld.cs, CullJob.Cull

# UpdateGraphInputs
old = '__Rewind.Opaque<int>("__load4((__struct_bits(PROcclusionWorld.graph.roomPortals) + 8L))")'
n = s.count(_resolve(s, old))
if n != 2: raise SystemExit(f'130: roomPortals length reads x{n}')
s = s.replace(_resolve(s, old), 'graph.roomPortals.Length')
old = _anchor('A1:1609:2:0:108:2b45b746ad2ae4e5:fb347ad9449c3763bda7c5da:fb347ad9449c3763bda7c5da')  # anchor: 2 line(s) of PROcclusionWorld.cs, CullJob.UpdateGraphInputs
if s.count(_resolve(s, old)) != 1: raise SystemExit('130: PVS view copy not found')
s = s.replace(_resolve(s, old), f'''												value4.view = new View(portalView); {TAG}: the 88-byte view copy''')
s = re.sub(r'\n\t+__Rewind\.Note\("7 part\(s\) of this method were not recovered: load: address without a typed base; Unity\.Collections\.NativeList<int> used as a number[^\n]*', '', s)
write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'130: PROcclusionWorld re-lifted (Contains, PortalAt, OtherRoom, Clip, Traverse, Cull, UpdateGraphInputs); placeholders left: {left}')
