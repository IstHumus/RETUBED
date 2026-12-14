// Port-added: the hand joints of XR_EXT_hand_tracking for the PC port's finger tracking (no setting: automatic on a
// controller that senses the fingers; PortTest.RecompFingers reads them, Footlong's PCVRPlatform curls each finger of the free hand by them).
// SteamVR answers this extension for controllers that sense the fingers (Valve Index; it estimates a skeleton for
// the others). The Unity OpenXR package (1.16.1) itself has no hand joints (those are in com.unity.xr.hands, which
// this project does not carry), so the three functions of the extension are called directly:
//   xrCreateHandTrackerEXT / xrLocateHandJointsEXT / xrDestroyHandTrackerEXT   (OpenXR specification, 12.31)
// and the time for the query comes from XR_KHR_win32_convert_performance_counter_time (the plugin does not hand a
// feature the frame's display time). The joints are only compared with each other (bend angles), so "now" is good
// enough and the reference space does not matter.
// A runtime without either extension: nothing is created, TryGetJoints answers false, the game keeps the three-value
// hand of the Quest build.
using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features;
#if UNITY_EDITOR
using UnityEditor;
#endif

namespace PortTest.OpenXR
{
#if UNITY_EDITOR
    [UnityEditor.XR.OpenXR.Features.OpenXRFeature(UiName = "Port: Hand Joints (finger tracking)",
        BuildTargetGroups = new[] { BuildTargetGroup.Standalone },
        Company = "PortTest", Desc = "XR_EXT_hand_tracking joints for the PC port's per-finger hand",
        OpenxrExtensionStrings = HandExtension + " " + TimeExtension, Version = "0.0.1",
        Category = UnityEditor.XR.OpenXR.Features.FeatureCategory.Feature, FeatureId = featureId)]
#endif
    public partial class PortHandTracking : OpenXRFeature
    {
        public const string featureId = "com.porttest.openxr.feature.handtracking";
        public const string HandExtension = "XR_EXT_hand_tracking";
        public const string TimeExtension = "XR_KHR_win32_convert_performance_counter_time";

        public const int JointCount = 26;          // XR_HAND_JOINT_COUNT_EXT: palm, wrist, thumb x4, four fingers x5
        const int JointBytes = 40;                 // XrHandJointLocationEXT: flags u64, quaternion 4 f, position 3 f, radius f
        const int TypeCreateInfo = 1000051001;     // XR_TYPE_HAND_TRACKER_CREATE_INFO_EXT
        const int TypeLocateInfo = 1000051002;     // XR_TYPE_HAND_JOINTS_LOCATE_INFO_EXT
        const int TypeLocations = 1000051003;      // XR_TYPE_HAND_JOINT_LOCATIONS_EXT
        const ulong PositionValid = 2;             // XR_SPACE_LOCATION_POSITION_VALID_BIT

        [StructLayout(LayoutKind.Sequential)]
        struct CreateInfo { public int type; public IntPtr next; public int hand; public int handJointSet; }

        [StructLayout(LayoutKind.Sequential)]
        struct LocateInfo { public int type; public IntPtr next; public ulong baseSpace; public long time; }

        [StructLayout(LayoutKind.Sequential)]
        struct Locations { public int type; public IntPtr next; public uint isActive; public uint jointCount; public IntPtr jointLocations; }

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int GetInstanceProcAddr(ulong instance, [MarshalAs(UnmanagedType.LPStr)] string name, out IntPtr function);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int CreateHandTracker(ulong session, ref CreateInfo info, out ulong tracker);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int DestroyHandTracker(ulong tracker);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int LocateHandJoints(ulong tracker, ref LocateInfo info, ref Locations locations);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int ConvertCounterToTime(ulong instance, ref long counter, out long time);

        [DllImport("kernel32.dll")]
        static extern bool QueryPerformanceCounter(out long counter);

        static PortHandTracking live;

        ulong instance, session, space;
        readonly ulong[] trackers = new ulong[2];
        bool created, failed;
        CreateHandTracker create;
        DestroyHandTracker destroy;
        LocateHandJoints locate;
        ConvertCounterToTime convert;
        IntPtr buffer = IntPtr.Zero;
        readonly byte[] bytes = new byte[JointCount * JointBytes];
        readonly float[][] cache = { new float[JointCount * 3], new float[JointCount * 3] };
        readonly bool[] cacheOk = new bool[2];
        readonly int[] cacheFrame = { -1, -1 };

        /// <summary>What the runtime gave, for the log and the probes ("no session", "XR_EXT_hand_tracking not offered", "ready", ...).</summary>
        public static string Status { get; private set; } = "no OpenXR session";

        /// <summary>True once both hand trackers exist (the runtime may still report a hand as not active).</summary>
        public static bool Ready => live != null && live.created;

        /// <summary>The 26 joint positions of one hand (x, y, z each, OpenXR joint order = the game's HandPose order), in
        /// the runtime's own axes and space: for comparing joints with each other only. False when the runtime does not
        /// track this hand's joints now. positions must hold 78 floats.</summary>
        public static bool TryGetJoints(bool left, float[] positions)
        {
            var f = live;
            if (f == null || positions == null || positions.Length < JointCount * 3) return false;
            int h = left ? 0 : 1;
            if (f.cacheFrame[h] != Time.frameCount)
            {
                f.cacheFrame[h] = Time.frameCount;
                f.cacheOk[h] = f.Locate(h);
            }
            if (!f.cacheOk[h]) return false;
            Array.Copy(f.cache[h], positions, JointCount * 3);
            return true;
        }

        protected override bool OnInstanceCreate(ulong xrInstance)
        {
            instance = xrInstance;
            failed = false;
            if (!OpenXRRuntime.IsExtensionEnabled(HandExtension)) { Status = HandExtension + " not offered by the runtime"; failed = true; }
            else if (!OpenXRRuntime.IsExtensionEnabled(TimeExtension)) { Status = TimeExtension + " not offered by the runtime"; failed = true; }
            else Status = "extensions on, no session yet";
            Debug.Log("[PortHandTracking] " + Status);
            live = this;
            return true;   // never stops the OpenXR start: the feature is optional
        }

        /// <summary>The OpenXR session state as the runtime last reported it (XrSessionState: 4 = visible, the runtime's
        /// own menu has the input; 5 = focused). 0 until a session reports one. Read by PortTest.RecompFocusPause: the
        /// Quest build pauses while the system menu is open (MetaPlatform: OVRManager.InputFocusLost / VrFocusLost).</summary>
        public static int SessionState { get; private set; }

        /// <summary>Counts the session state changes (a reader compares it to notice one).</summary>
        public static int SessionStateChanges { get; private set; }

        protected override void OnSessionStateChange(int oldState, int newState)
        {
            SessionState = newState;
            SessionStateChanges++;
        }

        protected override void OnSessionCreate(ulong xrSession) { session = xrSession; }

        protected override void OnAppSpaceChange(ulong xrSpace)
        {
            space = xrSpace;
            AppSpaceChanges++;   // PortHandTracking.Spaces.cs: the tracking diagnostics read it
        }

        protected override void OnSessionDestroy(ulong xrSession)
        {
            ReleaseSpaces();
            Release();
            session = 0;
            space = 0;
            if (!failed) Status = "session ended";
        }

        protected override void OnInstanceDestroy(ulong xrInstance)
        {
            ReleaseSpaces();
            Release();
            if (buffer != IntPtr.Zero) { Marshal.FreeHGlobal(buffer); buffer = IntPtr.Zero; }
            instance = 0;
            if (live == this) live = null;
            Status = "no OpenXR session";
        }

        void Release()
        {
            if (!created) return;
            created = false;
            for (int h = 0; h < 2; h++)
            {
                if (trackers[h] != 0 && destroy != null)
                {
                    try { destroy(trackers[h]); } catch (Exception) { }
                }
                trackers[h] = 0;
            }
        }

        T Function<T>(GetInstanceProcAddr get, string name) where T : Delegate
        {
            int r = get(instance, name, out IntPtr p);
            if (r < 0 || p == IntPtr.Zero) throw new InvalidOperationException($"{name}: xrGetInstanceProcAddr gave {r}");
            return Marshal.GetDelegateForFunctionPointer<T>(p);
        }

        bool Create()
        {
            if (failed || instance == 0 || session == 0) return false;
            try
            {
                IntPtr gipa = xrGetInstanceProcAddr;
                if (gipa == IntPtr.Zero) throw new InvalidOperationException("no xrGetInstanceProcAddr");
                var get = Marshal.GetDelegateForFunctionPointer<GetInstanceProcAddr>(gipa);
                create = Function<CreateHandTracker>(get, "xrCreateHandTrackerEXT");
                destroy = Function<DestroyHandTracker>(get, "xrDestroyHandTrackerEXT");
                locate = Function<LocateHandJoints>(get, "xrLocateHandJointsEXT");
                convert = Function<ConvertCounterToTime>(get, "xrConvertWin32PerformanceCounterToTimeKHR");
                for (int h = 0; h < 2; h++)
                {
                    var info = new CreateInfo { type = TypeCreateInfo, next = IntPtr.Zero, hand = h + 1, handJointSet = 0 };   // XR_HAND_LEFT_EXT 1, RIGHT 2; default joint set
                    int r = create(session, ref info, out trackers[h]);
                    if (r < 0) throw new InvalidOperationException($"xrCreateHandTrackerEXT ({(h == 0 ? "left" : "right")}) gave {r}");
                }
                if (buffer == IntPtr.Zero) buffer = Marshal.AllocHGlobal(JointCount * JointBytes);
                created = true;
                Status = "ready";
                Debug.Log("[PortHandTracking] hand trackers created");
                return true;
            }
            catch (Exception ex)
            {
                failed = true;
                Status = "not available: " + ex.Message;
                Debug.Log("[PortHandTracking] " + Status);
                for (int h = 0; h < 2; h++)
                {
                    if (trackers[h] != 0 && destroy != null)
                    {
                        try { destroy(trackers[h]); } catch (Exception) { }
                    }
                    trackers[h] = 0;
                }
                return false;
            }
        }

        bool Locate(int h)
        {
            if (!created && !Create()) return false;
            if (space == 0) return false;
            try
            {
                if (!QueryPerformanceCounter(out long counter)) return false;
                if (convert(instance, ref counter, out long time) < 0) return false;
                var info = new LocateInfo { type = TypeLocateInfo, next = IntPtr.Zero, baseSpace = space, time = time };
                var loc = new Locations { type = TypeLocations, next = IntPtr.Zero, isActive = 0, jointCount = JointCount, jointLocations = buffer };
                if (locate(trackers[h], ref info, ref loc) < 0 || loc.isActive == 0) return false;
                Marshal.Copy(buffer, bytes, 0, bytes.Length);
                var o = cache[h];
                for (int j = 0; j < JointCount; j++)
                {
                    int at = j * JointBytes;
                    if ((BitConverter.ToUInt64(bytes, at) & PositionValid) == 0) return false;
                    o[j * 3] = BitConverter.ToSingle(bytes, at + 24);       // after flags (8) and the orientation (16)
                    o[j * 3 + 1] = BitConverter.ToSingle(bytes, at + 28);
                    o[j * 3 + 2] = BitConverter.ToSingle(bytes, at + 32);
                }
                return true;
            }
            catch (Exception ex)
            {
                failed = true;
                Release();
                Status = "stopped: " + ex.Message;
                Debug.Log("[PortHandTracking] " + Status);
                return false;
            }
        }
    }
}
