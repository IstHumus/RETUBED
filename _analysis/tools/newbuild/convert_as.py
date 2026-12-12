"""Run recomp/convert.py on a game build that recomp/supported.json does not name yet (developer tool for moving to a
new build, recomp/docs/UPDATING.md): the build name, APK hash and size are taken from the APK given, in memory only.

    python _analysis/tools/newbuild/convert_as.py <build> <apk> [convert.py arguments ...]
e.g. python _analysis/tools/newbuild/convert_as.py v200596 v200596/com.rustltd.h3vr2.apk --work W --out O --tools T --stages verify,unpack,recover,sanitize
"""
import hashlib
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'recomp'))
build, apk = sys.argv[1], sys.argv[2]
os.environ['PORT_GAME_VERSION'] = build
h = hashlib.sha256()
with open(apk, 'rb') as f:
    for b in iter(lambda: f.read(1 << 20), b''):
        h.update(b)
import convert  # noqa: E402

convert.SUPPORTED['game']['build'] = build
convert.SUPPORTED['game']['apk_sha256'] = h.hexdigest().upper()
convert.SUPPORTED['game']['apk_size'] = os.path.getsize(apk)
sys.argv = ['convert.py', apk] + sys.argv[3:]
convert.main()
