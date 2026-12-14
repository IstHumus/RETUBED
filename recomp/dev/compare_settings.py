"""Developer check: the game settings in an assembled player's globalgamemanagers against a Unity-built one.

usage: python recomp/dev/compare_settings.py <assembled *_Data> <reference *_Data>
Compares the serialized bytes of TagManager, PhysicsManager, TimeManager, and NavMeshProjectSettings, and PlayerSettings' bundleVersion string
(the objects recomp/player/game_settings.py writes from the APK). Needs UnityPy (the content conversion's dependency).
Exit code 0 when all are identical.
"""
import os
import re
import sys

import UnityPy

UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
TYPES = ('TagManager', 'PhysicsManager', 'TimeManager', 'NavMeshProjectSettings')


def objects(data_dir):
    env = UnityPy.load(os.path.join(data_dir, 'globalgamemanagers'))
    res = {}
    for obj in env.objects:
        name = obj.type.name
        if name in TYPES or name == 'PlayerSettings':
            res[name] = obj.get_raw_data()
    return res


def bundle_version(raw):
    # bundleVersion is stored as an aligned length-prefixed string; the game's is the date form 2026xxxxX
    m = re.search(rb'\x09\x00\x00\x00(20[0-9]{6}[A-Z])', raw)
    return m.group(1).decode() if m else None


def main():
    a, b = objects(sys.argv[1]), objects(sys.argv[2])
    ok = True
    for t in TYPES:
        same = a.get(t) == b.get(t)
        print(f'{t:16s} {"identical" if same else "DIFFERENT"} ({len(a.get(t) or b"")} / {len(b.get(t) or b"")} bytes)')
        ok &= same
    va, vb = bundle_version(a.get('PlayerSettings', b'')), bundle_version(b.get('PlayerSettings', b''))
    print(f'{"bundleVersion":16s} {va} / {vb}')
    ok &= va is not None and va == vb
    print('RESULT:', 'identical' if ok else 'differences')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
