"""Run the opening probe (kit BootflowProbe, -porttest-bootflow) in a desktop player run and keep the user's saves.

The probe selects a save slot and presses Continue, which writes that profile (settings, the Hub's first save). This
wrapper copies <persistentDataPath>/SaveData to a backup folder first and puts it back after the player exits
(also when the run fails). persistentDataPath = %USERPROFILE%/AppData/LocalLow/<companyName>/<productName> of the
PortRun project (read from its ProjectSettings.asset).

  python run_bootflow.py [--exe unity/PortRun/Builds/PortTest/PortTest.exe] [--content port/unity_test_kit_out_full]
                         [--slot 0..2] [--seconds 150] [--tag bootflow] [--keep-changes]
Prints the probe's PASS / FAIL lines at the end.
"""
import os, sys, re, shutil, argparse, subprocess, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
KIT_TOOLS = os.path.join(ROOT, 'port', 'unity_test_kit', 'tools')

ap = argparse.ArgumentParser()
ap.add_argument('--exe', default=os.path.join(ROOT, 'unity', 'PortRun', 'Builds', 'PortTest', 'PortTest.exe'))
ap.add_argument('--content', default=os.path.join(ROOT, 'port', 'unity_test_kit_out_full'))
ap.add_argument('--slot', default=None)
ap.add_argument('--seconds', default='150')
ap.add_argument('--tag', default='bootflow')
ap.add_argument('--keep-changes', action='store_true', help='do not restore SaveData afterwards')
a = ap.parse_args()

ps = open(os.path.join(ROOT, 'unity', 'PortRun', 'ProjectSettings', 'ProjectSettings.asset'), encoding='utf-8').read()
company = re.search(r'^\s*companyName: (.*)$', ps, re.M).group(1).strip()
product = re.search(r'^\s*productName: (.*)$', ps, re.M).group(1).strip()
pdp = os.path.join(os.environ['USERPROFILE'], 'AppData', 'LocalLow', company, product)
save = os.path.join(pdp, 'SaveData')
backup = os.path.join(pdp, 'SaveData.porttest-bootflow-backup-' + time.strftime('%Y%m%d_%H%M%S'))
had = os.path.isdir(save)
if had:
    shutil.copytree(save, backup)
    print(f'saves backed up: {save} -> {backup}')
else:
    print(f'no SaveData yet at {save} (every slot is a new game)')

extra = '-porttest-bootflow' + (f' -porttest-bootflow-slot {a.slot}' if a.slot is not None else '')
cmd = [sys.executable, os.path.join(KIT_TOOLS, 'run_boot.py'), '--exe', a.exe, '--content', a.content,
       '--seconds', a.seconds, '--timeout', str(int(a.seconds) + 120), '--tag', a.tag, '--extra=' + extra + ' -porttest-gap-continue']
try:
    rc = subprocess.run(cmd).returncode
finally:
    if not a.keep_changes:
        if os.path.isdir(save): shutil.rmtree(save)
        if had:
            shutil.copytree(backup, save)
            shutil.rmtree(backup)
            print('saves restored')
        else:
            print('SaveData written by the run removed (there was none before)')
log = os.path.join(os.path.abspath(a.content), f'boot_{a.tag}.log')
if os.path.exists(log):
    for l in open(log, encoding='utf-8', errors='replace'):
        if l.startswith('[PortTest] bootflow:'): print(l.rstrip())
