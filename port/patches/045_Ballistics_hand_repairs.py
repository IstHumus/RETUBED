"""Footlong.Ballistics hand repairs (see port/REPAIRS.md #045).

* GatherAllNewEvents.OnDestroy: the singleton's one field (a NativeList) was held in a register and rebuilt as
  `new NativeList { m_ListData = (UnsafeList*)(nint)singleton }` -> `GetSingleton<Singleton>().Events.Dispose()`.
* InfoTrailExtractionSystem: `new DynamicBuffer<T>(x.m_Buffer, (int)x.m_InternalCapacity)` (an inlined copy) -> `x`.
* ProjectileResolveSystem: the three job set-ups lost the job's leading fields to an untranslated Memcpy (88/68/72
  bytes = exactly the NativeArray fields that precede the ones that ARE set, in the no-safety-checks layout of the
  shipped player), so the jobs would run on empty arrays: restored from the batch. ScheduleFlight also never
  assigned its `out batch` as a whole (CS0177) -> `batch = default;` first. ResolveFlightJob.Environment is the
  ProjectileEnvironment singleton (the recovered code only kept its Gravity in registers).
* ProjectilePhysicsMoveSystem: the material-stack walk (`Span` over the buffer, 72-byte stride, TransformState
  read/written through raw offsets) -> the same walk through a ProjectileMaterialStack pointer.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

B = 'Footlong.Ballistics/Footlong/Ballistics/'
done = 0


def sub(rel, old, new, count=1):
    global done
    s = read(B + rel)
    if _resolve(s, new) in s and _resolve(s, old) not in s:
        return
    n = s.count(_resolve(s, old))
    if n != count: raise SystemExit(f'045: {rel}: anchor found {n}x (want {count}): {old[:80]!r}')
    write(B + rel, s.replace(_resolve(s, old), new)); done += 1


sub('GatherAllNewEvents.cs', _anchor('A1:238:5:0:249:9c7c8a7b80829f5a:4b877ed0bcbb3ac4f70767f2:4b877ed0bcbb3ac4f70767f2'), '''			NativeList<NativeArray<ProjectileEvent>> nativeList = __query_703050514_1.GetSingleton<Singleton>().Events; // REPAIRED (port/REPAIRS.md #045): one-field singleton held in a register
			nativeList.Dispose();''')  # anchor: 5 line(s) of GatherAllNewEvents.cs, TypeHandle.OnDestroy

sub('InfoTrailExtractionSystem.cs', _anchor('A1:510:1:5:117:d4dea16d0cf91e5d:d4dea16d0cf91e5d448ef59f:b78f03f6fd156545c4448020'),  # anchor: 1 line(s) of InfoTrailExtractionSystem.cs, receiver.OnUpdate
    'DynamicBuffer<TrailEventMarker> dynamicBuffer = tuple.Item3; // REPAIRED (port/REPAIRS.md #045): inlined copy')

sub('ProjectileResolveSystem.cs', _anchor('A1:250:2:0:236:1986174c4e64388c:c11916b5a89efc2a789c217a:c11916b5a89efc2a789c217a'), '''			__Rewind.Note("3 part(s) of this method were not recovered: runtime helper Memcpy not translated; Frame value used as data (%3646 Add); Frame value used as data (%3657 Add)");
			batch = default; // REPAIRED (port/REPAIRS.md #045): the out parameter was only assigned field by field
			ProjectileEnvironment projectileEnvironment = default;''')  # anchor: 2 line(s) of ProjectileResolveSystem.cs, receiver.ScheduleFlight
sub('ProjectileResolveSystem.cs', _anchor('A1:289:2:0:92:bec2607e8d5998f0:1dc031b0563b4ca5e04ce071:1dc031b0563b4ca5e04ce071'), '''			// REPAIRED (port/REPAIRS.md #045): the job's leading 88 bytes, copied field by field (was a throwing Memcpy placeholder, left in until v200584)
			jobData.ChunkBaseEntityIndices = chunkBaseEntityIndices;
			jobData.ForwardCasts = forwardCasts;
			jobData.IntegratedPhase = integratedPhases;
			jobData.Environment = singleton;
			jobData.LayerMask = layerMask;''')  # anchor: 2 line(s) of ProjectileResolveSystem.cs, receiver.ScheduleFlight
sub('ProjectileResolveSystem.cs', _anchor('A1:320:2:0:92:964391260cbfb4c9:8f8ce9167925e2d6ef44b3f2:8f8ce9167925e2d6ef44b3f2'), '''			// REPAIRED (port/REPAIRS.md #045): the job's leading 68 bytes, copied field by field (was a throwing Memcpy placeholder, left in until v200584)
			jobData.ForwardHits = batch.ForwardHits;
			jobData.Integrated = batch.IntegratedPhases;
			jobData.ChunkBaseEntityIndices = batch.ChunkBaseEntityIndices;
			jobData.BackwardCasts = batch.BackwardCasts;
			jobData.LayerMask = layerMask;''')  # anchor: 2 line(s) of ProjectileResolveSystem.cs, receiver.ScheduleBackward
sub('ProjectileResolveSystem.cs', _anchor('A1:388:2:0:118:9e105d97b2e8890a:06c9634fd072e5c6ecb79441:06c9634fd072e5c6ecb79441'), '''			// REPAIRED (port/REPAIRS.md #045): the job's leading 72 bytes, copied field by field (was a throwing Memcpy placeholder, left in until v200584)
			jobData.ForwardHits = batch.ForwardHits;
			jobData.BackwardHits = batch.BackwardHits;
			jobData.IntegratedPhase = batch.IntegratedPhases;
			jobData.ChunkBaseEntityIndices = batch.ChunkBaseEntityIndices;
			jobData.EntityLinkLookup = singleton3.ObjectToReference;''')  # anchor: 2 line(s) of ProjectileResolveSystem.cs, receiver.ScheduleResolve

sub('ProjectilePhysicsMoveSystem.cs', _anchor('A1:320:2:0:75:f1f2cd2aa65831c5:bb7d68f4e1d84b89b25dc4b3:bb7d68f4e1d84b89b25dc4b3'), '''					ulong num5 = (uint)span.Length;
					nint num6 = (nint)dynamicBuffer.GetUnsafePtr(); // REPAIRED (port/REPAIRS.md #045): Span's pointer''')  # anchor: 2 line(s) of ProjectilePhysicsMoveSystem.cs, TypeHandle.__AssignHandles
sub('ProjectilePhysicsMoveSystem.cs', _anchor('A1:325:1:6:66:09caf05a7e62411b:09caf05a7e62411b56378518:1f013bb9abb54fd60bb64ed7'),  # anchor: 1 line(s) of ProjectilePhysicsMoveSystem.cs, TypeHandle.__AssignHandles
    'Collider collider = ((ProjectileMaterialStack*)num6)->Collider;')
sub('ProjectilePhysicsMoveSystem.cs', _anchor('A1:351:4:0:159:936dc9f99fb77e17:ef1a3dc945d779621d62e1c7:ef1a3dc945d779621d62e1c7'), '''									// REPAIRED (port/REPAIRS.md #045): TransformState read through raw offsets
									bool b = ((ProjectileMaterialStack*)num6)->TransformState.HasValue;
									if (b)
									{
										float4x5 = ((ProjectileMaterialStack*)num6)->TransformState.Value;''')  # anchor: 4 line(s) of ProjectilePhysicsMoveSystem.cs, TypeHandle.__AssignHandles
sub('ProjectilePhysicsMoveSystem.cs', _anchor('A1:396:2:0:93:e9a5f3932bbcc18b:77c872c8e8837908ca1a5282:77c872c8e8837908ca1a5282'), '''								((ProjectileMaterialStack*)num6)->TransformState = value; // REPAIRED (port/REPAIRS.md #045)''')  # anchor: 2 line(s) of ProjectilePhysicsMoveSystem.cs, TypeHandle.__AssignHandles
# ResizeScratch<T>: the generic call on the list went through IL2CPP's runtime generic context (an indirect call
# Rewind could not resolve; Burst BC1101 on the resulting function-pointer code). It sizes the scratch list to
# `length` and the caller clears it on request -> NativeList.ResizeUninitialized (inferred from the arguments: the
# list and the length; clearing is done right after by hand, so the resize itself does not clear).
s = read(B + 'ProjectileResolveSystem.cs')
if 'ResizeUninitialized(length)' not in s:
    a = s.index(_resolve(s, _anchor('A1:163:1:0:98:e51df623367b9843:e51df623367b9843f5612784:b5d2fb63a2934c9c55478fad')))  # anchor: 1 line(s) of ProjectileResolveSystem.cs, receiver.ResizeScratch
    b = s.index(_resolve(s, _anchor('A1:177:1:0:50:379e75f141861af4:379e75f141861af4d11766b6:379e75f141861af4d11766b6')), a)  # anchor: 1 line(s) of ProjectileResolveSystem.cs, receiver.ResizeScratch
    s = s[:a] + '			storage.ResizeUninitialized(length); // REPAIRED (port/REPAIRS.md #045): indirect generic call\n' + s[b:]
    write(B + 'ProjectileResolveSystem.cs', s); done += 1
print(f'045: {done} Ballistics repairs')
