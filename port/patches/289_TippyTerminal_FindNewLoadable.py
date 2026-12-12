"""TippyTerminal.FindNewLoadable: re-lifted (see port/REPAIRS.md #289). RUNTIME.

TippyTerminal is the ammunition terminal of the facility levels (metal capacity, fills a magazine / clip / speedloader
in its bay, spawns rounds). FindNewLoadable (0x50AB568) picks the loadable in its sensor and the rounds it can take.
Rewind's body (with #052's `numN = 1L` object-handle shadows) was broken three ways: `long num32 =
__Rewind.Opaque<long>("__load8(m4)")` (the List<ItemRoundDef> class load before `new`, a dead value that threw) in the
magazine and speedloader branches; `__load4((m22 + 24L))` for the round list's Count; and the round lists reaching the
selection only through shadow variables that the magazine / stripper-clip / generic paths never set (RoundItems would
have been null). Re-lifted from the machine code:
  - previous selection (0x50AB714): loadable / index of selectedLoadable (+0x198), or (null, -1); selectedLoadable = null
  - list of DetectedLoadable { gameObject, body, Loadable } for every ILoadable under each active body in
    bodiesInSensor (+0x1B0) (0x50AB79C..0x50AB8F8)
  - per detected loadable (foundRound = false, canFill = true; null Loadable -> NRE):
      Magazine (class check 0xA5BDB90): skip if IsInserted or IsInternal (+0x20); fillable = true; three new lists;
        for each RoundContainers[i] (re-read +0x68) and CompatibleRoundTypes[j] (+0x10): TryGetAsset && asset != null
        && TryAddRoundToList(...) && asset == LastLoadedRoundType (+0x1C8) -> index = roundTypes.Count - 1
      RevolverSpeedloader (0xA5C0640): skip if IsInserted; fillable = true; three new lists; for each RoundSlots
        (+0x40) slot and its CompatibleRoundTypes (+0x30): TryAddRoundToList(...) & (index < 0) && type ==
        slot.LastLoadedRoundType (+0x98) -> index = Count - 1
      StripperClip (0xA5C1CD0): skip if IsInserted; fillable = true; lists sized by CompatibleRoundTypes (+0x70);
        TryAddRoundToList(...) && type == LastLoadedRoundType (+0x1A0) -> index = Count - 1
      other: fillable = false, canFill = false; ILoadable slot 2 LoadableRoundHolders; per holder (24-byte struct,
        CompatibleRoundTypes at +0x10) fresh lists sized by its type count, TryAddRoundToList for each type; no
        holders -> no lists
    index starts at -1 (0x50ABD4C / 0x50ABAE4 / 0x50ABE78 / 0x50AC044).
  - selection (0x50ABD54..0x50AC1C8): skip if no list, !foundRound or Count == 0; skip if !canFill and a loadable is
    already selected; else select it and store the three lists (+0x30 / +0x38 / +0x40); SelectedRoundIndex (+0x48) =
    the previous index when it is the same loadable and 1 <= index < Count, else 0, then (Count > 1) the last-loaded
    type's index if its round is not null, else the first non-null round; stop when canFill.
The local function TryAddRoundToList is unchanged.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/TippyTerminal.cs'
if not os.path.exists(path(P)):
    print('289: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #289)'
if _resolve(s, TAG) in s:
    print('289: already applied'); sys.exit(0)

sig = _anchor('A1:1162:2:0:33:935793b5ce2bc41e:269b658b57ff516434467183:702a43f4ca260f40d3f36a55')  # anchor: 2 line(s) of TippyTerminal.cs, CG_DelayRoundAddVelocity_d__69.FindNewLoadable
if s.count(_resolve(s, sig)) != 1: raise SystemExit(f'289: signature x{s.count(_resolve(s, sig))}')
i = s.index(_resolve(s, sig))
local = _anchor('A1:1569:1:0:85:7286f6de39f2f683:7286f6de39f2f683f3dc784d:db7ecb27ac49834eeeaab26b')  # anchor: 1 line(s) of TippyTerminal.cs, CG_DelayRoundAddVelocity_d__69.FindNewLoadable
j = s.find(_resolve(s, local), i)
if j < 0: raise SystemExit('289: local function not found')
body = f'''		private void FindNewLoadable()
		{{
			{TAG}: re-lifted from 0x50AB568
			DetectedLoadable detectedLoadable = selectedLoadable;
			RoundTypeDef asset = null;
			ILoadable loadable;
			int num;
			if (detectedLoadable != null)
			{{
				loadable = detectedLoadable.Loadable;
				num = detectedLoadable.SelectedRoundIndex;
			}}
			else
			{{
				loadable = null;
				num = -1;
			}}
			selectedLoadable = null;
			List<DetectedLoadable> list = new List<DetectedLoadable>();
			foreach (VirtualRigidbody item in bodiesInSensor)
			{{
				if (!item.gameObject.activeInHierarchy)
				{{
					continue;
				}}
				ILoadable[] componentsInChildren = item.GetComponentsInChildren<ILoadable>();
				for (int i = 0; i < componentsInChildren.Length; i++)
				{{
					DetectedLoadable detected = new DetectedLoadable();
					detected.gameObject = item.gameObject;
					detected.body = item;
					detected.Loadable = componentsInChildren[i];
					list.Add(detected);
				}}
			}}
			foreach (DetectedLoadable current2 in list)
			{{
				bool foundRound = false;
				bool canFill = true;
				ILoadable loadable3 = current2.Loadable;
				if (loadable3 == null)
				{{
					throw new NullReferenceException();
				}}
				List<ItemRoundDef> roundItems = null;
				List<RoundTypeDef> roundTypes = null;
				List<ItemRoundDef> allRounds = null;
				int lastLoadedIndex = -1;
				if (loadable3 is Magazine magazine)
				{{
					if (magazine.IsInserted || magazine.IsInternal)
					{{
						continue;
					}}
					current2.fillable = true;
					roundItems = new List<ItemRoundDef>();
					roundTypes = new List<RoundTypeDef>();
					allRounds = new List<ItemRoundDef>();
					for (int i = 0; i < magazine.RoundContainers.Length; i++)
					{{
						ExternalReference<RoundTypeDef>[] compatibleRoundTypes = magazine.RoundContainers[i].CompatibleRoundTypes;
						for (int j = 0; j < compatibleRoundTypes.Length; j++)
						{{
							if (compatibleRoundTypes[j].TryGetAsset(out asset) && asset != null && TryAddRoundToList(asset, current2, roundItems, roundTypes, allRounds, ref foundRound, ref canFill) && asset == magazine.LastLoadedRoundType)
							{{
								lastLoadedIndex = roundTypes.Count + -1;
							}}
						}}
					}}
				}}
				else if (loadable3 is RevolverSpeedloader speedloader)
				{{
					if (speedloader.IsInserted)
					{{
						continue;
					}}
					current2.fillable = true;
					roundItems = new List<ItemRoundDef>();
					roundTypes = new List<RoundTypeDef>();
					allRounds = new List<ItemRoundDef>();
					RevolverSpeedloader.RoundSlot[] roundSlots = speedloader.RoundSlots;
					for (int i = 0; i < roundSlots.Length; i++)
					{{
						RevolverSpeedloader.RoundSlot roundSlot = roundSlots[i];
						ExternalReference<RoundTypeDef>[] compatibleRoundTypes2 = roundSlot.CompatibleRoundTypes;
						for (int j = 0; j < compatibleRoundTypes2.Length; j++)
						{{
							RoundTypeDef roundTypeDef = compatibleRoundTypes2[j];
							if ((TryAddRoundToList(roundTypeDef, current2, roundItems, roundTypes, allRounds, ref foundRound, ref canFill) & (lastLoadedIndex < 0)) && roundTypeDef == roundSlot.LastLoadedRoundType)
							{{
								lastLoadedIndex = roundTypes.Count + -1;
							}}
						}}
					}}
				}}
				else if (loadable3 is StripperClip stripperClip)
				{{
					if (stripperClip.IsInserted)
					{{
						continue;
					}}
					current2.fillable = true;
					roundItems = new List<ItemRoundDef>(stripperClip.CompatibleRoundTypes.Length);
					roundTypes = new List<RoundTypeDef>(stripperClip.CompatibleRoundTypes.Length);
					allRounds = new List<ItemRoundDef>();
					ExternalReference<RoundTypeDef>[] compatibleRoundTypes3 = stripperClip.CompatibleRoundTypes;
					for (int j = 0; j < compatibleRoundTypes3.Length; j++)
					{{
						RoundTypeDef roundTypeDef2 = compatibleRoundTypes3[j];
						if (TryAddRoundToList(roundTypeDef2, current2, roundItems, roundTypes, allRounds, ref foundRound, ref canFill) && roundTypeDef2 == stripperClip.LastLoadedRoundType)
						{{
							lastLoadedIndex = roundTypes.Count + -1;
						}}
					}}
				}}
				else
				{{
					current2.fillable = false;
					canFill = false;
					ILoadable.LoadableRoundHolder[] loadableRoundHolders = loadable3.LoadableRoundHolders;
					for (int i = 0; i < loadableRoundHolders.Length; i++)
					{{
						ExternalReference<RoundTypeDef>[] compatibleRoundTypes4 = loadableRoundHolders[i].CompatibleRoundTypes;
						roundItems = new List<ItemRoundDef>(compatibleRoundTypes4.Length);
						roundTypes = new List<RoundTypeDef>(compatibleRoundTypes4.Length);
						allRounds = new List<ItemRoundDef>();
						for (int j = 0; j < compatibleRoundTypes4.Length; j++)
						{{
							TryAddRoundToList(compatibleRoundTypes4[j], current2, roundItems, roundTypes, allRounds, ref foundRound, ref canFill);
						}}
					}}
				}}
				if (roundItems == null || !foundRound || roundItems.Count == 0)
				{{
					continue;
				}}
				if (!canFill && selectedLoadable != null)
				{{
					continue;
				}}
				selectedLoadable = current2;
				current2.RoundItems = roundItems;
				current2.RoundTypes = roundTypes;
				current2.AllCompatibleRoundItems = allRounds;
				int count = roundItems.Count;
				if (loadable == selectedLoadable.Loadable && num >= 1 && num < count)
				{{
					current2.SelectedRoundIndex = num;
				}}
				else
				{{
					current2.SelectedRoundIndex = 0;
					if (count > 1)
					{{
						if (lastLoadedIndex >= 0 && roundItems[lastLoadedIndex] != null)
						{{
							current2.SelectedRoundIndex = lastLoadedIndex;
						}}
						else
						{{
							for (int k = 0; k < roundItems.Count; k++)
							{{
								if (roundItems[k] != null)
								{{
									current2.SelectedRoundIndex = k;
									break;
								}}
							}}
						}}
					}}
				}}
				if (canFill)
				{{
					break;
				}}
			}}
'''
s = s[:i] + body + s[j:]
write(P, s)
print('289: TippyTerminal.FindNewLoadable re-lifted')
