"""Compare a Unity project's Library/PackageCache folder hashes with the ones the shipped build was made from.

python verify_package_hashes.py --project <UnityProject>
The game's metadata contains source paths like `com.unity.entities@8cc175c78756` (Unity 6 PackageCache folder =
name@<content hash>). Same hash in your project => same package build as the game used. Assumes the hash depends
only on the package contents (true for registry packages as far as known; treat a mismatch as "check", not "wrong").
"""
import os, re, argparse
SHIPPED = {
    'com.atmoky.truespatial-fmod': 'e422cb6f88b7', 'com.bitheads.braincloud': '8a23258ce867',
    'com.meta.xr.sdk.haptics': 'c3494ba5707d', 'com.meta.xr.sdk.platform': '9e2d6d5fa75b',
    'com.unity.ai.navigation': 'c33a115e9883', 'com.unity.burst': '973857688024', 'com.unity.collections': '14e905e9bd30',
    'com.unity.entities.graphics': 'b5621cc7bc48', 'com.unity.entities': '8cc175c78756', 'com.unity.inputsystem': '02433b2481ab',
    'com.unity.mathematics': '19a9377c4ffa', 'com.unity.memoryprofiler': '34fef3cbda0a', 'com.unity.profiling.core': '8a49f7027d06',
    'com.unity.render-pipelines.core': 'b5371ec5a8ac', 'com.unity.serialization': 'c463b52e88d7', 'com.unity.timeline': '7f8b2fb101b6',
    'com.unity.ugui': '8873725e650d', 'com.unity.xr.core-utils': 'f0450cbac8d6', 'com.unity.xr.interaction.toolkit': '8a8cfde33e41',
    'com.unity.xr.legacyinputhelpers': '9535ff2c27ac', 'com.unity.xr.management': 'e3a3882b360a', 'com.unity.xr.openxr': 'ef0033a586bf',
}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--project', required=True); a = ap.parse_args()
    cache = os.path.join(a.project, 'Library', 'PackageCache')
    have = {}
    for d in os.listdir(cache) if os.path.isdir(cache) else []:
        m = re.match(r'(.+)@([0-9a-f]{12})$', d)
        if m: have[m.group(1)] = m.group(2)
    for name, h in sorted(SHIPPED.items()):
        mine = have.get(name)
        state = 'MATCH' if mine == h else ('not installed' if mine is None else f'differs ({mine})')
        print(f'{name:38s} shipped {h}  {state}')

if __name__ == '__main__':
    main()
