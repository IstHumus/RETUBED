"""Classify every file of a built Windows player and say what may ship in the public "empty" player.

    python check_player.py <player dir> [--empty] [--json out.json]

Classes (one per file):
  unity-runtime   the player executable, UnityPlayer.dll, Mono (MonoBleedingEdge), the class libraries, UnityEngine
                  engine modules, the built-in resources (Resources/unity default resources, unity_builtin_extra)
  unity-package   assemblies of Unity packages (Unity.*, UnityEngine.UI, ...) and DLLs those packages bundle
  ours            the kit's assemblies (PortTest.*) that do not reference game code
  ours-needs-game a kit assembly compiled against game assemblies (PortTest.Game): ours, but it cannot be built or
                  loaded without the game code; the converter builds it next to the game DLLs
  game-code       assemblies compiled from the game's recovered code (studio code and the third-party code recovered
                  from the game), and Rewind's signature stubs of assemblies the port does not run
  vendor-code     managed vendor integrations compiled from the vendor's source (FMOD for Unity)
  vendor-native   native vendor libraries (FMOD, atmoky, Meta haptics, Resonance Audio)
  player-data     serialized player data and the lists Unity writes; "names game types" when it contains the name of a
                  game assembly (MonoScript records, RuntimeInitializeOnLoads / ScriptingAssemblies entries)
  burst           lib_burst_generated.dll: machine code Burst compiled from every assembly in the build (game code
                  included when the game was in the build)
  build-debug     *_BurstDebugInformation_DoNotShip and similar: never shipped

--empty: exit 1 if any file is game-code, ours-needs-game or vendor-*, or player data names a game assembly.
Standard library only (pe_meta.py next to this file reads the assemblies).
"""
import os, sys, json, struct, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pe_meta import Assembly, NotManaged

STUDIO = ['Footlong', 'FootlongAI', 'Footlong.Ballistics', 'Footlong.Content.Definitions', 'Footlong.Content.System',
          'Footlong.Damage', 'Footlong.Save', 'Footlong.Platforms.Meta', 'Assembly-CSharp']
# third-party code the game shipped compiled, recovered from it (port/src) - not obtainable from its vendors as is
RECOVERED_THIRD_PARTY = ['DOTween', 'DOTween.Modules', 'Sirenix.OdinInspector.Attributes', 'Sirenix.Serialization',
                         'Sirenix.Serialization.Config', 'Sirenix.Utilities', 'I2.Runtime', 'TechniePhysicsCreator',
                         'LoopScrollRect.Runtime', 'BrewedInk.MarkdownSupport', 'BrewedInk.MarkdownSupport.Highlight',
                         'BrewedInk.MarkdownSupport.Markdig', 'Oculus.Haptics', 'atmoky.truespatialfmod.runtime']
# Rewind's rebuilt DLLs (game metadata, placeholder bodies), staged by stage_recovered_code.py --stubs
REWIND_STUBS = ['BrainCloud', 'BrainCloudPlugin', 'Oculus.Platform', 'Oculus.VR']
GAME = set(STUDIO) | set(RECOVERED_THIRD_PARTY) | set(REWIND_STUBS)
VENDOR_CODE = ['FMODUnity', 'FMODUnityResonance', 'FMODUnityHaptics']
VENDOR_NATIVE = {'fmodstudio.dll': 'FMOD Studio API (Firelight Technologies)', 'fmod.dll': 'FMOD Core (Firelight)',
                 'resonanceaudio.dll': 'Resonance Audio plugin, shipped with FMOD for Unity (Google, Apache-2.0)',
                 'atmokytruespatial.dll': 'atmoky trueSpatial FMOD plugin (atmoky GmbH)',
                 'haptics_sdk.dll': 'Meta Haptics SDK native library (Meta Platforms)'}
UNITY_NATIVE = {'openxr_loader.dll': 'Khronos OpenXR loader, shipped in com.unity.xr.openxr (Apache-2.0)',
                'unityopenxr.dll': 'com.unity.xr.openxr native plugin', 'd3d12core.dll': 'Agility SDK, shipped by Unity',
                'lib_burst_generated.dll': None}
SERIALIZED_EXT = ('.assets', '.ress', '.resource')


def pstr(s):
    b = s.encode('utf-8')
    return struct.pack('<I', len(b)) + b


GAME_PATTERNS = sorted({pstr(n) for n in GAME} | {pstr(n + '.dll') for n in GAME})


def names_game(data):
    """game assembly names stored as Unity serialized strings (MonoScript m_AssemblyName and similar)"""
    return sorted({p[4:].decode() for p in GAME_PATTERNS if p in data})


def classify_managed(path, sa_types):
    fn = os.path.basename(path); stem = fn[:-4]
    try:
        a = Assembly.load(path)
    except NotManaged:
        return 'unity-runtime', 'native DLL in Managed'
    name = a.name or stem
    refs = {n for n, _ in a.references}
    game_refs = sorted(refs & GAME)
    if name in STUDIO: return 'game-code', 'studio code (recovered)'
    if name in RECOVERED_THIRD_PARTY: return 'game-code', 'third-party code recovered from the game'
    if name in REWIND_STUBS: return 'game-code', 'Rewind signature stub (game metadata)'
    if name in VENDOR_CODE: return 'vendor-code', 'FMOD for Unity integration'
    if name.startswith('PortTest'):
        return ('ours-needs-game', 'references ' + ', '.join(game_refs)) if game_refs else ('ours', '')
    t = sa_types.get(fn)
    if t == 2 or (t is None and name.startswith('UnityEngine') and not game_refs): return 'unity-runtime', 'engine module'
    if t is None: return 'unity-runtime', 'Mono class library'
    if game_refs: return 'game-code', 'unknown assembly referencing ' + ', '.join(game_refs)
    return 'unity-package', ''


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('player'); ap.add_argument('--empty', action='store_true')
    ap.add_argument('--json'); a = ap.parse_args()
    root = os.path.abspath(a.player)
    exe = [f for f in os.listdir(root) if f.endswith('.exe') and f != 'UnityCrashHandler64.exe']
    data_dirs = [d for d in os.listdir(root) if d.endswith('_Data') and os.path.isdir(os.path.join(root, d))]
    if len(data_dirs) != 1: sys.exit(f'expected one *_Data folder in {root}, found {data_dirs}')
    data = os.path.join(root, data_dirs[0])
    sa_path = os.path.join(data, 'ScriptingAssemblies.json')
    sa = json.load(open(sa_path, encoding='utf-8')) if os.path.exists(sa_path) else {'names': [], 'types': []}
    sa_types = dict(zip(sa['names'], sa['types']))
    rows = []
    for dp, dns, fns in os.walk(root):
        for fn in sorted(fns):
            p = os.path.join(dp, fn); rel = os.path.relpath(p, root).replace(os.sep, '/'); low = fn.lower()
            size = os.path.getsize(p); cls, note = None, ''
            parts = rel.split('/')
            if 'DoNotShip' in rel or low.endswith('.pdb'):
                cls, note = 'build-debug', 'not shipped'
            elif parts[0] == 'MonoBleedingEdge' or fn in exe or low in ('unityplayer.dll', 'unitycrashhandler64.exe', 'winpixeventruntime.dll'):
                cls = 'unity-runtime'
            elif len(parts) > 2 and parts[1] == 'Managed' and low.endswith('.dll'):
                cls, note = classify_managed(p, sa_types)
            elif low in VENDOR_NATIVE:
                cls, note = 'vendor-native', VENDOR_NATIVE[low]
            elif low == 'lib_burst_generated.dll':
                cls, note = 'burst', 'Burst AOT code of the assemblies in the build'
            elif low in UNITY_NATIVE:
                cls, note = 'unity-package', UNITY_NATIVE[low]
            elif len(parts) > 2 and parts[1] == 'Resources' and low in ('unity default resources', 'unity_builtin_extra'):
                cls, note = 'unity-runtime', 'built-in resources'
            elif low == 'recomp_empty_player.json':
                cls, note = 'ours', 'how the empty player was built (RecompEmptyPlayer)'
            elif len(parts) > 1 and parts[0] == data_dirs[0]:
                cls = 'player-data'
            else:
                cls = 'other'
            if cls in ('player-data', 'unity-runtime', 'burst') and size < 512 << 20 and not low.endswith('.dll') or cls == 'burst':
                with open(p, 'rb') as f: blob = f.read()
                hits = names_game(blob)
                if low.endswith('.json'):
                    hits = sorted({n for n in GAME if f'"{n}' in blob.decode('utf-8', 'replace')})
                if hits:
                    note = (note + '; ' if note else '') + 'names game assemblies: ' + ', '.join(hits[:8]) + (' ...' if len(hits) > 8 else '')
            rows.append(dict(path=rel, size=size, cls=cls, note=note))
    by = {}
    for r in rows: by.setdefault(r['cls'], []).append(r)
    for cls in sorted(by):
        rs = by[cls]
        print(f'== {cls}: {len(rs)} files, {sum(r["size"] for r in rs) / 1e6:.1f} MB')
        detail = [r for r in rs if r['note']] if cls in ('unity-runtime', 'unity-package') else rs
        for r in detail[:400]:
            print(f'   {r["size"]:>11,d}  {r["path"]}' + (f'   [{r["note"]}]' if r['note'] else ''))
    if a.json: json.dump(rows, open(a.json, 'w'), indent=1)
    bad = [r for r in rows if r['cls'] in ('game-code', 'ours-needs-game', 'vendor-code', 'vendor-native', 'other')
           or 'names game assemblies' in r['note']]
    if a.empty:
        print(f'\n--empty: {len(bad)} file(s) must not be in the public player' if bad else '\n--empty: OK, nothing game-derived or vendor')
        sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
