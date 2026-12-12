"""I2 HindiFixer.Fix clears the nukta after the U+0940 and U+0964 combinations too (see port/REPAIRS.md #382). RUNTIME
(Hindi text). After 102.

0x86C974C: for each character followed by NUKTA (U+093C) the pair becomes one precomposed character and the nukta slot
is zeroed - `sturh w, [x24,#-2]` (arr[i] = combined) then `strh wzr, [xN]` (arr[i + 1] = '\0') and the changed flag
w26 = 1. The U+0940 -> U+0963 case (0x86C99FC) and the U+0964 -> U+093D case (0x86C9A30) share the tail at 0x86C9A38:
arr[i] = w10; arr[i + 1] = 0 (strh wzr, [x9], x9 = &arr[i + 1]).
Rewind printed that tail (IL_0354) as `ref char reference3 = '\0';` - the store through the ref local folded into a
declaration - and #102 made it compile as a ref to a fresh local holding '\0', so the nukta was never cleared in those
two cases. The ref local is declared once with the others and the store is written out.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 382
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/HindiFixer.cs'
if not os.path.exists(path(P)):
    print(f'{N}: I2.Runtime not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
I = '\t' * 5
OLD = (f'{I}array[num2] = (char)num9;\n'
       f"{I}char reference3Init = '\\0';\n"
       f'{I}ref char reference3 = ref reference3Init;\n')
NEW = (f'{I}array[num2] = (char)num9;\n'
       f"{I}reference3 = '\\0'; {TAG}: strh wzr, [x9] (0x86C9A40)\n")
if s.count(OLD) != 1: raise SystemExit(f'{N}: the IL_0354 tail is not there exactly once')
s = s.replace(OLD, NEW)
DECL = f'{I}ref char reference2 = ref reference2__unset; // REPAIRED (port/REPAIRS.md #040)\n'
if s.count(DECL) != 1: raise SystemExit(f'{N}: reference2 declaration not found')
s = s.replace(DECL, DECL + f'{I}char reference3__unset = default;\n{I}ref char reference3 = ref reference3__unset; {TAG}\n')
write(P, s)
print(f'{N}: HindiFixer clears the nukta in the U+0940 / U+0964 cases')
