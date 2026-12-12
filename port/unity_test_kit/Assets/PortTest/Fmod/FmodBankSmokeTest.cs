using System;
using System.Collections;
using System.IO;
using System.Text;
using UnityEngine;

namespace PortTest
{
    // FMOD Studio smoke test: load all 45 shipped banks (unchanged, still encrypted) from the test container with
    // the Windows FMOD Studio runtime, enumerate events, play a few. Only compiled with scripting define PORTTEST_FMOD
    // (needs the FMOD for Unity package, 2.03.x). Runs when the player is started with -porttest-fmod.
    // The bank encryption key is NOT stored in this kit: tools/run_smoke.py reads it from the game's own data and
    // passes it in the PORTTEST_FMOD_KEY environment variable.
    public class FmodBankSmokeTest : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-fmod") < 0) return;
            var go = new GameObject("PortTest FMOD"); DontDestroyOnLoad(go); go.AddComponent<FmodBankSmokeTest>();
        }

        readonly StringBuilder sb = new StringBuilder();
        void Line(string s) { sb.AppendLine(s); Debug.Log("[PortTest/FMOD] " + s); }

        IEnumerator Start()
        {
            ContentSmokeTest.Busy++;
            try { yield return Run(); }
            finally { ContentSmokeTest.Busy--; }
        }

        IEnumerator Run()
        {
            string dir = null; var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == "-porttest-content") dir = a[i + 1];
            dir = dir ?? Environment.GetEnvironmentVariable("PORTTEST_CONTENT") ?? Path.Combine(Path.GetDirectoryName(Application.dataPath), "PortTestContent");
            var index = JsonUtility.FromJson<PortTestIndex>(File.ReadAllText(Path.Combine(dir, "porttest_index.json"), Encoding.UTF8));
            var key = Environment.GetEnvironmentVariable("PORTTEST_FMOD_KEY");
            Line($"FMOD runtime version {FMOD.VERSION.number:X} (shipped game: 20312), key {(string.IsNullOrEmpty(key) ? "NOT SET (banks will fail to load)" : "set")}");

            Check(FMOD.Studio.System.create(out var studio), "Studio.System.create");
            var adv = new FMOD.Studio.ADVANCEDSETTINGS();
            Check(studio.setAdvancedSettings(adv, key ?? ""), "setAdvancedSettings(encryptionKey)");
            // the banks' spatializer: atmoky trueSpatial (the game ships it as com.atmoky.truespatial-fmod). Windows build
            // from atmoky's download, placed in Assets/Plugins/atmoky/x86_64 -> <exe>_Data/Plugins/x86_64 in a player
            var atmoky = Path.Combine(Application.dataPath, "Plugins", "x86_64", "atmokyTrueSpatial.dll");
            if (File.Exists(atmoky) && studio.getCoreSystem(out var core) == FMOD.RESULT.OK)
                Check(core.loadPlugin(atmoky, out uint _), "loadPlugin atmokyTrueSpatial.dll");
            else Line("atmoky plugin not found at " + atmoky + " (14 banks need it)");
            Check(studio.initialize(512, FMOD.Studio.INITFLAGS.NORMAL, FMOD.INITFLAGS.NORMAL, IntPtr.Zero), "initialize");

            int loaded = 0, events = 0;
            using (var fs = File.OpenRead(Path.Combine(dir, index.container)))
            {
                // strings bank first so event paths resolve
                Array.Sort(index.banks, (x, y) => (y.name.Contains(".strings") ? 1 : 0) - (x.name.Contains(".strings") ? 1 : 0));
                foreach (var b in index.banks)
                {
                    var buf = new byte[b.size]; fs.Seek(b.offset, SeekOrigin.Begin);
                    int got = 0; while (got < buf.Length) { int n = fs.Read(buf, got, buf.Length - got); if (n <= 0) break; got += n; }
                    var r = studio.loadBankMemory(buf, FMOD.Studio.LOAD_BANK_FLAGS.NORMAL, out var bank);
                    if (r != FMOD.RESULT.OK) { Line($"  bank {b.name}: {r}"); continue; }
                    loaded++;
                    bank.getEventCount(out var n2); events += n2;
                }
            }
            Line($"banks loaded {loaded}/{index.banks.Length}, events {events}");

            // play the first event of up to 8 banks for 1 s each
            studio.getBankList(out var banks); int played = 0;
            foreach (var bank in banks)
            {
                if (played >= 8) break;
                if (bank.getEventList(out var list) != FMOD.RESULT.OK || list.Length == 0) continue;
                list[0].getPath(out var path);
                if (list[0].createInstance(out var inst) != FMOD.RESULT.OK) continue;
                var startResult = inst.start(); float t = 0; FMOD.Studio.PLAYBACK_STATE st = FMOD.Studio.PLAYBACK_STATE.STOPPED;
                bool everPlaying = false; float playedFor = 0;
                while (t < 1f)
                {
                    studio.update(); inst.getPlaybackState(out st);
                    if (st == FMOD.Studio.PLAYBACK_STATE.PLAYING) { everPlaying = true; playedFor = t; }
                    t += Time.unscaledDeltaTime; yield return null;
                }
                list[0].getLength(out int lengthMs);
                Line($"  played {path}: start {startResult}, reached PLAYING {(everPlaying ? "yes" : "NO")} (for {playedFor:F2} s; event length {lengthMs} ms), state after 1 s {st}");
                inst.stop(FMOD.Studio.STOP_MODE.IMMEDIATE); inst.release(); studio.update(); played++;
            }
            File.WriteAllText(Path.Combine(dir, $"porttest_fmod_{DateTime.Now:yyyyMMdd_HHmmss}.txt"), sb.ToString());
            studio.release();
        }

        void Check(FMOD.RESULT r, string what) { Line($"{what}: {r}"); }
    }
}
