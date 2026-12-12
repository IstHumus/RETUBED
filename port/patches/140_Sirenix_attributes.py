"""Sirenix.OdinInspector.Attributes: the last placeholders (see port/REPAIRS.md #140). After 139.

Editor-side members - the group attributes are [Conditional("UNITY_EDITOR")], so the C# compiler leaves them out of
every player build - restored so the assembly is complete. Rewind read the other attribute's fields at raw offsets
(other as XGroupAttribute, cast elided); the offsets are the dump's field offsets:
* FoldoutGroupAttribute.CombineValuesWith: expanded 0x31, <HasDefinedExpanded> 0x32 - each side takes the other's
  defined Expanded.
* ToggleGroupAttribute: ToggleGroupTitle 0x38 (one side's title fills the other's), CollapseOthersOnExpand 0x40 (and).
* ResponsiveButtonGroupAttribute: DefaultButtonSize 0x34 (a non-Medium (22) size wins), UniformLayout 0x38 (or).
* TabGroupAttribute: TabId 0x40, TabLayouting 0x5C (non-MultiRow wins), UseFixedHeight / Paddingless /
  HideTabGroupIfTabGroupOnlyHasOneTab 0x48-0x4A (or), then the tab of the same TabId takes the other's TextColor 0x50,
  Icon 0x58, TabName 0x38 where unset, or the other tab is added.
* TitleGroupAttribute: Subtitle, Alignment 0x40 (non-Left wins), HorizontalLine 0x44 / BoldTitle 0x45 (and),
  Indent 0x46 (or), exactly in the machine code's per-field order.
* SelfValidationResultItemExtensions.WithFix<T> x2: item.Fix = SelfFix.Create<T>(...) (the generic call went through
  the runtime generic context).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC

TAG = '// REPAIRED (port/REPAIRS.md #140)'
A = os.path.join('Sirenix.OdinInspector.Attributes', 'Sirenix', 'OdinInspector')
if not os.path.isdir(os.path.join(SRC, A)):
    print('140: no Sirenix in the tree'); sys.exit(0)
CVW = r'(?m)^\t\tprotected override void CombineValuesWith\(PropertyGroupAttribute other\)'   # the top-level class's (TabGroupAttribute nests TabSubGroupAttribute's own)


def method(f, rx, text):
    P = os.path.join(A, f); s = read(P)
    s = replace_method(s, rx, text)
    write(P, s)


method('FoldoutGroupAttribute.cs', CVW, f'''		protected override void CombineValuesWith(PropertyGroupAttribute other) {TAG}
		{{
			FoldoutGroupAttribute attr = other as FoldoutGroupAttribute;
			if (attr.HasDefinedExpanded)
			{{
				HasDefinedExpanded = true;
				expanded = attr.expanded;
			}}
			if (HasDefinedExpanded)
			{{
				attr.HasDefinedExpanded = true;
				attr.expanded = expanded;
			}}
		}}''')
method('ToggleGroupAttribute.cs', CVW, f'''		protected override void CombineValuesWith(PropertyGroupAttribute other) {TAG}
		{{
			ToggleGroupAttribute attr = other as ToggleGroupAttribute;
			if (ToggleGroupTitle == null)
			{{
				ToggleGroupTitle = attr.ToggleGroupTitle;
			}}
			else if (attr.ToggleGroupTitle == null)
			{{
				attr.ToggleGroupTitle = ToggleGroupTitle;
			}}
			CollapseOthersOnExpand = CollapseOthersOnExpand && attr.CollapseOthersOnExpand;
			attr.CollapseOthersOnExpand = CollapseOthersOnExpand;
		}}''')
method('ResponsiveButtonGroupAttribute.cs', CVW, f'''		protected override void CombineValuesWith(PropertyGroupAttribute other) {TAG}
		{{
			ResponsiveButtonGroupAttribute attr = other as ResponsiveButtonGroupAttribute;
			if (attr == null)
			{{
				return;
			}}
			if (attr.DefaultButtonSize != ButtonSizes.Medium)
			{{
				DefaultButtonSize = attr.DefaultButtonSize;
			}}
			else if (DefaultButtonSize != ButtonSizes.Medium)
			{{
				attr.DefaultButtonSize = DefaultButtonSize;
			}}
			UniformLayout = UniformLayout || attr.UniformLayout;
		}}''')
method('TabGroupAttribute.cs', CVW, f'''		protected override void CombineValuesWith(PropertyGroupAttribute other) {TAG}
		{{
			TabGroupAttribute attr = other as TabGroupAttribute;
			if (attr.TabId == null)
			{{
				return;
			}}
			if (attr.TabLayouting != TabLayouting.MultiRow)
			{{
				TabLayouting = attr.TabLayouting;
			}}
			UseFixedHeight = UseFixedHeight || attr.UseFixedHeight;
			Paddingless = Paddingless || attr.Paddingless;
			HideTabGroupIfTabGroupOnlyHasOneTab = HideTabGroupIfTabGroupOnlyHasOneTab || attr.HideTabGroupIfTabGroupOnlyHasOneTab;
			for (int i = 0; i < Tabs.Count; i++)
			{{
				TabGroupAttribute tab = Tabs[i];
				if (tab.TabId == attr.TabId)
				{{
					if (tab.TextColor == null)
					{{
						tab.TextColor = attr.TextColor;
					}}
					if (tab.Icon == SdfIconType.None)
					{{
						tab.Icon = attr.Icon;
					}}
					if (tab.TabName == null)
					{{
						tab.TabName = attr.TabName;
					}}
					return;
				}}
			}}
			Tabs.Add(attr);
		}}''')
method('TitleGroupAttribute.cs', CVW, f'''		protected override void CombineValuesWith(PropertyGroupAttribute other) {TAG}
		{{
			TitleGroupAttribute attr = other as TitleGroupAttribute;
			if (Subtitle != null)
			{{
				attr.Subtitle = Subtitle;
			}}
			else
			{{
				Subtitle = attr.Subtitle;
			}}
			if (Alignment != TitleAlignments.Left)
			{{
				attr.Alignment = Alignment;
			}}
			else
			{{
				Alignment = attr.Alignment;
			}}
			if (HorizontalLine)
			{{
				HorizontalLine = attr.HorizontalLine;
			}}
			else
			{{
				attr.HorizontalLine = false;
			}}
			if (BoldTitle)
			{{
				BoldTitle = attr.BoldTitle;
			}}
			else
			{{
				attr.BoldTitle = false;
			}}
			if (Indent)
			{{
				attr.Indent = true;
			}}
			else
			{{
				Indent = attr.Indent;
			}}
		}}''')
method('SelfValidationResultItemExtensions.cs',
       r'public static ref SelfValidationResult\.ResultItem WithFix<T>\(this ref SelfValidationResult\.ResultItem item, string title, Action<T> fix, bool offerInInspector = true\)',
       f'''		public static ref SelfValidationResult.ResultItem WithFix<T>(this ref SelfValidationResult.ResultItem item, string title, Action<T> fix, bool offerInInspector = true) where T : new() {TAG}
		{{
			item.Fix = SelfFix.Create<T>(title, fix, offerInInspector);
			return ref item;
		}}''')
method('SelfValidationResultItemExtensions.cs',
       r'public unsafe static ref SelfValidationResult\.ResultItem WithFix<T>\(this ref SelfValidationResult\.ResultItem item, Action<T> fix, bool offerInInspector = true\)',
       f'''		public static ref SelfValidationResult.ResultItem WithFix<T>(this ref SelfValidationResult.ResultItem item, Action<T> fix, bool offerInInspector = true) where T : new() {TAG}
		{{
			item.Fix = SelfFix.Create<T>(fix, offerInInspector);
			return ref item;
		}}''')
print('140: Sirenix attributes: CombineValuesWith x5, WithFix<T> x2')
