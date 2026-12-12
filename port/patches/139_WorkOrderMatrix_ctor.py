"""WorkOrderMatrix(): the Matrix field initializer (see port/REPAIRS.md #139). RUNTIME. After 138.

0x4ECFBB8: ColumnHeaders = new string[6]; Rows / Columns from the 8-byte constant at 0x19AC5A0 = (100, 6);
Matrix = il2cpp GenArrayNew(WorkOrderDefinition[,], lengths) with the lengths vector at 0x1A0F420 = (100, 6) - the
field initializer `new WorkOrderDefinition[100, 6]` (constant lengths, not the Rows / Columns fields). Rewind left
the multi-dimensional array creation opaque, so every WorkOrderMatrix instance threw a NullReferenceException while
Unity created it, before Odin could deserialize its Matrix (the Hub's story work orders never loaded).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'WorkOrderMatrix.cs')
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #139)'
if _resolve(s, TAG) in s:
    print('139: already applied'); sys.exit(0)
old = _anchor('A1:23:1:0:117:feee7bccada8bb47:feee7bccada8bb4799d91ec3:feee7bccada8bb4799d91ec3')  # anchor: 1 line(s) of StoryWorkOrderMatrix.cs, GridCell
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'139: WorkOrderMatrix ctor x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'			Matrix = new WorkOrderDefinition[100, 6]; {TAG}: GenArrayNew with the constant lengths (100, 6)')
write(P, s)
print('139: WorkOrderMatrix() Matrix = new WorkOrderDefinition[100, 6]')
