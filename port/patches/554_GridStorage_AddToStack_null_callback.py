"""GridStorage.AddToStack does not throw when nobody listens to onPlayerStoreOrRemove. RUNTIME.

`Action action = onPlayerStoreOrRemove; action();` threw NullReferenceException when the event had no subscriber
(6 times in the 2026-12-09 headset session, from InteractionHand.Update): onStoreOrRemove and UpdateStoredMass after
it were skipped and the rest of that hand's Update was aborted. The sibling path of the same class has
`onPlayerStoreOrRemove?.Invoke()`. Fix: the same null-conditional call. Not compared with the machine code.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 554
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/GridStorage.cs'
if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = ('\t\t\t\tAction action = onPlayerStoreOrRemove;\n'
       '\t\t\t\taction();\n')
NEW = (f'\t\t\t\tonPlayerStoreOrRemove?.Invoke(); {TAG}\n')
if s.count(OLD) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(OLD)}')
write(REL, s.replace(OLD, NEW))
print(f'{N}: GridStorage.AddToStack null-conditional callback')
