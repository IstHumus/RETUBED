"""ObjectSerialization.RestoreObjects: its two exception regions (see port/REPAIRS.md #163). RUNTIME. After 069.

Rewind noted "exception handling not reconstructed: the landing pads of one try region set up registers differently" and
dropped both regions of 0x4F73844. Their extent is read from the function's C++ call-site table (LSDA at 0x24F7B68,
via the FDE in .eh_frame_hdr):
* try / finally: every call site from `new GameObject[count]` (0x4F73AD0), the first call after `_deserializingDepth++`
  (0x4F73AC8), to the end of the affixment loop lands, directly or through the inner handlers, in 0x4F74C48, which
  decrements ObjectSerialization._deserializingDepth (static +4) and rethrows; the normal exit (0x4F74824) decrements it
  and returns the array: `_deserializingDepth++; try { ... return array; } finally { _deserializingDepth--; }`.
  The tree decremented on the normal return only (#069), so one exception left the depth at 1, and every later
  ObjectSerialization.SaveObjectState / SaveObjectStates threw "Trying to serialize an object during object
  deserialization?" for the rest of the session: no hub autosave, player state, inventory dump or holster save.
* try / catch (Exception): only the call sites of the component's ISavableState.RestoreState
  ([0x4F740CC, 0x4F74100), with the null check of serializedComponent at 0x4F74114) land in 0x4F74120, which tests the
  exception against System.Exception (0x48A17E0), logs String.Concat(string[5]) {"Error while restoring state for
  component ", serializedComponent.Id (+0x10), " on object ", component.gameObject.name (the SerializableObjectRoot
  from TryGetComponent, [sp+0x90]), ". See next error for details."} and then the exception with Debug.LogError, and
  continues with the next component (0x4F74100). ToObject and Migrate (0x4F73FE8, 0x4F7408C) land in the outer finally,
  outside the catch. Without it, one component whose RestoreState throws aborted the whole restore (the remaining
  components, objects and affixments) instead of being logged and skipped as on Quest.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/Serialization/ObjectSerialization.cs'
if not os.path.exists(path(P)):
    print('163: Footlong not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #163)'
if TAG in s:
    print('163: already applied'); sys.exit(0)

# 1. the catch around the component's RestoreState
T12 = '\t' * 12
old = T12 + 'savableState.RestoreState(saveStateContext, componentState3.State);\n'
if s.count(old) != 1: raise SystemExit(f'163: RestoreState call x{s.count(old)}')
s = s.replace(old, (
    T12 + f"try {TAG}: catch (Exception) around the component's RestoreState only (LSDA: [0x4F740CC, 0x4F74100) -> 0x4F74120)\n"
    + T12 + '{\n'
    + T12 + '\tsavableState.RestoreState(saveStateContext, componentState3.State);\n'
    + T12 + '}\n'
    + T12 + 'catch (Exception restoreException)\n'
    + T12 + '{\n'
    + T12 + '\tDebug.LogError("Error while restoring state for component " + serializedComponent.Id + " on object " + component.gameObject.name + ". See next error for details.");\n'
    + T12 + '\tDebug.LogError(restoreException);\n'
    + T12 + '}\n'))

# 2. the finally around the body: from `new GameObject[count]` to `return array;`
T6 = '\t' * 6
head = T6 + '_deserializingDepth++;\n' + T6 + 'GameObject[] array = new GameObject[count];\n'
tail = (T6 + 'enumerator.Dispose();\n'
        + T6 + "_deserializingDepth += -1; // REPAIRED (port/REPAIRS.md #069): the pending-exception register lived in enumerator2's (nulled) slot\n"
        + T6 + 'return array;\n')
i = s.find(head); j = s.find(tail)
if s.count(head) != 1 or s.count(tail) != 1 or not 0 <= i < j: raise SystemExit('163: body bounds not found')
body = s[i + len(T6 + '_deserializingDepth++;\n'):j] + T6 + 'enumerator.Dispose();\n' + T6 + 'return array;\n'
body = ''.join(('\t' + l) if l.strip() else l for l in body.splitlines(True))
s = (s[:i] + T6 + '_deserializingDepth++;\n'
     + T6 + f'try {TAG}: try / finally (LSDA: every call site from 0x4F73AD0 lands in 0x4F74C48)\n'
     + T6 + '{\n' + body + T6 + '}\n'
     + T6 + 'finally\n' + T6 + '{\n'
     + T6 + f'\t_deserializingDepth--; {TAG}: on every exit (was: the normal return only)\n'
     + T6 + '}\n' + s[j + len(tail):])
s = re.sub(r'\n\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: lift: exception handling not reconstructed: the landing pads of one try region set up registers differently"\);', '', s)
write(P, s)
print('163: ObjectSerialization.RestoreObjects try / finally (_deserializingDepth) and catch around RestoreState')
