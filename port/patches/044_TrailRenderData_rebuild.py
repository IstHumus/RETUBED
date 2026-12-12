"""Footlong.Ballistics TrailRenderData.UpdateFromECS / Draw rebuilt by hand (see port/REPAIRS.md #044).

IL2CPP kept TrailSegments, the marker enumerator, a float3x3 and a Matrix4x4 in the stack slot of the local
`markerTransforms` (a NativeList<Matrix4x4>), and read the list's length straight from its UnsafeList (`+8`), so the
recovered methods do not compile. What they do is plain:
  * (re)allocate the segment/color GraphicsBuffers (capacity max(128, segments)) and bind them to the property block;
  * upload each TrailSegment as float4(Position, Time) to `_Positions` and its Color to `_Colors`;
  * build one transform per TrailEventMarker: a quad facing along -Normal (FromToRotation(forward, -Normal)),
    scaled by EventMarkerSize, at the marker's Position;
  * Draw: trail lines (back then front material), then the markers instanced.
Every value and its layout is taken from the recovered stores (TrailSegment = Position, Time, Color; float3x3 columns
times EventMarkerSize; c3 = (Position, 1)).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method

REL = 'Footlong.Ballistics/Footlong/Ballistics/TrailRenderData.cs'
MARK = 'REBUILT BY HAND (port/REPAIRS.md #044)'

UPDATE = r'''		public void UpdateFromECS(DynamicBuffer<TrailSegment> segments, DynamicBuffer<TrailEventMarker> markers, Bounds bounds, BulletTrailSettings settings)
		{
			// REBUILT BY HAND (port/REPAIRS.md #044)
			if (segments.Length == 0 && markers.Length == 0)
			{
				return;
			}
			Bounds = bounds;
			if (_block == null)
			{
				_block = new MaterialPropertyBlock();
				_markerTransforms = new NativeList<Matrix4x4>(Allocator.Persistent);
			}
			if (_segmentBuffer == null || segments.Length > _segmentCapacity)
			{
				_segmentBuffer?.Dispose();
				_colorBuffer?.Dispose();
				_segmentCapacity = (128 >= segments.Length) ? 128 : segments.Length;
				_segmentBuffer = new GraphicsBuffer(GraphicsBuffer.Target.Structured, _segmentCapacity, 16);
				_colorBuffer = new GraphicsBuffer(GraphicsBuffer.Target.Structured, _segmentCapacity, 16);
				_block.SetBuffer(_propPositions, _segmentBuffer);
				_block.SetBuffer(_propColors, _colorBuffer);
			}
			if (segments.Length >= 1)
			{
				NativeArray<float4> positions = new NativeArray<float4>(segments.Length, Allocator.Temp);
				NativeArray<float4> colors = new NativeArray<float4>(segments.Length, Allocator.Temp);
				for (int i = 0; i < segments.Length; i++)
				{
					TrailSegment segment = segments[i];
					positions[i] = new float4(segment.Position, segment.Time);
					colors[i] = segment.Color;
				}
				_segmentBuffer.SetData(positions);
				_colorBuffer.SetData(colors);
				positions.Dispose();
				colors.Dispose();
			}
			_markerTransforms.Clear();
			foreach (TrailEventMarker marker in markers)
			{
				Quaternion rotation = Quaternion.FromToRotation(Vector3.forward, -marker.Normal);
				float size = settings.EventMarkerSize;
				float3x3 r = new float3x3((quaternion)rotation);
				float4x4 m = default;
				m.c0 = new float4(r.c0.x * size, r.c0.y * size, size * r.c0.z, 0f);
				m.c1 = new float4(r.c1.x * size, r.c1.y * size, size * r.c1.z, 0f);
				m.c2 = new float4(r.c2.x * size, r.c2.y * size, size * r.c2.z, 0f);
				m.c3 = new float4(marker.Position, 1f);
				Matrix4x4 value = m;
				_markerTransforms.Add(in value);
			}
		}'''

DRAW = r'''		public void Draw(Camera camera, BulletTrailSettings settings, int segmentCount)
		{
			// REBUILT BY HAND (port/REPAIRS.md #044): the list length was read from its UnsafeList (+8)
			RenderParams renderParams;
			if (segmentCount > 1)
			{
				_block.SetFloat("_Lifetime", settings.SegmentLifetime);
				renderParams = new RenderParams(settings.TrailMaterialBack);
				renderParams.layer = 0;
				renderParams.worldBounds = Bounds;
				renderParams.matProps = _block;
				renderParams.camera = camera;
				int vertexCount = (segmentCount << 1) + -2;
				RenderParams rparams = renderParams;
				Graphics.RenderPrimitives(in rparams, MeshTopology.Lines, vertexCount);
				rparams.material = settings.TrailMaterialFront;
				Graphics.RenderPrimitives(in rparams, MeshTopology.Lines, vertexCount);
			}
			else if (_markerTransforms.Length == 0)
			{
				return;
			}
			if (_markerTransforms.Length >= 1)
			{
				renderParams = new RenderParams(settings.EventMaterial);
				renderParams.layer = 0;
				renderParams.worldBounds = Bounds;
				renderParams.camera = camera;
				Graphics.RenderMeshInstanced(renderParams, settings.QuadMesh, 0, _markerTransforms.AsArray());
			}
		}'''

s = read(REL)
if MARK in s:
    print('044: already applied')
else:
    s = replace_method(s, r'public unsafe void UpdateFromECS\(', UPDATE)
    s = replace_method(s, r'public void Draw\(Camera camera', DRAW)
    write(REL, s)
    print('044: TrailRenderData rebuilt')
