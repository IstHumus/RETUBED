"""Hub onboarding work-order scripts: three broken iterators re-lifted from their MoveNext (see port/REPAIRS.md #390).
RUNTIME - this blocked leaving the Hub's starter room.

Rewind folded each `<woScript>d__N` state machine back into a `yield` method whose state switch reads a local
(`num2`) that nothing assigns, so every resume restarted at state 0: the first voice line / speech was yielded again
and again and the wait-for-condition part never ran (the #302 defect class). Bodies as compiled (fields: +0x10
state, +0x18 current, +0x20 this):

ShootYourWayOutV2.<woScript>d__3.MoveNext (0x4EC88E4) - "solve your problem with violence", the barrier room:
  state 0: if (!turnoff.activeInHierarchy) turnoff.SetActive(true); same for turnoff2 (+0x88 / +0x90);
           Player.I.LocomotionController (+0x80) .disableAllMovement (+0xA0) .Reset() (0x4DFA9F8);
           current = PlayAudioAndWait("onboard/SQuest_onboard_sys_04", null); state = 1      (0x4EC89CC..0x4EC8A80)
  state 1, 2: if (naniteCube (+0x80) != null) { current = new WaitForEndOfFrame(); state = 2 }
           else { turnoff.SetActive(false); PlayAudioAndWait("onboard/SQuest_onboard_sys_05", null) - created and
           dropped, never iterated, as compiled; FinishWorkOrder(); return false }        (0x4EC8954..0x4EC8AB0)
GetOutofHere.<woScript>d__7.MoveNext (0x4EC251C):
  state 0: current = foremeatController (+0xB0) .npc (+0x20) .SpeakCoroutine("/VO_Tutorial",
           "onboard/SQuest_onboard_fm_06d"); state = 1                                    (0x4EC25A8..0x4EC25FC)
  state 1, 2: if (relayBox (+0xA8) .IsReady()) { ExitDoor(); FinishWorkOrder(); return false }
           else { current = new WaitForSeconds(0.5f); state = 2 }                         (0x4EC2574..0x4EC2644)
PasswordEntry.<woScript>d__4.MoveNext (0x4EC517C):
  state 0: current = foremeatController (+0x88) .npc .SpeakCoroutine("/VO_Tutorial", "onboard/SQuest_onboard_fm_07");
           state = 1                                                                           (0x4EC51F0..0x4EC5244)
  state 1, 2: if (passwordEntered (+0xB0)) { FinishWorkOrder(); return false }
           else { current = new WaitForSeconds(0.5f); state = 2 }                         (0x4EC51D4..0x4EC528C)
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

NUM = '390'
TAG = f'// REPAIRED (port/REPAIRS.md #{NUM})'
BODIES = {
    'Footlong/Footlong/ShootYourWayOutV2.cs': f'''		public override IEnumerator woScript() {TAG}: re-lifted from <woScript>d__3.MoveNext (0x4EC88E4)
		{{
			if (!turnoff.activeInHierarchy)
			{{
				turnoff.SetActive(value: true);
			}}
			if (!turnoff2.activeInHierarchy)
			{{
				turnoff2.SetActive(value: true);
			}}
			Singleton<Player>.I.LocomotionController.disableAllMovement.Reset();
			yield return PlayAudioAndWait("onboard/SQuest_onboard_sys_04", (Transform)null);
			while (naniteCube != null)
			{{
				yield return new WaitForEndOfFrame();
			}}
			turnoff.SetActive(value: false);
			PlayAudioAndWait("onboard/SQuest_onboard_sys_05", (Transform)null); {TAG}: as compiled, the iterator is created and never run
			FinishWorkOrder();
		}}''',
    'Footlong/Footlong/GetOutofHere.cs': f'''		public override IEnumerator woScript() {TAG}: re-lifted from <woScript>d__7.MoveNext (0x4EC251C)
		{{
			yield return foremeatController.npc.SpeakCoroutine("/VO_Tutorial", "onboard/SQuest_onboard_fm_06d");
			while (!relayBox.IsReady())
			{{
				yield return new WaitForSeconds(0.5f);
			}}
			ExitDoor();
			FinishWorkOrder();
		}}''',
    'Footlong/Footlong/PasswordEntry.cs': f'''		public override IEnumerator woScript() {TAG}: re-lifted from <woScript>d__4.MoveNext (0x4EC517C)
		{{
			yield return foremeatController.npc.SpeakCoroutine("/VO_Tutorial", "onboard/SQuest_onboard_fm_07");
			while (!passwordEntered)
			{{
				yield return new WaitForSeconds(0.5f);
			}}
			FinishWorkOrder();
		}}''',
}
for P, body in BODIES.items():
    if not os.path.exists(path(P)):
        print(f'{NUM}: {P} not in this tree'); continue
    s = read(P)
    if _resolve(s, TAG) in s:
        print(f'{NUM}: {P} already applied'); continue
    if s.count(_resolve(s, _anchor('A1:25:1:3:19:3748fcdb62de4d8d:3748fcdb62de4d8d3dae500c:891e28ad6974b92a24473b3d'))) != 1 or s.count(_resolve(s, _anchor('A1:28:1:4:15:d3cf21979767a530:d3cf21979767a530504d0088:684eb258d14c39c821dc163f'))) != 1:  # anchor: 1 line(s) of MarkdownObjectExtensions.cs, CG_InlineDescendantsInternal_d__5.Descendants; 1 line(s) of MarkdownObjectExtensions.cs, CG_InlineDescendantsInternal_d__5.Descendants
        raise SystemExit(f'{NUM}: {P}: expected the broken state local once')
    s = replace_method(s, r'public override IEnumerator woScript\(\)', body)
    write(P, s)
    print(f'{NUM}: {P} woScript re-lifted')
