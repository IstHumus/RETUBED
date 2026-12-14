// Port-added: the runtime's own reference spaces, for the log only (PortTest.RecompTrackingGuard asks for this line at XR
// start and on every tracking origin event or app space change). Why: a SteamVR start with a Quest 3 (2026-12-13) showed
// the whole world upside down until the player recentered (Play (Debug) logs debug_20261213_141027 and the player logs
// 140802 / 140839: the head 1.3 m BELOW the play-space floor). Unity's OpenXR plug-in hands the game one space (the "app
// space": with the Floor origin and no XR_EXT_local_floor, a floor space it approximates from STAGE or LOCAL); whether
// the runtime's STAGE itself was upside down or only the plug-in's space was could not be told from the logs. This line
// says it: the head (VIEW) located in the app space, in LOCAL, and in STAGE, and LOCAL located in STAGE, each with the
// runtime's location flags (OV / PV orientation / position valid, OT / PT tracked) and its up vector's Y (1 = upright,
// -1 = upside down).
// Plain OpenXR 1.0 core calls (xrCreateReferenceSpace, xrLocateSpace, xrDestroySpace; specification 7.2, 7.3) on the
// session the plug-in made; "now" from XR_KHR_win32_convert_performance_counter_time, as the hand joints. Poses are in
// OpenXR's axes (right-handed, -Z forward). Nothing here is called per frame, and it never throws.
using System;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine.XR.OpenXR;

namespace PortTest.OpenXR
{
    public partial class PortHandTracking
    {
        const int TypeReferenceSpaceCreateInfo = 37;   // XR_TYPE_REFERENCE_SPACE_CREATE_INFO
        const int TypeSpaceLocation = 42;              // XR_TYPE_SPACE_LOCATION
        const int RefView = 1, RefLocal = 2, RefStage = 3;   // XrReferenceSpaceType

        [StructLayout(LayoutKind.Sequential)]
        struct Posef { public float qx, qy, qz, qw, px, py, pz; }

        [StructLayout(LayoutKind.Sequential)]
        struct ReferenceSpaceCreateInfo { public int type; public IntPtr next; public int referenceSpaceType; public Posef pose; }

        [StructLayout(LayoutKind.Sequential)]
        struct SpaceLocation { public int type; public IntPtr next; public ulong flags; public Posef pose; }

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int CreateReferenceSpace(ulong session, ref ReferenceSpaceCreateInfo info, out ulong space);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int LocateSpace(ulong space, ulong baseSpace, long time, ref SpaceLocation location);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        delegate int DestroySpace(ulong space);

        /// <summary>Counts the plug-in's app space changes (a new tracking origin space: start, origin mode change, a
        /// recenter the plug-in follows, RefreshRecenterSpace). Read by PortTest.RecompTrackingGuard.</summary>
        public static int AppSpaceChanges { get; private set; }

        CreateReferenceSpace createSpace;
        LocateSpace locateSpace;
        DestroySpace destroySpace;
        ConvertCounterToTime spaceClock;
        ulong viewSpace, localSpace, stageSpace;
        bool spacesFailed;

        /// <summary>One line on the runtime's spaces now (see the file's head), or why there is none.</summary>
        public static string DescribeSpaces()
        {
            var f = live;
            if (f == null) return "runtime spaces: no OpenXR instance";
            try { return f.Spaces(); }
            catch (Exception ex) { return "runtime spaces: " + ex.GetType().Name + ": " + ex.Message; }
        }

        string Spaces()
        {
            if (spacesFailed) return "runtime spaces: not available";
            if (instance == 0 || session == 0) return "runtime spaces: no session";
            if (createSpace == null)
            {
                IntPtr gipa = xrGetInstanceProcAddr;
                if (gipa == IntPtr.Zero) { spacesFailed = true; return "runtime spaces: no xrGetInstanceProcAddr"; }
                var get = Marshal.GetDelegateForFunctionPointer<GetInstanceProcAddr>(gipa);
                try
                {
                    createSpace = Function<CreateReferenceSpace>(get, "xrCreateReferenceSpace");
                    locateSpace = Function<LocateSpace>(get, "xrLocateSpace");
                    destroySpace = Function<DestroySpace>(get, "xrDestroySpace");
                    if (OpenXRRuntime.IsExtensionEnabled(TimeExtension))
                        spaceClock = Function<ConvertCounterToTime>(get, "xrConvertWin32PerformanceCounterToTimeKHR");
                }
                catch (Exception ex)
                {
                    spacesFailed = true;
                    createSpace = null;
                    return "runtime spaces: " + ex.Message;
                }
            }
            if (spaceClock == null) return "runtime spaces: no clock (" + TimeExtension + " not enabled)";
            if (viewSpace == 0) viewSpace = MakeSpace(RefView);
            if (localSpace == 0) localSpace = MakeSpace(RefLocal);
            if (stageSpace == 0) stageSpace = MakeSpace(RefStage);
            if (!QueryPerformanceCounter(out long counter)) return "runtime spaces: no performance counter";
            if (spaceClock(instance, ref counter, out long time) < 0) return "runtime spaces: no time";
            var sb = new StringBuilder("runtime spaces (OpenXR axes): ");
            sb.Append("head in app space ").Append(Locate(viewSpace, space, time));
            sb.Append("; head in LOCAL ").Append(Locate(viewSpace, localSpace, time));
            sb.Append("; head in STAGE ").Append(Locate(viewSpace, stageSpace, time));
            sb.Append("; LOCAL in STAGE ").Append(Locate(localSpace, stageSpace, time));
            sb.Append("; app space in STAGE ").Append(Locate(space, stageSpace, time));
            return sb.ToString();
        }

        ulong MakeSpace(int type)
        {
            var info = new ReferenceSpaceCreateInfo
            {
                type = TypeReferenceSpaceCreateInfo, next = IntPtr.Zero, referenceSpaceType = type,
                pose = new Posef { qw = 1f },
            };
            return createSpace(session, ref info, out ulong s) < 0 ? 0 : s;
        }

        string Locate(ulong what, ulong baseSpace, long time)
        {
            if (what == 0 || baseSpace == 0) return "(no space)";
            var loc = new SpaceLocation { type = TypeSpaceLocation, next = IntPtr.Zero };
            int r = locateSpace(what, baseSpace, time, ref loc);
            if (r < 0) return "(xrLocateSpace " + r + ")";
            var p = loc.pose;
            ulong fl = loc.flags;
            string flags = ((fl & 1) != 0 ? "OV " : "") + ((fl & 2) != 0 ? "PV " : "") + ((fl & 4) != 0 ? "OT " : "") + ((fl & 8) != 0 ? "PT" : "");
            float upY = 1f - 2f * (p.qx * p.qx + p.qz * p.qz);
            float norm = p.qx * p.qx + p.qy * p.qy + p.qz * p.qz + p.qw * p.qw;
            var c = CultureInfo.InvariantCulture;
            return string.Format(c, "[{0}] at ({1:0.00}, {2:0.00}, {3:0.00}) q ({4:0.000}, {5:0.000}, {6:0.000}, {7:0.000}) |q|^2 {8:0.00} up.y {9:0.00}",
                flags.Trim().Length > 0 ? flags.Trim() : "no flags", p.px, p.py, p.pz, p.qx, p.qy, p.qz, p.qw, norm, upY);
        }

        void ReleaseSpaces()
        {
            foreach (var s in new[] { viewSpace, localSpace, stageSpace })
            {
                if (s != 0 && destroySpace != null)
                {
                    try { destroySpace(s); } catch (Exception) { }
                }
            }
            viewSpace = localSpace = stageSpace = 0;
        }
    }
}
