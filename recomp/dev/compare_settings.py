"""Developer check: the game settings in an assembled player's globalgamemanagers against a Unity-built one.

usage: python recomp/dev/compare_settings.py <assembled *_Data> <reference *_Data>
Compares the serialized bytes of TagManager, PhysicsManager, TimeManager, and NavMeshProjectSettings, and PlayerSettings' bundleVersion string
(the objects recomp/player/game_settings.py writes from the APK). Needs UnityPy (the content conversion's dependency).
QualitySettings: the one intended difference is the texture mipmap limit group RecompWorld that game_settings.py adds
(PC only, offset 0 in every quality level); the rest must be identical, and the group must be in the assembled player.
Exit code 0 when all are identical.
"""
import os
import re
import sys

import UnityPy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'player'))
import game_settings  # noqa: E402

UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
TYPES = ('TagManager', 'PhysicsManager', 'TimeManager', 'NavMeshProjectSettings')


def objects(data_dir):
    env = UnityPy.load(os.path.join(data_dir, 'globalgamemanagers'))
    res = {}
    for obj in env.objects:
        name = obj.type.name
        if name in TYPES or name == 'PlayerSettings':
            res[name] = obj.get_raw_data()
        elif name == 'QualitySettings':
            res[name] = obj.read_typetree()
    return res


def bundle_version(raw):
    # bundleVersion is stored as an aligned length-prefixed string; the game's is the date form 2026xxxxX
    m = re.search(rb'\x09\x00\x00\x00(20[0-9]{6}[A-Z])', raw)
    return m.group(1).decode() if m else None


def without_groups(q):
    """a QualitySettings dict without the groups game_settings.py adds (and their per-level entries)"""
    if q is None:
        return None
    names = q.get('m_TextureMipmapLimitGroupNames', [])
    keep = [i for i, n in enumerate(names) if n not in game_settings.TEXTURE_GROUPS]
    out = dict(q, m_TextureMipmapLimitGroupNames=[names[i] for i in keep])
    out['m_QualitySettings'] = [dict(lv, textureMipmapLimitSettings=[lv.get('textureMipmapLimitSettings', [])[i] for i in keep
                                                                      if i < len(lv.get('textureMipmapLimitSettings', []))])
                                for lv in q.get('m_QualitySettings', [])]
    return out


def main():
    a, b = objects(sys.argv[1]), objects(sys.argv[2])
    ok = True
    for t in TYPES:
        same = a.get(t) == b.get(t)
        print(f'{t:16s} {"identical" if same else "DIFFERENT"} ({len(a.get(t) or b"")} / {len(b.get(t) or b"")} bytes)')
        ok &= same
    qa, qb = a.get('QualitySettings'), b.get('QualitySettings')
    rest = without_groups(qa) == without_groups(qb)
    groups = game_settings.texture_groups(qa or {})
    added = all(g in groups and all(e == (0, 0) for e in groups[g]) for g in game_settings.TEXTURE_GROUPS)
    print(f'{"QualitySettings":16s} {"identical" if rest else "DIFFERENT"} apart from the intended group(s) '
          f'{", ".join(game_settings.TEXTURE_GROUPS)}: {"present at offset 0" if added else "MISSING or not at offset 0"}')
    ok &= rest and added
    va, vb = bundle_version(a.get('PlayerSettings', b'')), bundle_version(b.get('PlayerSettings', b''))
    print(f'{"bundleVersion":16s} {va} / {vb}')
    ok &= va is not None and va == vb
    print('RESULT:', 'identical' if ok else 'differences')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
