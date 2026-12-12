"""GridLevelGenerator.GenerateSafe: the handler the game has, replacing #103's (see port/REPAIRS.md #255). RUNTIME.
After 103 (and 221). Touches Footlong/PCG/GridLevelGenerator.cs, GenerateSafe only.

#103 rebuilt the lost try region as `catch (OperationCanceledException) { } catch (Exception e) {
Debug.LogException(e, this); }`. The game's <GenerateSafe>d__62.MoveNext (0x4F8C42C) has one typed catch, on
System.Exception (class slot 0xA3C37C8 -> 0xA5B9E58, the same class the async lowering's outer catch at 0x4F8C644 uses
for SetException), with no filter:
  0x4F8C5D0  LogError("Error during level generation. See next log for details." (literal 0xA3F8580), this (x20 =
             <>4__this, +0x18))                                   - Debug.LogError(object, Object) 0x99DCADC
  0x4F8C5E8  ex null -> NRE; x9 = ex->klass vtable +0x168 (slot 3, ToString); LogError(ex.ToString()) - Debug.LogError(object) 0x99DC9D4
  0x4F8C600  -> 0x4F8C4D0: state -2, builder.SetResult (0x4BEFBB0): the exception is swallowed.
So a cancellation is logged as an error too, and the exception goes to the log as two LogError lines, not as
LogException. Same control flow as #103 otherwise (the awaiter, the outer catch -> SetException).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = 'Footlong/Footlong/PCG/GridLevelGenerator.cs'
if not os.path.exists(path(P)):
    print('255: GridLevelGenerator not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #255)'
if TAG in s:
    print('255: already applied'); sys.exit(0)
OLD = '''			catch (OperationCanceledException)
			{
			}
			catch (Exception exception)
			{
				Debug.LogException(exception, this);
			}'''
NEW = f'''			catch (Exception ex) {TAG}: one catch (Exception), 0x4F8C560..0x4F8C604
			{{
				Debug.LogError("Error during level generation. See next log for details.", this);
				Debug.LogError(ex.ToString());
			}}'''
i = s.find(_resolve(s, _anchor('A1:3250:1:2:67:c0c3ab4e523238d7:c0c3ab4e523238d764667b13:1e27f9053af675f3e706817a')))  # anchor: 1 line(s)
if i < 0: raise SystemExit('255: GenerateSafe not found')
j = s.find(OLD, i)
if j < 0 or j > i + 600 or s.count(OLD) != 1: raise SystemExit("255: #103's handler not found in GenerateSafe")
s = s[:j] + NEW + s[j + len(OLD):]
write(P, s)
print('255: GridLevelGenerator.GenerateSafe logs as the game does (LogError x2, no cancellation case)')
