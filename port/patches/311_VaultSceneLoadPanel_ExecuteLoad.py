"""VaultSceneLoadPanel.ExecuteLoad re-lifted with its try/catch/finally (null receiver). RUNTIME.

The vault page's "load scene" button (SetScene -> GetLoadoutData adds the listener in sandbox mode) runs ExecuteLoad.
Rewind called `((VaultListItemSpawnerPage)null).LoadScene(vaultScene)` - a NullReferenceException on every scene
load from the vault - and did not reconstruct the try region ("the landing pads of one try region set up registers
differently"), so the button was never re-enabled and a failed load was not logged.

<ExecuteLoad>d__11.MoveNext (0x4F4ED3C); fields +0x18 this, +0x20 vaultScene, +0x28 btn, +0x30 awaiter; panel +0x28
_vaultListItemSpawnerPage, +0x48 _loadButton (ReactiveButton). Try regions from the LSDA:
  0x4F4EDA8..0x4F4EDCC  btn = _loadButton.GetComponent<Button>() - outside the try (pad 0x4F4EFC8 -> outer 0x4F4F110)
  0x4F4EDEC..0x4F4EE7C  btn.interactable = false; await _vaultListItemSpawnerPage.LoadScene(vaultScene)
                        (bl 0x4F4BE90 = VaultListItemSpawnerPage.LoadScene, receiver this+0x28) - inside (pad 0x4F4EFCC)
  0x4F4EFCC..0x4F4F07C  catch (Exception ex): Debug.LogError("Scene Load Failed: " + ex.Message) (vtable 0x188 =
                        Exception.get_Message), then falls through to completion
  0x4F4EE88..0x4F4EEE4  finally, not when suspended (state >= 0 skips it): if ((bool)_loadButton) btn.interactable = true
  outer (0x4F4F110): the compiler's catch -> builder.SetException.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import relift, path, read

P = 'Footlong/Footlong/VendOS/ItemSpawner/VaultSceneLoadPanel.cs'
if not os.path.exists(path(P)):
    print('311: no Footlong in the tree - nothing to do'); sys.exit(0)
if 'REPAIRS.md #311' not in read(P) and 'private struct CG_ExecuteLoad_d__11 : IAsyncStateMachine' not in read(P):
    raise SystemExit('311: the ExecuteLoad state machine is not there as expected')

NEW = '''		private async Awaitable ExecuteLoad(SavedSceneState vaultScene)
		{
			// REPAIRED (port/REPAIRS.md #311): re-lifted from <ExecuteLoad>d__11.MoveNext (0x4F4ED3C) with its try/catch/finally; the receiver is _vaultListItemSpawnerPage (this+0x28)
			Button btn = _loadButton.GetComponent<Button>();
			try
			{
				btn.interactable = false;
				await _vaultListItemSpawnerPage.LoadScene(vaultScene);
			}
			catch (Exception ex)
			{
				UnityEngine.Debug.LogError("Scene Load Failed: " + ex.Message);
			}
			finally
			{
				if ((bool)_loadButton)
				{
					btn.interactable = true;
				}
			}
		}
'''
relift(P, 'private struct CG_ExecuteLoad_d__11 : IAsyncStateMachine',
       r'private Awaitable ExecuteLoad\(SavedSceneState vaultScene\)', NEW,
       '311: VaultSceneLoadPanel.ExecuteLoad')
