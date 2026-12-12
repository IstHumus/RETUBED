"""WorkOrderDefinition.WorkOrderObjective.GetDynamicDescription: the per-constraint header line (see
port/REPAIRS.md #286). Not reached in the build (no caller: callers.py finds no `bl` to 0x4ECD84C, no literal or
attribute names it) - repaired because it is a public method of the work-order objective a mod or debug UI may call.

0x4ECD84C, loop over the objective's constraints (0x4ECDBC4..0x4ECDCD4): `new string[6]` (0x48A121C, w1 = 6) filled
with [0] = the running text (x21: the header text first, then each iteration's result), [1] = '\\n>' (literal slot
0xA3F39F8), [2] = constraint.objectType (+0x10).ToString(), [3] = ' ', [4] = constraint.preposition (+0x14)
.ToString(), [5] = ' ', then String.Concat(string[]) (0x8776AA0). Rewind left the array allocation and the six stores
as placeholders. Repaired: string.Concat(text5, "\\n>", objectType.ToString(), " ", preposition.ToString(), " ")
through the same array.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/WorkOrderDefinition.cs'
if not os.path.exists(path(P)):
    print('286: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #286)'
if _resolve(s, TAG) in s:
    print('286: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'286: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


T = '\t' * 7
sub(f'''{T}long bits = __Rewind.Opaque<long>("__SzArrayNew(__load8(173569936L), 6L)");
{T}__Rewind.Effect("__store8((t66 + 32L), m0)");
{T}__Rewind.Effect("__store8((t66 + 40L), __load8(174053160L))");
{T}EventFilter.ObjectType objectType = current.objectType;
{T}__Rewind.Effect("__store8((t66 + 48L), box<ObjectType>(local67).ToString())");
{T}__Rewind.Effect("__store8((t66 + 56L), \\" \\")");
{T}EventFilter.Preposition preposition = current.preposition;
{T}EventFilter.Preposition preposition2 = preposition;
{T}__Rewind.Effect("__store8((t66 + 64L), box<Preposition>(local69).ToString())");
{T}__Rewind.Effect("__store8((t66 + 72L), \\" \\")");
{T}string text6 = string.Concat(__Rewind.Reference<string[]>(bits));
''', f'''{T}EventFilter.ObjectType objectType = current.objectType;
{T}EventFilter.Preposition preposition = current.preposition;
{T}string text6 = string.Concat(new string[6] {{ text5, "\\n>", objectType.ToString(), " ", preposition.ToString(), " " }}); {TAG}: string[6] at 0x4ECDBD8, [0] = running text, [1] = literal 0xA3F39F8
''', 'header line')
sub(_anchor('A1:549:2:0:213:44e69c7159c95dde:97d2d71775baf4b42d5161b9:7e8c91d0ffe3dee09acaac76'), '', 'note')  # anchor: 2 line(s) of WorkOrderDefinition.cs, WorkOrderObjective.GetDynamicDescription
write(P, s)
print('286: WorkOrderObjective.GetDynamicDescription header line')
