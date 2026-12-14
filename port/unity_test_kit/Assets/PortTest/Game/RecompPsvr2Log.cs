using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // psvr2_log.txt: everything needed to debug the PSVR2 adaptive triggers and headset vibration from a tester's
    // report, without a PSVR2 here. Written whenever a headset is in use (it stays a few lines long on other
    // headsets: "PSVR2 Toolkit not found"). In the game's data folder, next to recomp_settings.json; the last run's
    // file is kept as psvr2_log_prev.txt. What it records:
    //   - the system: game and engine version, Windows, graphics card, the XR runtime and the devices it reports
    //   - where the PSVR2 Toolkit's library was looked for and what was found (path, size, date), load and export
    //     errors, the result of every connection attempt that differs from the one before
    //   - every command sent to the driver with its result code (trigger effects per controller, headset motor), and
    //     every unchanged effect sent again with the reason (the firearm's state changed, a shot; the periodic ones
    //     only once per firearm held)
    //   - what the game saw: the firearm in each hand (type, name, break and reset positions, safety / cocked / double
    //     action / automatic, magazine in or out, loaded or empty, action open or closed), the trigger passing the
    //     break and the reset, the shots per hand, hits that pulse the headset
    //   - the settings, and every change of them
    // Nothing personal is written: no user name, no paths outside the Steam library and the temp path file.
    // Thread-safe (the driver calls happen on a worker thread). Stops growing at 4 MB.
    public static class RecompPsvr2Log
    {
        const long MaxBytes = 4L << 20;
        static readonly object gate = new object();
        static StreamWriter writer;
        static long written;
        static bool full;
        static DateTime start;

        public static string Path { get; private set; }

        public static bool Open => writer != null;

        /// <summary>Main thread only (it asks Unity for the data folder). Starts a new file.</summary>
        public static void Begin()
        {
            lock (gate)
            {
                Close();
                try
                {
                    string dir = RecompPaths.PersistentDataPath;
                    Directory.CreateDirectory(dir);
                    Path = System.IO.Path.Combine(dir, "psvr2_log.txt");
                    string prev = System.IO.Path.Combine(dir, "psvr2_log_prev.txt");
                    if (File.Exists(Path))
                    {
                        if (File.Exists(prev)) File.Delete(prev);
                        File.Move(Path, prev);
                    }
                    writer = new StreamWriter(Path, false, new UTF8Encoding(false)) { AutoFlush = true };
                    written = 0;
                    full = false;
                    start = DateTime.UtcNow;
                }
                catch (Exception ex)
                {
                    writer = null;
                    Debug.Log("[Recomp] psvr2: no log file: " + ex.Message);
                    return;
                }
            }
            Line("RETUBED PSVR2 log, started " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " (times below are seconds since then)");
            Line($"game {Application.version}, Unity {Application.unityVersion}, {SystemInfo.operatingSystem}");
            Line($"graphics {SystemInfo.graphicsDeviceName} ({SystemInfo.graphicsDeviceType}), {SystemInfo.processorType}, {SystemInfo.systemMemorySize} MB");
            Line("XR: " + XrSummary());
            Line("command line options: " + Options());
        }

        static string Options()
        {
            var keep = new List<string>();
            foreach (var a in Environment.GetCommandLineArgs())
                if (a.StartsWith("-pcvr-", StringComparison.Ordinal) || a.StartsWith("-porttest-psvr2", StringComparison.Ordinal)) keep.Add(a);
            return keep.Count == 0 ? "none of the -pcvr- ones" : string.Join(" ", keep);
        }

        /// <summary>The XR runtime and what it reports as headset and controllers (main thread).</summary>
        public static string XrSummary()
        {
            var sb = new StringBuilder();
            sb.Append(XRSettings.isDeviceActive ? "device '" + XRSettings.loadedDeviceName + "'" : "no device active");
            try
            {
                var t = Type.GetType("UnityEngine.XR.OpenXR.OpenXRRuntime, Unity.XR.OpenXR");
                if (t != null)
                {
                    string Get(string n) => t.GetProperty(n, BindingFlags.Public | BindingFlags.Static)?.GetValue(null) as string;
                    sb.Append($"; OpenXR runtime '{Get("name")}' {Get("version")}, api {Get("apiVersion")}, plugin {Get("pluginVersion")}");
                }
            }
            catch (Exception ex)
            {
                sb.Append("; OpenXR runtime not readable (" + ex.Message + ")");
            }
            try
            {
                var devices = new List<InputDevice>();
                InputDevices.GetDevices(devices);
                sb.Append($"; {devices.Count} input devices");
                foreach (var d in devices) sb.Append($" | '{d.name}' by '{d.manufacturer}' [{d.characteristics}]");
            }
            catch (Exception ex)
            {
                sb.Append("; devices not readable (" + ex.Message + ")");
            }
            return sb.ToString();
        }

        public static void Line(string text)
        {
            lock (gate)
            {
                if (writer == null || full) return;
                try
                {
                    string line = $"{(DateTime.UtcNow - start).TotalSeconds,9:F3}  {text}";
                    writer.WriteLine(line);
                    written += line.Length + 2;
                    if (written > MaxBytes)
                    {
                        writer.WriteLine("(log full: 4 MB; nothing more is written this run)");
                        full = true;
                    }
                }
                catch (Exception)
                {
                    full = true;
                }
            }
        }

        public static void Close()
        {
            lock (gate)
            {
                if (writer == null) return;
                try { writer.Dispose(); } catch (Exception) { }
                writer = null;
            }
        }
    }
}
