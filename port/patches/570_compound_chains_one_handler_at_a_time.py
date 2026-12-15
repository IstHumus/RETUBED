"""Interactable.AddedToCompound / RemovedFromCompound: an item's parent-handler chains go on and come off the compound's
events one handler at a time (see port/REPAIRS.md #570). RUNTIME. A DELIBERATE DEVIATION FROM THE ORIGINAL.

When an item joins a compound (a magazine locked into a firearm, an attachment on a rail, sosig parts), it adds each of
its six parent-handler chains (OnParentGrab, OnParentDrop, OnParentHoverStart, OnParentHoverEnd, OnParentFirstGrab,
OnParentLastDrop) to the compound's matching event as one delegate, and takes it off again as one delegate when it
leaves (machine code 0x4C8AA34 / 0x4C8AB10, v200596: the fields go straight to the add / remove accessors). Taking a
chain of two or more handlers off with one Delegate.Remove can leave a multicast delegate whose list holds a single
handler; the class library does not fold that back into a plain delegate (Quest's IL2CPP MulticastDelegate.RemoveImpl
0x895D838..0x895D8DC, and Mono's, the same code). The next removal of a single handler from it throws
InvalidOperationException (0x895D80C). That is what happens when the compound is destroyed: Throwable.OnDestroy stops
at its first such removal, and its later unsubscriptions are skipped. Quest throws the same; the PC build no longer does.
The same removal leaves an empty multicast list when the event holds just that chain's handlers in another array
(an array of length 0, 0x895D884). Quest's multicast invoke runs no handler for it (InteractEvent stub 0x4108C0C reads the
length first); the PC player's Mono throws IndexOutOfRangeException on invoke. The guard never makes that list either.

The guard: two helpers on Interactable. RecompAddChain adds the chain's handlers one by one (the same list as the one
Delegate.Combine makes). RecompRemoveChain finds the chain where Delegate.Remove finds it (the last place its handlers
stand together, in order; a single handler it holds when the event has only one), takes the handlers from the end of the
event's list down to that place off one by one, and puts the ones after the chain back in order. The event ends with the
same handlers in the same order as with Delegate.Remove, always as a well-formed delegate. Handlers repeated in several
chains (SosigBody.LinkGrabbed on every link, a VirtualJoint's GrabChanged on both of its bodies) stay where the original
leaves them; taking the chain's own handlers off from their last place would not do that.

Nothing is quoted from the recovered code: the six add and the six remove statements (an event of the compound's
Interactable, a parent-handler field of this one) are found by their shape inside the two methods, the backing field of
each event by its declaration.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 570
P = 'Footlong/Footlong/Interactable.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: Interactable not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
NL = '\r\n' if '\r\n' in s else '\n'
for helper in ('RecompAddChain', 'RecompRemoveChain'):
    if re.search(rf'\b{helper}\b', s):
        raise SystemExit(f'{N}: {helper} already in the file')

W = r'[A-Za-z_]\w*'


def method(name):
    ms = list(re.finditer(rf'private void {name}\(CompoundRigidbody (?P<p>{W})\)\s*\{{', s))
    if len(ms) != 1:
        raise SystemExit(f'{N}: Interactable.{name}(CompoundRigidbody) x{len(ms)}')
    a = ms[0].end() - 1
    return a, _block_end(s, a), ms[0]['p']


def statements(body, par, op):
    rx = re.compile(rf'^(?P<i>[ \t]*){re.escape(par)}\.(?P<o>{W})\.(?P<ev>{W}) {re.escape(op)}= this\.(?P<f>{W});[ \t]*\r?$', re.M)
    return list(rx.finditer(body))


def field_of(ev):
    if len(re.findall(rf'^[ \t]*private InteractEvent m_{ev};', s, re.M)) != 1:
        raise SystemExit(f'{N}: no single backing field for {ev}')
    return f'm_{ev}'


edits = []   # (start, end, text) in s, applied from the back
helpers_at = None
for name, op in (('AddedToCompound', '+'), ('RemovedFromCompound', '-')):
    a, b, par = method(name)
    body = s[a:b]
    st = statements(body, par, op)
    if len(st) != 6:
        raise SystemExit(f'{N}: {name}: expected six chain statements, found {len(st)}')
    owners = {m['o'] for m in st}
    if len(owners) != 1 or len({m['ev'] for m in st}) != 6 or len({m['f'] for m in st}) != 6:
        raise SystemExit(f'{N}: {name}: the statements do not pair six events of one Interactable with six fields')
    if any(not re.fullmatch(r'm_OnParent\w+', m['f']) for m in st):
        raise SystemExit(f'{N}: {name}: a field is not a parent-handler chain')
    tgt = f'{par}.{owners.pop()}'
    for k, m in enumerate(st):
        i, ev, f = m['i'], m['ev'], m['f']
        tag = f' {TAG}: one handler at a time (a deliberate deviation)' if k == 0 else ''
        if op == '+':
            text = f'{i}RecompAddChain(this.{f}, h => {tgt}.{ev} += h);{tag}'
        else:
            text = f'{i}RecompRemoveChain({tgt}.{field_of(ev)}, this.{f}, h => {tgt}.{ev} -= h, h => {tgt}.{ev} += h);{tag}'
        line_end = m.end() - (1 if body[m.end() - 1:m.end()] == '\r' else 0)
        edits.append((a + m.start(), a + line_end, text))
    if name == 'RemovedFromCompound':
        helpers_at = b
if helpers_at is None:
    raise SystemExit(f'{N}: RemovedFromCompound not found')

ind = re.match(r'[ \t]*', s[s.rfind('\n', 0, helpers_at - 1) + 1:]).group(0)
b2 = ind + '\t'
b3 = b2 + '\t'
helpers = [
    '',
    '',
    f'{ind}{TAG}: a deliberate deviation from the original, which adds and removes each chain as one delegate.',
    f'{ind}// Removing a chain of two or more that way can leave a one-handler multicast list, and the next single removal',
    f'{ind}// from it throws InvalidOperationException (on Quest too): Throwable.OnDestroy of a compound stopped there.',
    f'{ind}// The chain goes on one handler at a time: the same list as Delegate.Combine makes.',
    f'{ind}private static void RecompAddChain(InteractEvent chain, Action<InteractEvent> add)',
    f'{ind}{{',
    f'{b2}if ((object)chain == null)',
    f'{b2}{{',
    f'{b3}return;',
    f'{b2}}}',
    f'{b2}Delegate[] each = chain.GetInvocationList();',
    f'{b2}for (int i = 0; i < each.Length; i++)',
    f'{b2}{{',
    f'{b3}add((InteractEvent)each[i]);',
    f'{b2}}}',
    f'{ind}}}',
    '',
    f'{ind}// The chain comes off where Delegate.Remove takes it: the last place its handlers stand together in order (when the',
    f'{ind}// event holds one handler and the chain two or more, that handler goes if the chain holds it). The handlers from',
    f'{ind}// the end of the list down to that place come off one at a time, those after the chain go back in order: the same',
    f'{ind}// handlers in the same order as Delegate.Remove leaves, always a well-formed delegate.',
    f'{ind}private static void RecompRemoveChain(InteractEvent have, InteractEvent chain, Action<InteractEvent> remove, Action<InteractEvent> add)',
    f'{ind}{{',
    f'{b2}if ((object)have == null || (object)chain == null)',
    f'{b2}{{',
    f'{b3}return;',
    f'{b2}}}',
    f'{b2}Delegate[] list = have.GetInvocationList();',
    f'{b2}Delegate[] take = chain.GetInvocationList();',
    f'{b2}if (list.Length == 1 && take.Length > 1)',
    f'{b2}{{',
    f'{b3}if (Array.IndexOf(take, list[0]) >= 0)',
    f'{b3}{{',
    f'{b3}\tremove((InteractEvent)list[0]);',
    f'{b3}}}',
    f'{b3}return;',
    f'{b2}}}',
    f'{b2}int at = -1;',
    f'{b2}for (int i = list.Length - take.Length; i >= 0; i--)',
    f'{b2}{{',
    f'{b3}int j = 0;',
    f'{b3}while (j < take.Length && list[i + j].Equals(take[j]))',
    f'{b3}{{',
    f'{b3}\tj++;',
    f'{b3}}}',
    f'{b3}if (j == take.Length)',
    f'{b3}{{',
    f'{b3}\tat = i;',
    f'{b3}\tbreak;',
    f'{b3}}}',
    f'{b2}}}',
    f'{b2}if (at < 0)',
    f'{b2}{{',
    f'{b3}return;',
    f'{b2}}}',
    f'{b2}for (int i = list.Length - 1; i >= at; i--)',
    f'{b2}{{',
    f'{b3}remove((InteractEvent)list[i]);',
    f'{b2}}}',
    f'{b2}for (int i = at + take.Length; i < list.Length; i++)',
    f'{b2}{{',
    f'{b3}add((InteractEvent)list[i]);',
    f'{b2}}}',
    f'{ind}}}',
]
edits.append((helpers_at, helpers_at, NL.join(helpers)))
for a, b, text in sorted(edits, reverse=True):
    s = s[:a] + text + s[b:]
if not re.search(r'^using System;', s, re.M):
    raise SystemExit(f'{N}: Interactable.cs does not use System (Action, Delegate, Array)')
write(P, s)
print(f'{N}: Interactable.AddedToCompound / RemovedFromCompound add and remove the six parent-handler chains one handler at a time')
