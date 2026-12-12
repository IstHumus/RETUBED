"""ConfiguR.PortAddRow (#400): leave a new row ACTIVE while it is set up, as DoInitialize does. RUNTIME, PORT.

Defect (user report: the grenade handle of our option sliders sat at the far left/right end of the track, the game's
own sits under the selected option's label): FixedVendOSSlider.SetOptions instantiates one label per option into its
_optionsContainer (a HorizontalLayoutGroup), forces the canvas / layout update and then sets the handle slide area from
the laid-out labels: offsetMin.x = first label's anchoredPosition.x, offsetMax.x = -(container width - last label's
anchoredPosition.x), so the handle travels from the first label's center to the last one's and sits under the selected
label. The game's DoInitialize instantiates the row (active, under the active input container), calls SetOptions, and
only THEN deactivates rows of other tabs (gameObject2.SetActive(tab == _homeCat)). #400's PortAddRow deactivated the row
(SetActive(key == _currentTab), false for every port row during the hook) BEFORE the kit called SetOptions: an inactive
row is not laid out, the labels' anchoredPositions were stale, and the slide area was wrong (handle at the ends).

Fix: PortAddRow leaves the row active; the kit sets it up; the DoInitialize callback runs LoadTab(_homeCat) right after
PortRaisePagesRequested, which hides every row not on the home tab, exactly as for the game's rows. PortShowCurrentTab()
re-applies LoadTab for rows added outside that hook.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 402
TAG = f'// PORT (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/ConfiguR/ConfiguR.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
if '// PORT (port/REPAIRS.md #400)' not in s:
    raise SystemExit(f'{N}: needs #400 first')
OLD = '\t\t\trows.Add(row.gameObject);\n\t\t\trow.gameObject.SetActive(key == _currentTab);\n\t\t\treturn row;\n'
NEW = (f'\t\t\trows.Add(row.gameObject);\n'
       f'\t\t\t{TAG}: left active while the caller sets it up (FixedVendOSSlider.SetOptions lays out its option labels and\n'
       f'\t\t\t// places the handle slide area from them); LoadTab(_homeCat) after the hook hides it, as DoInitialize does\n'
       f'\t\t\treturn row;\n')
OLD2 = '\t\tprivate void PortRaisePagesRequested() // PORT (port/REPAIRS.md #400)\n'
NEW2 = (f'\t\t{TAG}: show only the current tab\'s rows (for rows added outside the PortPagesRequested hook)\n'
        f'\t\tpublic void PortShowCurrentTab()\n\t\t{{\n\t\t\tLoadTab(string.IsNullOrEmpty(_currentTab) ? _homeCat : _currentTab);\n\t\t}}\n\n' + OLD2)
for old, what in ((OLD, 'PortAddRow SetActive'), (OLD2, 'PortRaisePagesRequested')):
    if s.count(old) != 1:
        raise SystemExit(f'{N}: {what} anchor found {s.count(old)} times (expected 1)')
s = s.replace(OLD, NEW).replace(OLD2, NEW2)
write(P, s)
print(f'{N}: PortAddRow leaves rows active during set-up; PortShowCurrentTab added')
