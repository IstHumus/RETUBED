"""Weenie.OnUpdate re-lifted from the machine code (see port/REPAIRS.md #211). RUNTIME.

0x4D9ED40. Two of its paths end in `_flyingSound?.Stop()` as a tail call through IL2CPP's inlined interface dispatch:
the object's class interface-offset table (klass+0xB0, count klass+0x12E) is searched for IPlayingSound (slot
0xA3E7F48), method index +2 (`add w9, w9, #2`; slow path 0x48DB630 with w2 = 2), then `br x2` with x0 =
_flyingSound. IPlayingSound slot 2 is Stop() (dump: 0 get_State, 2 Stop). Rewind left both dispatches as
`__undefined()` / `__klass()` / `__interfaceentry()` / `__call_indirect` placeholders; the first threw every frame for
every super-occluded Weenie (144,884 times in boot_rg_fac.log), so its flight-loop sound was never stopped.

The method, in order (offsets from the dump):
  _occludable (+0x50) && SuperOccluded -> _flyingSound (+0x330)?.Stop(); return;
  StabilityUpdate(); AIUpdate(); SweepUpdate(); FlightUpdate();
  _chaffBlindnessTime (+0x478) > 0: subtract deltaTime; at <= 0: set 0, _chaffVFX (+0x210).Stop(true, StopEmitting);
  _EMPedTime (+0x47C) > 0: subtract deltaTime; at <= 0: set 0, _EMPVFX (+0x218).Stop(true, StopEmitting); then if
    Time.timeAsDouble >= _nextEMPSound (+0x480): _nextEMPSound = time + Random.Range(_EMPSoundInterval (+0x230)),
    Audio.PlaySound(_EMPSound (+0x220), new SoundParams { Transform = transform, OcclusionGroup = Mid (2) });
  _audioFlyingLoop (+0x238).IsNull -> return;
  _isDisrupted (+0x2EC) || _isDestabilized (+0x2E4) || _isDestroyed (+0x33E) || _EMPedTime > 0
    -> _flyingSound?.Stop(); return;
  _flyingSound != null: State (slot 0) == Finished (3), else State == Paused (2), else return; then
    _flyingSound?.Stop();
  _flyingSound = Audio.PlaySound(_audioFlyingLoop, new SoundParams { Transform = transform, OcclusionGroup = Near (1) }).
The non-dispatch parts of the recovered body already matched; they are kept as they were.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method

P = 'Footlong/Footlong/Weenie.cs'
if not os.path.exists(path(P)):
    print('211: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #211)'
if TAG in s:
    print('211: already applied'); sys.exit(0)
NEW = f'''		public void OnUpdate()
		{{
			{TAG}: re-lifted from 0x4D9ED40; the two inlined IPlayingSound dispatches are _flyingSound?.Stop() (interface slot 2)
			if ((bool)_occludable && _occludable.SuperOccluded)
			{{
				_flyingSound?.Stop();
				return;
			}}
			StabilityUpdate();
			AIUpdate();
			SweepUpdate();
			FlightUpdate();
			float chaffBlindnessTime = _chaffBlindnessTime;
			if (0f < chaffBlindnessTime && (_chaffBlindnessTime = chaffBlindnessTime - Time.deltaTime) <= 0f)
			{{
				ParticleSystem chaffVFX = _chaffVFX;
				_chaffBlindnessTime = 0f;
				if (chaffVFX != null)
				{{
					_chaffVFX.Stop(withChildren: true, ParticleSystemStopBehavior.StopEmitting);
				}}
			}}
			float eMPedTime = _EMPedTime;
			if (0f < eMPedTime)
			{{
				if ((_EMPedTime = eMPedTime - Time.deltaTime) <= 0f)
				{{
					ParticleSystem eMPVFX = _EMPVFX;
					_EMPedTime = 0f;
					if (eMPVFX != null)
					{{
						_EMPVFX.Stop(withChildren: true, ParticleSystemStopBehavior.StopEmitting);
					}}
				}}
				if (_nextEMPSound <= Time.timeAsDouble)
				{{
					_nextEMPSound = Time.timeAsDouble + (double)UnityEngine.Random.Range(_EMPSoundInterval.x, _EMPSoundInterval.y);
					Audio audio = Singleton<Audio>.I;
					SoundParams empParams = new SoundParams();
					empParams.Transform = transform;
					empParams.OcclusionGroup = AudioOcclusionGroup.Mid;
					audio.PlaySound(_EMPSound, empParams);
				}}
			}}
			if (_audioFlyingLoop.IsNull)
			{{
				return;
			}}
			if (_isDisrupted || _isDestabilized || _isDestroyed || 0f < _EMPedTime)
			{{
				_flyingSound?.Stop();
				return;
			}}
			if (_flyingSound != null)
			{{
				if (_flyingSound.State != SoundState.Finished && _flyingSound.State != SoundState.Paused)
				{{
					return;
				}}
				_flyingSound?.Stop();
			}}
			Audio audio2 = Singleton<Audio>.I;
			SoundParams loopParams = new SoundParams();
			loopParams.Transform = transform;
			loopParams.OcclusionGroup = AudioOcclusionGroup.Near;
			_flyingSound = audio2.PlaySound(_audioFlyingLoop, loopParams);
		}}
'''
s = replace_method(s, r'public void OnUpdate\(\)', NEW)
write(P, s)
print('211: Weenie.OnUpdate re-lifted')
