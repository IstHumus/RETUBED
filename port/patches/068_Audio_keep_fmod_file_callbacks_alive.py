"""Audio: keep the FMOD bank-file callback delegates alive (see port/REPAIRS.md #068). A RUNTIME fix (Mono only).

Audio.LoadBankInternal hands FMOD four file callbacks (open/close/read/seek) through BANK_INFO, written as method
groups: `info.readcallback = PackedBankReadCallback;` - a new delegate each time, referenced by nothing once the
call returns. Under IL2CPP (the shipped Quest build) a static [MonoPInvokeCallback] method is a fixed native function
pointer, so that is harmless. Under Mono (the PC player) FMOD keeps the delegate's native thunk and calls it from
its own threads for the whole life of the bank (sample data and streamed sounds are read on demand); once the
garbage collector has reclaimed the delegate, those calls run through freed memory and corrupt the managed heap.
Found by the first player runs: a crash inside the Mono GC a few seconds in, at a random frame and player-loop
phase, sooner the more often the GC ran (unity_test_kit GcStress, -porttest-gcstress). The game already caches its
FMOD event callback this way (CachedCallbackDelegate); the four file callbacks get the same treatment.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write

REL = 'Footlong/Audio.cs'
s = read(REL)
MARK = 'PackedBankOpenCallbackDelegate'
if MARK in s:
    print('068: already applied'); sys.exit(0)
decl = '\tprivate static readonly EVENT_CALLBACK CachedCallbackDelegate;\n'
assert s.count(decl) == 1, '068: anchor (CachedCallbackDelegate) not found'
s = s.replace(decl, decl + '''
	// Port (port/REPAIRS.md #068): FMOD calls these from its threads for as long as a bank is loaded; under Mono the
	// delegates must stay reachable (IL2CPP needed no instance).
	private static readonly FILE_OPEN_CALLBACK PackedBankOpenCallbackDelegate = PackedBankOpenCallback;

	private static readonly FILE_CLOSE_CALLBACK PackedBankCloseCallbackDelegate = PackedBankCloseCallback;

	private static readonly FILE_READ_CALLBACK PackedBankReadCallbackDelegate = PackedBankReadCallback;

	private static readonly FILE_SEEK_CALLBACK PackedBankSeekCallbackDelegate = PackedBankSeekCallback;
''')
n = 0
for k in ('Open', 'Close', 'Read', 'Seek'):
    a = f'info.{k.lower()}callback = PackedBank{k}Callback;'
    assert s.count(a) == 1, '068: ' + a
    s = s.replace(a, f'info.{k.lower()}callback = PackedBank{k}CallbackDelegate; // REPAIRED (port/REPAIRS.md #068): cached, kept alive')
    n += 1
write(REL, s)
print(f'068: FMOD bank file callbacks cached in static fields: {n}')
