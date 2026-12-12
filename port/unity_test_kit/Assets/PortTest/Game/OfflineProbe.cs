using System;
using System.Collections;
using System.Reflection;
using Footlong;
using Footlong.Challenge.ChallengeSelection;
using UnityEngine;

namespace PortTest
{
    // -porttest-offline: the PC build behaves as a Quest with no network on every online path (port/REPAIRS.md #077,
    // #260, #261). Run it in the Hub (the boot scene's OnlineServices and the Hub's Facility panel are used).
    //  1. Auth state: OnlineServices.State == Offline (4), IsLoggedIn false, UserId == Guid.Empty. On an offline Quest
    //     BeginAuth ends in state 4 ("Authentication not attempted. Are we offline?": MetaPlatform.TryBeginAuthenticate
    //     returns false without a user proof). State must not be AuthenticationFailed (3): FirearmBase.Fire (0x4E45898,
    //     cmp w8, #3) then multiplies recoil by Random.Range(2, 10).
    //  2. Leaderboard submit (#260): SendDynamicLeaderboardScore / SendLeaderboardScore return without an exception and
    //     do not call onComplete (on Quest only the success lambda calls it, 0x4D427B0).
    //  3. Cloud script: RunCloudScript("dailyrun/GetDailyRunInfo", "{}") completes at once with success false and error
    //     "Not authenticated" (the literal at 0xA3ECB28, stored on the branch 0x4D44C90 when _state != 2).
    //  4. Daily run data: DailyRun.GetDailyRunInfo() -> null (result.success false, 0x5070700);
    //     DailyRun.GetDailyRunResults(d, 10) -> null ("[DailyRun] OnlineServices not yet authenticated!").
    //  5. Leaderboard read: OnlineServices.GetLeaderboardScores faults with InvalidOperationException
    //     (ThrowIfNotAuthenticated, 0x4D2E2B4).
    //  6. Challenge score panel (#261): a ChallengeScorePanel built by the probe (3 global + 3 friends entries, all
    //     active; a debug text, inactive; _showDebugText true) gets SetChallenge(challenge, -1). Expected from
    //     <UpdateScores>d__15.MoveNext (0x4FFB1C4): no exception escapes; debug text active with "Error updating scores:
    //     Not logged into OnlineServices!"; every entry inactive; the CanvasGroup fades in to alpha 1 (FadeInPanel, 0.5 s).
    //  7. Daily run screen: the Hub's FacilityPanel.GoToDailyRunScreen(); after 1 s the screen shows its error screen
    //     (main and loading screens hidden, LoadDay 0x4C6BAC4 with a null DailyRunInfo), ReadyToGrind() false,
    //     GetConfig() null, so the panel's lever stays retracted and no daily run can start. Back to mode selection after.
    // Oracle: every expected value is a constant or branch read from the machine code (addresses above), checked against
    // scene state (GameObject.activeSelf, CanvasGroup.alpha, TMP text) and return values; nothing is computed by the code
    // under test. Before #260 step 2 throws NullReferenceException; before #261 step 6 throws NullReferenceException.
    // Logs "[PortTest] offline: PASS|FAIL <check> | <detail>" per check and "[PortTest] offline: N passed, M failed".
    public sealed class OfflineProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-offline") < 0) return;
            var go = new GameObject("PortTest.OfflineProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<OfflineProbe>();
        }

        int passed, failed;

        void Check(string what, bool ok, object detail = null)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] offline: {(ok ? "PASS" : "FAIL")} {what}" + (detail != null ? " | " + detail : ""));
        }

        static void Log(string s) => Debug.Log("[PortTest] offline: " + s);

        static object Get(object o, string name)
        {
            var t = o.GetType();
            for (; t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any); if (f != null) return f.GetValue(o);
                var p = t.GetProperty(name, Any); if (p != null) return p.GetValue(o);
            }
            return null;
        }

        static void Set(object o, string name, object value) => o.GetType().GetField(name, Any).SetValue(o, value);

        static string TextOf(Component tmp) => tmp == null ? null : (string)tmp.GetType().GetProperty("text").GetValue(tmp);

        IEnumerator Start()
        {
            // wait for the boot scene's OnlineServices and the Hub (Facility panel + player), as FacilityAutopilot does
            float t0 = Time.realtimeSinceStartup;
            FacilityPanel panel = null;
            while (FindFirstObjectByType<OnlineServices>(FindObjectsInactive.Include) == null || !Platform.IsInitialized
                   || (panel = FindFirstObjectByType<FacilityPanel>(FindObjectsInactive.Include)) == null
                   || (Singleton<Player>.I == null && FindFirstObjectByType<Player>() == null))
            {
                if (Time.realtimeSinceStartup - t0 > 240f) break;
                yield return null;
            }
            for (int i = 0; i < 120; i++) yield return null;

            // 1. auth state
            Check("State == Offline", OnlineServices.State == OnlineServices.AuthState.Offline, OnlineServices.State);
            Check("State != AuthenticationFailed (no FirearmBase recoil penalty)", OnlineServices.State != OnlineServices.AuthState.AuthenticationFailed);
            Check("IsLoggedIn false", !OnlineServices.IsLoggedIn);
            Check("UserId empty", OnlineServices.UserId == Guid.Empty, OnlineServices.UserId);

            // 2. leaderboard submit
            bool completed = false;
            Exception ex = null;
            try { OnlineServices.SendDynamicLeaderboardScore(new BraincloudLeaderboardConfig(), "challenge_porttest_offline", 1, () => completed = true); }
            catch (Exception e) { ex = e; }
            Check("SendDynamicLeaderboardScore returns", ex == null, ex?.GetType().Name);
            ex = null;
            try { OnlineServices.SendLeaderboardScore("porttest_offline", 1, () => completed = true); }
            catch (Exception e) { ex = e; }
            Check("SendLeaderboardScore returns", ex == null, ex?.GetType().Name);
            yield return new WaitForSecondsRealtime(1f);
            Check("onComplete not called", !completed);

            // 3. cloud script
            ex = null;
            try
            {
                var aw = OnlineServices.RunCloudScript("dailyrun/GetDailyRunInfo", "{}").GetAwaiter();
                Check("RunCloudScript completes at once", aw.IsCompleted);
                if (aw.IsCompleted)
                {
                    var r = aw.GetResult();
                    Check("RunCloudScript success false", !r.success);
                    Check("RunCloudScript error 'Not authenticated'", r.error == "Not authenticated", r.error);
                }
            }
            catch (Exception e) { Check("RunCloudScript", false, e.GetType().Name + ": " + e.Message); }

            // 4. daily run data
            try
            {
                var info = DailyRun.GetDailyRunInfo().GetAwaiter();
                Check("DailyRun.GetDailyRunInfo completes", info.IsCompleted);
                if (info.IsCompleted) Check("DailyRun.GetDailyRunInfo null", info.GetResult() == null);
                var res = DailyRun.GetDailyRunResults(DailyRun.DateTimeToDayIndex(DateTime.UtcNow), 10).GetAwaiter();
                Check("DailyRun.GetDailyRunResults completes", res.IsCompleted);
                if (res.IsCompleted) Check("DailyRun.GetDailyRunResults null", res.GetResult() == null);
            }
            catch (Exception e) { Check("DailyRun data", false, e.GetType().Name + ": " + e.Message); }

            // 5. leaderboard read (reflection: the signature has brainCloud's SortOrder)
            try
            {
                MethodInfo m = typeof(OnlineServices).GetMethod("GetLeaderboardScores", Any);
                var aw = ((Awaitable<LeaderboardScores>)m.Invoke(null, new object[] { "challenge_porttest_offline", Enum.ToObject(m.GetParameters()[1].ParameterType, 0), 10 })).GetAwaiter();
                Exception thrown = null;
                try { aw.GetResult(); } catch (Exception e) { thrown = e; }
                Check("GetLeaderboardScores faults with InvalidOperationException", thrown is InvalidOperationException, thrown?.GetType().Name ?? "no exception");
            }
            catch (Exception e) { Check("GetLeaderboardScores", false, (e.InnerException ?? e).GetType().Name); }

            // 6. challenge score panel
            yield return ScorePanel();

            // 7. daily run screen
            if (panel == null) Log("no FacilityPanel in this scene: daily run screen check skipped");
            else yield return DailyScreen(panel);

            Debug.Log($"[PortTest] offline: {passed} passed, {failed} failed");
        }

        IEnumerator ScorePanel()
        {
            Type tmpType = Type.GetType("TMPro.TextMeshProUGUI, Unity.TextMeshPro");
            var root = new GameObject("PortTest.OfflineScorePanel", typeof(RectTransform), typeof(CanvasGroup));
            ChallengeScorePanel sp = null;
            ChallengeLeaderboardEntry[] global = new ChallengeLeaderboardEntry[3], friends = new ChallengeLeaderboardEntry[3];
            Component debugText = null;
            ScriptableObject challenge = null;
            Exception ex = null;
            bool setupOk = false;
            try
            {
                sp = root.AddComponent<ChallengeScorePanel>();   // Awake: _rect, _canvasGroup, Hide()
                for (int i = 0; i < 3; i++)
                {
                    global[i] = new GameObject("global" + i, typeof(RectTransform)).AddComponent<ChallengeLeaderboardEntry>();
                    global[i].transform.SetParent(root.transform, false);
                    friends[i] = new GameObject("friend" + i, typeof(RectTransform)).AddComponent<ChallengeLeaderboardEntry>();
                    friends[i].transform.SetParent(root.transform, false);
                }
                var dt = new GameObject("debugText", typeof(RectTransform));
                dt.transform.SetParent(root.transform, false);
                debugText = dt.AddComponent(tmpType);
                dt.SetActive(false);
                Set(sp, "_globalLeaderboardEntries", global);
                Set(sp, "_friendsLeaderboardEntries", friends);
                Set(sp, "_debugText", debugText);
                Set(sp, "_showDebugText", true);
                challenge = ScriptableObject.CreateInstance<ChallengeDefinition>();
                setupOk = true;
            }
            catch (Exception e) { Check("score panel setup", false, e.GetType().Name + ": " + e.Message); }
            if (!setupOk) { Destroy(root); yield break; }

            try { sp.SetChallenge((ChallengeDefinition)challenge, -1); }
            catch (Exception e) { ex = e; }
            Check("ChallengeScorePanel.SetChallenge returns", ex == null, ex == null ? null : ex.GetType().Name + ": " + ex.Message);
            yield return new WaitForSecondsRealtime(1.5f);
            Check("debug text shown", debugText.gameObject.activeSelf);
            Check("debug text 'Error updating scores: Not logged into OnlineServices!'", TextOf(debugText) == "Error updating scores: Not logged into OnlineServices!", TextOf(debugText));
            int active = 0;
            foreach (var e in global) if (e.gameObject.activeSelf) active++;
            foreach (var e in friends) if (e.gameObject.activeSelf) active++;
            Check("all leaderboard entries hidden", active == 0, active + " active");
            float alpha = root.GetComponent<CanvasGroup>().alpha;
            Check("panel faded in (alpha 1)", Mathf.Approximately(alpha, 1f), alpha);
            Destroy(root);
            Destroy(challenge);
        }

        IEnumerator DailyScreen(FacilityPanel panel)
        {
            if (!panel.gameObject.activeInHierarchy)
            {
                for (var t = panel.transform; t != null; t = t.parent)
                    if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
                for (int i = 0; i < 30; i++) yield return null;
            }
            Exception ex = null;
            try { panel.GoToDailyRunScreen(); }
            catch (Exception e) { ex = e; }
            Check("FacilityPanel.GoToDailyRunScreen returns", ex == null, ex?.GetType().Name);
            yield return new WaitForSecondsRealtime(1f);
            var screen = Get(panel, "_dailyRunMenu") as FacilityDailyRunScreen;
            Check("daily run screen present", screen != null);
            if (screen == null) yield break;
            Check("daily: not loading", !(bool)Get(screen, "_loading"));
            Check("daily: no DailyRunInfo", Get(screen, "_dailyInfo") == null);
            Check("daily: error screen shown", ((GameObject)Get(screen, "_errorScreen")).activeSelf);
            Check("daily: main screen hidden", !((GameObject)Get(screen, "_mainScreen")).activeSelf);
            Check("daily: loading screen hidden", !((GameObject)Get(screen, "_loadingScreen")).activeSelf);
            Check("daily: ReadyToGrind false", !screen.ReadyToGrind());
            Check("daily: GetConfig null", screen.GetConfig() == null);
            object lever = Get(panel, "lever");
            object retracted = lever != null ? Get(lever, "retracted") : null;
            Check("daily: grinder lever retracted", retracted is bool b && b, retracted);
            try { panel.GoToModeSelectionScreen(); } catch (Exception e) { Log("GoToModeSelectionScreen threw " + e.GetType().Name); }
        }
    }
}
