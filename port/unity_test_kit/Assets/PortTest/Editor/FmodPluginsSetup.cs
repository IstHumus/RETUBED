using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using UnityEditor;
using UnityEngine;

namespace PortTest.Editor
{
    // The game's FMOD banks use DSP plugins: atmoky TrueSpatial (the spatializer) and Resonance Audio - the Quest APK
    // ships libatmokyTrueSpatial.so and libresonanceaudio.so. Their Windows DLLs are in the project
    // (Assets/Plugins/atmoky, the FMOD integration's platforms/win), but FMOD loads a dynamic plugin only when it is
    // listed in the FMOD settings; without them a bank that uses one fails with ERR_PLUGIN_MISSING ('Destructible'
    // was first, and the exception stopped every later bank from loading: no sound at all). Registers both on the
    // default platform (inherited by Windows). Reflection: the PortTest editor assembly does not reference FMODUnity.
    public static class FmodPluginsSetup
    {
        static readonly string[] Wanted = { "atmokyTrueSpatial", "resonanceaudio" };

        public static void Apply()
        {
            var settingsType = System.Type.GetType("FMODUnity.Settings, FMODUnity");
            var instance = settingsType?.GetProperty("Instance", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static)?.GetValue(null);
            var platform = settingsType?.GetField("DefaultPlatform", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(instance) as ScriptableObject;
            if (platform == null) { Debug.LogWarning("[PortTest] FMOD: no settings / default platform - plugins not registered"); return; }
            var props = platform.GetType().GetField("Properties", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(platform);
            var plugins = props?.GetType().GetField("Plugins")?.GetValue(props);
            if (plugins == null) { Debug.LogWarning("[PortTest] FMOD: platform has no Plugins property"); return; }
            var valueField = plugins.GetType().GetField("Value", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
            var hasValueField = plugins.GetType().GetField("HasValue", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
            var list = valueField?.GetValue(plugins) as IList ?? new List<string>();
            foreach (var w in Wanted) if (!list.Contains(w)) list.Add(w);
            valueField?.SetValue(plugins, list);
            hasValueField?.SetValue(plugins, true);
            EditorUtility.SetDirty(platform);
            if (instance is Object o) EditorUtility.SetDirty(o);
            AssetDatabase.SaveAssets();
            var names = new List<string>(); foreach (var x in list) names.Add(x.ToString());
            Debug.Log("[PortTest] FMOD dynamic plugins: " + string.Join(", ", names));
        }
    }
}
