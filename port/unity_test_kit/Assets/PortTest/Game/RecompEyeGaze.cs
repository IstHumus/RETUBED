using System;
using System.Reflection;
using System.Runtime.InteropServices;
using UnityEngine;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: whether this session uses the OpenXR eye gaze input (XR_EXT_eye_gaze_interaction,
    // the plugin's "Eye Gaze Interaction Profile" feature, which the base player enables for RecompFoveation).
    //
    // Why it matters: the Unity OpenXR plugin creates the actions of every enabled interaction feature in one pass
    // (OpenXRInput.AttachActionSets -> CreateActions, com.unity.xr.openxr 1.16) and gives up at the FIRST action the
    // runtime refuses: no binding is suggested, no action set is attached, and no controller exists for the whole
    // session. The eye gaze feature sorts first. Seen in a player's logs (2026-12-14, Virtual Desktop with a third-party
    // eye tracker added through an OpenXR API layer): "xrCreateAction: XR_ERROR_PATH_UNSUPPORTED", "Failed to create
    // Action 'eyegaze/pose'", then xrGetCurrentInteractionProfile XR_ERROR_ACTIONSET_NOT_ATTACHED, no "[ControllerProfiles]"
    // line, and the start screen could not be used. With the eye tracker off the same player's controllers worked.
    //
    // Rule (decided once, at boot, BeforeSceneLoad: before the plugin attaches its actions, which it does when the
    // session becomes ready, after the first frames):
    //   - the eye gaze input is used only when something needs it: Foveated Rendering is not Off AND Foveation Follows
    //     Eyes is on. With the defaults (Foveated Rendering Off) it is never used, so a player who never opened the
    //     settings has no eye gaze action that could take the controllers with it. Nothing else reads the eyes.
    //   - when it is wanted, a test action of the same kind (a pose action on /user/eyes_ext) is created in a throwaway
    //     action set first; if the runtime refuses it, the eye gaze input is left out and foveation stays fixed.
    //   - -pcvr-eye-gaze off: never; -pcvr-eye-gaze on: always and without the test (the 0.2.9 behavior, for tests);
    //     -pcvr-eye-gaze auto or nothing: the rule above.
    //   - if the plugin still reports "Failed to create Action 'eyegaze/..." (the test passed, the real one did not),
    //     Foveation Follows Eyes is turned off in the saved settings so the next start has controllers.
    // "Left out" = the feature's serialized enabled flag (OpenXRFeature.m_enabled) set to false by reflection: the public
    // setter refuses once the loader exists, and the loader exists from AfterAssembliesLoaded. The extension itself stays
    // enabled on the instance (requested at instance creation); an enabled extension with no action is harmless.
    // The change is in memory only (never in the editor, where it could be saved into the settings asset).
    // The base player's OpenXR settings are not changed: no rebuild of the empty player is needed.
    public static class RecompEyeGaze
    {
        public enum Mode { Auto, On, Off }

        public const string Switch = "-pcvr-eye-gaze";
        const string EyeGazeType = "UnityEngine.XR.OpenXR.Features.Interactions.EyeGazeInteraction";
        const string FailedPrefix = "Failed to create Action 'eyegaze/";

        /// <summary>True once Boot has run.</summary>
        public static bool Decided { get; private set; }

        /// <summary>The command-line mode read at boot.</summary>
        public static Mode SwitchMode { get; private set; } = Mode.Auto;

        /// <summary>Whether the settings (and the switch) wanted the eye gaze input at boot.</summary>
        public static bool Wanted { get; private set; }

        /// <summary>Whether the eye gaze input can exist this session (false once it was left out; true when it could
        /// not be decided, e.g. no OpenXR settings found).</summary>
        public static bool InSession { get; private set; } = true;

        /// <summary>The plugin's eye gaze feature was found in the player's OpenXR settings.</summary>
        public static bool FeatureFound { get; private set; }

        /// <summary>The boot decision left the feature out (its enabled flag set to false).</summary>
        public static bool LeftOut { get; private set; }

        /// <summary>The test action's result: null not run, else "accepted" or what failed.</summary>
        public static string TestResult { get; private set; }

        /// <summary>What was decided and why (the log line).</summary>
        public static string Status { get; private set; } = "not decided yet";

        /// <summary>The plugin reported that it could not create the eye gaze action (controllers lost this session).</summary>
        public static bool RefusedLive { get; private set; }

        static bool pendingTurnOff;

        // ------------------------------------------------------------------ the decision (pure: the probe checks it)

        /// <summary>-pcvr-eye-gaze on|off|auto (case-insensitive); anything else or nothing: Auto.</summary>
        public static Mode ParseSwitch(string[] args)
        {
            if (args == null) return Mode.Auto;
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (!string.Equals(args[i], Switch, StringComparison.OrdinalIgnoreCase)) continue;
                string v = (args[i + 1] ?? "").Trim().ToLowerInvariant();
                return v == "off" ? Mode.Off : v == "on" ? Mode.On : Mode.Auto;
            }
            return Mode.Auto;
        }

        /// <summary>Whether the eye gaze input is wanted: only when foveation is on and follows the eyes (Auto), or as the
        /// switch says.</summary>
        public static bool Decide(int foveation, bool followEyes, Mode mode, out string why)
        {
            if (mode == Mode.Off) { why = $"{Switch} off on the command line"; return false; }
            if (mode == Mode.On) { why = $"{Switch} on on the command line"; return true; }
            if (foveation <= 0) { why = "Foveated Rendering is Off, nothing reads the eyes"; return false; }
            if (!followEyes) { why = "Foveation Follows Eyes is off"; return false; }
            why = "Foveated Rendering is on and follows the eyes";
            return true;
        }

        // ------------------------------------------------------------------ boot

        // RecompRuntime.Boot (BeforeSceneLoad), after the automated-run reset of the graphics settings
        public static void Boot(RecompSettings s)
        {
            if (Decided) return;
            Decided = true;
            try { BootInner(s); }
            catch (Exception ex)
            {
                Status = "could not decide (" + ex.GetType().Name + ": " + ex.Message + "); left as the build has it";
                InSession = true;
            }
            Debug.Log("[Recomp] eye gaze: " + Status);
            if (InSession) Application.logMessageReceived += OnLog;
        }

        static void BootInner(RecompSettings s)
        {
            SwitchMode = ParseSwitch(Environment.GetCommandLineArgs());
            Wanted = Decide(s.foveation, s.foveationEyeTracking, SwitchMode, out string why);
            object feature = FindFeature(out string note);
            FeatureFound = feature != null;
            if (feature == null) { Status = $"{note}; {(Wanted ? "wanted" : "not wanted")} ({why})"; return; }
            bool on = FeatureEnabled(feature);
            if (!on)
            {
                InSession = false;
                Status = $"not available (the runtime does not offer XR_EXT_eye_gaze_interaction, or the build has the feature off); {(Wanted ? "wanted" : "not wanted")} ({why})";
                return;
            }
            if (ActionSetsAttached())
            {
                InSession = true;
                Status = $"decided too late: the OpenXR plugin had already created its actions; in use as the build has it; {(Wanted ? "wanted" : "not wanted")} ({why})";
                return;
            }
            if (!Wanted)
            {
                LeaveOut(feature, why);
                return;
            }
            if (SwitchMode != Mode.On)
            {
                bool? ok = TestAction(out string result);
                TestResult = result;
                if (ok == false)
                {
                    LeaveOut(feature, $"the runtime refused a test eye gaze action ({result}); with it no controller would work. Foveation stays fixed");
                    return;
                }
            }
            InSession = true;
            Status = $"used this session ({why}{(TestResult != null ? "; test action " + TestResult : SwitchMode == Mode.On ? "; no test action" : "")})";
        }

        static void LeaveOut(object feature, string why)
        {
            if (Application.isEditor)
            {
                InSession = true;
                Status = "editor: the settings asset is not changed (" + why + ")";
                return;
            }
            FieldInfo f = FindField(feature.GetType(), "m_enabled", BindingFlags.Instance | BindingFlags.NonPublic);
            if (f == null || f.FieldType != typeof(bool))
            {
                InSession = true;
                Status = "could not leave it out (OpenXRFeature.m_enabled not found in this plugin); in use as the build has it (" + why + ")";
                return;
            }
            f.SetValue(feature, false);
            LeftOut = !FeatureEnabled(feature);
            InSession = !LeftOut;
            Status = LeftOut ? "not used this session: " + why + "; the controllers do not depend on it"
                             : "could not leave it out (the feature still reads enabled); " + why;
        }

        // ------------------------------------------------------------------ reflection on the OpenXR plugin

        static Type OxrType(string name) => Type.GetType(name + ", Unity.XR.OpenXR");

        static FieldInfo FindField(Type t, string name, BindingFlags flags)
        {
            for (; t != null; t = t.BaseType)
            {
                var f = t.GetField(name, flags | BindingFlags.DeclaredOnly);
                if (f != null) return f;
            }
            return null;
        }

        // the player's OpenXR settings object without creating one: OpenXRSettings.Instance makes an empty one when the
        // asset is not loaded; the player keeps the loaded asset in s_RuntimeInstance
        static object Settings()
        {
            Type st = OxrType("UnityEngine.XR.OpenXR.OpenXRSettings");
            if (st == null) return null;
            var field = st.GetField("s_RuntimeInstance", BindingFlags.Static | BindingFlags.NonPublic);
            if (field != null) return field.GetValue(null);
            if (!Application.isEditor) return null;
            return st.GetProperty("Instance", BindingFlags.Static | BindingFlags.Public)?.GetValue(null);
        }

        /// <summary>The plugin's eye gaze feature object, or null (note says why).</summary>
        public static object FindFeature(out string note)
        {
            if (OxrType("UnityEngine.XR.OpenXR.OpenXRSettings") == null) { note = "no OpenXR plugin in this player"; return null; }
            object settings = Settings();
            if (settings == null) { note = "no OpenXR settings loaded"; return null; }
            var ff = FindField(settings.GetType(), "features", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
            var features = ff?.GetValue(settings) as Array
                           ?? settings.GetType().GetMethod("GetFeatures", Type.EmptyTypes)?.Invoke(settings, null) as Array;
            if (features == null) { note = "the OpenXR settings have no feature list"; return null; }
            foreach (object f in features)
                if (f != null && f.GetType().FullName == EyeGazeType) { note = "found"; return f; }
            note = "the eye gaze feature is not in this player's OpenXR settings";
            return null;
        }

        /// <summary>OpenXRFeature.enabled (false also when the runtime lacked the extension at instance creation).</summary>
        public static bool FeatureEnabled(object feature)
        {
            var p = feature?.GetType().GetProperty("enabled", BindingFlags.Instance | BindingFlags.Public);
            return p != null && (bool)p.GetValue(feature);
        }

        static bool ActionSetsAttached()
        {
            Type lb = OxrType("UnityEngine.XR.OpenXR.OpenXRLoaderBase");
            object loader = lb?.GetProperty("Instance", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public)?.GetValue(null);
            if (loader == null) return false;
            var f = FindField(loader.GetType(), "actionSetsAttached", BindingFlags.Instance | BindingFlags.NonPublic);
            return f != null && (bool)f.GetValue(loader);
        }

        // ------------------------------------------------------------------ the test action
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int GetProcFn(ulong instance, [MarshalAs(UnmanagedType.LPStr)] string name, out IntPtr function);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int StringToPathFn(ulong instance, [MarshalAs(UnmanagedType.LPStr)] string path, out ulong xrPath);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int CreateActionSetFn(ulong instance, IntPtr createInfo, out ulong actionSet);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int CreateActionFn(ulong actionSet, IntPtr createInfo, out ulong action);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int DestroyActionSetFn(ulong actionSet);

        const int TypeActionSetCreateInfo = 28;    // XR_TYPE_ACTION_SET_CREATE_INFO
        const int TypeActionCreateInfo = 29;       // XR_TYPE_ACTION_CREATE_INFO
        const int ActionTypePose = 4;              // XR_ACTION_TYPE_POSE_INPUT
        // XrActionSetCreateInfo: type 0, next 8, actionSetName[64] 16, localizedActionSetName[128] 80, priority 208; 216 bytes
        // XrActionCreateInfo: type 0, next 8, actionName[64] 16, actionType 80, countSubactionPaths 84, subactionPaths 88,
        //                     localizedActionName[128] 96; 224 bytes
        const int SetInfoSize = 216, ActionInfoSize = 224;

        static void Text(IntPtr buf, int offset, string s)
        {
            byte[] b = System.Text.Encoding.ASCII.GetBytes(s);
            Marshal.Copy(b, 0, buf + offset, b.Length);
            Marshal.WriteByte(buf + offset + b.Length, 0);
        }

        static void Zero(IntPtr buf, int size)
        {
            for (int i = 0; i < size; i++) Marshal.WriteByte(buf + i, 0);
        }

        // the XrInstance: the base player's PortHandTracking feature keeps it (OnInstanceCreate)
        static ulong XrInstance()
        {
            var t = Type.GetType("PortTest.OpenXR.PortHandTracking, PortTest.OpenXR");
            object live = t?.GetField("live", BindingFlags.Static | BindingFlags.NonPublic)?.GetValue(null);
            object v = live == null ? null : FindField(live.GetType(), "instance", BindingFlags.Instance | BindingFlags.NonPublic)?.GetValue(live);
            return v is ulong u ? u : 0UL;
        }

        static IntPtr ProcAddr()
        {
            Type ft = OxrType("UnityEngine.XR.OpenXR.Features.OpenXRFeature");
            object p = ft?.GetProperty("xrGetInstanceProcAddr", BindingFlags.Static | BindingFlags.NonPublic)?.GetValue(null);
            return p is IntPtr ip ? ip : IntPtr.Zero;
        }

        /// <summary>Creates, then destroys, a pose action on /user/eyes_ext in an action set of its own, as the plugin's eye
        /// gaze feature does. true: accepted; false: refused (result says how); null: could not be run.</summary>
        static bool? TestAction(out string result)
        {
            ulong instance = XrInstance();
            IntPtr gipa = ProcAddr();
            if (instance == 0 || gipa == IntPtr.Zero) { result = "not run (no OpenXR instance handle)"; return null; }
            IntPtr setInfo = IntPtr.Zero, actInfo = IntPtr.Zero, paths = IntPtr.Zero;
            ulong set = 0;
            DestroyActionSetFn destroy = null;
            try
            {
                var get = Marshal.GetDelegateForFunctionPointer<GetProcFn>(gipa);
                D Fn<D>(string name) where D : Delegate
                {
                    int r = get(instance, name, out IntPtr p);
                    if (r < 0 || p == IntPtr.Zero) throw new InvalidOperationException($"{name}: xrGetInstanceProcAddr gave {r}");
                    return Marshal.GetDelegateForFunctionPointer<D>(p);
                }
                var toPath = Fn<StringToPathFn>("xrStringToPath");
                var createSet = Fn<CreateActionSetFn>("xrCreateActionSet");
                var createAction = Fn<CreateActionFn>("xrCreateAction");
                destroy = Fn<DestroyActionSetFn>("xrDestroyActionSet");

                int res = toPath(instance, "/user/eyes_ext", out ulong eyes);
                if (res < 0) { result = $"xrStringToPath(/user/eyes_ext) gave {res}"; return false; }

                setInfo = Marshal.AllocHGlobal(SetInfoSize);
                Zero(setInfo, SetInfoSize);
                Marshal.WriteInt32(setInfo, 0, TypeActionSetCreateInfo);
                Text(setInfo, 16, "recomp_eye_gaze_check");
                Text(setInfo, 80, "Recomp eye gaze check");
                res = createSet(instance, setInfo, out set);
                if (res < 0) { set = 0; result = $"not run (xrCreateActionSet gave {res})"; return null; }

                paths = Marshal.AllocHGlobal(8);
                Marshal.WriteInt64(paths, (long)eyes);
                actInfo = Marshal.AllocHGlobal(ActionInfoSize);
                Zero(actInfo, ActionInfoSize);
                Marshal.WriteInt32(actInfo, 0, TypeActionCreateInfo);
                Text(actInfo, 16, "pose");
                Marshal.WriteInt32(actInfo, 80, ActionTypePose);
                Marshal.WriteInt32(actInfo, 84, 1);
                Marshal.WriteIntPtr(actInfo, 88, paths);
                Text(actInfo, 96, "Recomp eye gaze check pose");
                res = createAction(set, actInfo, out ulong _);
                if (res < 0) { result = $"xrCreateAction gave {res}{(res == -22 ? " (XR_ERROR_PATH_UNSUPPORTED)" : "")}"; return false; }
                result = "accepted";
                return true;
            }
            catch (Exception ex)
            {
                result = "not run (" + ex.GetType().Name + ": " + ex.Message + ")";
                return null;
            }
            finally
            {
                if (set != 0 && destroy != null) { try { destroy(set); } catch (Exception) { } }
                if (setInfo != IntPtr.Zero) Marshal.FreeHGlobal(setInfo);
                if (actInfo != IntPtr.Zero) Marshal.FreeHGlobal(actInfo);
                if (paths != IntPtr.Zero) Marshal.FreeHGlobal(paths);
            }
        }

        // ------------------------------------------------------------------ the backstop
        static void OnLog(string message, string stack, LogType type)
        {
            if (RefusedLive || (type != LogType.Error && type != LogType.Exception) || message == null) return;
            if (!message.StartsWith(FailedPrefix, StringComparison.Ordinal)) return;
            RefusedLive = true;
            pendingTurnOff = true;     // acted on in Tick (not inside Unity's log callback)
        }

        // RecompRuntime.Update
        public static void Tick()
        {
            if (!pendingTurnOff) return;
            pendingTurnOff = false;
            var s = RecompSettings.Current;
            bool turnOff = SwitchMode == Mode.Auto && s.foveationEyeTracking && !RecompRuntime.AutomatedRun();
            Status = "the runtime refused the eye gaze action: no controller works this session" +
                     (turnOff ? "; Foveation Follows Eyes is turned off for the next start" : SwitchMode == Mode.On ? $" ({Switch} on)" : "");
            Debug.LogWarning("[Recomp] eye gaze: " + Status);
            if (!turnOff) return;
            s.foveationEyeTracking = false;
            RecompSettings.NotifyChanged(saveNow: true);
        }
    }
}
