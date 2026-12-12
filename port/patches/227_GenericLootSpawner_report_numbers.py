"""GenericLootSpawner.Spawn: the numbers in the loot room report (see port/REPAIRS.md #227). RUNTIME (log text only).
After 108.

The "[LootGen] Room Report" Debug.Log of every Facility level prints its budgets as "?" because #108 replaced seven boxed
ints Rewind lost with a placeholder string. Machine code (<Spawn>d__0.MoveNext, 0x4D86174) boxes them as follows (box =
il2cpp_value_box 0x48A12B4 of an int spilled to the stack):
  "\\tLootAsset: {0}\\n\\tItemsSource: {1}\\n\\tTarget budget: {2}\\n\\tRemaining budget: {3}" (0x4D86B34):
      {2} = w25 = (int)(lootEntry.BudgetMultiplier * budget.BaseBudgetValue) (0x4D86A58..0x4D86A8C, boxed at 0x4D86E78),
      {3} = remainingRoomBudget, state machine field 0x9C (0x4D86EB4, boxed at 0x4D86EC4);
  " (+{0} {1})" (0x4D87768): {0} = lootItem.FillRoundCount (LootItem+0x28, 0x4D87720, boxed at 0x4D8773C);
  "\\nJunk spawning: {0} valid junk items, trying to spawn {1}" (0x4D87EA4): {0} = the valid junk list's Count (0x4D87E6C),
      {1} = junkSpawns.Random(...) (IntMinMax.Random 0x4D86C84, kept at [sp+0x1C], 0x4D87E8C);
  "\\nEnd loot room spawning\\nTotal materials spent: {0}\\nUnspent materials: {1}" (0x4D882FC): {0} = roomBudget -
      remainingRoomBudget (fields 0x98 - 0x9C, 0x4D882B4..0x4D882C4 - the same value subtracted from LootBudget.RemainingBudget),
      {1} = remainingRoomBudget (0x4D882E0).
Diagnostics only (the values are already computed in each place); it lets a log say whether "Loot asset generated no
loot" was a budget refusal.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = os.path.join('Footlong', 'Footlong', 'LevelLayoutUtils.cs')
if not os.path.exists(path(P.replace(os.sep, '/'))):
    print('227: LevelLayoutUtils not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #227)'
if TAG in s:
    print('227: already applied'); sys.exit(0)
OLD = '= "?"; // REPAIRED (port/REPAIRS.md #108): a boxed debug number Rewind lost'
NEW = {
    'bits2': ('list.Count', 'the valid junk items (0x4D87E6C)'),
    'bits3': ('num73', 'the junk spawn count, IntMinMax.Random (0x4D86C84)'),
    'bits4': ('num82', 'materials spent, roomBudget - remainingRoomBudget (0x4D882B4)'),
    'bits5': ('CG_remainingRoomBudget_5__12', 'unspent materials (0x4D882E0)'),
    'bits6': ('materialBudgetTarget', 'target budget (0x4D86A8C)'),
    'bits7': ('CG_remainingRoomBudget_5__12', 'remaining room budget (0x4D86EB4)'),
    'bits8': ('fillRoundCount', 'LootItem.FillRoundCount (0x4D87720)'),
}
for var, (expr, what) in NEW.items():
    old = f'object {var} {OLD}'
    if s.count(old) != 1:
        raise SystemExit(f'227: anchor for {var} found {s.count(old)} times, expected 1')
    s = s.replace(old, f'object {var} = {expr}; {TAG}: {what}')
write(P, s)
print('227: GenericLootSpawner.Spawn room report numbers (7)')
