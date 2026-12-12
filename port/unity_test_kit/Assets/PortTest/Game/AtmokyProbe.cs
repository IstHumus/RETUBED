using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using FMODUnity;
using UnityEngine;

namespace PortTest
{
    // -porttest-atmoky [-porttest-atmoky-max N]: where the game's 3D audio is spatialized on PC, read from FMOD at run time
    // (the banks themselves are not opened by any tool here). Start in any content scene once the banks are loaded.
    //  1. FMOD DSP plugins loaded (System.getNumPlugins / getPluginInfo): name and version of each. The game's FMOD
    //     settings (APK resources.assets, PlatformDefault) list one plugin, "atmokyTrueSpatial"; PC's also lists
    //     "resonanceaudio".
    //  2. The master channel group's DSP chain (a bus-level atmoky Renderer would show here).
    //  3. For up to N 3D events from every loaded bank (default 300): instance at volume 0, start, read the DSP chains of
    //     its channel group and sub-groups after 3 frames, stop, release. Per event: the atmoky / FMOD panner DSPs
    //     found. Summary: how many 3D events carry "atmoky Spatializer", "atmoky AmbisonicRenderer", "FMOD Pan" (FMOD's
    //     own spatializer), none of them.
    //  4. For the first 5 events with an atmoky DSP: every parameter by index with the name the loaded plugin gives it
    //     and the value the event set, to compare the PC plugin's layout (2.2.1: Spatializer 21 parameters,
    //     AmbisonicRenderer 9) with the Quest plugin's (19 and 7: attenuationRange / overrideRange absent).
    // Oracle: the plugin and DSP names come from FMOD itself; expected (Quest) facts are from the APK's FMOD settings and
    // libatmokyTrueSpatial.so (DSP descriptions: versions 1/1/2/1, parameter counts above). No check passes or fails on
    // its own; the log is the evidence. Logs "[PortTest] atmoky: ...".
    public sealed class AtmokyProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-atmoky") < 0) return;
            var go = new GameObject("PortTest.AtmokyProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<AtmokyProbe>();
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        static void Log(string s) => Debug.Log("[PortTest] atmoky: " + s);

        static string Name(byte[] b) => b == null ? "" : Encoding.ASCII.GetString(b).TrimEnd('\0');

        static void Chain(FMOD.ChannelGroup cg, List<FMOD.DSP> outDsps, int depth)
        {
            if (!cg.hasHandle() || depth > 8) return;
            if (cg.getNumDSPs(out int n) == FMOD.RESULT.OK)
                for (int i = 0; i < n; i++)
                    if (cg.getDSP(i, out FMOD.DSP d) == FMOD.RESULT.OK) outDsps.Add(d);
            if (cg.getNumGroups(out int g) == FMOD.RESULT.OK)
                for (int i = 0; i < g; i++)
                    if (cg.getGroup(i, out FMOD.ChannelGroup sub) == FMOD.RESULT.OK) Chain(sub, outDsps, depth + 1);
        }

        static string DspName(FMOD.DSP d, out uint version)
        {
            version = 0;
            return d.getInfo(out string name, out version, out _, out _, out _) == FMOD.RESULT.OK ? name : "?";
        }

        static string Params(FMOD.DSP d)
        {
            var sb = new StringBuilder();
            if (d.getNumParameters(out int n) != FMOD.RESULT.OK) return "no parameters";
            sb.Append(n).Append(" parameters:");
            for (int i = 0; i < n; i++)
            {
                if (d.getParameterInfo(i, out FMOD.DSP_PARAMETER_DESC p) != FMOD.RESULT.OK) { sb.Append($" [{i} ?]"); continue; }
                string v;
                switch (p.type)
                {
                    case FMOD.DSP_PARAMETER_TYPE.FLOAT: d.getParameterFloat(i, out float f); v = f.ToString("0.###"); break;
                    case FMOD.DSP_PARAMETER_TYPE.INT: d.getParameterInt(i, out int k); v = k.ToString(); break;
                    case FMOD.DSP_PARAMETER_TYPE.BOOL: d.getParameterBool(i, out bool bo); v = bo.ToString(); break;
                    default: v = "data"; break;
                }
                sb.Append($" [{i} {Name(p.name)}={v}]");
            }
            return sb.ToString();
        }

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (!RuntimeManager.IsInitialized || !RuntimeManager.HaveAllBanksLoaded || Singleton_Audio_Missing())
            {
                if (Time.realtimeSinceStartup - t0 > 300f) { Log("FMOD not ready after 300 s"); yield break; }
                yield return null;
            }
            yield return new WaitForSecondsRealtime(5f);
            int max = int.TryParse(Arg("-porttest-atmoky-max"), out int m) ? m : 300;

            // 1. plugins
            var core = RuntimeManager.CoreSystem;
            if (core.getNumPlugins(FMOD.PLUGINTYPE.DSP, out int np) == FMOD.RESULT.OK)
            {
                var names = new List<string>();
                for (int i = 0; i < np; i++)
                    if (core.getPluginHandle(FMOD.PLUGINTYPE.DSP, i, out uint h) == FMOD.RESULT.OK &&
                        core.getPluginInfo(h, out _, out string pn, 64, out uint pv) == FMOD.RESULT.OK &&
                        (pn.IndexOf("atmoky", StringComparison.OrdinalIgnoreCase) >= 0 || pn.IndexOf("resonance", StringComparison.OrdinalIgnoreCase) >= 0))
                        names.Add($"{pn} (version 0x{pv:X})");
                Log($"1 DSP plugins: {np} in total; atmoky / resonance: {(names.Count > 0 ? string.Join(", ", names) : "none")}");
            }
            else Log("1 getNumPlugins failed");
            // the mix format atmoky renders into: its Spatializer / Renderer output binaural only on a 2-channel mix
            // (binauralIf2ch); the Quest mixes in stereo, PC follows the Windows default device unless FMOD settings say
            core.getSoftwareFormat(out int rate, out FMOD.SPEAKERMODE mode, out int raw);
            string driver = "?";
            if (core.getDriver(out int drv) == FMOD.RESULT.OK && core.getDriverInfo(drv, out string dn, 256, out _, out int dr, out FMOD.SPEAKERMODE dm, out int dc) == FMOD.RESULT.OK)
                driver = $"'{dn}' {dr} Hz {dm} ({dc} ch)";
            Log($"1 mix format {rate} Hz {mode}; output driver {driver}");

            // 2. master channel group
            var master = new List<FMOD.DSP>();
            if (core.getMasterChannelGroup(out FMOD.ChannelGroup mcg) == FMOD.RESULT.OK) Chain(mcg, master, 7);
            var mn = new List<string>();
            foreach (var d in master) mn.Add(DspName(d, out _));
            Log("2 master channel group DSPs: " + string.Join(", ", mn));

            // 3. 3D events
            var events = new List<FMOD.Studio.EventDescription>();
            if (RuntimeManager.StudioSystem.getBankList(out FMOD.Studio.Bank[] banks) == FMOD.RESULT.OK)
                foreach (var bank in banks)
                    if (bank.getEventList(out FMOD.Studio.EventDescription[] evs) == FMOD.RESULT.OK)
                        foreach (var ev in evs)
                            if (ev.is3D(out bool is3d) == FMOD.RESULT.OK && is3d) events.Add(ev);
            Log($"3 {events.Count} 3D events in {banks?.Length ?? 0} banks; sampling {Math.Min(max, events.Count)}");
            var counts = new Dictionary<string, int>();
            int detailed = 0, sampled = 0, noGroup = 0;
            for (int e = 0; e < events.Count && sampled < max; e += Math.Max(1, events.Count / Math.Max(1, max)))
            {
                var ev = events[e];
                ev.getPath(out string path);
                if (ev.createInstance(out FMOD.Studio.EventInstance inst) != FMOD.RESULT.OK) continue;
                inst.setVolume(0f);
                inst.start();
                yield return null; yield return null; yield return null;
                sampled++;
                var dsps = new List<FMOD.DSP>();
                if (inst.getChannelGroup(out FMOD.ChannelGroup cg) == FMOD.RESULT.OK) Chain(cg, dsps, 0); else noGroup++;
                var found = new List<string>();
                FMOD.DSP firstAtmoky = default;
                foreach (var d in dsps)
                {
                    string n = DspName(d, out uint v);
                    if (n.StartsWith("atmoky") || n == "FMOD Pan" || n.StartsWith("FMOD Object") || n.Contains("Resonance"))
                    {
                        found.Add($"{n} v0x{v:X}");
                        if (n.StartsWith("atmoky") && !firstAtmoky.hasHandle()) firstAtmoky = d;
                    }
                }
                string key = found.Count == 0 ? "(no spatializer DSP)" : string.Join(" + ", new SortedSet<string>(found.ConvertAll(s => s.Split(' ')[0] + " " + s.Split(' ')[1])));
                counts[key] = counts.TryGetValue(key, out int c) ? c + 1 : 1;
                if (firstAtmoky.hasHandle() && detailed < 5)
                {
                    detailed++;
                    Log($"4 {path}: {string.Join(", ", found)}; first atmoky DSP {Params(firstAtmoky)}");
                }
                inst.stop(FMOD.Studio.STOP_MODE.IMMEDIATE);
                inst.release();
            }
            foreach (var kv in counts) Log($"3 {kv.Value} of {sampled} sampled 3D events: {kv.Key}");
            if (noGroup > 0) Log($"3 {noGroup} instances had no channel group after 3 frames (not started or virtual)");
            Log("done");
        }

        static bool Singleton_Audio_Missing() => Footlong.Singleton<global::Audio>.I == null;
    }
}
