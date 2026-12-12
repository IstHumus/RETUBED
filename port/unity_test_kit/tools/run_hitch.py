"""wp-hitch: run HitchProbe (-porttest-hitch) on the desktop (no headset) with cold, warm or the default shader caches.

    python _analysis/work/hitch/tools/run_hitch.py cold      fresh, empty cache folders for this run (see below)
    python _analysis/work/hitch/tools/run_hitch.py warm      the cache folders of the latest cold run (filled by it)
    python _analysis/work/hitch/tools/run_hitch.py default   the machine's real caches (what a normal launch uses)
    options: --exe <PortTest.exe> --content <dir> --cache <folder> (warm: a specific cold run's folder) --extra "..."

Two on-disk caches decide whether a Vulkan pipeline is compiled from scratch:
  * Unity's VkPipelineCache file, Application.temporaryCachePath/vulkan_pso_cache.bin; temporaryCachePath is
    %TMP% (GetTempPath: TMP, then TEMP) + /DefaultCompany/PortTest. Loaded at device creation, saved at quit.
  * the NVIDIA driver's own disk cache (%LOCALAPPDATA%/NVIDIA/GLCache for Vulkan/OpenGL); nvoglv64.dll reads
    __GL_SHADER_DISK_CACHE_PATH.
"cold" points both at new folders under <content>/hitch_cache/<time>/ (TMP=TEMP=.../tmp, __GL_SHADER_DISK_CACHE_PATH=
.../nvcache) in the CHILD's environment only. Nothing is deleted anywhere and nothing under the user's AppData is
touched; the folders stay for the warm run and may be removed by hand afterwards. Not controllable from here: other
GPU vendors' caches, and NVIDIA's cache if the driver ignores the variable - the probe's "caches at start" line and
the folder's file count after the run show whether it was honored.
Wraps port/unity_test_kit/tools/run_boot.py (FMOD key in the child env, XR_RUNTIME_JSON = no headset, 960x540 window,
-porttest-auto so the probe quits itself after its verdict) and prints the probe's summary lines.
"""
import os, sys, time, argparse, subprocess, glob
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
ap = argparse.ArgumentParser()
ap.add_argument('mode', choices=['cold', 'warm', 'default'])
ap.add_argument('--exe', default=os.path.join(ROOT, 'unity', 'PortRun', 'Builds', 'PortTest', 'PortTest.exe'))
ap.add_argument('--content', default=os.path.join(ROOT, 'port', 'unity_test_kit_out_full'))
ap.add_argument('--cache', default='')
ap.add_argument('--extra', default='')
a = ap.parse_args()
content = os.path.abspath(a.content)
stamp = time.strftime('%m%d_%H%M%S')
env = dict(os.environ)
cache = None
if a.mode == 'cold':
    cache = os.path.join(content, 'hitch_cache', stamp)
elif a.mode == 'warm':
    cache = a.cache or max(glob.glob(os.path.join(content, 'hitch_cache', '*')), default=None, key=os.path.getmtime)
    if not cache or not os.path.isdir(cache):
        sys.exit('warm: no cold run folder under ' + os.path.join(content, 'hitch_cache') + ' (run "cold" first)')
if cache:
    tmp, nv = os.path.join(cache, 'tmp'), os.path.join(cache, 'nvcache')
    os.makedirs(tmp, exist_ok=True); os.makedirs(nv, exist_ok=True)
    env['TMP'] = env['TEMP'] = tmp
    env['__GL_SHADER_DISK_CACHE_PATH'] = nv
    print(f'{a.mode}: TMP=TEMP={tmp}; __GL_SHADER_DISK_CACHE_PATH={nv}')
tag = f'hitch_{a.mode}_{stamp}'
cmd = [sys.executable, os.path.join(ROOT, 'port', 'unity_test_kit', 'tools', 'run_boot.py'), '--exe', a.exe, '--content', content,
       '--scene-ref', 'extref://footlong.base/SceneDef_Hub', '--seconds', '1500', '--timeout', '1800', '--tag', tag,
       '--extra=' + ('-porttest-hitch ' + a.extra).strip()]   # '=' form: argparse would take a leading '-' for an option
subprocess.run(cmd, env=env)
log = os.path.join(content, f'boot_{tag}.log')
if os.path.exists(log):
    print('--- probe summary', log)
    for l in open(log, encoding='utf-8', errors='replace'):
        if l.startswith('Vulkan PSO:') or any(k in l for k in ('hitch: caches', 'hitch: sampler on', 'hitch: SUMMARY', 'hitch: TOTAL',
                                                                  'hitch: VERDICT', 'hitch: FAIL', 'hitch: gun:', 'hitch: recorders')):
            print('  ' + l.rstrip()[:400])
if cache:
    n = sum(len(f) for _, _, f in os.walk(os.path.join(cache, 'nvcache')))
    psob = glob.glob(os.path.join(cache, 'tmp', '**', 'vulkan_pso_cache.bin'), recursive=True)
    print(f'after the run: driver cache folder has {n} file(s) (0 = the driver did not use it); Unity PSO cache file: '
          f'{psob[0] + " " + str(os.path.getsize(psob[0])) + " bytes" if psob else "none"}')
