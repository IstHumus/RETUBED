"""StoryWorkOrderManager.GetStoryWorkOrders: the WorkOrderMatrix column scan (see port/REPAIRS.md #143). RUNTIME.
After 142.

0x4EC8CD4: the NPC's column (Fore Meat 0 ... Shadow Meat 5) of the Odin-deserialized WorkOrderMatrix.Matrix
(WorkOrderDefinition[,]) is walked row by row (row count = Matrix.GetLength(0), read once; Matrix re-read each row);
a cell is kept when it is set (UnityEngine.Object != null) and the player has not completed it:
Singleton<WorkOrderManager>.I (+0xA0 SaveData) (+0x30 <CompletedWorkOrdersRefs>) .Contains(cell (+0x18 RefId)._refId).
Rewind left the multi-dimensional element read and that field chain opaque; with Odin recovered (#132-#139) the
Matrix is real and this threw instead (every Hub NPC lost its story work orders).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = os.path.join('Footlong', 'Footlong', 'StoryWorkOrderManager.cs')
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #143)'
if TAG in s:
    print('143: already applied'); sys.exit(0)
old_head = _anchor('A1:99:2:0:100:d61074a1adcaf81d:13246b959ca068a86552cbf7:e680b0571866370bfc6a26c4')  # anchor: 2 line(s) of StoryWorkOrderManager.cs, StoryWorkOrderManager.GetStoryWorkOrders
i = s.find(_resolve(s, old_head))
if i < 0 or s.count(_resolve(s, old_head)) != 1: raise SystemExit('143: matrix read not found')
old_tail = '''						Debug.Log("all: " + __Rewind.Reference<Object>(bits).name);
						list.Add(__Rewind.Reference<WorkOrderDefinition>(bits));
					}
'''
j = s.find(old_tail, i)
if j < 0: raise SystemExit('143: loop body end not found')
j += len(old_tail)
s = s[:i] + f'''					WorkOrderDefinition[,] matrix = workOrderMatrix.Matrix; {TAG}: matrix[row, column]
					WorkOrderDefinition workOrderDefinition = matrix[(int)num4, (int)num];
					if (workOrderDefinition != null && !Singleton<WorkOrderManager>.I.SaveData.CompletedWorkOrdersRefs.Contains(workOrderDefinition.RefId.RefId))
					{{
						Debug.Log("all: " + workOrderDefinition.name);
						list.Add(workOrderDefinition);
					}}
''' + s[j:]
write(P, s)
print('143: StoryWorkOrderManager.GetStoryWorkOrders column scan (matrix[row, column], completed-work-order filter)')
