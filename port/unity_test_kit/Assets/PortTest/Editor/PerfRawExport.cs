using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEditor.Profiling;
using UnityEditorInternal;
using UnityEngine;

namespace PortTest.Editor
{
    // wp-perf tier 2: turns the profiler segments of a perf session (play.py --perf --raw: <session>/raw/seg_NNNN.raw,
    // written by PerfExtreme) into text, without anyone opening the Profiler window.
    //   Unity.exe -batchmode -nographics -projectPath unity/PortRun -executeMethod PortTest.Editor.PerfRawExport.Run
    //             -perfSession <session folder> [-perfSlowMs <ms>] [-perfDepth <n>] [-perfMinMs <ms>] -logFile <log>
    //   (or the menu "Port Test/Perf: export a session's profiler segments")
    // Writes <session>/raw_export/:
    //   frames.csv          every profiler frame: segment, profiler frame index, our frame index (frame metadata written
    //                       by PerfExtreme), frame ms, frame start ns
    //   slow_frames.txt     for every frame over the slow threshold (default: the session's slow_ms from frames.bin
    //                       meta, else 16.7): the main thread's merged hierarchy (total / self ms, calls, GC alloc) down
    //                       to -perfDepth (default 14) for items over -perfMinMs (default 0.1), then every other thread's
    //                       top items (render thread, job workers, audio, loading)
    //   slow_frames.jsonl   the same, one JSON object per frame (perf_report.py merges it)
    // The editor keeps at most its profiler history ("Frame count", max 2000 frames) of one file; segments are written
    // short enough (15 s) to fit. The history length is raised to 2000 through ProfilerUserSettings when available.
    public static class PerfRawExport
    {
        static readonly Guid FrameGuid = new Guid("7d4ea6f3-0c5b-4b55-9c4f-5e2b8a3f1d01");   // = PerfExtreme.FrameGuid

        [MenuItem("Port Test/Perf: export a session's profiler segments")]
        public static void Menu()
        {
            string dir = EditorUtility.OpenFolderPanel("perf session folder", "", "");
            if (!string.IsNullOrEmpty(dir)) Export(dir, 0f, 14, 0.1f);
        }

        public static void Run()
        {
            var a = Environment.GetCommandLineArgs();
            string Arg(string n) { int i = Array.IndexOf(a, n); return i >= 0 && i + 1 < a.Length ? a[i + 1] : null; }
            float F(string n, float d) => float.TryParse(Arg(n), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : d;
            string session = Arg("-perfSession");
            int rc = 0;
            try
            {
                if (string.IsNullOrEmpty(session) || !Directory.Exists(session)) { Debug.LogError("[PortTest] perf-export: -perfSession <folder> missing or not found"); rc = 2; }
                else Export(session, F("-perfSlowMs", 0f), (int)F("-perfDepth", 14f), F("-perfMinMs", 0.1f));
            }
            catch (Exception e) { Debug.LogError("[PortTest] perf-export: FAILED " + e); rc = 1; }
            if (Application.isBatchMode) EditorApplication.Exit(rc);
        }

        static void RaiseHistory()
        {
            try
            {
                var t = typeof(ProfilerDriver).Assembly.GetType("UnityEditor.Profiling.ProfilerUserSettings");
                var p = t?.GetProperty("frameCount", System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic);
                if (p != null && p.CanWrite) { p.SetValue(null, 2000); Debug.Log("[PortTest] perf-export: profiler history set to 2000 frames"); }
            }
            catch (Exception e) { Debug.Log("[PortTest] perf-export: profiler history not changed: " + e.GetType().Name); }
        }

        static float SlowFromSession(string session)
        {
            // frames.bin META block (type 5) carries "slow_ms"; read the first one
            try
            {
                var p = Path.Combine(session, "frames.bin");
                using (var fs = new FileStream(p, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (var br = new BinaryReader(fs))
                {
                    br.ReadBytes(8);
                    while (fs.Position + 5 <= fs.Length)
                    {
                        byte type = br.ReadByte(); int len = br.ReadInt32();
                        if (type == 5)
                        {
                            string j = Encoding.UTF8.GetString(br.ReadBytes(len));
                            int i = j.IndexOf("\"slow_ms\":", StringComparison.Ordinal);
                            if (i >= 0)
                            {
                                int s = i + 10, e = s;
                                while (e < j.Length && (char.IsDigit(j[e]) || j[e] == '.')) e++;
                                if (float.TryParse(j.Substring(s, e - s), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) && v > 0) return v;
                            }
                            return 0f;
                        }
                        fs.Position += len;
                    }
                }
            }
            catch (Exception) { }
            return 0f;
        }

        public static void Export(string session, float slowMs, int depth, float minMs)
        {
            string rawDir = Path.Combine(session, "raw");
            var files = Directory.Exists(rawDir) ? Directory.GetFiles(rawDir, "*.raw").OrderBy(f => f, StringComparer.Ordinal).ToArray() : new string[0];
            if (files.Length == 0) { Debug.LogWarning("[PortTest] perf-export: no .raw files in " + rawDir); return; }
            if (slowMs <= 0f) slowMs = SlowFromSession(session);
            if (slowMs <= 0f) slowMs = 16.7f;
            RaiseHistory();
            string outDir = Path.Combine(session, "raw_export");
            Directory.CreateDirectory(outDir);
            int slowFrames = 0, frames = 0;
            using (var csv = new StreamWriter(Path.Combine(outDir, "frames.csv"), false, new UTF8Encoding(false)))
            using (var txt = new StreamWriter(Path.Combine(outDir, "slow_frames.txt"), false, new UTF8Encoding(false)))
            using (var jsl = new StreamWriter(Path.Combine(outDir, "slow_frames.jsonl"), false, new UTF8Encoding(false)))
            {
                csv.WriteLine("segment,profiler_frame,frame,frame_ms,start_ns,threads");
                txt.WriteLine($"perf-export of {files.Length} segment(s); slow threshold {slowMs:0.0} ms; depth {depth}; items >= {minMs:0.##} ms");
                foreach (var file in files)
                {
                    string seg = Path.GetFileNameWithoutExtension(file);
                    ProfilerDriver.ClearAllFrames();
                    if (!ProfilerDriver.LoadProfile(file, false)) { txt.WriteLine($"== {seg}: could not load"); continue; }
                    int first = ProfilerDriver.firstFrameIndex, last = ProfilerDriver.lastFrameIndex;
                    txt.WriteLine($"== {seg}: profiler frames {first}..{last}");
                    for (int fi = first; fi <= last && fi >= 0; fi++)
                    {
                        float ms; ulong startNs; long ourFrame = -1; int threads = 0;
                        using (var main = ProfilerDriver.GetRawFrameDataView(fi, 0))
                        {
                            if (main == null || !main.valid) continue;
                            ms = main.frameTimeMs; startNs = main.frameStartTimeNs;
                            try
                            {
                                var md = main.GetFrameMetaData<long>(FrameGuid, 0);
                                if (md.IsCreated && md.Length > 0) ourFrame = md[0];
                            }
                            catch (Exception) { }
                        }
                        for (int t = 0; t < 256; t++)
                        {
                            using (var v = ProfilerDriver.GetRawFrameDataView(fi, t)) { if (v == null || !v.valid) break; }
                            threads++;
                        }
                        frames++;
                        csv.WriteLine(string.Join(",", seg, fi.ToString(CultureInfo.InvariantCulture), ourFrame.ToString(CultureInfo.InvariantCulture),
                            ms.ToString("0.###", CultureInfo.InvariantCulture), startNs.ToString(CultureInfo.InvariantCulture), threads.ToString(CultureInfo.InvariantCulture)));
                        if (ms < slowMs) continue;
                        slowFrames++;
                        var j = new StringBuilder();
                        j.Append("{\"segment\":").Append(Q(seg)).Append(",\"profiler_frame\":").Append(fi).Append(",\"frame\":").Append(ourFrame)
                         .Append(",\"frame_ms\":").Append(N(ms)).Append(",\"threads\":[");
                        txt.WriteLine($"-- {seg} profiler frame {fi} (our frame {ourFrame}): {ms:0.00} ms");
                        bool wroteThread = false;
                        for (int t = 0; t < threads; t++)
                        {
                            using (var h = ProfilerDriver.GetHierarchyFrameDataView(fi, t, HierarchyFrameDataView.ViewModes.MergeSamplesWithTheSameName, HierarchyFrameDataView.columnTotalTime, false))
                            {
                                if (h == null || !h.valid) continue;
                                bool isMain = t == 0;
                                var items = new List<(int depth, string name, float total, float self, float calls, float gc)>();
                                Walk(h, h.GetRootItemID(), 0, isMain ? depth : 3, isMain ? minMs : Math.Max(minMs, 0.5f), items);
                                if (items.Count == 0) continue;
                                string tn = h.threadGroupName + "/" + h.threadName;
                                txt.WriteLine($"   [{tn}]");
                                foreach (var it in items)
                                    txt.WriteLine($"   {new string(' ', 2 * it.depth)}{it.name}  total {it.total:0.00}  self {it.self:0.00}  calls {it.calls:0}{(it.gc > 0 ? $"  gc {it.gc / 1024f:0.0} KB" : "")}");
                                if (wroteThread) j.Append(',');
                                wroteThread = true;
                                j.Append("{\"thread\":").Append(Q(tn)).Append(",\"items\":[");
                                for (int k = 0; k < items.Count; k++)
                                {
                                    var it = items[k];
                                    if (k > 0) j.Append(',');
                                    j.Append("[").Append(it.depth).Append(',').Append(Q(it.name)).Append(',').Append(N(it.total)).Append(',').Append(N(it.self)).Append(',').Append(N(it.calls)).Append(',').Append(N(it.gc)).Append(']');
                                }
                                j.Append("]}");
                            }
                        }
                        j.Append("]}");
                        jsl.WriteLine(j.ToString());
                    }
                }
                ProfilerDriver.ClearAllFrames();
            }
            Debug.Log($"[PortTest] perf-export: {frames} frames, {slowFrames} slow (>= {slowMs:0.0} ms) -> {outDir}");
        }

        static void Walk(HierarchyFrameDataView h, int id, int d, int maxDepth, float minMs, List<(int, string, float, float, float, float)> outItems)
        {
            var children = new List<int>();
            h.GetItemChildren(id, children);
            foreach (var c in children)
            {
                float total = h.GetItemColumnDataAsFloat(c, HierarchyFrameDataView.columnTotalTime);
                if (total < minMs) continue;
                outItems.Add((d, h.GetItemName(c), total, h.GetItemColumnDataAsFloat(c, HierarchyFrameDataView.columnSelfTime),
                    h.GetItemColumnDataAsFloat(c, HierarchyFrameDataView.columnCalls), h.GetItemColumnDataAsFloat(c, HierarchyFrameDataView.columnGcMemory)));
                if (d + 1 < maxDepth) Walk(h, c, d + 1, maxDepth, minMs, outItems);
            }
        }

        static string N(float v) => float.IsNaN(v) || float.IsInfinity(v) ? "null" : v.ToString("0.###", CultureInfo.InvariantCulture);
        static string Q(string s)
        {
            var sb = new StringBuilder("\"");
            foreach (char ch in s ?? "")
            {
                if (ch == '"' || ch == '\\') sb.Append('\\').Append(ch);
                else if (ch < 0x20) sb.Append("\\u").Append(((int)ch).ToString("x4"));
                else sb.Append(ch);
            }
            return sb.Append('"').ToString();
        }
    }
}
