"""I2 LocalizationManager.InitializeIfNeeded registers the language sources again (UpdateSources). RUNTIME.

Machine code, LocalizationManager::InitializeIfNeeded 0x86BF880 (I2.Runtime):
  0x86BF8DC  bl String.IsNullOrEmpty(mCurrentLanguage)      -> 0x86BF91C if empty
  0x86BF900  ldr Sources (statics +0x38); ldr w8, [x8,#0x18] (List._size); cbz -> 0x86BF91C; else ret
  0x86BF928  bl 0x86BF940  AutoLoadGlobalParamManagers
  0x86BF92C  bl 0x86BFB20  UpdateSources            <- missing in Rewind's output (and so in port/src)
  0x86BF938  b  0x86BFBA4  SelectStartupLanguage (tail call)
Rewind kept the first and the tail call and dropped the middle one (its bool result is unused). UpdateSources
(0x86BFB20: UnregisterDeletededSources, RegisterSourceInResources, RegisterSceneSources) is what loads the
"I2Languages" table into LocalizationManager.Sources. Without it nothing ever registers a source: the only other
caller on the start-up path is ResourceManager.MyOnLevelWasLoaded, whose sceneLoaded hook is installed by
ResourceManager.pInstance, which only RegisterSourceInResources reaches. With Sources empty, SelectStartupLanguage
returns at once and every LocalizationManager.GetTranslation returns the term itself (the studio's I2 returns Term
when TryGetTranslation fails): the Hub level selector showed "UIStrings/sandboxes", the work-order notifications
their "WorkOrders/..." / "Objectives/..." terms, VendOS WienRpedia / UpgradR / lesson texts likewise.
(The table itself is also absent on PC; #421 supplies it.)
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 420
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'I2.Runtime/I2/Loc/LocalizationManager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: no I2.Runtime in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)

OLD = _anchor('A1:374:8:0:192:50fa8f35af5de657:2b6c11ba852ae6c301f336fb:2b6c11ba852ae6c301f336fb')  # anchor: 8 line(s) of LocalizationManager.cs, CG_Delayed_Import_Google_d__63.InitializeIfNeeded
NEW = f'''		public static void InitializeIfNeeded()
		{{
			if (string.IsNullOrEmpty(mCurrentLanguage) || Sources.Count == 0)
			{{
				AutoLoadGlobalParamManagers();
				UpdateSources(); {TAG}: bl 0x86BFB20 at 0x86BF92C
				SelectStartupLanguage();
			}}
		}}'''
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: InitializeIfNeeded anchor x{s.count(_resolve(s, OLD))}')
write(P, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: LocalizationManager.InitializeIfNeeded calls UpdateSources again')
