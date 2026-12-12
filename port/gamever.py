"""Which game build the port works on, and where that build's inputs live.

The build is named by its Android versionCode: 'v200551' (the first APK, 2026-11-30, inputs in the legacy places) or
'v200584' (2026-12-04, in v200584/). Selected by the PORT_GAME_VERSION environment variable, else by port/GAME_VERSION.

    import sys, os; sys.path.insert(0, os.path.join(<repo root>, 'port')); import gamever
    gamever.REWIND_OUT   _analysis/<ver>/rewind_out   (Rewind's decompile of the game assemblies: src/, assemblies/)
    gamever.GAME_BIN     _analysis/game_<ver>         (libil2cpp.so + global-metadata.dat)
    gamever.APK, gamever.CONTAINER                    (the APK and footlong.base.hdog content container)
"""
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
LEGACY = 'v200551'


def _version():
    v = os.environ.get('PORT_GAME_VERSION')
    if not v:
        try:
            v = open(os.path.join(ROOT, 'port', 'GAME_VERSION'), encoding='utf-8').read().strip()
        except FileNotFoundError:
            v = LEGACY
    return v


VERSION = _version()
if VERSION == LEGACY:
    REWIND_OUT = os.path.join(ROOT, '_analysis', 'rewind_out')
    GAME_BIN = os.path.join(ROOT, '_analysis', 'game')
    GAME_FILES = os.path.join(ROOT, 'game files')
else:
    REWIND_OUT = os.path.join(ROOT, '_analysis', VERSION, 'rewind_out')
    GAME_BIN = os.path.join(ROOT, '_analysis', 'game_' + VERSION)
    GAME_FILES = os.path.join(ROOT, VERSION)
APK = os.path.join(GAME_FILES, 'com.rustltd.h3vr2.apk')
CONTAINER = os.path.join(GAME_FILES, 'com.rustltd.h3vr2', 'footlong.base.hdog')
LIBIL2CPP = os.path.join(GAME_BIN, 'libil2cpp.so')
METADATA = os.path.join(GAME_BIN, 'global-metadata.dat')

if __name__ == '__main__':
    for k in ('VERSION', 'REWIND_OUT', 'GAME_BIN', 'APK', 'CONTAINER'):
        v = globals()[k]
        print(f'{k:10} {v}' + ('' if k == 'VERSION' or os.path.exists(v) else '   (missing)'))
