"""TechniePhysicsCreator: silent defects that compiled (see port/REPAIRS.md #151). After 150.

Rewind lifted the inlined SIMD Vector3.Min / Vector3.Max / Mathf.Max lane selects as integer bit operations on the
floats' bit patterns, and in three places handed the resulting int to a float numerically (C# converts int -> float:
1.0f's bits 0x3F800000 become 1065353216f). No marker; Rewind printed "Expected F4, but got I4" comments only:
* Utils.Inflate (0x91A46C4): min = Vector3.Min(min, point), max = Vector3.Max(max, point).
* RotatedCapsuleFitter.FitCapsule (0x918C6B0): radius / height = running Mathf.Max of Distance(a, p) and
  2 * Distance(center, a) (fcmgt + bif at 0x918C828, start 0, stored as one 8-byte pair at +0x18).
* Rigid.Hull.CalcRequiredArea (0x91AA650): min / max of the rotated vertices.
Face.areaSquared (0x91AC300) rebuilt two doubles byte by byte; re-read from the machine code as the plain
|Cross(p1 - p0, p2 - p0)|^2 (summed z^2 + (x^2 + y^2), the machine code's order).
Unity semantics checked against UnityEngine.CoreModule 6000.3.3f1 (Mathf.Min a < b ? a : b, Mathf.Max a > b ? a : b,
Vector3.Distance). Authoring code only: none of this runs in the player.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import build_table_path as _btp  # the per-build table (port/gamever.py), not one build's by name
from _technie_tables import apply_table, have_assembly, table_path

TAG = '// REPAIRED (port/REPAIRS.md #151)'
if not have_assembly():
    print('151: no TechniePhysicsCreator in the tree'); sys.exit(0)
HERE = os.path.dirname(os.path.abspath(__file__))
apply_table(open(_btp('151_technie_silent_bodies', 'cs.txt'), encoding='utf-8').read(), TAG, '151')
