using System.IO;
using UnityEditor;
using UnityEngine;

namespace PortTest.Editor
{
    // The game's content uses components from XR Interaction Toolkit's "Starter Assets" sample (assembly
    // Unity.XR.Interaction.Toolkit.Samples.StarterAssets) - e.g. XRPokeFollowAffordance on the wrist menu's / panels'
    // prev / next buttons (the press-in animation). A sample is not part of the package until imported, so those
    // components came up "The referenced script ... is missing". Copies the sample's asmdef + Scripts (no scenes,
    // models or materials: content references the classes by assembly + class name) from the installed XRI package.
    public static class XriStarterAssetsImport
    {
        const string Dest = "Assets/Samples/XRIStarterAssets";

        public static void Apply()
        {
            var info = UnityEditor.PackageManager.PackageInfo.FindForAssetPath("Packages/com.unity.xr.interaction.toolkit");
            if (info == null) { Debug.LogWarning("[PortTest] XRI package not found - Starter Assets not imported"); return; }
            string src = Path.Combine(info.resolvedPath, "Samples~", "Starter Assets");
            if (!Directory.Exists(src)) { Debug.LogWarning("[PortTest] XRI Starter Assets sample not found in " + info.resolvedPath); return; }
            if (File.Exists(Path.Combine(Dest, "StarterAssets.asmdef"))) return;
            Directory.CreateDirectory(Path.Combine(Dest, "Scripts"));
            File.Copy(Path.Combine(src, "StarterAssets.asmdef"), Path.Combine(Dest, "StarterAssets.asmdef"), true);
            int n = 0;
            foreach (var f in Directory.GetFiles(Path.Combine(src, "Scripts"), "*.cs"))
            {
                File.Copy(f, Path.Combine(Dest, "Scripts", Path.GetFileName(f)), true);
                n++;
            }
            AssetDatabase.Refresh();
            Debug.Log($"[PortTest] XRI Starter Assets imported ({info.version}): {n} scripts -> {Dest}");
        }
    }
}
