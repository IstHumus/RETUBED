using System;
using System.Collections;
using System.Reflection;
using System.Text;
using UnityEngine;

namespace PortTest
{
    // -porttest-technie: TechniePhysicsCreator recovered from the game (port/REPAIRS.md #150-#151).
    // At run time the game only lets Unity construct this assembly's objects from content (HullData: 116 assets,
    // PaintingData: 5, RigidColliderCreator: 5 components, content census in _analysis/work/technie); nothing calls it.
    //  1. Constructors / field initializers against constants read straight from the machine code (not from the
    //     recovered source): PaintingData() 0x9195BF4 (activeHull/faceThickness one 8-byte store 0x3DCCCCCDFFFFFFFF,
    //     autoHullPreset/lastVhacdPreset 1), VhacdParameters() 0x91A5B90 (three 16-byte literals at 0x1A10210,
    //     0x1A0E510, 0x1A0DC70, maxConvexHulls 0x400, projectHullVertices 1), Rigid.Hull() 0x91AAA90 (literal
    //     '<unnamed hull>', colour fmov #1.0 x4, inflationAmount 0x3C23D70A, (boxFitMethod, maxPlanes) = (1, 255) at
    //     0x19AC5E0, autoMeshes new Mesh[0], collisionSphere not set), Hash160() 0x91908C0 (data = new byte[0]),
    //     HullData() / RigidColliderCreator() = base constructor only.
    //  2. After each scene load: how many HullData / PaintingData / RigidColliderCreator objects are loaded, and that
    //     every loaded PaintingData has its serialized hulls (its type tree in content lists them).
    // Reflection only (no assembly reference needed). Logs "[PortTest] Technie: N passed, M failed" and a content line.
    public sealed class TechnieProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-technie") < 0) return;
            var go = new GameObject("PortTest.TechnieProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<TechnieProbe>();
        }

        int passed, failed;
        readonly StringBuilder failures = new StringBuilder();

        void Check(string what, bool ok, object got = null)
        {
            if (ok) { passed++; return; }
            failed++;
            failures.Append("\n  FAIL ").Append(what).Append(got != null ? " (got " + got + ")" : "");
        }

        static Type T(string name) => Type.GetType("Technie.PhysicsCreator." + name + ", TechniePhysicsCreator");
        static object F(object o, string field) =>
            o.GetType().GetField(field, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic).GetValue(o);
        static uint Bits(object f) => BitConverter.ToUInt32(BitConverter.GetBytes((float)f), 0);

        IEnumerator Start()
        {
            Type hullData = T("HullData"), painting = T("PaintingData"), creator = T("RigidColliderCreator");
            Type hull = T("Rigid.Hull"), hash = T("Hash160"), vhacd = T("VhacdParameters");
            Check("types present", hullData != null && painting != null && creator != null && hull != null && hash != null && vhacd != null);
            if (failed == 0)
            {
                ScriptableObject hd = null, pd = null;
                try { hd = ScriptableObject.CreateInstance(hullData); } catch (Exception e) { Check("HullData()", false, e.GetType().Name); }
                Check("HullData()", hd != null);
                try { pd = ScriptableObject.CreateInstance(painting); } catch (Exception e) { Check("PaintingData()", false, e.GetType().Name); }
                if (pd != null)
                {
                    Check("PaintingData.activeHull == -1", (int)F(pd, "activeHull") == -1, F(pd, "activeHull"));
                    Check("PaintingData.faceThickness bits 0x3DCCCCCD", Bits(F(pd, "faceThickness")) == 0x3DCCCCCDu, Bits(F(pd, "faceThickness")).ToString("X8"));
                    Check("PaintingData.hulls empty list", F(pd, "hulls") is IList l && l.Count == 0);
                    Check("PaintingData.autoHullPreset == 1", Convert.ToInt32(F(pd, "autoHullPreset")) == 1);
                    Check("PaintingData.lastVhacdPreset == 1", Convert.ToInt32(F(pd, "lastVhacdPreset")) == 1);
                    object v = F(pd, "vhacdParams");
                    Check("PaintingData.vhacdParams set", v != null);
                    if (v != null)
                    {
                        uint[] want = { 0x3A83126Fu, 0x3D4CCCCDu, 0x3D4CCCCDu, 0x38D1B717u };   // 0x1A10210
                        string[] fs = { "concavity", "alpha", "beta", "minVolumePerCH" };
                        for (int i = 0; i < 4; i++) Check("VhacdParameters." + fs[i], Bits(F(v, fs[i])) == want[i], Bits(F(v, fs[i])).ToString("X8"));
                        string[] us = { "resolution", "maxNumVerticesPerCH", "planeDownsampling", "convexhullDownsampling", "pca", "mode", "convexhullApproximation", "oclAcceleration", "maxConvexHulls" };
                        uint[] uw = { 100000, 64, 4, 4, 0, 0, 1, 0, 1024 };                       // 0x1A0E510, 0x1A0DC70, 0x400
                        for (int i = 0; i < us.Length; i++) Check("VhacdParameters." + us[i], (uint)F(v, us[i]) == uw[i], F(v, us[i]));
                        Check("VhacdParameters.projectHullVertices", (bool)F(v, "projectHullVertices"));
                    }
                }
                object h = Activator.CreateInstance(hull);
                Check("Hull.name", (string)F(h, "name") == "<unnamed hull>", F(h, "name"));
                Check("Hull.isVisible", (bool)F(h, "isVisible"));
                Check("Hull.type == ConvexHull(1)", Convert.ToInt32(F(h, "type")) == 1);
                Check("Hull.colour == (1,1,1,1)", (Color)F(h, "colour") == new Color(1f, 1f, 1f, 1f), F(h, "colour"));
                Check("Hull.inflationAmount bits 0x3C23D70A", Bits(F(h, "inflationAmount")) == 0x3C23D70Au);
                Check("Hull.boxFitMethod == 1", Convert.ToInt32(F(h, "boxFitMethod")) == 1);
                Check("Hull.maxPlanes == 255", (int)F(h, "maxPlanes") == 255);
                Check("Hull.selectedFaces empty", F(h, "selectedFaces") is IList a && a.Count == 0);
                Check("Hull.cachedTriangleVertices empty", F(h, "cachedTriangleVertices") is IList b && b.Count == 0);
                Check("Hull.autoMeshes length 0", F(h, "autoMeshes") is Array m && m.Length == 0);
                Check("Hull.collisionSphere null", F(h, "collisionSphere") == null);
                object hs = Activator.CreateInstance(hash);
                Check("Hash160().data length 0", F(hs, "data") is byte[] d && d.Length == 0);
                var go = new GameObject("PortTest.TechnieCreator");
                Component c = null;
                try { c = go.AddComponent(creator); } catch (Exception e) { Check("RigidColliderCreator()", false, e.GetType().Name); }
                Check("RigidColliderCreator() hullMapping null", c != null && F(c, "hullMapping") == null);
                Destroy(go);
                if (hd != null) Destroy(hd);
                if (pd != null) Destroy(pd);
            }
            Debug.Log("[PortTest] Technie: " + passed + " passed, " + failed + " failed" + failures);
            if (hullData == null) yield break;
            string last = null;
            while (true)
            {
                string scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
                if (scene != last)
                {
                    last = scene;
                    yield return new WaitForSeconds(5f);
                    var hds = Resources.FindObjectsOfTypeAll(hullData);
                    var pds = Resources.FindObjectsOfTypeAll(painting);
                    var rcs = Resources.FindObjectsOfTypeAll(creator);
                    int withHulls = 0;
                    foreach (var p in pds) if (F(p, "hulls") is IList l && l.Count > 0) withHulls++;
                    Debug.Log("[PortTest] Technie content (" + scene + "): HullData " + hds.Length + ", PaintingData " + pds.Length +
                              " (" + withHulls + " with serialized hulls), RigidColliderCreator " + rcs.Length);
                }
                yield return new WaitForSeconds(2f);
            }
        }
    }
}
