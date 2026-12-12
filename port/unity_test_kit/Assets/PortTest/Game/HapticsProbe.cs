using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using Footlong;
using Footlong.Content;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // -porttest-haptics: the game's haptics on PC (_analysis/work/haptics/REPORT.md, patches 190-193).
    //   1. Content oracle, at every scene load: every Oculus.Haptics.HapticClip in memory must carry the clip JSON the
    //      game ships, byte for byte (length + FNV-1a 32 of its UTF-8 bytes, table below), the Haptic singleton's
    //      clipDictionary must hold the 7 UI clips, and every HapticProfile asset in memory must point at the clips the
    //      content says. ORACLE: the table was extracted offline from the APK / footlong.base.hdog by
    //      _analysis/work/haptics/tools/scan_haptic_assets.py, reading the serialized bytes directly (UnityPy, no game
    //      code) - independent of Oculus.Haptics' deserialization and of Footlong.Haptic, the code under test.
    //      Lines: "[PortTest] haptics: clips ok N/24" / "... MISMATCH <name> ...", "dictionary ok", "profile ok/MISMATCH".
    //   2. Request log: every PlayHaptic / StopHaptics the game makes (Haptic.PortTrace, patch 192), with its
    //      parameters. Lines: "[PortTest] haptics: request ...". Not logged: XRI's SimpleHapticFeedback impulses (the
    //      UI interactors on the player rig), which do not go through Footlong.Haptic.
    //      For a headset session: the expected requests per action are in REPORT.md ("Every place the game asks").
    //   Oculus.Haptics is reached by reflection, so the kit's asmdef needs no new reference.
    //   3. -porttest-haptics-play: 5 s after the first scene, every UI clip by name on both controllers, then every
    //      weapon clip through PlayHaptic(FootlongHapticClip, Both), 1.5 s apart, each logged first - to feel them.
    public sealed class HapticsProbe : MonoBehaviour
    {
        struct Expect
        {
            public int length; public uint fnv;
            public Expect(int l, uint f) { length = l; fnv = f; }
        }

        static readonly Dictionary<string, Expect> Clips = new Dictionary<string, Expect>
        {
            { "G2Temp_BreachClose", new Expect(2709, 0x66FBE315u) },
            { "G2Temp_BreachOpen", new Expect(2871, 0xC3148524u) },
            { "G2Temp_ChamberRound", new Expect(2374, 0x697E6064u) },
            { "G2Temp_CockHammer", new Expect(2847, 0xFA7DCA71u) },
            { "G2Temp_ExtractRound", new Expect(2354, 0xC441442Cu) },
            { "G2Temp_HammerHit", new Expect(2288, 0x518B4CD0u) },
            { "G2Temp_Switch", new Expect(2668, 0x2DA341DEu) },
            { "G2Temp_TriggerReset", new Expect(2244, 0xE7DE2798u) },
            { "ui_Back", new Expect(3325, 0x394C71C1u) },
            { "ui_Fail", new Expect(2188, 0xB71F0C72u) },
            { "ui_Panel_Close", new Expect(2121, 0xE09D73E2u) },
            { "ui_Panel_Open", new Expect(2612, 0xB45280F0u) },
            { "ui_Select", new Expect(3221, 0xF21ABB13u) },
            { "ui_Spawn", new Expect(3344, 0xE343E08Eu) },
            { "ui_ValueChange", new Expect(1569, 0x38B489A7u) },
            { "wpn_Foley_Grab", new Expect(3117, 0xF45F0DE5u) },
            { "wpn_Foley_HandReposition_01", new Expect(2838, 0x0198100Bu) },
            { "wpn_Foley_Release", new Expect(3221, 0x045F77D7u) },
            { "wpn_Foley_Scoop", new Expect(3292, 0x2594A3C9u) },
            { "wpn_Pistol_ContenderG2_BounceClose", new Expect(6044, 0xAB6A31BDu) },
            { "wpn_Pistol_ContenderG2_BounceOpen", new Expect(3648, 0x9D6AEA05u) },
            { "wpn_Pistol_ContenderG2_LatchClose", new Expect(3304, 0x61ACC647u) },
            { "wpn_Pistol_ContenderG2_LatchOpen", new Expect(3311, 0xD0D2AD31u) },
            { "wpn_Shot_Rifle308_N_1", new Expect(3921, 0x8A42349Eu) },
        };

        static readonly string[] UiClips = { "ui_Back", "ui_Fail", "ui_Panel_Close", "ui_Panel_Open", "ui_Select", "ui_Spawn", "ui_ValueChange" };

        // profile asset name -> field -> HapticClip name (null field = no clip in the content)
        static readonly Dictionary<string, string> Profiles = new Dictionary<string, string>
        {
            { "G2 Contender Breach", "Open=G2Temp_BreachOpen Close=G2Temp_BreachClose LatchOpen=wpn_Pistol_ContenderG2_LatchOpen LatchClose=wpn_Pistol_ContenderG2_LatchClose BounceOpen=wpn_Pistol_ContenderG2_BounceOpen BounceClose=wpn_Pistol_ContenderG2_BounceClose" },
            { "Trapdoor 1884 Breach", "Open=G2Temp_BreachOpen Close=G2Temp_BreachClose LatchOpen=wpn_Pistol_ContenderG2_LatchOpen LatchClose=wpn_Pistol_ContenderG2_LatchClose BounceOpen=wpn_Pistol_ContenderG2_BounceOpen BounceClose=wpn_Pistol_ContenderG2_BounceClose" },
            { "G2 Contender Chamber", "InsertRound=G2Temp_ChamberRound ExtractRound=G2Temp_ExtractRound" },
            { "G2 Contender Grip", "Grab=wpn_Foley_Grab Release=wpn_Foley_Release Reposition=wpn_Foley_HandReposition_01" },
            { "G2 Contender Hammer", "Cock=G2Temp_CockHammer Drop=G2Temp_HammerHit ToHalfCock=null ToSafe=null" },
            { "M24 Handle", "Grab=wpn_Foley_Grab Release=wpn_Foley_HandReposition_01 Forward=G2Temp_BreachOpen Rear=G2Temp_BreachClose Up=G2Temp_CockHammer Down=G2Temp_Switch" },
            { "G2 Contender Shot", "Shots=wpn_Shot_Rifle308_N_1 ShotsSuppressed=wpn_Shot_Rifle308_N_1 ShotsSubsonic=wpn_Shot_Rifle308_N_1" },
            { "G2 Contender Switch", "Forward=null Back=null" },
            { "G2 Contender Trigger", "Reset=G2Temp_TriggerReset ResetDisconnector=G2Temp_TriggerReset" },
            { "G2 Contender Object", "Scoop=wpn_Foley_Scoop Holster=null Unholster=null Rattle=null" },
        };

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-haptics") < 0) return;
            var go = new GameObject("PortTest.HapticsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<HapticsProbe>();
        }

        void OnEnable()
        {
            Haptic.PortTrace = line => Debug.Log("[PortTest] haptics: request " + line + " (frame " + Time.frameCount + ")");
            SceneManager.sceneLoaded += OnSceneLoaded;
        }

        void OnDisable()
        {
            Haptic.PortTrace = null;
            SceneManager.sceneLoaded -= OnSceneLoaded;
        }

        static readonly Type ClipType = Type.GetType("Oculus.Haptics.HapticClip, Oculus.Haptics");
        static readonly Type HapticsType = Type.GetType("Oculus.Haptics.Haptics, Oculus.Haptics");
        static readonly Type ControllerType = Type.GetType("Oculus.Haptics.Controller, Oculus.Haptics");

        static UnityEngine.Object HapticClipOf(FootlongHapticClip fc) => typeof(FootlongHapticClip).GetField("hapticClip").GetValue(fc) as UnityEngine.Object;

        static string Json(UnityEngine.Object clip) => ClipType?.GetField("json")?.GetValue(clip) as string;

        void OnSceneLoaded(Scene scene, LoadSceneMode mode) => StartCoroutine(CheckLater(scene.name));

        IEnumerator Start()
        {
            yield return CheckLater("(first)");
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-haptics-play") >= 0)
            {
                yield return new WaitForSecondsRealtime(5f);
                yield return PlayAll();
            }
        }

        IEnumerator CheckLater(string scene)
        {
            yield return new WaitForSecondsRealtime(2f);
            try { Check(scene); }
            catch (Exception e) { Debug.Log("[PortTest] haptics: check threw " + e.GetType().Name + ": " + e.Message); }
        }

        static uint Fnv(string s)
        {
            uint h = 0x811C9DC5u;
            foreach (byte b in Encoding.UTF8.GetBytes(s)) { h ^= b; h *= 0x01000193u; }
            return h;
        }

        static void Check(string scene)
        {
            // 1. the clip assets
            if (ClipType == null) { Debug.Log("[PortTest] haptics: no Oculus.Haptics.HapticClip type"); return; }
            var clips = Resources.FindObjectsOfTypeAll(ClipType);
            int ok = 0;
            var seen = new HashSet<string>();
            foreach (var c in clips)
            {
                if (c == null) continue;
                seen.Add(c.name);
                if (!Clips.TryGetValue(c.name, out var e)) { Debug.Log($"[PortTest] haptics: clip not in the content table: {c.name}"); continue; }
                string json = Json(c);
                int len = json != null ? json.Length : -1;
                uint h = json != null ? Fnv(json) : 0u;
                if (len == e.length && h == e.fnv) ok++;
                else Debug.Log($"[PortTest] haptics: clip MISMATCH {c.name}: length {len} (expected {e.length}), fnv {h:X8} (expected {e.fnv:X8})");
            }
            Debug.Log($"[PortTest] haptics: scene {scene}: clips ok {ok}/{seen.Count} in memory ({Clips.Count} in the content)");

            // 2. the Haptic singleton
            var hap = UnityEngine.Object.FindObjectOfType<Haptic>();
            if (hap == null) Debug.Log("[PortTest] haptics: no Haptic in the scene");
            else
            {
                var d = typeof(Haptic).GetField("clipDictionary").GetValue(hap) as IDictionary;   // Dictionary<string, HapticClip>
                var missing = new List<string>();
                foreach (var n in UiClips) if (d == null || !d.Contains(n) || (d[n] as UnityEngine.Object) == null) missing.Add(n);
                var player = typeof(Haptic).GetField("player", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)?.GetValue(hap);
                var supported = typeof(Haptic).GetField("supported", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)?.GetValue(hap);
                Debug.Log($"[PortTest] haptics: dictionary {(missing.Count == 0 ? "ok" : "MISSING " + string.Join(",", missing))} ({(d != null ? d.Count : -1)} entries), supported {supported}, clip player {(player != null ? "yes" : "no")}, Meta runtime {(player != null ? (true.Equals(HapticsType?.GetProperty("IsPCMHaptics")?.GetValue(null)) ? "OVRPlugin backend" : "callback backend") : "not in use")}");
            }

            // 3. the profiles in memory
            foreach (var p in Resources.FindObjectsOfTypeAll<ReferencableAsset>())
            {
                // only haptic profiles: "G2 Contender Object" is also the name of an AudioProfileObject (same bundle,
                // footlong.base CAB-4666e297...), which has no FootlongHapticClip fields - the old "MISMATCH" line (vrinput)
                if (p == null || !p.GetType().Name.StartsWith("HapticProfile") || !Profiles.TryGetValue(p.name, out var want)) continue;
                var sb = new StringBuilder();
                foreach (var f in p.GetType().GetFields())
                {
                    if (f.FieldType != typeof(FootlongHapticClip)) continue;
                    var fc = f.GetValue(p) as FootlongHapticClip;
                        var hc = fc == null ? null : HapticClipOf(fc);
                    string clip = fc == null ? "null" : (hc != null ? hc.name : "missing");
                    if (sb.Length > 0) sb.Append(' ');
                    sb.Append(f.Name).Append('=').Append(clip);
                }
                string got = sb.ToString();
                Debug.Log($"[PortTest] haptics: profile {(got == want ? "ok" : "MISMATCH")} {p.name}: {got}" + (got == want ? "" : " (expected " + want + ")"));
            }
        }

        static IEnumerator PlayAll()
        {
            var hap = Singleton<Haptic>.I;
            if (hap == null) { Debug.Log("[PortTest] haptics: play - no Haptic"); yield break; }
            foreach (var n in UiClips)
            {
                Debug.Log("[PortTest] haptics: play UI clip " + n + " on both controllers");
                try { typeof(Haptic).GetMethod("PlayHaptic", new[] { typeof(string), ControllerType }).Invoke(hap, new object[] { n, Enum.ToObject(ControllerType, 2) }); }   // Controller.Both
                catch (Exception e) { e = (e as System.Reflection.TargetInvocationException)?.InnerException ?? e; Debug.Log("[PortTest] haptics: play threw " + e.GetType().Name + ": " + e.Message); }
                yield return new WaitForSecondsRealtime(1.5f);
            }
            var done = new HashSet<string>();
            foreach (var fc in Resources.FindObjectsOfTypeAll<FootlongHapticClip>())
            {
                if (fc == null || !done.Add(fc.name)) continue;
                Debug.Log("[PortTest] haptics: play weapon clip " + fc.name + " on both controllers");
                try { typeof(Haptic).GetMethod("PlayHaptic", new[] { typeof(FootlongHapticClip), typeof(Player.Handedness) }).Invoke(hap, new object[] { fc, Player.Handedness.Both }); }
                catch (Exception e) { e = (e as System.Reflection.TargetInvocationException)?.InnerException ?? e; Debug.Log("[PortTest] haptics: play threw " + e.GetType().Name + ": " + e.Message); }
                yield return new WaitForSecondsRealtime(1.5f);
            }
            Debug.Log("[PortTest] haptics: play done");
        }
    }
}
