"""Run the T3 player through the GAME'S OWN boot (PortTest.Game GameBoot, -porttest-boot) and summarize the log.

usage: python run_boot.py --exe <PortTest.exe> --content <dir> [--scene-ref extref://footlong.base/SceneDef_X]
                          [--seconds 30] [--api vulkan|d3d11|d3d12] [--tag name] [--extra "..."]
The content dir (a build_test_content.py output) is both the kit's report folder and the game's content path
(-footlong-content, read by PCVRPlatform). The FMOD bank key goes to the player in PORTTEST_FMOD_KEY (child
environment only; never printed or written). Log: <content>/boot_<tag>.log, summary next to it.
"""
import os, sys, argparse, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ap = argparse.ArgumentParser()
ap.add_argument('--exe', required=True); ap.add_argument('--content', required=True)
ap.add_argument('--scene-ref', default=''); ap.add_argument('--seconds', default='30')
ap.add_argument('--api', default='vulkan', choices=['vulkan', 'd3d11', 'd3d12'])
ap.add_argument('--tag', default='run'); ap.add_argument('--extra', default='')
ap.add_argument('--timeout', type=int, default=420)
ap.add_argument('--xr', action='store_true', help='let the player use the headset (default: desktop only)')
a = ap.parse_args()
content = os.path.abspath(a.content)
log = os.path.join(content, f'boot_{a.tag}.log')
env = dict(os.environ)
try:
    from fmod_key import read_key
    env['PORTTEST_FMOD_KEY'] = read_key().encode('latin1').decode('utf-8')  # the key's bytes are UTF-8 (2 of them non-ASCII); FMOD's C# wrapper re-encodes the string as UTF-8 - a Latin-1 view gave it 27 wrong bytes: every sample bank failed with ERR_VERSION
except Exception as e:
    print('FMOD key not available:', e.__class__.__name__)
if not a.xr:
    # automated runs must never take the user's headset: the OpenXR loader reads XR_RUNTIME_JSON first, and a file that
    # does not exist means "no runtime", so the player starts as on a machine with no headset (child environment only)
    env['XR_RUNTIME_JSON'] = os.path.join(content, 'no_openxr_runtime_for_automated_runs.json')
cmd = [os.path.abspath(a.exe), '-force-' + a.api, '-porttest-boot', '-porttest-content', content,
       '-footlong-content', content, '-porttest-auto', a.seconds, '-logFile', log]
if not a.xr: cmd += ['-screen-fullscreen', '0', '-screen-width', '960', '-screen-height', '540']
if a.scene_ref: cmd += ['-porttest-scene-ref', a.scene_ref]
cmd += a.extra.split()
try:
    rc = subprocess.run(cmd, env=env, timeout=a.timeout).returncode
except subprocess.TimeoutExpired:
    rc = 'TIMEOUT'
txt = open(log, encoding='utf-8', errors='replace').read() if os.path.exists(log) else ''
print(f'rc={rc} crashed={"Crash!!!" in txt} log={log}')
for l in txt.splitlines():
    if l.startswith('[PortTest] boot') or l.startswith('[PortTest] camera') or l.startswith('[Platform]') or \
       l.startswith('[PCVRPlatform]') or l.startswith('[Loading]') or l.startswith('[Scene]') or \
       (l.startswith('[Content]') and ('Dir:' in l or 'Loading content' in l or 'Finished' in l or 'Skipping' in l)):
        print('  ' + l[:200])
subprocess.run([sys.executable, os.path.join(HERE, 'summarize_player_log.py'), log])
