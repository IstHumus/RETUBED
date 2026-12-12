"""MainMenuController.BackToMainMenu / LoadSlot: one scale tween, whose onComplete gets the lambda. RUNTIME (main menu).

The machine code makes ONE tween and appends the lambda to its onComplete (BackToMainMenu 0x4CEF1C0, LoadSlot
0x4CEF2FC, its DOScale at 0x4CEF3C4 and the same sequence after it):
    0x4CEF260  bl ShortcutExtensions.DOScale(target, Vector3.zero, 0.2f)     ; x0 = the tween
    0x4CEF264  cbz x0 ...                                                      ; null check of THAT tween
    0x4CEF27C  ldr x21, [x20, #0x80]!                                          ; x20 = &tween.onComplete, x21 = old value
    0x4CEF298  bl TweenCallback..ctor(closure / this, <lambda>)
    0x4CEF2A8  bl Delegate.Combine(x21, lambda)
    0x4CEF2C4  str x8, [x20]                                                   ; tween.onComplete = combined (type-checked)
    0x4CEF2DC  str xzr, [x20]                                                  ; or null when Combine returned null
i.e. `t = target.DOScale(Vector3.zero, 0.2f); t.onComplete = (TweenCallback)Delegate.Combine(t.onComplete, b);`
(the C# `t.onComplete += b`). Rewind re-evaluated the call expression for the read and for each store, so the
recovered methods start a tween to read onComplete (and discard it), then a SECOND tween that gets the callback:
two simultaneous scale-to-zero tweens on the main menu / startup-options canvas for every slot selection and every
Back. The lambdas (0x4CF0138 / 0x4CF01A8) are already right. Discarded value; the second tween is removed.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 319
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/MainMenuController.cs'
if not os.path.exists(path(P)):
    print(f'{N}: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def fix(s, target_expr, lambda_body, label):
    old = f'''			Transform target = {target_expr};
			TweenCallback onComplete = target.DOScale(Vector3.zero, 0.2f).onComplete;
			TweenCallback b = () =>
			{{
{lambda_body}
			}};
			Delegate obj = Delegate.Combine(onComplete, b);
			if ((object)obj != null)
			{{
				target.DOScale(Vector3.zero, 0.2f).onComplete = (TweenCallback)obj;
			}}
			else
			{{
				target.DOScale(Vector3.zero, 0.2f).onComplete = null;
			}}'''
    new = f'''			Transform target = {target_expr};
			Tweener tween = target.DOScale(Vector3.zero, 0.2f); {TAG}: one tween (0x4CEF260 / 0x4CEF3C4), its onComplete gets the lambda
			TweenCallback onComplete = tween.onComplete;
			TweenCallback b = () =>
			{{
{lambda_body}
			}};
			tween.onComplete = (TweenCallback)Delegate.Combine(onComplete, b); {TAG}'''
    if s.count(old) != 1:
        raise SystemExit(f'{N}: {label} anchor x{s.count(old)}')
    return s.replace(old, new)


s = fix(s, '_startupOptions.Canvas.transform', '''				_startupOptionsObj.SetActive(value: false);
				gameObject.SetActive(value: true);
				gameObject.transform.DOScale(defaultScale, 0.2f);''', 'BackToMainMenu')
s = fix(s, 'transform', '''				gameObject.SetActive(value: false);
				_startupOptionsObj.SetActive(value: true);''', 'LoadSlot')
write(P, s)
print(f'{N}: MainMenuController BackToMainMenu / LoadSlot - one scale tween each')
