"""SosigBrain.ThreatPerception tests the observation it just picked, not the empty one. RUNTIME.

ThreatPerception picks the first qualifying observation of the vision query and, if there is one, updates _mainThreat
(the only writer of _mainThreat). Rewind read the nullable's HasValue BEFORE the assignment
(`bool hasValue = obsResults.HasValue; obsResults = obsResults2;` with obsResults still the null of its declaration),
so the update never ran: no Sosig ever had a main threat, SosigBehaviorCombat.PriorityTick returned -1 and Sosigs never
engaged, from sight or from being aimed at (user report 2026-12-09: "none of the Sosigs would shoot me or aggro").
Same fault class as #370 (flag read before the copy). Fix: test the value that was assigned.
Not compared with the machine code instruction by instruction: the recovered order cannot be the original (the test
would be constant false).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 552
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/AI/SosigBrain.cs'
if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = ('\t\t\t\tObsResults? obsResults2 = value;\n'
       '\t\t\t\tbool hasValue = obsResults.HasValue;\n'
       '\t\t\t\tobsResults = obsResults2;\n')
NEW = ('\t\t\t\tObsResults? obsResults2 = value;\n'
       f'\t\t\t\tbool hasValue = obsResults2.HasValue; {TAG}: the observation just picked (Rewind tested the nullable before assigning it)\n'
       '\t\t\t\tobsResults = obsResults2;\n')
if s.count(OLD) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(OLD)}')
write(REL, s.replace(OLD, NEW))
print(f'{N}: SosigBrain.ThreatPerception updates the main threat')
