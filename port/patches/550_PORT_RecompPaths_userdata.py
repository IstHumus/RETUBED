"""PORT: the game's data under RecompLauncher goes to <RECOMPLAUNCHER_DATA>\\userdata. RUNTIME, PORT. After 353.

RecompLauncher's rule (docs/DEVELOPERS.md, "Where your game writes"): "Write only under {install} and {data}" and
"Write to RECOMPLAUNCHER_DATA when it's set, otherwise to your game's usual per-user place". The game writes, like any
Unity game, under Application.persistentDataPath (%USERPROFILE%\\AppData\\LocalLow\\<company>\\<product>) and keeps
PlayerPrefs in the registry.

This patch adds Footlong.PortCompat.RecompPaths / RecompPrefs (text in 550_RecompPaths.cs next to this patch) to
I2.Runtime, the lowest recovered assembly that every user references (Footlong references I2.Runtime; I2.Runtime
references no game assembly; no recovered assembly references the kit), and routes through them:
  * every `Application.persistentDataPath` read: SaveManager (5: profiles, global save, DeleteEverything x2, the debug
    capture zip), VaultSystem (12: objects / loadouts / scenes), LogWatcher (1), I2BasePersistentStorage (1: I2's
    Persistent files) and the port's ControllerProfiles (1: recomp_controller_offsets.json; #353 writes that file
    afresh on every run, so this patch re-applies to it after a replay of #353);
  * every `PlayerPrefs.` call: SaveManager (Footlong_SaveProfileIndex), SaveSlotSelector (hasSeenProfileSelector),
    I2BasePersistentStorage (10: I2's settings, e.g. "I2 Language", I2SourceVersion_*, LastGoogleUpdate_*).
Without RECOMPLAUNCHER_DATA (and without -recomp-userdata) RecompPaths.PersistentDataPath returns
Application.persistentDataPath at every call and RecompPrefs calls UnityEngine.PlayerPrefs with the same arguments:
the game behaves exactly as before and keeps using the existing LocalLow save.

The patch quotes no recovered code: it replaces the two Unity API names in the files below, whose expected counts it
checks, and then checks that no other file in the tree reads either.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, SRC

N = 550
HELPER_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '550_RecompPaths.cs')
HELPER = 'I2.Runtime/Footlong/PortCompat/RecompPaths.cs'
PDP = re.compile(r'(?<![\w.])Application\.persistentDataPath\b')
PDP_NEW = 'global::Footlong.PortCompat.RecompPaths.PersistentDataPath'
PREFS = re.compile(r'(?<![\w.])PlayerPrefs\.(?=(?:GetInt|SetInt|GetString|SetString|GetFloat|SetFloat|HasKey|DeleteKey|DeleteAll|Save)\s*\()')
PREFS_NEW = 'global::Footlong.PortCompat.RecompPrefs.'
# file -> (persistentDataPath reads, PlayerPrefs calls) in the tree as #353 leaves it
SITES = {
    'Footlong/Footlong/SaveManager.cs': (5, 1),
    'Footlong/Footlong/VaultSystem.cs': (12, 0),
    'Footlong/Footlong/LogWatcher.cs': (1, 0),
    'Footlong/Footlong/PortCompat/ControllerProfiles.cs': (1, 0),
    'I2.Runtime/I2/Loc/I2BasePersistentStorage.cs': (1, 10),
    'Footlong/SaveSlotSelector.cs': (0, 1),
}

if not os.path.isdir(path('I2.Runtime')) or not os.path.exists(path('Footlong/Footlong/SaveManager.cs')):
    print(f'{N}: I2.Runtime or Footlong not recovered from source in this tree - nothing to do'); sys.exit(0)
if not os.path.exists(HELPER_SRC):
    raise SystemExit(f'{N}: 550_RecompPaths.cs missing next to the patch')

helper = open(HELPER_SRC, encoding='utf-8').read().replace('\r\n', '\n')
os.makedirs(os.path.dirname(path(HELPER)), exist_ok=True)
if not os.path.exists(path(HELPER)) or open(path(HELPER), encoding='utf-8').read() != helper:
    write(HELPER, helper)

routed = [0, 0]
for rel, (want_pdp, want_prefs) in SITES.items():
    if not os.path.exists(path(rel)):
        raise SystemExit(f'{N}: {rel} is missing')
    s = read(rel)
    n_pdp, n_prefs = len(PDP.findall(s)), len(PREFS.findall(s))
    if (n_pdp, n_prefs) == (0, 0):
        continue   # already routed
    if (n_pdp, n_prefs) != (want_pdp, want_prefs):
        raise SystemExit(f'{N}: {rel}: {n_pdp} persistentDataPath reads and {n_prefs} PlayerPrefs calls, expected '
                         f'{want_pdp} and {want_prefs} (another game build, or an earlier patch changed)')
    s = PREFS.sub(PREFS_NEW, PDP.sub(PDP_NEW, s))
    write(rel, s)
    routed[0] += n_pdp; routed[1] += n_prefs

# nothing else in the tree may still write past the helper
helper_path = os.path.normcase(os.path.abspath(path(HELPER)))
stray = []
for dp, _, fns in os.walk(SRC):
    for fn in fns:
        if not fn.endswith('.cs'):
            continue
        p = os.path.join(dp, fn)
        if os.path.normcase(os.path.abspath(p)) == helper_path:
            continue
        t = open(p, encoding='utf-8', errors='replace').read()
        if PDP.search(t) or PREFS.search(t):
            stray.append(os.path.relpath(p, SRC))
if stray:
    raise SystemExit(f'{N}: not routed through RecompPaths / RecompPrefs: {", ".join(sorted(stray))}')
if routed == [0, 0]:
    print(f'{N}: already applied (RecompPaths.cs refreshed)')
else:
    print(f'{N}: {routed[0]} persistentDataPath reads and {routed[1]} PlayerPrefs calls routed through '
          f'Footlong.PortCompat.RecompPaths / RecompPrefs (I2.Runtime)')
