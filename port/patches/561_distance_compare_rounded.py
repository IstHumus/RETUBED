"""Distance comparers: both sides rounded to float before they are compared. Three places. RUNTIME.

Three sort callbacks compute a squared distance for each of the two elements and compare them: the first distance is
stored in a float local, the second is the argument of the comparison call, still an unstored expression. In the
Quest build both are single-precision registers. On the PC player's Mono the stored one has been rounded to float
and the unstored one has not, so the two differ in the last bits even when both elements are the same one: measured
in the player, a hit compared with itself was "not equal" in 4310 of 20000 random cases.

  RaycastHitComparer.Compare            a projectile's hits of one step, nearest first (ResolveHitsJob sorts them when
                                        there are two or more). Unity.Collections checks a comparer before it sorts
                                        (on in this player) and throws "Comparison function is incorrect": the job
                                        stopped for that chunk, the step's hits were lost, and the log filled up
                                        (about 42,000 exceptions in under a minute of sosig gunfire, 2026-12-12)
  SecuritySystem (alert responders)     the extruders nearest to the alert first
  LootPoint.TryPackLoot                 loot items by size, largest first

Fix: the stored distance is assigned through an explicit float conversion, the other one goes into a float local
the same way, and the result is -1 / 0 / 1 from the two locals. Measured after the fix: 0 of 20000.

Nothing is quoted from the recovered code: the return statement is found by its shape (a local compared with an
expression), the local's declaration by its name. Each file must match exactly once.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 561
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
FILES = [
    'Footlong.Ballistics/Footlong/Ballistics/RaycastHitComparer.cs',
    'Footlong/Footlong/SecuritySystem.cs',
    'Footlong/Footlong/PCG/LootPoint.cs',
]
# `return <local>.CompareTo(<an expression with arithmetic in it>);` - a plain `a.CompareTo(b)` of two stored values
# is not this defect and does not match
RETURN = re.compile(r'^(?P<indent>[ \t]*)return (?P<local>[A-Za-z_]\w*)\.CompareTo\((?P<expr>[^;\n]*[*+][^;\n]*)\);[ \t]*$', re.M)

done = []
for rel in FILES:
    if not os.path.exists(path(rel)):
        print(f'{N}: {rel} not in this tree - skipped')
        continue
    s = read(rel)
    if TAG in s:
        print(f'{N}: {rel} already repaired')
        continue
    ms = list(RETURN.finditer(s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {rel}: expected one distance comparison, found {len(ms)}')
    m = ms[0]
    local, expr, indent = m.group('local'), m.group('expr'), m.group('indent')
    # the last declaration of that local before the comparison: `float <local> = <expression>;`
    decls = list(re.finditer(r'^([ \t]*)float ' + re.escape(local) + r' = ([^;\n]+);[ \t]*$', s[:m.start()], re.M))
    if not decls:
        raise SystemExit(f'{N}: {rel}: no declaration of {local} before the comparison')
    d = decls[-1]
    other = f'port{N}Other'
    if other in s:
        raise SystemExit(f'{N}: {rel}: the name {other} is taken')
    new_return = (f'{indent}float {other} = (float)({expr}); {TAG}: both distances rounded to float, then compared\n'
                  f'{indent}return {local} < {other} ? -1 : ({local} > {other} ? 1 : 0);')
    new_decl = f'{d.group(1)}float {local} = (float)({d.group(2)}); {TAG}'
    s = s[:d.start()] + new_decl + s[d.end():m.start()] + new_return + s[m.end():]
    write(rel, s)
    done.append(os.path.basename(rel))

if done:
    print(f'{N}: distance comparers compare rounded floats: ' + ', '.join(done))
