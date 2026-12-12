"""Make the Unity project the public "empty" player is built from: the developer project's settings, packages and kit,
without the game's code (and, unless --vendor, without FMOD / atmoky / Meta haptics).

    python prepare_empty_project.py --from <developer project, e.g. unity/PortRun> --to <new project dir>
                                    [--kit port/unity_test_kit] [--vendor] [--settings shipped|apk] [--force]

Copies:
  Packages/      manifest.json, packages-lock.json and the embedded packages: com.unity.entities and com.unity.collections
                 (InternalsVisibleTo the game assemblies, kit/tools/embed_packages_ivt.py) and
                 com.unity.render-pipelines.universal (the port's render patch, kit/tools/urp_port_patch.py) - checked
  ProjectSettings/
  Assets/        the developer project's Assets EXCEPT Recovered/ (game code), Plugins/RewindStubs/ (game metadata stubs),
                 the C# of PortTest/Game/ (kit code compiled against the game: the converter builds PortTest.Game.dll -
                 recomp/player/build_kit_game.py), TutorialInfo/ and Readme.asset (template scripts: they would create
                 an Assembly-CSharp.dll), and without --vendor Plugins/FMOD, Plugins/atmoky, Plugins/x86_64/haptics_sdk.dll.
                 PortTest/Game/Resources/ IS copied: the kit's own assets the player loads by name (the spectator
                 effects VolumeProfile, the object-motion material and shader) - Unity data and our shader, no game code.
                 Then the kit's current sources (port/unity_test_kit/Assets/PortTest minus Game/*.cs) over it, keeping the
                 developer project's .meta files (the boot scene's script references stay valid), and
                 recomp/player/unity_editor/Editor as Assets/RecompEditor/.
--settings shipped (default): the game's layer names, physics, timestep and version string are baked in (the kit's
                 GameSettingsImport, Editor/game_settings.json) - settings path (a).
--settings apk:  path (b): Editor/game_settings.json is left out and ProjectSettings get Unity's defaults (TagManager user
                 layers empty, gravity -9.81, full collision matrix, 1/50 s step) and the version placeholder 000000000;
                 assemble.py --game-settings-from-apk writes the player's own values (recomp/player/game_settings.py).
                 URP asset / renderer / quality values stay baked in either way (they decide shader variant stripping).
Not copied: Library/ (Unity rebuilds it on first open; the package cache comes from Unity's registry or the local cache).
Then (the lead): Unity.exe -batchmode -quit -nographics -projectPath <new project>
                 -executeMethod Recomp.Editor.RecompEmptyPlayer.Build -logFile <log>
"""
import os, re, sys, shutil, argparse, glob

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
SKIP_ASSETS = ['Recovered', 'Recovered.meta', 'Plugins/RewindStubs', 'Plugins/RewindStubs.meta', 'PortTest/Game',
               'TutorialInfo', 'TutorialInfo.meta', 'Readme.asset', 'Readme.asset.meta']
VENDOR_ASSETS = ['Plugins/FMOD', 'Plugins/FMOD.meta', 'Plugins/atmoky', 'Plugins/atmoky.meta',
                 'Plugins/x86_64/haptics_sdk.dll', 'Plugins/x86_64/haptics_sdk.dll.meta']
EMBEDDED = {'com.unity.entities': ('Unity.Entities/Port.InternalsVisibleTo.cs', 'InternalsVisibleTo("Footlong")'),
            'com.unity.collections': (None, 'InternalsVisibleTo("Footlong")'),
            'com.unity.render-pipelines.universal': ('Runtime/Overrides/Tonemapping.cs', 'PORT (render)')}
GAME_NAMES = ('Footlong', 'Assembly-CSharp', 'BrainCloud', 'BrainCloudPlugin', 'Oculus.VR', 'Oculus.Platform', 'DOTween',
              'Sirenix.Serialization', 'I2.Runtime', 'PortTest.Game')
PLACEHOLDER = '000000000'


def copytree_filtered(src, dst, skip_rel):
    skip = {s.replace('/', os.sep) for s in skip_rel}
    for dp, dns, fns in os.walk(src):
        rel = os.path.relpath(dp, src)
        rel = '' if rel == '.' else rel
        dns[:] = [d for d in dns if os.path.join(rel, d) not in skip]
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in fns:
            if os.path.join(rel, f) in skip: continue
            shutil.copy2(os.path.join(dp, f), os.path.join(dst, rel, f))


def check_embedded(pkg_dir, name):
    rel, marker = EMBEDDED[name]
    files = [os.path.join(pkg_dir, rel)] if rel else glob.glob(os.path.join(pkg_dir, '**', 'Port.InternalsVisibleTo.cs'), recursive=True)
    if not any(os.path.exists(f) and marker in open(f, encoding='utf-8', errors='replace').read() for f in files):
        sys.exit(f'{name}: the port\'s change is missing ({marker!r}); run the kit tool first '
                 f'({"urp_port_patch.py" if "render" in name else "embed_packages_ivt.py"})')


def edit(path, pattern, repl, count=1):
    s = open(path, encoding='utf-8', newline='').read()
    s2, n = re.subn(pattern, repl, s, flags=re.M)
    if n != count: sys.exit(f'{path}: expected {count} match(es) of {pattern!r}, found {n}')
    open(path, 'w', encoding='utf-8', newline='').write(s2)


def neutral_settings(project):
    """settings path (b): Unity's defaults where the game's values were"""
    ps = os.path.join(project, 'ProjectSettings')
    p = os.path.join(ps, 'TagManager.asset')
    s = open(p, encoding='utf-8', newline='').read()
    nl = '\r\n' if '\r\n' in s else '\n'
    m = re.search(r'^  layers:' + nl + r'((?:  - .*' + nl + r'){32})', s, re.M)
    if not m: sys.exit(f'{p}: 32 layers not found')
    builtin = {0: 'Default', 1: 'TransparentFX', 2: 'Ignore Raycast', 4: 'Water', 5: 'UI'}
    layers = ''.join(f'  - {builtin.get(i, "")}{nl}' for i in range(32))
    s = s[:m.start(1)] + layers + s[m.end(1):]
    s = re.sub(r'^  tags:.*$', '  tags: []', s, count=1, flags=re.M)
    open(p, 'w', encoding='utf-8', newline='').write(s)
    p = os.path.join(ps, 'DynamicsManager.asset')
    edit(p, r'^  m_Gravity: \{.*\}$', '  m_Gravity: {x: 0, y: -9.81, z: 0}')
    edit(p, r'^  m_LayerCollisionMatrix: [0-9a-f]+$', '  m_LayerCollisionMatrix: ' + 'f' * 256)
    p = os.path.join(ps, 'TimeManager.asset')
    edit(p, r'^    m_Count: \d+$', '    m_Count: 2822400')
    edit(p, r'^  Maximum Allowed Timestep: .*$', '  Maximum Allowed Timestep: 0.3333333')
    edit(os.path.join(ps, 'ProjectSettings.asset'), r'^  bundleVersion: .*$', f'  bundleVersion: {PLACEHOLDER}')
    gs = os.path.join(project, 'Assets', 'PortTest', 'Editor', 'game_settings.json')
    for f in (gs, gs + '.meta'):
        if os.path.exists(f): os.remove(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='src', required=True); ap.add_argument('--to', required=True)
    ap.add_argument('--kit', default=os.path.join(ROOT, 'port', 'unity_test_kit'))
    ap.add_argument('--vendor', action='store_true', help='keep FMOD for Unity, atmoky and the Meta haptics DLL (vendor variant)')
    ap.add_argument('--settings', choices=['shipped', 'apk'], default='shipped')
    ap.add_argument('--force', action='store_true', help='replace an existing target project')
    a = ap.parse_args()
    src, dst = os.path.abspath(a.src), os.path.abspath(a.to)
    if os.path.exists(dst):
        if not a.force: sys.exit(f'{dst} exists (--force replaces it)')
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, 'Packages'))
    for f in ('manifest.json', 'packages-lock.json'):
        shutil.copy2(os.path.join(src, 'Packages', f), os.path.join(dst, 'Packages', f))
    for p in EMBEDDED:
        if not os.path.isdir(os.path.join(src, 'Packages', p)): sys.exit(f'{p} is not embedded in {src} (run the kit tools first)')
        check_embedded(os.path.join(src, 'Packages', p), p)
        shutil.copytree(os.path.join(src, 'Packages', p), os.path.join(dst, 'Packages', p))
    shutil.copytree(os.path.join(src, 'ProjectSettings'), os.path.join(dst, 'ProjectSettings'))
    copytree_filtered(os.path.join(src, 'Assets'), os.path.join(dst, 'Assets'), SKIP_ASSETS + ([] if a.vendor else VENDOR_ASSETS))
    # the kit's own Resources assets (developer project's copies with their .meta files)
    game_dir = os.path.join(src, 'Assets', 'PortTest', 'Game')
    if os.path.isdir(os.path.join(game_dir, 'Resources')):
        shutil.copytree(os.path.join(game_dir, 'Resources'), os.path.join(dst, 'Assets', 'PortTest', 'Game', 'Resources'))
        for m in ('Game.meta', os.path.join('Game', 'Resources.meta')):
            f = os.path.join(src, 'Assets', 'PortTest', m)
            if os.path.exists(f): shutil.copy2(f, os.path.join(dst, 'Assets', 'PortTest', m))
    # the kit's current sources (keeps the developer project's .meta files); Game: only Resources (no C#)
    kit = os.path.join(a.kit, 'Assets', 'PortTest')
    copytree_filtered(kit, os.path.join(dst, 'Assets', 'PortTest'), ['Game'])
    if os.path.isdir(os.path.join(kit, 'Game', 'Resources')):
        copytree_filtered(os.path.join(kit, 'Game', 'Resources'), os.path.join(dst, 'Assets', 'PortTest', 'Game', 'Resources'), [])
    shutil.copytree(os.path.join(HERE, 'Editor'), os.path.join(dst, 'Assets', 'RecompEditor'))
    if a.settings == 'apk':
        neutral_settings(dst)
    # what is left must contain no game code: no C# under PortTest/Game, no game-named DLL or asmdef
    left = []
    for dp, dns, fns in os.walk(os.path.join(dst, 'Assets')):
        for f in fns:
            stem = os.path.splitext(f)[0]
            if f.endswith('.cs') and os.sep + os.path.join('PortTest', 'Game') + os.sep in dp + os.sep: left.append(os.path.join(dp, f))
            if f.endswith(('.dll', '.asmdef')) and stem in GAME_NAMES: left.append(os.path.join(dp, f))
    if left: sys.exit('game-derived code still in Assets: ' + ', '.join(left))
    open(os.path.join(dst, 'recomp_empty_project.txt'), 'w').write(
        f'vendor={"kept" if a.vendor else "left out"}\nsettings={a.settings}\n')
    n = sum(len(fns) for _, _, fns in os.walk(dst))
    print(f'empty-player project ready: {dst} ({n} files; vendor {"kept" if a.vendor else "left out"}; settings {a.settings})')
    env = (['set RECOMP_VENDOR=1'] if a.vendor else []) + (['set RECOMP_GAME_SETTINGS=apk'] if a.settings == 'apk' else [])
    print('next: ' + ' & '.join(env + [f'Unity.exe -batchmode -quit -nographics -projectPath "{dst}" '
                                       '-executeMethod Recomp.Editor.RecompEmptyPlayer.Build -logFile <log>']))


if __name__ == '__main__':
    main()
