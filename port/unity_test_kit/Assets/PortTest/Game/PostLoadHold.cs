using System;
using Footlong;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // wp-hitch round 4: the frame ~1 s after every scene activation (release 145-245 ms, 41 MB in ~486,000
    // allocations, the same count in the Hub and the range) is WorkOrderManager.delayedLoad: WaitForSeconds(1f), then
    // ReloadWorkorders(), which for EVERY WorkOrderDefinition runs Load() -> Save() -> SaveData.SaveImmediate() (scope.Save(
    // immediate: true): JSON + gzip + file write of the whole WorkOrderSaveData) and UpdateWorkorderUIImmediate().
    // That is the game's own code (machine code: Load 0x4EC962C -> Save 0x4ECB6EC -> SaveImmediate 0x4C2AEE4 with
    // immediate = 1), so the Quest build runs the same work at the same moment.
    //
    // The Quest sequence, relative to activation (FLSceneManager.SceneTransitionAsync after allowSceneActivation and one
    // frame): FreezePlayer(0.5); FadeInAfterDelay = black, WaitForSecondsAsync(0.6), FadeToColor(clear, 0.5) -> picture
    // fully back at ~1.1 s; FinishLoadingScreen destroys the loading overlay at 0.5 s. WorkOrderManager.delayedLoad
    // (started by its Start or by its sceneLoaded handler) runs at ~1.0 s: in the middle of the fade-in on Quest too.
    // The PC port shows the same freeze, but in the eye buffer (Quest's compositor keeps reprojecting a dim frame).
    //
    // Port-side choice (changes the timing, not the game logic): after each Single scene activation, if the scene has a
    // WorkOrderManager and no other owner of the fade (Facility level generation, the shader warm-up), keep the view
    // black (FLSceneManager.CancelFadeIn, the game's own call) until the work-order reload has happened - scaled time
    // 1.0 s after activation (delayedLoad's WaitForSeconds) plus 2 frames, capped at 3 s real time - then fade in over
    // the game's 0.5 s. The picture comes back at ~1.6 s instead of ~1.1 s and the freeze is behind black.
    // OFF by default (the game's timing). -porttest-wo-hold on: the hold, for experiments only.
    // Also (BeforeSceneLoad): Log and Warning messages without stack traces, as the Quest player is configured
    // (globalgamemanagers PlayerSettings.m_StackTraceTypes = [1,1,0,0,1,1]: Error / Assert / Exception ScriptOnly,
    // Warning / Log None; unity/PortRun has ScriptOnly for all, which costs a managed stack walk per Debug.Log in a
    // development player). -porttest-keep-stacktraces: leave them.
    public sealed class PostLoadHold : MonoBehaviour
    {
        static bool Has(string a) => Array.IndexOf(Environment.GetCommandLineArgs(), a) >= 0;
        static string Arg(string n) { var a = Environment.GetCommandLineArgs(); int i = Array.IndexOf(a, n); return i >= 0 && i + 1 < a.Length ? a[i + 1] : null; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void QuestStackTraces()
        {
            if (Has("-porttest-keep-stacktraces")) return;
            Application.SetStackTraceLogType(LogType.Log, StackTraceLogType.None);
            Application.SetStackTraceLogType(LogType.Warning, StackTraceLogType.None);
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            Debug.Log($"[PortTest] post-load hold: {(Arg("-porttest-wo-hold") == "on" ? "on" : "off (the game's own timing; user decision 2026-12-08)")}; Log / Warning stack traces {Application.GetStackTraceLogType(LogType.Log)} / {Application.GetStackTraceLogType(LogType.Warning)}");
            if (Arg("-porttest-wo-hold") != "on") return;   // OFF by default: the extra black is not in the original game
            var go = new GameObject("PortTest.PostLoadHold");
            DontDestroyOnLoad(go);
            go.AddComponent<PostLoadHold>();
        }

        enum State { Idle, Check, Hold }
        State state;
        static PostLoadHold instance;
        /// <summary>True while the view is held black after a load (HitchProbe counts these frames as loading-screen frames).</summary>
        public static bool Holding => instance != null && instance.state != State.Idle;
        void Awake() => instance = this;
        float scaled0, real0, thresholdFrameReal; int framesSince, framesAfter;
        string sceneName;

        void OnEnable() => SceneManager.sceneLoaded += OnLoaded;
        void OnDisable() => SceneManager.sceneLoaded -= OnLoaded;

        void OnLoaded(Scene s, LoadSceneMode m)
        {
            if (m != LoadSceneMode.Single) return;
            state = State.Check; scaled0 = Time.time; real0 = Time.realtimeSinceStartup; framesSince = 0; framesAfter = 0; sceneName = s.name;
        }

        void LateUpdate()
        {
            if (state == State.Idle) return;
            framesSince++;
            if (state == State.Check)
            {
                // the transition starts FadeInAfterDelay the frame after activation; decide then
                if (framesSince < 1) return;
                if (Singleton<WorkOrderManager>.I == null || Singleton<Facility>.I != null || ShaderWarmup.Active) { state = State.Idle; return; }
                state = State.Hold;
            }
            if (ShaderWarmup.Active || Singleton<Facility>.I != null) { state = State.Idle; return; }   // someone else owns the fade now
            try { FLSceneManager.CancelFadeIn(); ViewFade.FadeToColor(new Color(0f, 0f, 0f), 0f); } catch (Exception) { }
            bool due = Time.time - scaled0 >= 1f;
            if (due) framesAfter++;
            if ((due && framesAfter > 2) || Time.realtimeSinceStartup - real0 > 3f)
            {
                state = State.Idle;
                ViewFade.FadeToColor(default, 0.5f);
                Debug.Log($"[PortTest] post-load hold: scene '{sceneName}': fade-in started {Time.realtimeSinceStartup - real0:0.00} s after activation (game: 0.6 s), work orders initialized {Singleton<WorkOrderManager>.I?.IsInitialized}");
            }
        }
    }
}
