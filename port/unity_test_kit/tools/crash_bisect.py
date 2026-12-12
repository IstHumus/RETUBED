"""Run the T3 test player N times with given ECS systems disabled and count crashes (bisection of intermittent crashes).

usage: python crash_bisect.py --exe <PortTest.exe> --content <dir> --scene <bundle> --runs 4 --seconds 30
                              [--disable "A,B,..."] [--tag name] [--api vulkan|d3d11|d3d12] [--extra "-force-gfx-direct ..."]
A run counts as crashed when the player log has "Crash!!!" or the process exits with a signal / non-zero code.
Logs: <content>/bisect_<tag>_<i>.log. See port/unity_test_kit/README.md (SystemSwitch, -porttest-disable-systems).
"""
import argparse, os, subprocess

ap = argparse.ArgumentParser()
ap.add_argument('--exe', required=True); ap.add_argument('--content', required=True)
ap.add_argument('--scene', default='footlong.base_Sandbox_IndoorRange')
ap.add_argument('--runs', type=int, default=4); ap.add_argument('--seconds', default='30')
ap.add_argument('--disable', default=''); ap.add_argument('--api', default='vulkan', choices=['vulkan','d3d11','d3d12']); ap.add_argument('--tag', default='run'); ap.add_argument('--extra', default='', help='extra player args, space-separated')
a = ap.parse_args()
crashes = 0
for i in range(a.runs):
    log = os.path.join(a.content, f'bisect_{a.tag}_{i}.log')
    cmd = [a.exe, '-force-' + a.api, '-porttest-content', a.content, '-porttest-scene', a.scene,
           '-porttest-auto', a.seconds, '-logFile', log]
    if a.disable: cmd += ['-porttest-disable-systems', a.disable]
    cmd += a.extra.split()
    try:
        rc = subprocess.run(cmd, timeout=int(float(a.seconds)) + 240).returncode
    except subprocess.TimeoutExpired:
        rc = 'timeout'
    txt = open(log, encoding='utf-8', errors='replace').read() if os.path.exists(log) else ''
    crashed = 'Crash!!!' in txt or (rc not in (0, 'timeout'))
    done = '[PortTest] report written' in txt
    crashes += crashed
    print(f'{a.tag} run {i}: rc={rc} crashed={crashed} report={done}', flush=True)
print(f'{a.tag}: {crashes}/{a.runs} crashed (disabled: {a.disable or "-"})')
