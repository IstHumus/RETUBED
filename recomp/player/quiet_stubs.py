"""Make Rewind's stub assemblies (BrainCloud, BrainCloudPlugin, Oculus.Platform, Oculus.VR: the game's metadata with
`throw null` bodies, from the converter's recover stage) safe to load in the player: Unity's own calls into them become
no-ops (tools/QuietStubs.cs, the developer project's REPAIRS #315 step), game calls still throw.

    python quiet_stubs.py --stubs <dir> --out <dir> --player <player *_Data/Managed> --roslyn <folder with csc.dll>
                          --cecil <folder with Mono.Cecil.dll>

Mono.Cecil (MIT): the empty player's build tools folder has it (ilpp-probe/, from com.unity.nuget.mono-cecil), or NuGet.
"""
import os, sys, glob, shutil, argparse, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from recomplib import dotnet


def main():
    ap = argparse.ArgumentParser()
    for k in ('--stubs', '--out', '--player', '--roslyn', '--cecil'): ap.add_argument(k, required=True)
    a = ap.parse_args()
    cecil = os.path.join(a.cecil, 'Mono.Cecil.dll')
    if not os.path.exists(cecil): sys.exit(f'no Mono.Cecil.dll in {a.cecil}')
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    tool_dir = os.path.join(out, '_quietstubs_tool')
    csc = dotnet.find_csc(a.roslyn); dotnet.check_csc(csc)
    tool = dotnet.build_tool('QuietStubs', csc, tool_dir, extra_refs=[cecil], src=os.path.join(HERE, 'tools', 'QuietStubs.cs'))
    shutil.copy2(cecil, tool_dir)
    stubs = sorted(glob.glob(os.path.join(a.stubs, '*.dll')))
    if not stubs: sys.exit(f'no DLLs in {a.stubs}')
    for s in stubs:
        dst = os.path.join(out, os.path.basename(s))
        r = subprocess.run(['dotnet', tool, s, dst, os.path.abspath(a.player), os.path.abspath(a.stubs)], capture_output=True, text=True)
        if r.returncode: sys.exit(f'QuietStubs {os.path.basename(s)} failed:\n{r.stdout}{r.stderr}')
        print('  ' + r.stdout.strip().splitlines()[-1])
    shutil.rmtree(tool_dir, ignore_errors=True)
    print(f'{len(stubs)} stub assemblies -> {out}')


if __name__ == '__main__':
    main()
