"""KioskPanelGlitchController.RunTextGlitchLoopAsync re-lifted with its two exception handlers (see port/REPAIRS.md
#172). RUNTIME.

<RunTextGlitchLoopAsync>d__23.MoveNext (0x4F68B08) has two landing pads. The inner one (0x4F68E2C) covers the whole
body: it tests the exception against the class at slot 0xA3EF0F0 (the type Rewind names OperationCanceledException
in SosigNPCConversationRuntime.<EvaluateConversation>d__53, same slot) and, failing that, against the slot
0xA3C37C8 class (System.Exception, the class the outer compiler catch tests). OperationCanceledException: nothing,
fall through to `state = -2; builder.SetResult()` (0x4F68EF8 -> 0x4F6920C). Any other exception:
Debug.LogError(string.Format("Glitch loop failed for {0}: {1}", targetText.name, ex)) (0x4F68EA0..0x4F68EF4), then
the same SetResult. The outer pad (0x4F68F4C) is the compiler's catch (Exception): state = -2,
builder.SetException (0x4BEFAE0). The hoisted glitchState / canvasGroup are cleared only on the normal loop exit
(0x4F691EC), i.e. they are scoped inside the try.

Rewind reconstructed neither handler ("exception handling not reconstructed"), so the OperationCanceledException that
Awaitable.WaitForSecondsAsync raises when OnDisable / OnDestroy cancel _cts escaped MoveNext and Unity logged it
("OperationCanceledException: coroutine canceled", 9 times whenever the Hub is left, by scene change or by quit).
The Quest build swallows it. The body below is
the state machine's own logic (unchanged from the recovered MoveNext; field offsets 0x40 _targetCanvas, 0x48..0x5C
the six timings, 0x70 _localizedTexts; the alpha threshold is the float at 0x19AE5C0 = 0.95f).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import relift, path

P = 'Footlong/Footlong/Content/KioskPanelGlitchController.cs'
if not os.path.exists(path(P)):
    print('172: Footlong not in this tree'); sys.exit(0)

NEW = '''		private async Awaitable RunTextGlitchLoopAsync(TMP_Text targetText, CancellationToken token)
		{
			// REPAIRED (port/REPAIRS.md #172): re-lifted from CG_RunTextGlitchLoopAsync_d__23 with the try region and handlers Rewind did not reconstruct
			try
			{
				await Awaitable.WaitForSecondsAsync(UnityEngine.Random.Range(_minInitializationDelay, _maxInitializationDelay), token);
				TextGlitchState glitchState = targetText.GetComponent<TextGlitchState>();
				if (!glitchState)
				{
					glitchState = targetText.gameObject.AddComponent<TextGlitchState>();
				}
				CanvasGroup canvasGroup = (_targetCanvas ? _targetCanvas.GetComponent<CanvasGroup>() : null);
				while (!token.IsCancellationRequested)
				{
					await Awaitable.WaitForSecondsAsync(UnityEngine.Random.Range(_minGlitchTime, _maxGlitchTime), token);
					bool canvasVisible = (bool)_targetCanvas && _targetCanvas.gameObject.activeInHierarchy && _targetCanvas.enabled;
					if (canvasVisible && (!canvasGroup || !(canvasGroup.alpha < 0.95f)) && gameObject.activeInHierarchy && targetText.gameObject.activeInHierarchy && _localizedTexts.Count != 0)
					{
						TriggerGlitch(targetText, glitchState);
						await Awaitable.WaitForSecondsAsync(UnityEngine.Random.Range(_minGlitchDuration, _maxGlitchDuration), token);
						glitchState.Revert();
					}
				}
			}
			catch (OperationCanceledException)
			{
			}
			catch (Exception arg)
			{
				UnityEngine.Debug.LogError(string.Format("Glitch loop failed for {0}: {1}", targetText.name, arg));
			}
		}
'''
relift(P, 'private struct CG_RunTextGlitchLoopAsync_d__23 : IAsyncStateMachine',
       r'private Awaitable RunTextGlitchLoopAsync\(TMP_Text targetText, CancellationToken token\)', NEW,
       '172: KioskPanelGlitchController.RunTextGlitchLoopAsync')
