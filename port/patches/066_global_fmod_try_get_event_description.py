"""`RuntimeManager.TryGetEventDescription(ref, out desc)` -> a port shim (see port/REPAIRS.md #066).

The game's FMOD for Unity integration is a modified 2.03 (its RuntimeManager has TryGetEventDescription overloads);
stock FMOD for Unity 2.03.12 - the runtime the shipped banks need, see unity_test_kit/RESULTS.md T2 - does not, so the
recovered code stopped compiling once real FMOD replaced Rewind's signature stub. The method's body was not recovered
(third-party code); the shim does what the name says with the stock API: GetEventDescription, false when the event is
not found (EventNotFoundException) or the description is invalid. Written to Footlong.Content.Definitions as
Port.FmodCompat.cs (port-added, not recovered code).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

SHIM = '''// Port-added (port/REPAIRS.md #066) - NOT recovered code: the game's modified FMOD integration had
// RuntimeManager.TryGetEventDescription; stock FMOD for Unity 2.03.12 does not.
namespace Footlong.PortCompat
{
	internal static class FmodCompat
	{
		public static bool TryGetEventDescription(FMODUnity.EventReference eventReference, out FMOD.Studio.EventDescription eventDescription)
		{
			try
			{
				eventDescription = FMODUnity.RuntimeManager.GetEventDescription(eventReference);
				return eventDescription.isValid();
			}
			catch (FMODUnity.EventNotFoundException)
			{
				eventDescription = default;
				return false;
			}
		}
	}
}
'''
n = 0
asms = set()
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if _resolve(s, _anchor('A1:16:1:33:38:01698b1a8826a3c4:01698b1a8826a3c42ed6f58e:4d0cf48032f128b7a95c000b')) not in s: continue  # anchor: 1 line(s) of AudioProfile.cs, AudioProfile.LoadSampleData
    t, k = re.subn(r'(?<![\w.])(?:FMODUnity\.)?RuntimeManager\.TryGetEventDescription\(', 'global::Footlong.PortCompat.FmodCompat.TryGetEventDescription(', s)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t); n += k
        asms.add(os.path.relpath(f, SRC).split(os.sep)[0])
for a in asms:
    p = os.path.join(SRC, a, 'Footlong', 'PortCompat', 'Port.FmodCompat.cs')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8', newline='').write(SHIM)
print(f'066: TryGetEventDescription -> shim: {n} sites ({", ".join(sorted(asms)) or "none"})')
