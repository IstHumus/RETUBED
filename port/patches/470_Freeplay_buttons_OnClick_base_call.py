"""FreeplayLoadoutButton.OnClick / FreeplayLevelButton.OnClick: the base call, not a call to themselves. RUNTIME.

Both buttons show their overlay list and then run BackgroundZoomButton.OnClick (EventSystem.current
.SetSelectedGameObject(null)). Machine code (identical shape):
  FreeplayLoadoutButton::OnClick 0x4C664E4      FreeplayLevelButton::OnClick 0x4C66228
    ldr  x0, [x0, #0x50]                          ldr  x0, [x0, #0x50]      (_loadoutOverlay / _levelOverlay, dump.cs 0x50)
    cbz  x0 -> NullReferenceException             cbz  x0 -> NullReferenceException
    mov  w1, #1 ; bl GameObject.SetActive         mov  w1, #1 ; bl GameObject.SetActive
    ldr  x30, [sp], #0x10                         ldr  x30, [sp], #0x10
    b    0x4C6544C  BackgroundZoomButton::OnClick b    0x4C6544C  BackgroundZoomButton::OnClick
The tail branch is a direct (non-virtual) call of the base method = `base.OnClick()`. Rewind lost the receiver
("an instance method called on an object the code did not keep") and wrote `this.OnClick()`, a virtual self call:
every click recursed until StackOverflowException (boot_play_1208_155831.log line 3281, x2, at
Footlong.FreeplayLoadoutButton.OnClick); the overlay opened but the click never completed. The level button has the
same defect (not clicked in that session). _analysis/work/challenge/tools/self_calls*.py finds no other method in
port/src that calls itself this way.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 470
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
NOTE = '\t\t\t__Rewind.Note("1 part(s) of this method were not recovered: an instance method called on an object the code did not keep");\n'

SITES = [
    ('Footlong/Footlong/FreeplayLoadoutButton.cs', '_loadoutOverlay'),
    ('Footlong/Footlong/FreeplayLevelButton.cs', '_levelOverlay'),
]

if not os.path.exists(path(SITES[0][0])):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

done = 0
for rel, overlay in SITES:
    s = read(rel)
    if TAG in s:
        print(f'{N}: {rel} already applied'); continue
    OLD = (f'\t\tpublic override void OnClick()\n\t\t{{\n{NOTE}'
           f'\t\t\t{overlay}.SetActive(value: true);\n\t\t\tthis.OnClick();\n\t\t}}\n')
    NEW = (f'\t\tpublic override void OnClick()\n\t\t{{\n'
           f'\t\t\t{overlay}.SetActive(value: true);\n'
           f'\t\t\tbase.OnClick(); {TAG}: tail branch to BackgroundZoomButton::OnClick 0x4C6544C (was this.OnClick(): endless recursion)\n\t\t}}\n')
    if s.count(OLD) != 1:
        raise SystemExit(f'{N}: {rel}: OnClick anchor x{s.count(OLD)}')
    write(rel, s.replace(OLD, NEW))
    done += 1
print(f'{N}: Freeplay loadout / level button OnClick -> base.OnClick() ({done} file(s))')
