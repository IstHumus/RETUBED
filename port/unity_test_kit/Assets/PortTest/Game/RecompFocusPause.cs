using System;
using System.Reflection;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // The game pauses while the headset's own menu has the input, as on Quest.
    //
    // Quest build (MetaPlatform.InitializeAsync): OVRManager.InputFocusLost / VrFocusLost / HMDUnmounted -> Pause.PauseGame,
    // InputFocusAcquired / VrFocusAcquired / HMDMounted -> Pause.UnpauseGame. The PC platform had no counterpart: with the
    // SteamVR dashboard, the Steam Link menu or the Meta Link menu open the game kept running behind it.
    // On PC the same fact is the OpenXR session state: FOCUSED (5) while the game has the input, VISIBLE (4) while a
    // runtime menu has it. The base player's PortTest.OpenXR.PortHandTracking feature reports the state (an older base
    // player does not have it: nothing happens then). One PauseGame per loss, one UnpauseGame when focus returns
    // (Pause counts its callers).
    public sealed class RecompFocusPause : MonoBehaviour
    {
        const int Visible = 4, Focused = 5;

        /// <summary>Test seam: the session state instead of the runtime's (null = the runtime's).</summary>
        public static Func<int> TestState;

        /// <summary>True while this class holds a pause.</summary>
        public static bool Holding { get; private set; }

        public static int Pauses { get; private set; }

        static Func<int> runtimeState;
        bool wasFocused;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            try
            {
                var t = Type.GetType("PortTest.OpenXR.PortHandTracking, PortTest.OpenXR");
                var p = t?.GetProperty("SessionState", BindingFlags.Public | BindingFlags.Static);
                if (p != null && p.PropertyType == typeof(int)) runtimeState = (Func<int>)Delegate.CreateDelegate(typeof(Func<int>), p.GetGetMethod());
            }
            catch (Exception ex)
            {
                Debug.Log("[Recomp] focus pause: no session state in this player: " + ex.Message);
            }
            var go = new GameObject("Recomp.FocusPause");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompFocusPause>();
        }

        void Update()
        {
            var source = TestState ?? runtimeState;
            if (source == null) return;
            int state = source();
            if (state == Focused)
            {
                wasFocused = true;
                if (Holding)
                {
                    Holding = false;
                    Debug.Log("[Recomp] focus pause: the game has the input again");
                    Pause.UnpauseGame();
                }
            }
            else if (state == Visible && wasFocused && !Holding)
            {
                // only after the game once had the focus: a session passes through VISIBLE while it starts
                Holding = true;
                Pauses++;
                Debug.Log("[Recomp] focus pause: a headset menu has the input (session visible, not focused)");
                Pause.PauseGame();
            }
        }
    }
}
