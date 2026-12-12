"""ReflectorProbe.RefreshOvertime restores the scene's ambient probe after each face (see port/REPAIRS.md #378). RUNTIME
(Facility halls: HallChunk adds ReflectorProbe to its reflection probes, HallChunk.cs AddComponent<ReflectorProbe>).

<RefreshOvertime>d__51.MoveNext (0x4FDA544), per cubemap face:
  0x4FDA6EC  RenderSettings.ambientProbe (get, into sp+0xF8) -> memcpy 0x6C to sp+0x164           saved = ambient
  0x4FDA704  if overrideAmbient (+0x60): memcpy saved to sp+0x1E0, set_ambientProbe(overriddenAmbient +0x64);
             either way the saved 0x6C bytes end at sp+0x250 (0x4FDA738 / 0x4FDA744 -> memcpy 0x4FDA750)
  ... HideAll, camera.Render, RestoreAll ...
  0x4FDA858  set_ambientProbe(sp+0x250)                                                          ambient = saved
Rewind discarded the getter's result (`_ = RenderSettings.ambientProbe;`) and left the copy as `__Rewind.Opaque("__frame()")`
/ `__Rewind.Effect("__Memcpy(__frame(), m1, 108L)")`: the method threw, and with the placeholders skipped it restored
a default (all-zero) SphericalHarmonicsL2 - black ambient light - after every face it rendered.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 378
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Reflector/ReflectorProbe.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
I = '\t' * 6
OLD = (f'{I}_ = RenderSettings.ambientProbe;\n'
       f'{I}if (reflectorProbe.overrideAmbient)\n'
       f'{I}{{\n'
       f'{I}\tSphericalHarmonicsL2 overriddenAmbient = reflectorProbe.overriddenAmbient;\n'
       f'{I}\tRenderSettings.ambientProbe = overriddenAmbient;\n'
       f'{I}\tlong num3 = __Rewind.Opaque<long>("__frame()");\n'
       f'{I}}}\n'
       f'{I}else\n'
       f'{I}{{\n'
       f'{I}\tlong num3 = __Rewind.Opaque<long>("__frame()");\n'
       f'{I}}}\n'
       f'{I}__Rewind.Effect("__Memcpy(__frame(), m1, 108L)");\n')
NEW = (f'{I}sphericalHarmonicsL = RenderSettings.ambientProbe; {TAG}: saved (0x4FDA6EC), restored after the render (0x4FDA870)\n'
       f'{I}if (reflectorProbe.overrideAmbient)\n'
       f'{I}{{\n'
       f'{I}\tSphericalHarmonicsL2 overriddenAmbient = reflectorProbe.overriddenAmbient;\n'
       f'{I}\tRenderSettings.ambientProbe = overriddenAmbient;\n'
       f'{I}}}\n')
if s.count(OLD) != 1: raise SystemExit(f'{N}: the ambient block is not there exactly once')
s = s.replace(OLD, NEW)
write(P, s)
print(f'{N}: ReflectorProbe.RefreshOvertime restores the saved ambient probe')
