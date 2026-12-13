"""Compile the self-test's BepInEx test plugin (recomp/player/modtest/ModTest.cs) into ModTest.dll - no Unity editor.

    python build_modtest.py --managed <game folder, or its *_Data\\Managed> --bepinex <BepInEx folder> --out <dir>
                            --roslyn <folder with csc.dll> [--dotnet <dotnet.exe>]

--bepinex: a folder with BepInEx's core folder in it, as RETUBED keeps it (<data>\\mods, or <data>\\mods\\BepInEx) or as
the BepInEx zip unpacks (its top folder); the plugin is compiled against core\\BepInEx.dll and core\\0Harmony.dll.
--roslyn: the release's own compiler (<release>\\app\\tools\\roslyn\\...: any folder find_csc knows), run with
--dotnet (the release's <release>\\app\\dotnet\\dotnet.exe) or the dotnet on PATH.
References: every managed DLL of the game's Managed folder (its mscorlib too: -nostdlib), then the two of BepInEx.
The plugin is for selftest.py's "mods" probe; it is not part of the game or of a release.
"""
import argparse
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
from pe_meta import Assembly  # noqa: E402
from recomplib import dotnet  # noqa: E402

NAME = 'ModTest'
SOURCE = os.path.join(HERE, 'modtest', NAME + '.cs')


def managed_dir(path):
    """a Managed folder, or the one inside a game folder (<exe>_Data\\Managed)"""
    if os.path.isfile(os.path.join(path, 'mscorlib.dll')):
        return os.path.abspath(path)
    found = sorted(glob.glob(os.path.join(path, '*_Data', 'Managed')))
    if found and os.path.isfile(os.path.join(found[0], 'mscorlib.dll')):
        return os.path.abspath(found[0])
    sys.exit(f'{path}: no Managed folder with mscorlib.dll (give the game folder or its *_Data\\Managed)')


def core_dir(path):
    for d in (os.path.join(path, 'core'), os.path.join(path, 'BepInEx', 'core'), path):
        if os.path.isfile(os.path.join(d, 'BepInEx.dll')) and os.path.isfile(os.path.join(d, '0Harmony.dll')):
            return os.path.abspath(d)
    sys.exit(f'{path}: no BepInEx core folder (BepInEx.dll, 0Harmony.dll) in it')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--managed', required=True)
    ap.add_argument('--bepinex', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--roslyn', required=True)
    ap.add_argument('--dotnet', default='dotnet', help='the dotnet program that runs csc.dll (default: the one on PATH)')
    a = ap.parse_args(argv)
    managed, core = managed_dir(a.managed), core_dir(a.bepinex)
    refs = []
    for f in sorted(glob.glob(os.path.join(managed, '*.dll'))):
        try:
            Assembly.load(f)
        except Exception:  # noqa: BLE001  (native)
            continue
        refs.append(f)
    refs += [os.path.join(core, 'BepInEx.dll'), os.path.join(core, '0Harmony.dll')]
    os.makedirs(a.out, exist_ok=True)
    out = os.path.join(os.path.abspath(a.out), NAME + '.dll')
    rsp = os.path.join(a.out, NAME + '.rsp')
    lines = ['-nologo', '-nostdlib+', '-noconfig', '-target:library', '-optimize+', '-deterministic', '-langversion:9.0',
             '-nowarn:CS1701,CS1702', f'-out:"{out}"'] + [f'-r:"{r}"' for r in refs] + [f'"{SOURCE}"']
    with open(rsp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    csc = dotnet.find_csc(a.roslyn)
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT='1')
    if a.dotnet != 'dotnet':
        env.update(DOTNET_ROOT=os.path.dirname(os.path.abspath(a.dotnet)), DOTNET_MULTILEVEL_LOOKUP='0',
                   DOTNET_ROLL_FORWARD='Major')
    else:
        dotnet.check_csc(csc)
    r = subprocess.run([a.dotnet, csc, '-noconfig', '@' + rsp], capture_output=True, encoding='utf-8', errors='replace',
                       env=env)
    errs = [ln for ln in (r.stdout + r.stderr).splitlines() if ': error ' in ln]
    if r.returncode or errs or not os.path.isfile(out):
        print('\n'.join(errs[:40]) or r.stdout + r.stderr)
        sys.exit(f'{NAME}: compile failed ({len(errs)} errors)')
    print(f'{NAME}: {out} ({os.path.getsize(out):,} bytes); {len(refs)} references (Managed: {managed}; BepInEx: {core})')
    return out


if __name__ == '__main__':
    main()
