"""LootUtils.ShuffleArrayWeighted<T> (see port/REPAIRS.md #112). RUNTIME. Runs after 099.

A shared generic (one body for every reference-type T): Rewind left its generic-context plumbing as placeholders -
two `__rgctx()` tests choosing between identical branches, `__undefined()` guards around nothing, the cached
lambda's allocation as `__ObjectNew(...)`, and the Sum call cast to WeightedItem<object>. Every vending machine /
loot roll in a Facility level threw here (LootPatternDef.SpawnAmmo), aborting level generation's post pass.
Re-lifted with the recovered control flow kept exactly (including that a pick does not end the inner walk - that is
what the shipped code does): random ?? new Random(); for each slot: total weight, a roll, walk the list subtracting
weights, take the item where the roll goes negative or at the last index.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = os.path.join('Footlong.Content.Definitions', 'Footlong', 'Content', 'LootUtils.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:162:1:2:99:0095a12c0958b85c:0095a12c0958b85c339585eb:211d46c8c4e21d6f09c1d65a'))), '''		public static T[] ShuffleArrayWeighted<T>(List<WeightedItem<T>> items, Random random = null)
		{
			// REPAIRED (port/REPAIRS.md #112): generic-context placeholders; control flow as recovered
			Random random2 = random ?? new Random();
			T[] array = new T[items.Count];
			for (long num = 0L; num < array.Length; num++)
			{
				Func<WeightedItem<T>, float> selector = CG__c__2<T>.CG__9__2_0;
				if (selector == null)
				{
					selector = new Func<WeightedItem<T>, float>(CG__c__2<T>.CG__9.CG_ShuffleArrayWeighted_b__2_0);
					CG__c__2<T>.CG__9__2_0 = selector;
				}
				float num3 = items.Sum(selector);
				double num4 = random2.NextDouble();
				if (items.Count >= 1)
				{
					float num5 = num3 * (float)num4;
					int num6 = 0;
					while (true)
					{
						float num7 = num5 - items[num6].Weight;
						int num8;
						if (0f <= num7 && num6 != items.Count + -1)
						{
							num8 = items.Count;
						}
						else
						{
							array[num] = items[num6].Item;
							items.RemoveAt(num6);
							num8 = items.Count;
						}
						int num9 = num6 + 1;
						if (num9 >= num8)
						{
							break;
						}
						num5 = num7;
						num6 = num9;
					}
				}
			}
			return array;
		}
''')  # anchor: 1 line(s) of LootUtils.cs, CG__c__2.ShuffleArrayWeighted
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:126:1:2:121:1e73ba277385f485:1e73ba277385f485d164f368:0a2d5e3418bc84c604363294'))), '''		public static T SelectRandomWeighted<T>(IEnumerable<T> poolSource, Random random = null) where T : ItemDefProperty
		{
			// REPAIRED (port/REPAIRS.md #112): generic-context placeholders (the cached lambda's allocation, rgctx loads)
			Func<T, ItemDef> selector = CG__c__1<T>.CG__9__1_0;
			if (selector == null)
			{
				selector = new Func<T, ItemDef>(CG__c__1<T>.CG__9.CG_SelectRandomWeighted_b__1_0);
				CG__c__1<T>.CG__9__1_0 = selector;
			}
			ItemDef itemDef = SelectRandomWeighted(poolSource.Select(selector), random);
			if (itemDef == null)
			{
				return null;
			}
			return itemDef.GetProperty<T>();
		}
''')  # anchor: 1 line(s) of LootUtils.cs, CG__c__2.SelectRandomWeighted
write(P, s)
print('112: LootUtils.ShuffleArrayWeighted, SelectRandomWeighted<T> re-lifted')
