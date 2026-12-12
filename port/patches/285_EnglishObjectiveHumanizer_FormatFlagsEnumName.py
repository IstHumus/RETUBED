"""EnglishObjectiveHumanizer.FormatFlagsEnumName<TEnum>: re-lifted (see port/REPAIRS.md #285). RUNTIME.

Called by GetSosigProfileDescription for a work-order constraint on a sosig role (TagSosigRole flags):
`FormatFlagsEnumName(sosigRole) + " Sosig"`. Rewind lifted the fully shared generic body (rgctx loads, Memset /
Memcpy of the unboxed TEnum, RuntimeConstrainedCall) as 32 placeholders. The instance the game calls,
FormatFlagsEnumName<TagSosigRole> at 0x5E4F7E8 (from GetSosigProfileDescription 0x4EBAEE0), reads plainly:
  list = new List<string>(); e = Enum.GetValues(typeof(TEnum)).GetEnumerator();
  while e.MoveNext(): item = (TEnum)e.Current (klass element check, InvalidCast / NRE otherwise; 0x5E4FA4C)
      if Convert.ToInt64((object)item) != 0 (0x5E4FA98) && value.HasFlag(item) (receiver = value on the stack,
      argument = boxed item, 0x5E4FAE4): list.Add(FormatEnumName(item.ToString())) (0x5E4FB14 / 0x5E4FB1C)
  finally: (e as IDisposable)?.Dispose()
  Count 1 -> list[0]; Count 0 -> FormatEnumName(value.ToString()) (0x5E4FC6C);
  else StringBuilder: for i < Count - 1: (i != 0 ? Append(", ") : -) Append(list[i]); then Append(" or ")
  .Append(list[Count - 1]) (literals ', ' 0xA3C6788, ' or ' 0xA3F2CA0); ToString.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = 'Footlong/Footlong/EnglishObjectiveHumanizer.cs'
if not os.path.exists(path(P)):
    print('285: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #285)'
if _resolve(s, TAG) in s:
    print('285: already applied'); sys.exit(0)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1368:1:2:88:3968b8fdac6c7dbb:3968b8fdac6c7dbb0b2b9b44:8a6e5fddb77ea68e8d7bcd37'))), f'''		private static string FormatFlagsEnumName<TEnum>(TEnum value) where TEnum : struct, Enum
		{{
			{TAG}: re-lifted from the TagSosigRole instance 0x5E4F7E8
			List<string> list = new List<string>();
			foreach (TEnum item in Enum.GetValues(typeof(TEnum)))
			{{
				if (Convert.ToInt64(item) != 0L && value.HasFlag(item))
				{{
					list.Add(FormatEnumName(item.ToString()));
				}}
			}}
			switch (list.Count)
			{{
			case 1:
				return list[0];
			case 0:
				return FormatEnumName(value.ToString());
			default:
			{{
				StringBuilder stringBuilder = new StringBuilder();
				for (int i = 0; i < list.Count - 1; i++)
				{{
					if (i != 0)
					{{
						stringBuilder.Append(", ");
					}}
					stringBuilder.Append(list[i]);
				}}
				stringBuilder.Append(" or ").Append(list[list.Count - 1]);
				return stringBuilder.ToString();
			}}
			}}
		}}''')  # anchor: 1 line(s) of EnglishObjectiveHumanizer.cs, EnglishObjectiveHumanizer.FormatFlagsEnumName
write(P, s)
print('285: EnglishObjectiveHumanizer.FormatFlagsEnumName re-lifted')
