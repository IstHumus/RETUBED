"""Settings.EnglishLocale / ExitRequested / GetAndroidPackageName on PC: the genuine install's identity. RUNTIME, PORT.

Three Settings methods check that the app is the Quest package com.rustltd.h3vr2 (machine code):
  EnglishLocale  0x4D1B864: Application.identifier == "com.rustltd.h3vr2" (0x4D1B8CC) and GetAndroidPackageName()
                 == "com.rustltd.h3vr2" (0x4D1B8D4) -> false; anything else -> true. Its one caller,
                 MainMenuController.Start (0x4CEEF38), then hides the main menu's `logo` and shows `logo (1)`.
  ExitRequested  0x4D1BC2C: identifier != "com.rustltd.h3vr2" -> Application.Quit (0x4D1BCB0); then package name !=
                 "com.rustltd.h3vr2" -> Application.Quit. Its one caller is StartupOptions.Continue for a profile
                 that already has play stats (0x4D2C2C0) - choosing an existing save slot and pressing Continue.
  GetAndroidPackageName 0x4D1B908: AndroidJavaClass("com.unity3d.player.UnityPlayer").currentActivity.getPackageName().
On the Quest the app IS that package, so both checks pass: the menu shows `logo` and Continue goes on to the Hub. On
PC Application.identifier is the PC project's (com.Unity-Technologies.com.unity.template.urp-blank in PortRun) and
there is no Android activity, so the PC build showed `logo (1)` and quit when a returning player pressed Continue
(and the JNI call has no Android VM behind it). PORT: off Android the identity these checks read is the genuine
package's, "com.rustltd.h3vr2" (the literal at 0xA3EBB50); on Android nothing changes. Player.IsDetected (the other
half of the logo condition) already returns false off Android in the game's own code.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 320
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Settings.cs'
if not os.path.exists(path(P)):
    print(f'{N}: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)

edits = [
    ('EnglishLocale identifier',
     _anchor('A1:44:3:0:100:33320058b637579a:32534f5f9bb60ec48771ffa6:32534f5f9bb60ec48771ffa6'),  # anchor: 3 line(s) of Settings.cs, SettingsSaveData.EnglishLocale
     f'''		public bool EnglishLocale()
		{{
			bool flag = PortApplicationIdentifier().Equals("com.rustltd.h3vr2"); {TAG}: PORT'''),
    ('ExitRequested identifier',
     _anchor('A1:53:2:0:85:70ecf45b40066f9c:47de92712d772b2899a9d5a3:47de92712d772b2899a9d5a3'),  # anchor: 2 line(s) of Settings.cs, SettingsSaveData.ExitRequested
     f'''			long bits = 0L;
			bool flag = PortApplicationIdentifier().Equals("com.rustltd.h3vr2"); {TAG}: PORT'''),
    ('GetAndroidPackageName',
     _anchor('A1:69:3:0:80:923ad6e0ca1b2cd9:218ecc9f3b486c371aa67ba2:597d4f83fc1d2bfa76aad176'),  # anchor: 3 line(s) of Settings.cs, SettingsSaveData.GetAndroidPackageName
     f'''		// {TAG.lstrip('/ ')}: PORT - the identity of the genuine Quest install off Android (no Android activity on PC; the PC
		// project's identifier is not the game's). Android is unchanged.
		private static string PortApplicationIdentifier()
		{{
			return (Application.platform == RuntimePlatform.Android) ? Application.identifier : "com.rustltd.h3vr2";
		}}

		public string GetAndroidPackageName()
		{{
			if (Application.platform != RuntimePlatform.Android) {TAG}: PORT
			{{
				return "com.rustltd.h3vr2";
			}}
			AndroidJavaClass androidJavaClass'''),
]
for label, old, new in edits:
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'{N}: {label} anchor x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)
write(P, s)
print(f'{N}: Settings - package identity checks pass on PC as on the Quest install')
