"""GridLevelGenerator.GenerateSafe re-lifted with its exception handler (see port/REPAIRS.md #103). RUNTIME. After 099.

Facility.Start starts level generation without awaiting it (`levelGen.Generate(level)`): Generate awaits GenerateSafe,
which wraps GenerateAsync in a try region whose handler Rewind did not reconstruct ("exception handling not
reconstructed: a protected call outside its try region"). Without it, a failure anywhere in generation was stored in
an Awaitable nobody observes: the Facility stayed on its loading rig with no message at all. Re-lifted as the wrapper
its name says it is - the exception is logged (Debug.LogException), cancellation passes quietly.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import relift

NEW = '''		private async Awaitable GenerateSafe(CancellationToken cancelToken)
		{
			// REPAIRED (port/REPAIRS.md #103): the try region Rewind did not reconstruct
			try
			{
				await GenerateAsync(cancelToken);
			}
			catch (OperationCanceledException)
			{
			}
			catch (Exception exception)
			{
				Debug.LogException(exception, this);
			}
		}
'''
relift(os.path.join('Footlong', 'Footlong', 'PCG', 'GridLevelGenerator.cs'), 'private struct CG_GenerateSafe_d__62',
       r'\[AsyncStateMachine\(typeof\(CG_GenerateSafe_d__62\)\)\]\s*private Awaitable GenerateSafe\(CancellationToken cancelToken\)',
       NEW, '103: GridLevelGenerator.GenerateSafe')
