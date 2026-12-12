"""Player's IAIWrite.Write reports the firearm flags. RUNTIME.

Player.IAIWrite.Write fills the player's ArmedComp from CheckHandArmed(left / right). Rewind lost the packed bools:
`armedFirearm = (byte)((meleeArmed ? 1u : 0u) >> 8) != 0` and `firearmAimA.present = (byte)((meleeArmed ? 1u : 0u)
>> 32) != 0` are constant false, and the computed `firearmArmed` local was never used. The player never counted as
armed with a firearm (threat sorting), and a firearm in the LEFT hand never counted as aimed at anyone. Same pattern
as #113 in Sosig.Write. Fix: the values CheckHandArmed computed.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 553
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/Player.cs'
if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = ('\t\t\tcomponentData2.armedFirearm = (byte)((meleeArmed ? 1u : 0u) >> 8) != 0;\n'
       '\t\t\tcomponentData2.firearmAimA.present = (byte)((meleeArmed ? 1u : 0u) >> 32) != 0;\n')
NEW = (f'\t\t\tcomponentData2.armedFirearm = firearmArmed; {TAG}\n'
       f'\t\t\tcomponentData2.firearmAimA.present = aim.present; {TAG}\n')
if s.count(OLD) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(OLD)}')
write(REL, s.replace(OLD, NEW))
print(f'{N}: Player IAIWrite reports armedFirearm and the left-hand aim')
