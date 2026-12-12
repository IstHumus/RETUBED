"""DeathTrigger: a player standing in a death trigger is killed even when the body capsule never touches it. RUNTIME, PORT.

Player report (2026-12-10): "the void in the bathroom does not kill / respawn you unless you crouch".

Why (read from the game, v200584; the Quest build's code is the same, RaycastCharacterController.UpdateCapsuleSize was
compared with libil2cpp.so 0x4CE854C):
  * DeathTrigger.OnTriggerEnter only reacts to a collider whose own GameObject carries Player: the character motor's
    capsule. The head and torso hitboxes are other GameObjects.
  * RaycastCharacterController.UpdateCapsuleSize shortens that capsule with a ray cast down from the head, and that ray
    also hits triggers (Physics.queriesHitTriggers is on): the capsule ends just above the first collider under the head.
  * Room_Bunker_Bathroom_Void is the one pit whose trigger is shallow: a box 1.4 m high whose top is 1.26 m above a
    solid pit floor (the other pits' triggers are 7 to 20 m down, with nothing under them). A standing player falls onto
    that floor with the head above the trigger: the ray hits the trigger's top, the capsule stops short of it and never
    overlaps, so nothing fires. Crouching puts the head inside the trigger: the ray starts inside and misses it, the
    capsule is full length and overlaps.
  * With teleport locomotion the fall is a teleport onto the pit floor with the capsule still sized from above, which
    overlaps: that is probably why the pit works for players who teleport.

The repair leaves the capsule alone (changing the ray would change the body's shape near every trigger in the game) and
adds one test to DeathTrigger: while the player's feet (the Player transform, the character motor's base) are inside this
trigger's collider, it runs its own OnTriggerEnter with the player's capsule, at most once a second. A player whose feet
are inside a death trigger is in it by any reading. Deliberately different from the Quest code; nothing recovered is
changed, a method and two fields are added.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// PORT (port/REPAIRS.md #556)'
P = 'Footlong/Footlong/DeathTrigger.cs'
if not os.path.exists(path(P)):
    print('556: no DeathTrigger in the tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print('556: already applied'); sys.exit(0)

m = list(re.finditer(r'^([ \t]*)private void OnTriggerEnter\(Collider other\)[ \t]*\r?$', s, re.M))
if len(m) != 1:
    raise SystemExit(f'556: OnTriggerEnter: expected once, found {len(m)}')
nl = '\r\n' if '\r\n' in s else '\n'
ind = m[0].group(1)
ADD = f'''{ind}{TAG}: the player's feet inside this trigger count as entering it (the body capsule can stop short
{ind}// of a shallow pit trigger: see port/patches/556_PORT_DeathTrigger_feet_in_pit.py)
{ind}private Collider portOwnCollider;

{ind}private float portNextFeetCheck;

{ind}private void FixedUpdate()
{ind}{{
{ind}	if (Time.unscaledTime < portNextFeetCheck)
{ind}	{{
{ind}		return;
{ind}	}}
{ind}	Player player = Singleton<Player>.I;
{ind}	if (player == null || player.IsDead)
{ind}	{{
{ind}		return;
{ind}	}}
{ind}	if (portOwnCollider == null)
{ind}	{{
{ind}		portOwnCollider = GetComponent<Collider>();
{ind}		if (portOwnCollider == null)
{ind}		{{
{ind}			portNextFeetCheck = float.MaxValue;
{ind}			return;
{ind}		}}
{ind}	}}
{ind}	if (!portOwnCollider.enabled || !portOwnCollider.isTrigger || portOwnCollider is MeshCollider)
{ind}	{{
{ind}		return;
{ind}	}}
{ind}	Vector3 feet = player.transform.position + Vector3.up * 0.02f;
{ind}	if (!portOwnCollider.bounds.Contains(feet) || (portOwnCollider.ClosestPoint(feet) - feet).sqrMagnitude > 1E-08f)
{ind}	{{
{ind}		return;
{ind}	}}
{ind}	Collider body = player.GetComponent<Collider>();
{ind}	if (body == null)
{ind}	{{
{ind}		return;
{ind}	}}
{ind}	portNextFeetCheck = Time.unscaledTime + 1f;
{ind}	Debug.Log("[DeathTrigger] the player's feet are inside '" + name + "' (body capsule not touching it): treated as entering");
{ind}	OnTriggerEnter(body);
{ind}}}

'''.replace('\n', nl)
s = s[:m[0].start()] + ADD + s[m[0].start():]
write(P, s)
print('556: DeathTrigger - feet inside the trigger count as entering (shallow pit)')
