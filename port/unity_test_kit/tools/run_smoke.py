"""Run the Tier-1 smoke test player over every scene in the test container and collect the reports.

python run_smoke.py --exe <Builds/PortTest/PortTest.exe> --content <dir from build_test_content.py>
                    [--api vulkan|d3d11|both] [--fmod] [--seconds 10] [--scene <bundle>]
"""
import os, sys, json, glob, argparse, subprocess, time

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exe', required=True); ap.add_argument('--content', required=True)
    ap.add_argument('--api', default='vulkan', choices=['vulkan', 'd3d11', 'both'])
    ap.add_argument('--fmod', action='store_true'); ap.add_argument('--seconds', default='10'); ap.add_argument('--scene', action='append')
    ap.add_argument('--timeout', type=int, default=600)
    a = ap.parse_args()
    content = os.path.abspath(a.content); a.exe = os.path.abspath(a.exe)
    index = json.load(open(os.path.join(content, 'porttest_index.json')))
    scenes = a.scene or [s['bundle'] for s in index['scenes']]
    apis = ['vulkan', 'd3d11'] if a.api == 'both' else [a.api]
    env = dict(os.environ)
    if a.fmod:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from fmod_key import read_key
        env['PORTTEST_FMOD_KEY'] = read_key().encode('latin1').decode('utf-8')  # the key's bytes are UTF-8 (2 of them non-ASCII); FMOD's C# wrapper re-encodes the string as UTF-8 - a Latin-1 view gave it 27 wrong bytes: every sample bank failed with ERR_VERSION          # child process environment only
    for api in apis:
        for s in scenes:
            log = os.path.join(content, f'player_{s}_{api}.log')
            cmd = [a.exe, f'-force-{api}', '-porttest-content', content, '-porttest-scene', s,
                   '-porttest-auto', a.seconds, '-logFile', log] + (['-porttest-fmod'] if a.fmod else [])
            print('>>', ' '.join(cmd[1:]), flush=True); t0 = time.time()
            try: rc = subprocess.run(cmd, env=env, timeout=a.timeout).returncode
            except subprocess.TimeoutExpired: rc = 'TIMEOUT'
            print(f'   exit {rc} after {time.time() - t0:.0f}s; log {log}')
    for r in sorted(glob.glob(os.path.join(content, 'porttest_report_*.txt')) + glob.glob(os.path.join(content, 'porttest_fmod_*.txt'))):
        print('\n=====', os.path.basename(r)); print(open(r, encoding='utf-8', errors='replace').read()[:4000])

if __name__ == '__main__':
    main()
