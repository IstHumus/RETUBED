"""Port-added PortTmpFonts: TMP <font="..."> tags that name the game's built-in font assets (see port/REPAIRS.md #393).
RUNTIME - the VendOS / Hub icon glyphs rendered as squares on PC.

Not a lift repair: a PC-side stand-in for a Quest player Resources entry. Evidence:
- The VendOS and Hub UI texts (bundles footlong.base_VendO, footlong.base_Hub) and the code (ComingSoonPanel,
  FacilityCampaignScreen, LevelDropDownItem) draw their icons as `<font="VendOS/FontAwesome/FA6SDF">\\uXXXX</font>`.
  TMP resolves the tag in TMP_Text (ugui 2.0 TMP_Text.cs ~7413): MaterialReferenceManager cache, then the static
  hook TMP_Text.OnFontAssetRequest, then Resources.Load<TMP_FontAsset>(TMP_Settings.defaultFontAssetPath + name).
- On Quest that is resources.assets "fonts & materials/vendos/fontawesome/fa6sdf" (path id 1650): a dynamic TMP font
  asset (version 1.1.0, "Font Awesome 6 Pro" Solid, empty character table, m_SourceFontFile = Font "FA6", path id
  237, an OpenType font of 2,118,304 bytes whose cmap holds every code point in the play logs) with creation settings
  point size 90, padding 9, 1024 x 1024 atlas, render mode 4165 (SDFAA), multi-atlas.
- The PC player has no such Resource (the PC project's TMP Settings, like the game's, use "Fonts & Materials/" and an
  empty global fallback list; builtin_resources.unity3d leaves MonoBehaviours out), so the tag failed and TMP drew
  the code point with the text's own font: "\\uF015 was not found in the [LiberationSans SDF] font asset ...".
This file hooks TMP_Text.OnFontAssetRequest: for a name TMP cannot find it loads the game's source Font from
builtin_resources.unity3d (entry "porttmp/fonts & materials/<name>", added by the build_resources_bundle.py change
delivered with this patch) and builds the dynamic font asset with FA6SDF's creation settings
(TMP_FontAsset.CreateFontAsset; material shader TextMeshPro/Mobile/Distance Field, which the PC build ships through
the TMP essentials' LiberationSans SDF material). Results, including misses, are cached per name.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import write, path

P = 'Footlong/Footlong/PortCompat/PortTmpFonts.cs'
if not os.path.exists(path('Footlong/Footlong/PortCompat/PortResources.cs')):
    print('393: Footlong (PortCompat) not in this tree'); sys.exit(0)
BODY = '''// Port-added (port/REPAIRS.md #393) - NOT recovered code: TMP <font="..."> tags naming the game's built-in font assets
// (Quest: data.unity3d/resources.assets "Fonts & Materials/..."), which a PC player does not have as Resources.
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.TextCore.LowLevel;

namespace Footlong.PortCompat
{
	internal static class PortTmpFonts
	{
		private const string SourceFontPrefix = "porttmp/";

		private static readonly Dictionary<string, TMP_FontAsset> _cache = new Dictionary<string, TMP_FontAsset>();

		[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
		private static void Install()
		{
			TMP_Text.OnFontAssetRequest -= Request;
			TMP_Text.OnFontAssetRequest += Request;
		}

		private static TMP_FontAsset Request(int hashCode, string name)
		{
			if (string.IsNullOrEmpty(name))
			{
				return null;
			}
			if (_cache.TryGetValue(name, out TMP_FontAsset cached))
			{
				return cached;
			}
			string resourcePath = TMP_Settings.defaultFontAssetPath + name;
			TMP_FontAsset fontAsset = Resources.Load<TMP_FontAsset>(resourcePath);
			if (fontAsset == null)
			{
				Font sourceFont = PortResources.Load<Font>(SourceFontPrefix + resourcePath);
				if (sourceFont != null)
				{
					// the game's FA6SDF creation settings: 90 pt sampling, padding 9, SDFAA, 1024 x 1024, dynamic, multi-atlas
					fontAsset = TMP_FontAsset.CreateFontAsset(sourceFont, 90, 9, GlyphRenderMode.SDFAA, 1024, 1024, AtlasPopulationMode.Dynamic, true);
					if (fontAsset != null)
					{
						int slash = name.LastIndexOf('/');
						fontAsset.name = slash >= 0 ? name.Substring(slash + 1) : name;
					}
				}
				Debug.Log("[PortTmpFonts] <font=\\"" + name + "\\">: " + (fontAsset != null ? "built from the game's source font " + sourceFont.name : "no font asset (no Resource, no " + SourceFontPrefix + resourcePath + " in builtin_resources.unity3d)"));
			}
			_cache[name] = fontAsset;
			return fontAsset;
		}
	}
}
'''
if os.path.exists(path(P)):
    cur = open(path(P), encoding='utf-8').read()
    if cur == BODY:
        print('393: already applied'); sys.exit(0)
    raise SystemExit('393: PortTmpFonts.cs exists with other content')
write(P, BODY)
print('393: PortTmpFonts.cs added')
