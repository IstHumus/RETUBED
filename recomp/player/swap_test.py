"""Swap test: does a player built WITHOUT the game code run the game once assemble.py adds the game DLLs?

    python swap_test.py split    --dev <developer build dir> --dlls <out dir> [--vendor <out dir>]
        copies from a Unity-built developer player (unity/PortRun/Builds/PortTest) the game-derived assemblies
        (check_player.py classes game-code and ours-needs-game) to --dlls, and with --vendor its vendor DLLs
        (FMODUnity*.dll, fmodstudio, resonanceaudio, atmoky, haptics) to --vendor
    python swap_test.py simulate --dev <developer build dir> --out <dir>
        a stand-in "empty" player made by deleting those files from a copy of the developer build and removing them
        from its two JSON lists (no Unity needed). It still carries the game's MonoScript records in
        globalgamemanagers.assets, so it tests assemble.py and the JSON lists, not a real empty build.
    python swap_test.py compare  --dev <developer build dir> --assembled <assemble.py output>
        ScriptingAssemblies.json and RuntimeInitializeOnLoads.json of the assembled player against the developer
        build's: same assemblies (types), same entries, same order of entries
    python swap_test.py plan     prints the steps for the lead (below)
"""
import os, sys, json, shutil, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_player
from pe_meta import Assembly, NotManaged

PLAN = r"""
Public-variant build and test (the lead runs it; nothing here starts Unity or the player by itself; run from the repo root).
Done offline by wp-player on 2026-12-08 against stand-ins: steps 0 and 3 (lists equal; settings byte-identical).

 0. (offline) stand-in of the public empty player: the dev build minus game DLLs and vendor binaries, Unity's default settings
    python recomp/player/swap_test.py simulate --dev unity/PortRun/Builds/PortTest --out _analysis/work/player/swap/sim_public --strip-vendor --neutral-settings

 1. the public empty player: no game code, vendor binaries stripped after the build, game settings from the APK
    python recomp/player/unity_editor/prepare_empty_project.py --from unity/PortRun --to unity/RecompEmpty --vendor --settings apk --force
    set RECOMP_VENDOR=strip
    set RECOMP_GAME_SETTINGS=apk
    set RECOMP_TYPEMANAGER_REFLECTION=1        (only for converter DLLs WITHOUT Unity's type registry; omit while the
                                                converter runs the Entities IL post-processor)
    "<Unity 6000.3.3f1>\Editor\Unity.exe" -batchmode -quit -nographics -projectPath unity/RecompEmpty -executeMethod Recomp.Editor.RecompEmptyPlayer.Build -logFile unity/build_recomp_empty.log
    expect: "[Recomp] empty player build Succeeded", "[Recomp] vendor binaries removed ...", "[Recomp] build tools: N files";
            Builds/RETUBED/recomp_empty_player.json; Builds/RETUBED_buildtools/ (convert.py --ilpp-codegen etc.)
    python recomp/player/check_player.py unity/RecompEmpty/Builds/RETUBED --empty
    expect: "--empty: OK" (no game code, no vendor binary, no game assembly names in the data files).
    The shipped-settings variant (decision (a)): --settings shipped at prepare, RECOMP_GAME_SETTINGS unset.

 2. the parts made on the player's machine (here: the developer's stand-ins)
    game DLLs:   _analysis/work/pipeline/conv_release_out/ (wp-pipeline) - or the dev build's: swap_test.py split --dev ... --dlls D
    stubs:       python recomp/player/quiet_stubs.py --stubs <convert work>/recover/stubs --out S --player <empty Managed> --roslyn <csc dir> --cecil <buildtools>/ilpp-probe
    kit game:    python recomp/player/build_kit_game.py --player <empty Managed> --dlls D --vendor V --out K --roslyn <csc dir>
    vendor:      python recomp/player/build_vendor.py --out V --player <empty Managed> --roslyn <csc dir> --fmod fmodstudio20312.unitypackage --atmoky atmokyTrueSpatial_FMOD_v2.2.1.zip --fetch-haptics
    content:     python recomp/player/convert_content.py v200584/com.rustltd.h3vr2.apk --out C

 3. assemble
    python recomp/player/assemble.py --player unity/RecompEmpty/Builds/RETUBED --dlls D --dlls S --dlls K --vendor V --content C --game-settings-from-apk v200584/com.rustltd.h3vr2.apk --apk v200584/com.rustltd.h3vr2.apk --container v200584/com.rustltd.h3vr2/footlong.base.hdog --out G --force
    expect: no "WARNING references"; the Burst warning only for Unity-built DLLs (then the launcher sets
            UNITY_BURST_DISABLE_COMPILATION=1; converter DLLs have no direct-call stubs).

 4. self-test (desktop probes; the test copy uses its own save folder, nothing under AppData is deleted)
    python recomp/player/selftest.py G
    expect: boot PASS, bootflow 0 failed, fade 9/0, strings 0 failed, withdraw 0 failed, lodrender p/p, comparers 0 failed; "ALL PASS".
    Then by hand with the headset: G/RETUBED.cmd
"""


def classify(dev):
    data = [d for d in os.listdir(dev) if d.endswith('_Data')][0]
    managed = os.path.join(dev, data, 'Managed')
    sa = json.load(open(os.path.join(dev, data, 'ScriptingAssemblies.json'), encoding='utf-8'))
    types = dict(zip(sa['names'], sa['types']))
    game, vendor_managed = [], []
    for f in sorted(os.listdir(managed)):
        if not f.lower().endswith('.dll'): continue
        cls, _ = check_player.classify_managed(os.path.join(managed, f), types)
        if cls in ('game-code', 'ours-needs-game'): game.append(f)
        elif cls == 'vendor-code': vendor_managed.append(f)
    natives = []
    for dp, _, fns in os.walk(os.path.join(dev, data, 'Plugins')):
        for f in fns:
            if f.lower() in check_player.VENDOR_NATIVE and os.path.basename(dp) == 'x86_64': natives.append(os.path.join(dp, f))
    return data, managed, game, vendor_managed, natives


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['split', 'simulate', 'compare', 'plan'])
    ap.add_argument('--dev'); ap.add_argument('--dlls'); ap.add_argument('--vendor'); ap.add_argument('--out')
    ap.add_argument('--assembled')
    ap.add_argument('--strip-vendor', action='store_true', help='simulate: also remove the vendor binaries (public variant)')
    ap.add_argument('--neutral-settings', action='store_true', help='simulate: Unity\'s default settings (settings path b)')
    a = ap.parse_args()
    if a.cmd == 'plan': print(PLAN); return
    data, managed, game, vman, natives = classify(a.dev)
    if a.cmd == 'split':
        os.makedirs(a.dlls, exist_ok=True)
        for f in game: shutil.copy2(os.path.join(managed, f), os.path.join(a.dlls, f))
        print(f'{len(game)} game-derived DLLs -> {a.dlls}: {", ".join(game)}')
        if a.vendor:
            os.makedirs(a.vendor, exist_ok=True)
            for f in vman: shutil.copy2(os.path.join(managed, f), os.path.join(a.vendor, f))
            for p in natives: shutil.copy2(p, os.path.join(a.vendor, os.path.basename(p)))
            print(f'{len(vman) + len(natives)} vendor DLLs -> {a.vendor}')
    elif a.cmd == 'simulate':
        if os.path.exists(a.out): shutil.rmtree(a.out)
        shutil.copytree(a.dev, a.out, ignore=shutil.ignore_patterns('*DoNotShip*'))
        m = os.path.join(a.out, data, 'Managed')
        for f in game: os.remove(os.path.join(m, f))
        names = {f[:-4] for f in game}
        sp = os.path.join(a.out, data, 'ScriptingAssemblies.json'); sa = json.load(open(sp, encoding='utf-8'))
        keep = [(n, t) for n, t in zip(sa['names'], sa['types']) if n not in game]
        json.dump({'names': [n for n, _ in keep], 'types': [t for _, t in keep]}, open(sp, 'w', encoding='utf-8'), separators=(',', ':'))
        rp = os.path.join(a.out, data, 'RuntimeInitializeOnLoads.json'); ri = json.load(open(rp, encoding='utf-8'))
        json.dump({'root': [e for e in ri['root'] if e['assemblyName'] not in names]}, open(rp, 'w', encoding='utf-8'), indent=4)
        print(f'stand-in empty player {a.out}: {len(game)} assemblies removed ({", ".join(sorted(names))})')
        info = {'vendor': '1', 'settings': 'shipped', 'stand_in': True}
        if a.strip_vendor:   # as RECOMP_VENDOR=strip: the vendor binaries go, their names stay in the JSON list
            removed = []
            for f in vman: os.remove(os.path.join(m, f)); removed.append('Managed/' + f)
            for dp, _, fns in os.walk(os.path.join(a.out, data, 'Plugins')):
                for f in fns:
                    if f.lower() in check_player.VENDOR_NATIVE:
                        os.remove(os.path.join(dp, f)); removed.append(os.path.relpath(os.path.join(dp, f), os.path.join(a.out, data)))
            info.update(vendor='strip', vendorRemoved=removed)
            print('  vendor binaries removed:', ', '.join(removed))
        if a.neutral_settings:   # as RECOMP_GAME_SETTINGS=apk: Unity's default layers / physics / time, version placeholder
            import game_settings
            game_settings.apply(os.path.join(a.out, data), dict(game_settings.NEUTRAL, bundleVersion=game_settings.PLACEHOLDER),
                                keep_orig=False)
            info.update(settings='apk', versionPlaceholder=game_settings.PLACEHOLDER)
            print('  game settings replaced by Unity\'s defaults')
        json.dump(info, open(os.path.join(a.out, 'recomp_empty_player.json'), 'w'), indent=1)
    elif a.cmd == 'compare':
        def lists(d):
            dd = [x for x in os.listdir(d) if x.endswith('_Data')][0]
            sa = json.load(open(os.path.join(d, dd, 'ScriptingAssemblies.json'), encoding='utf-8'))
            ri = json.load(open(os.path.join(d, dd, 'RuntimeInitializeOnLoads.json'), encoding='utf-8'))['root']
            return dict(zip(sa['names'], sa['types'])), [(e['assemblyName'], e['nameSpace'], e['className'], e['methodName'],
                                                          e['loadTypes'], e['isUnityClass']) for e in ri]
        s1, r1 = lists(a.dev); s2, r2 = lists(a.assembled)
        print('ScriptingAssemblies: only in dev', sorted(set(s1) - set(s2)), '; only in assembled', sorted(set(s2) - set(s1)),
              '; type differences', sorted(k for k in set(s1) & set(s2) if s1[k] != s2[k]))
        print(f'RuntimeInitializeOnLoads: dev {len(r1)}, assembled {len(r2)}; only in dev {sorted(set(r1) - set(r2))}; '
              f'only in assembled {sorted(set(r2) - set(r1))}; same order: {r1 == r2}')
        print('lists equal' if set(s1.items()) == set(s2.items()) and r1 == r2 else 'lists DIFFER')


if __name__ == '__main__':
    main()
