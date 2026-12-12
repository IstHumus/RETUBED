"""Footlong hand repairs (see port/REPAIRS.md #069): exact-text edits recorded in 069_hand_edits.<game build>.txt.

Runs LAST (099, was 069): the edits are recorded against the tree every other patch leaves (make_base.py),
so a new global patch (NNN < 099) that touches the same code is replayed in the same order it was captured. Made by hand against that tree, recorded with _analysis/tools/handedits/capture.py, and
replayed here (each OLD must occur exactly once). The classes of repair and every inference are listed in REPAIRS.md:
broken async state machines rebuilt as `async` methods (frame addressed through a raw pointer, shared-generic awaiter
copies), stack slots reused across types (enumerators / int? / ExternalReference staged in another local's slot),
engine and BCL internals inlined (Bounds.Contains, SphericalHarmonicsL2.AddDirectionalLight, UIElements IsSame, ...),
dropped local functions recovered from Rewind's rebuilt DLL (Easing), and the remaining one-offs.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _handedits import apply
from _lib import gamever

# per game build (port/gamever.py): 069_hand_edits.v200551.txt (the reference build) / 069_hand_edits.v200584.txt
# (the reference edits that still matched, those redone for the changed code, and v200584's own repairs)
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'069_hand_edits.{gamever.VERSION}.txt')
if not os.path.exists(p):
    raise SystemExit(f'069: no hand edits for this game build ({p}); see _analysis/tools/handedits/make_base.py')
apply(p, '069')
