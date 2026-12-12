"""Sosig behaviors: where to aim / move uses the threat's current position when it is visible (see port/REPAIRS.md
#370). RUNTIME.

Five places inline the same helper - "the main threat's position: its live position if the sosig can see it, else
where it was last seen". IL2CPP copies SosigBrain.MainThreat (the 0x20-byte Threat at brain +0x134: entity +0,
lastSeenPosition +8, lastSeenTime +0x14, canSee +0x18) to the frame with two overlapping 16-byte moves, then tests
the copy's canSee:
  SosigBehavior.CombatContext(Sosig)              0x5004478: ldr q0,[x8,#0x140] / ldr q0,[x8+0x134] -> sp+0x5C / sp+0x50,
                                                  ldrb w8,[sp,#0x68] (copy +0x18), cbz -> lastSeenPosition [sp,#0x58..0x60],
                                                  else Threat.GetPosition (0x50018E4)
  SosigBehaviorCombat.UpdateGunInHand             0x5006730: copy to sp+0x10, ldrb w8,[sp,#0x28] (0x50068C0)
  SosigBehaviorCombat.GetFirearmCombatMovePosition 0x5005788: copy to sp+0x10, ldrb w8,[sp,#0x28] (0x5005A84)
  SosigBehaviorExplode.Tick                       0x5007770: copy to sp, ldrb w8,[sp,#0x18] (0x5007828)
  SosigBehaviorFlee.Tick                          0x5007CC8: copy to sp, ldrb w8,[sp,#0x18] (0x5007D20)
Rewind split the overlapping moves and read canSee from the destination before the copy (`bool canSee =
threat.canSee; threat = brain.MainThreat;`, or `default(Threat).canSee` in CombatContext), so canSee was always false:
every combat behavior aimed, moved and fled towards the last-seen position instead of the live one. The fix reads
canSee from the copied threat; the copy-back of lastSeenPosition.y (the other half of the overlap) is harmless and kept.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 370
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
FILES = {
    'Footlong/Footlong/AI/SosigBehavior.cs': 1,
    'Footlong/Footlong/AI/SosigBehaviorCombat.cs': 2,
    'Footlong/Footlong/AI/SosigBehaviorExplode.cs': 1,
    'Footlong/Footlong/AI/SosigBehaviorFlee.cs': 1,
}
RX = re.compile(r'(?P<ind>\t+)bool canSee = (?:default\(Threat\)|\w+)\.canSee;\n'
                r'(?P<mid>(?:(?P=ind)float \w+ = Vector3\.up\.[xyz];\n){0,3})'
                r'(?P<asg>(?P=ind)(?:Threat )?(?P<t>\w+) = \w+\.MainThreat;\n)'
                r'(?P<back>(?P=ind)(?P=t)\.lastSeenPosition\.y = \w+;\n)')
if not os.path.exists(path('Footlong/Footlong/AI/SosigBehavior.cs')):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
total = 0
for rel, want in FILES.items():
    s = read(rel)
    if TAG in s:
        continue
    found = len(RX.findall(s))
    if found != want: raise SystemExit(f'{N}: {rel}: {found} sites, expected {want}')
    s = RX.sub(lambda m: m['mid'] + m['asg'] + m['back'] + f"{m['ind']}bool canSee = {m['t']}.canSee; {TAG}: the copied threat's +0x18\n", s)
    write(rel, s)
    total += want
print(f'{N}: threat position uses the copied threat\'s canSee ({total} sites)')
