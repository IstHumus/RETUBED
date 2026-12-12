using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.UI;

namespace PortTest
{
    // -porttest-loopscroll: behavior checks of LoopScrollRect.Runtime recovered from the game (port/REPAIRS.md #180).
    // Builds its own vertical list on an overlay canvas: viewport 200 x 300, cells of preferred height 50 (LayoutElement)
    // in a VerticalLayoutGroup + ContentSizeFitter, a data source that writes the item index into each cell.
    // Oracles (independent of LoopScrollRect's code): the geometry of fixed 50-unit cells in a 300-unit viewport - the
    // cells shown carry consecutive indices, cover the viewport without a gap, are never more than the viewport holds
    // plus a small recycling margin, and the cell under the viewport's top edge is the one that position implies
    // (RefillCells(k) -> k; RefillCellsFromEnd() -> the last cell at the bottom; verticalNormalizedPosition 0.5 ->
    // floor(0.5 * (total height - viewport) / 50)); a list shorter than the viewport shows exactly its items.
    // Logs one line per failed check and "[PortTest] LoopScroll parity: N passed, M failed".
    public sealed class LoopScrollParity : MonoBehaviour, LoopScrollPrefabSource, LoopScrollDataSource
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-loopscroll") < 0) return;
            var go = new GameObject("PortTest.LoopScrollParity");
            DontDestroyOnLoad(go);
            go.AddComponent<LoopScrollParity>();
        }

        const float Cell = 50f, ViewW = 200f, ViewH = 300f;
        int passed, failed;
        readonly StringBuilder failures = new StringBuilder();
        GameObject template;
        RectTransform viewRect;
        LoopVerticalScrollRect scroll;
        int provided;

        sealed class CellIndex : MonoBehaviour { public int index = -1; }

        public GameObject GetObject(int index)
        {
            var go = Instantiate(template, scroll.content);
            go.SetActive(true);
            return go;
        }

        public void ReturnObject(Transform trans) { Destroy(trans.gameObject); }

        public void ProvideData(Transform transform, int idx)
        {
            provided++;
            transform.GetComponent<CellIndex>().index = idx;
            transform.name = "Cell" + idx;
        }

        IEnumerator Start()
        {
            Build();
            var tests = new (string, Func<IEnumerator>)[]
            {
                ("fill from start", FillFromStart), ("refill at 500", RefillMiddle), ("refill from end", RefillEnd),
                ("normalized position 0.5", Normalized), ("short list", ShortList),
            };
            foreach (var (name, run) in tests)
            {
                int f0 = failed;
                IEnumerator e = null;
                try { e = run(); } catch (Exception ex) { Fail(name, "threw " + ex.GetType().Name + ": " + ex.Message); }
                while (e != null)
                {
                    object cur;
                    try { if (!e.MoveNext()) break; cur = e.Current; }
                    catch (Exception ex) { Fail(name, "threw " + ex.GetType().Name + ": " + ex.Message + "\n" + ex.StackTrace); break; }
                    yield return cur;
                }
                Debug.Log($"[PortTest] LoopScroll parity: {name}: " + (failed == f0 ? "ok" : $"{failed - f0} failure(s)"));
            }
            Debug.Log($"[PortTest] LoopScroll parity: {passed} passed, {failed} failed" + (failed > 0 ? "\n" + failures : ""));
        }

        void Pass() { passed++; }
        void Fail(string what, string msg) { failed++; failures.AppendLine($"  FAIL {what}: {msg}"); Debug.LogWarning($"[PortTest] LoopScroll parity FAIL {what}: {msg}"); }
        void Check(string what, bool ok, string msg) { if (ok) Pass(); else Fail(what, msg); }

        void Build()
        {
            var canvasGo = new GameObject("PortTest.LoopScroll.Canvas", typeof(RectTransform), typeof(Canvas));
            canvasGo.transform.SetParent(transform, false);
            canvasGo.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;

            var scrollGo = new GameObject("Scroll", typeof(RectTransform));
            scrollGo.transform.SetParent(canvasGo.transform, false);
            viewRect = (RectTransform)scrollGo.transform;
            viewRect.anchorMin = viewRect.anchorMax = new Vector2(0.5f, 0.5f);
            viewRect.sizeDelta = new Vector2(ViewW, ViewH);

            var contentGo = new GameObject("Content", typeof(RectTransform), typeof(VerticalLayoutGroup), typeof(ContentSizeFitter));
            contentGo.transform.SetParent(scrollGo.transform, false);
            var content = (RectTransform)contentGo.transform;
            content.anchorMin = new Vector2(0f, 1f);
            content.anchorMax = new Vector2(1f, 1f);
            content.pivot = new Vector2(0.5f, 1f);          // what LoopScrollRect asserts for a vertical list
            content.sizeDelta = Vector2.zero;
            var vlg = contentGo.GetComponent<VerticalLayoutGroup>();
            vlg.spacing = 0f;
            vlg.childControlHeight = true; vlg.childControlWidth = true;
            vlg.childForceExpandHeight = false; vlg.childForceExpandWidth = true;
            contentGo.GetComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            template = new GameObject("CellTemplate", typeof(RectTransform), typeof(LayoutElement), typeof(CellIndex));
            template.transform.SetParent(transform, false);
            template.GetComponent<LayoutElement>().preferredHeight = Cell;
            template.SetActive(false);

            scroll = scrollGo.AddComponent<LoopVerticalScrollRect>();
            scroll.content = content;
            scroll.horizontal = false;
            scroll.vertical = true;
            scroll.movementType = LoopScrollRectBase.MovementType.Clamped;
            scroll.prefabSource = this;
            scroll.dataSource = this;
        }

        // the cells as the viewport sees them: (index, top, bottom) in the scroll rect's local space, top first
        List<(int index, float top, float bottom)> Cells()
        {
            var res = new List<(int, float, float)>();
            var corners = new Vector3[4];
            foreach (Transform t in scroll.content)
            {
                if (!t.gameObject.activeSelf) continue;
                var ci = t.GetComponent<CellIndex>();
                ((RectTransform)t).GetWorldCorners(corners);
                float top = viewRect.InverseTransformPoint(corners[1]).y, bottom = viewRect.InverseTransformPoint(corners[0]).y;
                res.Add((ci != null ? ci.index : -1, top, bottom));
            }
            res.Sort((a, b) => b.Item2.CompareTo(a.Item2));
            return res;
        }

        IEnumerator Settle()
        {
            yield return null;
            Canvas.ForceUpdateCanvases();
            yield return null;
            Canvas.ForceUpdateCanvases();
        }

        // shared checks: consecutive indices, no gap over the viewport, bounded count, the index at the viewport top
        void Layout(string what, int topIndex, int total)
        {
            var cells = Cells();
            float viewTop = viewRect.rect.yMax, viewBottom = viewRect.rect.yMin;
            Check(what + " cells", cells.Count > 0, "no cells");
            if (cells.Count == 0) return;
            bool consecutive = true;
            for (int i = 1; i < cells.Count; i++)
                if (cells[i].index != cells[i - 1].index + 1 || Math.Abs(cells[i].top - cells[i - 1].bottom) > 0.5f) consecutive = false;
            Check(what + " consecutive", consecutive, "cells " + Describe(cells));
            // the viewport's cells (+1 when not aligned) and, per side, the cells within LoopScrollRect's documented
            // recycling threshold ("expanded to at least 1.5 * itemSize")
            int fits = Mathf.CeilToInt(ViewH / Cell);
            int bound = fits + 1 + 2 * Mathf.CeilToInt(1.5f);
            Check(what + " count", cells.Count <= Math.Min(total, bound), $"{cells.Count} cells, at most {bound}: {Describe(cells)}");
            var atTop = cells.Find(c => c.top >= viewTop - 0.5f && c.bottom < viewTop - 0.5f);
            Check(what + " top cell", atTop.index == topIndex, $"cell at the top {atTop.index}, want {topIndex}: {Describe(cells)}");
            float shownBottom = cells[cells.Count - 1].bottom, shownTop = cells[0].top;
            bool covered = shownTop >= viewTop - 0.5f && (shownBottom <= viewBottom + 0.5f || cells[cells.Count - 1].index == total - 1);
            Check(what + " coverage", covered, $"cells span {shownTop:F1}..{shownBottom:F1}, viewport {viewTop:F1}..{viewBottom:F1}");
        }

        static string Describe(List<(int index, float top, float bottom)> cells)
        {
            var sb = new StringBuilder();
            foreach (var c in cells) sb.Append($"[{c.index} {c.top:F0}..{c.bottom:F0}]");
            return sb.ToString();
        }

        IEnumerator FillFromStart()
        {
            scroll.totalCount = 1000;
            provided = 0;
            scroll.RefillCells();
            yield return Settle();
            Check("fill provided", provided > 0, "ProvideData never called");
            Layout("fill", 0, 1000);
        }

        IEnumerator RefillMiddle()
        {
            scroll.RefillCells(500);
            yield return Settle();
            Layout("refill 500", 500, 1000);
        }

        IEnumerator RefillEnd()
        {
            scroll.RefillCellsFromEnd();
            yield return Settle();
            var cells = Cells();
            Check("from end last", cells.Count > 0 && cells[cells.Count - 1].index == 999, "cells " + Describe(cells));
            if (cells.Count > 0)
                Check("from end bottom", Math.Abs(cells[cells.Count - 1].bottom - viewRect.rect.yMin) <= 0.5f,
                      $"last cell bottom {cells[cells.Count - 1].bottom:F1}, viewport bottom {viewRect.rect.yMin:F1}");
            Layout("from end", 1000 - Mathf.CeilToInt(ViewH / Cell), 1000);
        }

        IEnumerator Normalized()
        {
            scroll.RefillCells();
            yield return Settle();
            scroll.verticalNormalizedPosition = 0.5f;
            yield return Settle();
            int want = Mathf.FloorToInt(0.5f * (1000 * Cell - ViewH) / Cell);
            Layout("normalized 0.5", want, 1000);
        }

        IEnumerator ShortList()
        {
            scroll.totalCount = 3;
            scroll.RefillCells();
            yield return Settle();
            var cells = Cells();
            Check("short count", cells.Count == 3, "cells " + Describe(cells));
            Check("short indices", cells.Count == 3 && cells[0].index == 0 && cells[2].index == 2, "cells " + Describe(cells));
        }
    }
}
