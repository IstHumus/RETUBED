using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using Footlong;
using Footlong.PortCompat;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: on Valve Index controllers a hard squeeze pops the powerup in the hand.
    //
    // The game pops a held powerup (PowerupCapsule.Update, every frame while its Interactable is held) when the main
    // holding hand has at least three of: grip past 0.8, trigger past 0.8, face button 1 pressed, face button 2 pressed,
    // stick pressed (presses, not touches; requiredInputs = 3), or when the capsule comes within 0.1 m of the mouth. The
    // pop is PowerupCapsule.Crush(handedness): the item is destroyed, its status effect is added, its sound, shards, and
    // particles play. On Quest the three inputs are how a player "squeezes" the capsule.
    //
    // The Index controller measures the squeeze itself (squeeze/force, the Unity OpenXR plugin's legacy usage
    // "GripForce", 0..1; ControllerProfiles grabs by it only with -pcvr-index-grip hybrid or force, the default "value"
    // grabs by the capacitive squeeze value alone). For a hand whose controller is seen as the
    // Index profile this component also pops the powerup that hand holds (as its main holding hand) on a hard squeeze,
    // by the same call the game makes. The original condition is not touched and keeps working on every controller;
    // no other controller gets this (Touch, a PS VR2 Sense seen as Touch, and the rest have no force usage anyway, and
    // their profile is not Index).
    //
    // Holding on Index already means some grip (the capacitive value is near 1 by just holding, which in the default
    // "value" grip mode is also what grabs), so only the force counts, whatever the grip mode:
    // the force at or above PopForce (0.8, a hard squeeze) for PopSeconds (0.15 s) in a row pops. A short spike does not.
    // A grab made that hard and kept that hard pops right after the grab (the project owner's decision: 0.8 is a hard
    // squeeze). Not while the game is paused.
    //   -pcvr-index-squeeze off|on|<force>   off: never, on: the default, a number from 0.5 to 1: the pop force
    // Logged: the switch when given, and each pop (hand and force).
    public sealed class RecompIndexSqueeze : MonoBehaviour
    {
        public const string Switch = "-pcvr-index-squeeze";
        public const float DefaultPopForce = 0.8f;
        public const float PopSeconds = 0.15f;
        public const string ForceUsage = "GripForce";

        /// <summary>False with -pcvr-index-squeeze off (the probe sets it too).</summary>
        public static bool Enabled { get; set; } = true;

        public static float PopForce { get; set; } = DefaultPopForce;

        /// <summary>Probe seam: the frame time instead of Time.unscaledDeltaTime (null: the real one).</summary>
        public static Func<float> TestDeltaTime;

        /// <summary>Pops made by this component (not the game's own condition).</summary>
        public static int Pops { get; private set; }

        sealed class HandState
        {
            public Interactable held;      // what the hand held when last seen
            public PowerupCapsule capsule; // the powerup of that, or null
            public Interactable owner;     // the capsule's own Interactable (the one the game asks for its holding hand)
            public float above = -1f;      // seconds at or above PopForce, -1 while below

            public void Clear()
            {
                held = null;
                capsule = null;
                owner = null;
                Restart();
            }

            public void Restart()
            {
                above = -1f;
            }
        }

        static RecompIndexSqueeze instance;
        static FieldInfo capsuleInteractable;
        static bool fieldLooked;
        static bool warned;
        static readonly List<InputDevice> devices = new List<InputDevice>(4);
        static readonly InputFeatureUsage<float> GripForce = new InputFeatureUsage<float>(ForceUsage);
        readonly HandState left = new HandState();
        readonly HandState right = new HandState();

        /// <summary>The switch: (enabled, pop force). Unknown values keep the defaults.</summary>
        public static bool ParseSwitch(string[] args, out float popForce)
        {
            popForce = DefaultPopForce;
            if (args == null) return true;
            for (int i = 0; i < args.Length; i++)
            {
                if (!string.Equals(args[i], Switch, StringComparison.OrdinalIgnoreCase)) continue;
                string v = i + 1 < args.Length ? (args[i + 1] ?? "").Trim().ToLowerInvariant() : "";
                if (v == "off" || v == "0" || v == "false") return false;
                if (float.TryParse(v, NumberStyles.Float, CultureInfo.InvariantCulture, out float f) && f >= 0.5f && f <= 1f) popForce = f;
                return true;
            }
            return true;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (instance != null) return;
            string[] args = Environment.GetCommandLineArgs();
            Enabled = ParseSwitch(args, out float pop);
            PopForce = pop;
            var go = new GameObject("Recomp.IndexSqueeze");
            DontDestroyOnLoad(go);
            instance = go.AddComponent<RecompIndexSqueeze>();
            if (Array.FindIndex(args, a => string.Equals(a, Switch, StringComparison.OrdinalIgnoreCase)) >= 0)
                Debug.Log(Enabled ? $"[Recomp] index squeeze: on, pop force {PopForce:F2}" : "[Recomp] index squeeze: off");
        }

        void Update()
        {
            try
            {
                Step();
            }
            catch (Exception e)
            {
                left.Clear();
                right.Clear();
                if (!warned)
                {
                    warned = true;
                    Debug.LogWarning("[Recomp] index squeeze: " + e.GetType().Name + ": " + e.Message);
                }
            }
        }

        void Step()
        {
            Player player = Enabled ? Singleton<Player>.I : null;
            if (player == null)
            {
                left.Clear();
                right.Clear();
                return;
            }
            float dt = TestDeltaTime != null ? TestDeltaTime() : Time.unscaledDeltaTime;
            bool paused = Pause.IsPaused;
            StepHand(player.LeftInteractionHand, ControllerProfiles.LeftProfile, left, dt, paused);
            StepHand(player.RightInteractionHand, ControllerProfiles.RightProfile, right, dt, paused);
        }

        void StepHand(InteractionHand hand, ControllerProfiles.Profile profile, HandState st, float dt, bool paused)
        {
            Interactable held = hand != null ? hand.HoldingInteractable : null;
            if (held == null)
            {
                st.Clear();
                return;
            }
            if (!ReferenceEquals(held, st.held))
            {
                st.Clear();
                st.held = held;
                st.capsule = FindCapsule(held, out st.owner);
            }
            if (st.capsule == null || st.owner == null)
            {
                return;   // not a powerup (or popped and gone)
            }
            if (profile != ControllerProfiles.Profile.Index || st.owner.MainHoldingHand != hand || !ReadForce(hand.xrHand, out float force))
            {
                st.Restart();   // the game asks the main holding hand only; another controller: nothing
                return;
            }
            if (paused) return;
            if (force < PopForce)
            {
                st.above = -1f;
                return;
            }
            st.above = st.above < 0f ? 0f : st.above + dt;
            if (st.above + 1e-4f < PopSeconds) return;
            PowerupCapsule capsule = st.capsule;
            st.Restart();
            Pops++;
            Debug.Log($"[Recomp] index squeeze: {(hand.xrHand == Footlong.Input.XRHand.Left ? "left" : "right")} hand squeezed its powerup (force {force:F2}): pop");
            capsule.Crush(hand.handedness);
        }

        static PowerupCapsule FindCapsule(Interactable held, out Interactable owner)
        {
            owner = null;
            PowerupCapsule c = held.GetComponentInParent<PowerupCapsule>();
            if (c == null) c = held.GetComponentInChildren<PowerupCapsule>();
            if (c == null) return null;
            if (!fieldLooked)
            {
                fieldLooked = true;
                capsuleInteractable = typeof(PowerupCapsule).GetField("interactable", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
                if (capsuleInteractable != null && !typeof(Interactable).IsAssignableFrom(capsuleInteractable.FieldType)) capsuleInteractable = null;
            }
            if (capsuleInteractable != null) owner = capsuleInteractable.GetValue(c) as Interactable;
            else if (c.gameObject == held.gameObject) owner = held;
            return c;
        }

        /// <summary>The hand's squeeze force from where Footlong.Input reads that hand (ControllerProfiles.TestSource,
        /// else the first XR device at the hand's node). False when the controller has no force usage.</summary>
        static bool ReadForce(Footlong.Input.XRHand hand, out float force)
        {
            var test = ControllerProfiles.TestSource;
            if (test != null)
            {
                ControllerProfiles.Source s = test(hand);
                if (s != null) return s.TryGetFloat(ForceUsage, out force);
            }
            InputDevices.GetDevicesAtXRNode(hand == Footlong.Input.XRHand.Left ? XRNode.LeftHand : XRNode.RightHand, devices);
            if (devices.Count >= 1 && devices[0].TryGetFeatureValue(GripForce, out force)) return true;
            force = 0f;
            return false;
        }
    }
}
