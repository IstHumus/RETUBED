using System;
using System.Collections;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-audio: every 3 s, the FMOD state behind "no sound at all" (vr4: banks load, events are found, nothing
    // is heard): output driver, master bus + VCA volumes / mute / pause, the game's audio settings, listener
    // position vs the camera, channels playing, and the event instances the game thinks are active.
    public sealed class AudioProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-audio") < 0) return;
            var go = new GameObject("PortTest.AudioProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<AudioProbe>();
        }

        IEnumerator Start()
        {
            for (int n = 0; n < 200; n++)
            {
                yield return new WaitForSecondsRealtime(3f);
                try { Debug.Log("[PortTest] audio: " + Describe() + "; game: " + GameState()); }
                catch (Exception e) { Debug.Log("[PortTest] audio: probe threw " + e.GetType().Name + ": " + e.Message); }
                if (n == 1 || n == 5) yield return TestEvent();
            }
        }

        // the game's own bookkeeping (Audio: _activeEventCount, _deferredSounds, _soundsLookup)
        static string GameState()
        {
            var a = Singleton<Audio>.I;
            if (a == null) return "no Audio";
            object F(string n) => typeof(Audio).GetField(n, System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public)?.GetValue(a);
            var deferred = F("_deferredSounds") as ICollection;
            var lookup = F("_soundsLookup") as ICollection;
            return $"active events {F("_activeEventCount")}, deferred {(deferred != null ? deferred.Count : -1)}, tracked {(lookup != null ? lookup.Count : -1)}";
        }

        // every bank's loading / sample-loading state; then a one-shot event with a real length (> 200 ms): its samples
        // loaded explicitly, started at the camera, sampled after 0.05 / 0.3 s
        IEnumerator TestEvent()
        {
            var studio = FMODUnity.RuntimeManager.StudioSystem;
            studio.getBankList(out FMOD.Studio.Bank[] banks);
            var sb = new System.Text.StringBuilder();
            foreach (var b in banks)
            {
                b.getPath(out string bp); b.getLoadingState(out FMOD.Studio.LOADING_STATE ls); b.getSampleLoadingState(out FMOD.Studio.LOADING_STATE ss);
                b.getEventCount(out int ec);
                sb.Append($" {System.IO.Path.GetFileName(bp)}:{ls}/{ss}/{ec}ev");
            }
            Debug.Log($"[PortTest] audio test: {banks.Length} banks (loading/samples/events):{sb}");
            FMOD.Studio.EventDescription desc = default; string path = null; int length = 0;
            foreach (var b in banks)
            {
                b.getEventList(out FMOD.Studio.EventDescription[] evs);
                foreach (var ev in evs)
                {
                    ev.isOneshot(out bool oneshot); ev.getLength(out int len); ev.is3D(out bool is3d);
                    if (!oneshot || len < 200) continue;
                    ev.getPath(out path); desc = ev; length = len; break;
                }
                if (path != null) break;
            }
            if (path == null) { Debug.Log("[PortTest] audio test: no one-shot event longer than 200 ms"); yield break; }
            var lr = desc.loadSampleData();
            float t0 = Time.realtimeSinceStartup;
            FMOD.Studio.LOADING_STATE dls;
            do { yield return null; desc.getSampleLoadingState(out dls); } while (dls == FMOD.Studio.LOADING_STATE.LOADING && Time.realtimeSinceStartup - t0 < 5f);
            desc.createInstance(out FMOD.Studio.EventInstance inst);
            var cam = Camera.main != null ? Camera.main.transform : null;
            if (cam != null) inst.set3DAttributes(FMODUnity.RuntimeUtils.To3DAttributes(cam.position + cam.forward));
            var rs = inst.start();
            string Sample()
            {
                inst.getPlaybackState(out FMOD.Studio.PLAYBACK_STATE st);
                inst.getTimelinePosition(out int pos);
                FMODUnity.RuntimeManager.CoreSystem.getChannelsPlaying(out int playing, out int real);
                inst.getChannelGroup(out FMOD.ChannelGroup cg); int nch = -1; if (cg.hasHandle()) cg.getNumChannels(out nch);
                return $"{st} at {pos} ms, event channels {nch}, system channels {playing}";
            }
            yield return new WaitForSecondsRealtime(0.05f);
            string a = Sample();
            yield return new WaitForSecondsRealtime(0.25f);
            Debug.Log($"[PortTest] audio test: '{path}' ({length} ms) samples {lr} -> {dls}, start {rs}; 0.05 s: {a}; 0.3 s: {Sample()}");
            inst.release();
        }

        static string Describe()
        {
            var core = FMODUnity.RuntimeManager.CoreSystem;
            var studio = FMODUnity.RuntimeManager.StudioSystem;
            core.getDriver(out int driver);
            core.getNumDrivers(out int numDrivers);
            string driverName = "?";
            if (driver >= 0) core.getDriverInfo(driver, out driverName, 256, out Guid _, out int rate, out FMOD.SPEAKERMODE mode, out int chans);
            core.getOutput(out FMOD.OUTPUTTYPE output);
            core.getChannelsPlaying(out int playing, out int real);
            core.getMasterChannelGroup(out FMOD.ChannelGroup master);
            master.getVolume(out float masterCgVol); master.getMute(out bool masterCgMute); master.getPaused(out bool masterCgPaused);
            string Bus(string path)
            {
                var r = studio.getBus(path, out FMOD.Studio.Bus b);
                if (r != FMOD.RESULT.OK) return $"{path}={r}";
                b.getVolume(out float v); b.getMute(out bool m); b.getPaused(out bool p);
                return $"{path} vol {v:F2}{(m ? " MUTED" : "")}{(p ? " PAUSED" : "")}";
            }
            string Vca(string path)
            {
                var r = studio.getVCA(path, out FMOD.Studio.VCA v);
                if (r != FMOD.RESULT.OK) return $"{path}={r}";
                v.getVolume(out float vol);
                return $"{path} {vol:F2}";
            }
            string settings = "";
            var s = Singleton<Footlong.Settings>.I;
            if (s != null)
                foreach (var key in new[] { "audioMaster", "audioSoundEffects", "audioMusic", "audioDialog" })
                    settings += s.settings.TryGetValue(key, out var v) ? $" {key}={v.intValue}" : $" {key}=missing";
            studio.getListenerAttributes(0, out FMOD.ATTRIBUTES_3D la);
            studio.getNumListeners(out int listeners);
            var cam = Camera.main != null ? Camera.main.transform.position : Vector3.zero;
            return $"output {output}, driver {driver}/{numDrivers} '{driverName}', channels playing {playing} (real {real}), master group vol {masterCgVol:F2}{(masterCgMute ? " MUTED" : "")}{(masterCgPaused ? " PAUSED" : "")}; " +
                   $"{Bus("bus:/")}; {Vca("vca:/SFX")}; {Vca("vca:/MX")}; {Vca("vca:/DX")};{settings}; listeners {listeners} at ({la.position.x:F1},{la.position.y:F1},{la.position.z:F1}) camera ({cam.x:F1},{cam.y:F1},{cam.z:F1})";
        }
    }
}
