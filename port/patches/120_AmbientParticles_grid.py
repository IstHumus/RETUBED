"""AmbientParticleManager.ParticleState: its 3x3x3 System[,,] grid (see port/REPAIRS.md #120). RUNTIME. After 099.

Ambient particles (floating dust etc.) are a ring buffer of 3x3x3 particle systems around the player's head. The
grid is a 3D array of 16-byte structs (system 0, currentDensity 8, baseEmissionRate 12 - element (i, j, k) at
data + 32 + ((k + len2 * (j + len1 * i)) << 4)); Rewind translated neither its allocation (GenArrayNew) nor any
access, so the constructor threw and #109 had to skip ambient particles. Re-lifted from the recovered code:
* constructor: systems = new System[3, 3, 3]; per cell (num5, num6, num7): the prefab's ParticleSystem instantiated,
  the fading material set, baseEmissionRate = num4 (density x cell volume / particle lifetime), box shape of the
  cell size, local simulation
* UpdateSystems: the cell [x mod 3, y mod 3, z mod 3] (num17, num19, num20) - moved to its grid position, shown when
  its blended density is positive, and when the density changed: currentDensity stored, emission rate = density x
  baseEmissionRate, Play()
#109's skip of ambient particles is removed.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #120)'
P = os.path.join('Footlong', 'Footlong', 'AmbientParticleManager.cs')
s = read(P)
done = []

# --- allocation -------------------------------------------------------------------------------------------------
old = _anchor('A1:58:2:4:125:3cbd9dc877ea0c93:aca1aa0a40aaa0833ab320c8:b2ec83606f31809748550afa')  # anchor: 2 line(s) of AmbientParticleManager.cs, System
if s.count(_resolve(s, old)) != 1: raise SystemExit('120: allocation not found')
s = s.replace(_resolve(s, old), f'systems = new System[3, 3, 3]; {TAG}')
done.append('alloc')

# --- constructor cell body ----------------------------------------------------------------------------------------
i = s.index(_resolve(s, _anchor('A1:111:1:7:23:0eff7010a3659d6e:0eff7010a3659d6ed5d6f3a1:50a2a5163978f23ef50af75d')))  # anchor: 1 line(s) of AmbientParticleManager.cs, System
j = s.index(_resolve(s, _anchor('A1:133:1:7:60:f585cf93e8c8fe87:f585cf93e8c8fe8781c3e086:cee932aa38dd0bab14189194')), i) + len('main2.simulationSpace = ParticleSystemSimulationSpace.Local;')  # anchor: 1 line(s) of AmbientParticleManager.cs, System
ind = '\t\t\t\t\t\t\t'
body = f'''{TAG}: one cell of the 3x3x3 grid
{ind}ref System cell = ref systems[(int)num5, (int)num6, (int)num7];
{ind}cell.system = UnityEngine.Object.Instantiate(def.Prefab).GetComponent<ParticleSystem>();
{ind}cell.system.GetComponent<ParticleSystemRenderer>().sharedMaterial = material;
{ind}cell.baseEmissionRate = num4;
{ind}ParticleSystem.ShapeModule shape = cell.system.shape;
{ind}shape.shapeType = ParticleSystemShapeType.Box;
{ind}float num15 = gridCellSize;
{ind}Vector3 scale = new Vector3(num15, num15, num15);
{ind}shape.scale = scale;
{ind}ParticleSystem.MainModule main2 = cell.system.main;
{ind}main2.simulationSpace = ParticleSystemSimulationSpace.Local;'''
s = s[:i] + body + s[j:]
done.append('constructor cells')

# --- UpdateSystems ------------------------------------------------------------------------------------------------
E = 'systems[(int)num17, (int)num19, (int)num20]'
ELEM = r'__load8\(\(tB \+ 32L\)\) \* \(t36 \+ \(__load8\(\(tB \+ 16L\)\) \* t33\)\)\) << 4\)\)\)\) \+ \(t37 << 4\)\)\)'.replace('tB', r't\d+')
PFX = r'__address\(\(__address\(\(__address\(__reference_arithmetic\(\(t\d+ \+ \(\('
a = s.index(_resolve(s, _anchor('A1:265:1:3:27:d5c008b025bb0e62:d5c008b025bb0e629f8fc31e:02ff9b0cdd8acf5e4717503c')))  # anchor: 1 line(s) of AmbientParticleManager.cs, System.UpdateSystems
b = s.index(_resolve(s, _anchor('A1:466:1:3:24:9a5dbc1ee3c0ac48:9a5dbc1ee3c0ac485373da5e:ee8af2fcb6ea44c91c4723fe')), a)  # anchor: 1 line(s) of AmbientParticleManager.cs, System.UpdateView
u = s[a:b]
n_total = 0
def rs(pat, new, need=None):
    global u, n_total
    u, n = re.subn(pat, new, u)
    if need is not None and n != need: raise SystemExit(f'120: UpdateSystems {pat[:60]}: {n}')
    n_total += n
# the array's bounds loads (dead)
rs(r'\n[ \t]*long num\d+ = __Rewind\.Opaque<long>\("__load8\(__address\(__reference_arithmetic\(\(t\d+ \+ 16L\)\)\)\)"\);', '')
# element field reads
rs(r'__Rewind\.Opaque<(?:UnityEngine\.Object|Component|ParticleSystem)>\("__load8\(' + PFX + ELEM + r' \+ 32L\)\)\)"\)', E + '.system', need=4)
rs(r'__Rewind\.Opaque<int>\("__load4\(' + PFX + ELEM + r' \+ 40L\)\)\)"\)', f'BitConverter.SingleToInt32Bits({E}.currentDensity)', need=1)
rs(r'__Rewind\.Opaque<int>\("__load4\(' + PFX + ELEM + r' \+ 44L\)\)\)"\)', f'BitConverter.SingleToInt32Bits({E}.baseEmissionRate)', need=1)
# the emission update: the element's address, its system, the density store
rs(r'\n[ \t]*long num\d+ = __Rewind\.Opaque<long>\("__address\(\(__address\(__reference_arithmetic\(\(t\d+ \+ \(\(' + ELEM + r'"\);', '', need=1)
rs(r'long bits = __Rewind\.Opaque<long>\("__load8\(__address\(\(t\d+ \+ 32L\)\)\)"\);', f'{E}.currentDensity = num36; {TAG}', need=1)
rs(r'__Rewind\.Effect\("__store4\(__address\(\(t\d+ \+ 40L\)\), t\d+\)"\);\n', '', need=1)
rs(r'__Rewind\.Reference<ParticleSystem>\(bits\)\.emission', f'{E}.system.emission', need=1)
s = s[:a] + u + s[b:]
done.append(f'UpdateSystems ({n_total} sites)')

# --- #109's temporary skip, if present ----------------------------------------------------------------------------
m = re.search(r'ParticleState particleState;\n\t+try\n\t+\{\n\t+particleState = new ParticleState\(asset\);\n\t+\}\n\t+catch \(NotSupportedException ex\)\n\t+\{\n(?:[^\n]*\n)*?\t+return;\n\t+\}', s)
if m:
    s = s[:m.start()] + 'ParticleState particleState = new ParticleState(asset);' + s[m.end():]
    done.append('#109 skip removed')

write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'120: ambient particle grid: {", ".join(done)}; placeholders left: {left}')
