"""Re-create the game's addition to FMOD for Unity 2.03.12 in a project's copy of it (vendor code is git-ignored, so
the change is kept here as a script; re-run after re-importing FMOD).

usage: python patch_fmod_for_unity.py <UnityProject>

The game shipped a modified FMOD for Unity integration. Its RuntimeManager has
    LoadBank(string bankName, FMOD.Studio.BANK_INFO info, FMOD.Studio.LOAD_BANK_FLAGS flags, bool loadSamples)
used by the recovered Audio.LoadBankInternal to load each bank through custom file callbacks (the banks live inside
the game's packed content container, not as .bank files). Its body was not recovered (third-party code, Rewind
rebuilt only the signature), so it is written here the way stock 2.03.12 writes its own overloads: reference-count an
already loaded bank, else Studio loadBankCustom + RegisterLoadedBank under bankName. (The other addition the game
calls, TryGetEventDescription, is a port shim in recovered code instead: port/REPAIRS.md #066.)
"""
import os, sys

MARK = '// PORT-ADDED (port/vendor_patches/patch_fmod_for_unity.py)'
ADD = '''
        ''' + MARK + ''': the game's modified integration loads banks through custom
        // callbacks (from its packed content container). Shaped like the stock overloads below.
        public static void LoadBank(string bankName, FMOD.Studio.BANK_INFO info, FMOD.Studio.LOAD_BANK_FLAGS flags, bool loadSamples)
        {
            if (Instance.loadedBanks.ContainsKey(bankName))
            {
                ReferenceLoadedBank(bankName, loadSamples);
            }
            else
            {
                LoadedBank loadedBank = new LoadedBank();
                FMOD.RESULT loadResult = Instance.studioSystem.loadBankCustom(info, flags, out loadedBank.Bank);
                Instance.RegisterLoadedBank(loadedBank, bankName, bankName, loadSamples, loadResult);
            }
        }
'''
ANCHOR = '        public static void LoadBank(string bankName, bool loadSamples = false)\n'

proj = sys.argv[1]
p = os.path.join(proj, 'Assets', 'Plugins', 'FMOD', 'src', 'RuntimeManager.cs')
s = open(p, encoding='utf-8-sig', newline='').read()
if MARK in s:
    print('already patched:', p); sys.exit(0)
nl = '\r\n' if '\r\n' in s else '\n'
anchor = ANCHOR.replace('\n', nl)
if s.count(anchor) != 1:
    raise SystemExit('anchor not found (FMOD version?): ' + p)
s = s.replace(anchor, ADD.lstrip('\n').replace('\n', nl) + nl + anchor)
open(p, 'w', encoding='utf-8', newline='').write(s)
print('patched:', p)
