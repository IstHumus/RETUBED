"""MeleeWeapon.OnCollisionEnter: the blunt-hit receivers are collected in a pooled list inside `using` (see
port/REPAIRS.md #280). RUNTIME.

0x4E793B8 (v200584). After the BluntHitSummary is built (#069), the machine code does:
  0x4E798AC  CollectionPool<List<IGetBluntHit>, IGetBluntHit>.Get(out value) -> PooledObject {x0, x1} at sp+0x18;
             IL2CPP's finally frame at sp = { pending exception = 0, &pooled }
  0x4E798C4  collision.collider (null -> NRE) .GetComponents(value)
  0x4E798E8  value.Count == 0 && collision.rigidbody != null -> collision.rigidbody.GetComponents(value)
  0x4E7995C  for i < value.Count: value[i] (null -> NRE), interface dispatch IGetBluntHit slot 0 = BluntHit, with the
             344-byte summary copied (memcpy 0x158 to sp+0x330)
  0x4E79ABC  bl 0x4103064 - the finally: 0x74773F8 = PooledObject<T>.Dispose (m_Pool?.Release(m_ToReturn)), then
             rethrow a pending exception ([frame] != 0 -> 0x48A13D0); the landing pad (0x4E79A9C) takes the same helper
  0x4E79AC8  ExtraCollisionImpulse(collision, Rigidbody, extraImpulse)
That is `using (CollectionPool<...>.Get(out value)) { ... }` followed by ExtraCollisionImpulse. 0x4103064 is v200584's
address; Rewind's source names it by the v200551 address 0x40F4194 (000_build_map.v200584.tsv). Rewind left the
finally as an effect that threw after every blunt hit strong enough to count (3 per Habs run in boot_w2b_habs.log):
the pooled list was never returned and ExtraCollisionImpulse never ran, so melee hits lost their extra push. Its
`catch (Exception) { goto ... }` also swallowed exceptions the game lets propagate. The early null-check paths
(Rigidbody / collision / contact colliders null) end in IL2CPP's stack-protector check before the NRE helper; Rewind's
StackCheckFail effect there is replaced by the NullReferenceException the game raises (canary intact, as #245).

v200596 changed the method's logic before the pooled block (melee hit registration: the hit speed is now the
contact-normal component of the relative velocity, the held-weapon test sets a flag that a dispatch block after the
finally reads, the summary is 336 bytes without `impulse`, strength factor 1.5); the pooled block itself is the same.
Rewind now places the blocks after the try in another order (flag dispatch, stack-check, ExtraCollisionImpulse,
finally), so this patch works on the tail by block: the try/catch becomes the `using`, the finally block and the
stack-check block (no longer reached) are dropped, every other block (the flag dispatch) is kept as it is. Labels are
temporaries: found by what they hold, never by number.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

P = 'Footlong/Footlong/MeleeWeapon.cs'
if not os.path.exists(path(P)):
    print('280: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #280)'
if TAG in s:
    print('280: already applied'); sys.exit(0)

ms = list(re.finditer(r'\n\t\tprivate void OnCollisionEnter\(Collision collision\)\n\t\t\{\n', s))
if len(ms) != 1: raise SystemExit(f'280: OnCollisionEnter x{len(ms)}')
m0 = ms[0].end() - 1
m1 = _block_end(s, s.index('{', ms[0].start()))
body = s[m0:m1]

SCF = re.compile(r'\t\t\t(IL_\w+):\n\t\t\t__Rewind\.Effect\("__StackCheckFail\(\)"\);\n\t\t\t__Rewind\.Effect\("__noreturn\(\)"\);\n'
                 r'\t\t\treturn;\n')
scf = SCF.findall(body)
if len(scf) != 1: raise SystemExit(f'280: stack-check block x{len(scf)}')
scf = scf[0]

# 1. the method-level null paths: canary compare + jump to the stack-check block -> the NRE the game raises
NULLS = re.compile(r'\t\t\tif \(\d+L == (\w+)\)\n\t\t\t\{\n\t\t\t\tthrow new NullReferenceException\(\);\n\t\t\t\}\n'
                   r'\t\t\tgoto ' + scf + r';\n')
n = NULLS.findall(body)
if len(n) != 1: raise SystemExit(f'280: null paths x{len(n)}')
body = NULLS.sub(f'\t\t\tthrow new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8\n',
                 body)

# 2. the pooled block: Get(out value) + try/catch -> using; the blocks after it by what they hold
GET = '\t\t\tCollectionPool<List<IGetBluntHit>, IGetBluntHit>.Get(out value);\n\t\t\ttry\n\t\t\t{\n'
if body.count(GET) != 1: raise SystemExit(f'280: pooled block x{body.count(GET)}')
i = body.index(GET)
try_end = _block_end(body, i + len(GET) - 2)
c = re.compile(r'\n\t\t\tcatch \(Exception\)\n\t\t\t\{\n\t\t\t\tgoto (IL_\w+);\n\t\t\t\}\n').match(body, try_end)
if not c: raise SystemExit('280: catch (Exception) after the pooled try not found')
fin = c.group(1)
trybody = body[i:try_end]
if (len(re.findall(r'\w+\.GetComponents\(value\);', trybody)) != 2
        or len(re.findall(r'\.BluntHit\((?:\(BluntHitSummary\)\w+|bluntHitSummary)\);', trybody)) != 1):
    raise SystemExit('280: the pooled try is not the GetComponents / BluntHit loop')
if not re.search(r'\bBluntHitSummary bluntHitSummary = new BluntHitSummary\b', body[:i]):
    raise SystemExit('280: the BluntHitSummary built by #069 (bluntHitSummary) is not before the pooled block')
tail = body[c.end():body.rindex('\n\t\t}') + 1]  # the blocks after the catch, up to the method's closing brace
lead = re.match(r'\t\t\tgoto (IL_\w+);\n', tail)
if not lead or lead.group(1) != scf: raise SystemExit('280: the try does not fall through to the stack-check block')
tail = tail[lead.end():]
blocks = re.split(r'(?m)^(?=\t\t\tIL_\w+:\n)', tail)
if blocks[0]: raise SystemExit('280: unlabeled code after the pooled try')
kept, impulse = [], None
for b in blocks[1:]:
    lbl = re.match(r'\t\t\t(IL_\w+):\n', b).group(1)
    if lbl == scf:
        continue                                # stack-check: no longer reached (null paths throw, try is gone)
    if lbl == fin:
        if not re.fullmatch(r'\t\t\tIL_\w+:\n\t\t\t__Rewind\.Effect\("__native_0x40F4194\(__frame\(\)[^\n]*"\);\n'
                            r'\t\t\tgoto (IL_\w+);\n', b):
            raise SystemExit(f'280: the finally block {fin} is not the PooledObject.Dispose helper (0x40F4194)')
        impulse = re.search(r'goto (IL_\w+);\n$', b).group(1)
        continue
    kept.append((lbl, b))
if impulse is None: raise SystemExit(f'280: the finally block {fin} was not found')
k = [j for j, (lbl, b) in enumerate(kept) if lbl == impulse]
if len(k) != 1 or not re.fullmatch(r'\t\t\tIL_\w+:\n\t\t\tExtraCollisionImpulse\(collision, Rigidbody, extraImpulse\);\n'
                                   r'(?:\t\t\treturn;\n)?', kept[k[0]][1]):
    raise SystemExit(f'280: ExtraCollisionImpulse after the finally ({impulse}) not found')
if k[0] != len(kept) - 1:
    raise SystemExit('280: ExtraCollisionImpulse is not the last block after the pooled try (unexpected layout)')
kept[-1] = (impulse, kept[-1][1].replace('\t\t\treturn;\n', ''))
after = ''.join(b for _, b in kept)
if not after.startswith(f'\t\t\t{impulse}:\n'):
    after = f'\t\t\tgoto {impulse};\n' + after
body = body[:i] + f'''			using (CollectionPool<List<IGetBluntHit>, IGetBluntHit>.Get(out value)) {TAG}: the finally 0x4103064 (v200584) is PooledObject.Dispose + rethrow
			{{
				collision.collider.GetComponents(value);
				if (value.Count == 0 && collision.rigidbody != null)
				{{
					collision.rigidbody.GetComponents(value);
				}}
				for (int i = 0; i < value.Count; i++)
				{{
					value[i].BluntHit(bluntHitSummary); // REPAIRED (port/REPAIRS.md #069)
				}}
			}}
''' + after + '\t\t}'
for lbl in (scf, fin):
    if re.search(r'\bgoto ' + lbl + r';', body): raise SystemExit(f'280: {lbl} is still the target of a jump')

# 3. the note: every part it lists is repaired (#069 the frame copies, this patch the rest)
NOTE = re.compile(r'\t\t\t__Rewind\.Note\("\d+ part\(s\) of this method were not recovered: runtime helper Memset not '
                  r'translated;[^"\n]*"\);\n')
if len(NOTE.findall(body)) != 1: raise SystemExit(f'280: note x{len(NOTE.findall(body))}')
body = NOTE.sub('', body)
if '__Rewind.' in body: raise SystemExit('280: Rewind placeholders left in OnCollisionEnter (#069 frame copies missing?)')
s = s[:m0] + body + s[m1:]
write(P, s)
print('280: MeleeWeapon.OnCollisionEnter pooled blunt-hit list')
