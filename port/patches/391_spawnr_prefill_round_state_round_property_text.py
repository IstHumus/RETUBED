"""Spawnr: magazines spawn empty in sandbox; Round.SavableStateType; TagRoundPropertyExtension.DisplayText
(see port/REPAIRS.md #391). RUNTIME.

1. Sandbox / free spawning: ItemItemSpawnerPage.Spawn(int) and ItemRelatedItem.Spawn pass a configureItem callback
   that pre-fills a spawned round container (RoundContainerUtil.TryLoadRoundContainerWithDefaultRound) when
   ItemSpawner.ShouldFillRoundContainer() (true outside the Hub and the Facility). In the build the callbacks
   null-check the page's spawner field and call ShouldFillRoundContainer (0x4F3D944) with a dead x0:
   ItemItemSpawnerPage.<Spawn>b__45_0 (0x4F3D888): `ldr x8, [x0+0x20] (ItemSpawnerPage.ItemSpawner); cbz -> NRE;
   bl 0x4F3D944`; ItemRelatedItem.<Spawn>b__14_0 (0x4F3E494): `ldr x8, [x20+0x58] (_itemSpawner); cbz; bl 0x4F3D944`.
   ShouldFillRoundContainer only reads SceneSettings / CommonGameModes statics (its first x0 uses are writes).
   Rewind wrote the receiver as `((ItemSpawner)(object)this)` - an InvalidCastException inside the callback, which
   ItemSpawner.SpawnItem's async state machine swallows into its Awaitable: no error, and the magazine stays empty.
   Repaired: `ItemSpawner.ShouldFillRoundContainer()` / `_itemSpawner.ShouldFillRoundContainer()`.
2. Round.SavableStateType (0x4E98F38): `ldr x8, [x0+0x80] (roundData); cbz; b 0x4E98F4C (RoundData.
   get_SavableStateType)` with the Round still in x0; RoundData.get_SavableStateType never reads x0 (0x4E98F4C..
   0x4E98F98). Rewind wrote `((RoundData)(object)this)`, an InvalidCastException for every saved loose round.
   Repaired: `roundData.SavableStateType`.
3. TagRoundPropertyExtension.DisplayText (Footlong.Content.Definitions, 0x4BE1548): the class-init test before the
   second DisplayNames read (`ldr w9, [klass, #0xE4]; cbnz; bl 0x48A12AC`, 0x4BE15E8) was left as
   `__Rewind.Opaque<int>("__undefined()")`; both arms read the same static (the #291 pattern). Seen in the range
   play log (gap coverage, line 887) - the round-property line of the Spawnr item metadata.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

NUM = '391'
TAG = f'// REPAIRED (port/REPAIRS.md #{NUM})'


def patch(P, subs, note_prefixes, what):
    if not os.path.exists(path(P)):
        print(f'{NUM}: {P} not in this tree'); return
    s = read(P)
    if TAG in s:
        print(f'{NUM}: {P} already applied'); return
    for old, new in subs:
        if s.count(old) != 1: raise SystemExit(f'{NUM}: {P} x{s.count(old)}: {old.strip()[:70]}')
        s = s.replace(old, new)
    lines = s.split('\n')
    for pre in note_prefixes:
        k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(pre)]
        if len(k) != 1: raise SystemExit(f'{NUM}: {P} note x{len(k)}: {pre[:60]}')
        del lines[k[0]]
    write(P, '\n'.join(lines))
    print(f'{NUM}: {what}')


patch('Footlong/Footlong/VendOS/ItemSpawner/ItemItemSpawnerPage.cs', [(
    '''				if (((ItemSpawner)(object)this).ShouldFillRoundContainer() && spawnedObj != null && _item.HasProperty<ItemRoundContainerDef>())
''', f'''				if (ItemSpawner.ShouldFillRoundContainer() && spawnedObj != null && _item.HasProperty<ItemRoundContainerDef>()) {TAG}: [this+0x20] null-checked, x0 dead (0x4F3D8C4)
''')], [], 'ItemItemSpawnerPage.Spawn pre-fill callback')

patch('Footlong/Footlong/VendOS/ItemSpawner/ItemRelatedItem.cs', [(
    '''				if (((ItemSpawner)(object)this).ShouldFillRoundContainer() && spawnedObj != null''',
    '''				if (_itemSpawner.ShouldFillRoundContainer() && spawnedObj != null'''), (
    '''					RoundContainerUtil.TryLoadRoundContainerWithDefaultRound(spawnedObj, _item);
				}
			};
			itemSpawner.SpawnItem(item, configureItem);''',
    f'''					RoundContainerUtil.TryLoadRoundContainerWithDefaultRound(spawnedObj, _item);
				}}
			}}; {TAG}: the receiver is _itemSpawner (+0x58, null-checked, x0 dead; 0x4F3E4EC)
			itemSpawner.SpawnItem(item, configureItem);''')], [], 'ItemRelatedItem.Spawn pre-fill callback')

patch('Footlong/Footlong/Round.cs', [(
    '''		public Type SavableStateType => ((RoundData)(object)this).SavableStateType;
''', f'''		public Type SavableStateType => roundData.SavableStateType; {TAG}: [this+0x80], x0 dead (0x4E98F38)
''')], [], 'Round.SavableStateType')

patch('Footlong.Content.Definitions/Footlong/Content/TagRoundPropertyExtension.cs', [(
    '''				if (__Rewind.Opaque<int>("__undefined()") == 0)
''', f'''				if (true) {TAG}: klass+0xE4 class-init test (both arms read DisplayNames)
''')], ['__Rewind.Note("1 part(s) of this method were not recovered: native operation left in the code (undefined)");'],
    'TagRoundPropertyExtension.DisplayText class-init test')
