"""Audio.LoadBankInternal: FMOD BANK_INFO setup merged into an ExternalReference local (see port/REPAIRS.md #014).

Rewind reused the `ExternalReference refId` local (same-size struct) for the BANK_INFO initialization, giving
`new ExternalReference(Reference<string>(SizeOf), null, (string)openCallback, Reference<ReferencableAsset>(SelfPtr))`
followed by reads of its private fields into `info.*` (Note: "a reference stored over the fields of a struct").
The data flow maps each info field to its source unambiguously: size = Marshal.SizeOf<BANK_INFO>(),
userdata = LoadedBankData.SelfPtr, userdatalength = 0 (the null), opencallback = PackedBankOpenCallback —
FMOD's standard custom-file-callback setup for RuntimeManager.LoadBank(name, BANK_INFO, …).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

F = 'Footlong/Audio.cs'
s = read(F)
old_head = _anchor('A1:561:4:0:212:e91d06eaf0dd05af:9141a362dcaef250528dabac:9141a362dcaef250528dabac')  # anchor: 4 line(s) of Audio.cs, OcclusionCurves.LoadBankInternal
old_body = _anchor('A1:582:18:0:994:00fd9a7b2dba9b9c:616a97cddbcd970867ee338a:616a97cddbcd970867ee338a')  # anchor: 18 line(s) of Audio.cs, OcclusionCurves.LoadBankInternal
if _resolve(s, old_head) not in s:
    print('014: already applied'); sys.exit()
assert s.count(_resolve(s, old_body)) == 1, '014: anchor body'
s = s.replace(_resolve(s, old_head), '''		// REPAIRED (port/REPAIRS.md #014): BANK_INFO init was merged into an ExternalReference local.
		BANK_INFO info = default;''')
s = s.replace(_resolve(s, old_body), '''				string bankName = localizedBank.BankName;
				info.size = Marshal.SizeOf<BANK_INFO>();
				info.userdata = loadedBankData.SelfPtr;
				info.userdatalength = 0;
				info.opencallback = PackedBankOpenCallback;
				info.closecallback = PackedBankCloseCallback;
				info.readcallback = PackedBankReadCallback;
				info.seekcallback = PackedBankSeekCallback;''')
write(F, s)
print('014: applied')
