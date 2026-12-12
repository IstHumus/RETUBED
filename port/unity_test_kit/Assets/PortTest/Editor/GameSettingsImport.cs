using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace PortTest.Editor
{
    // The game's own project settings, from the APK's globalgamemanagers (_analysis/asset_spike/gamesettings.py ->
    // Assets/PortTest/Editor/game_settings.json): layer names, tags, the physics layer-collision matrix and physics
    // parameters (gravity -5!), the fixed timestep (1/72 s). Without the matrix the player's character controller counts
    // its own hitboxes as ground (Collidable layers come from it) and climbs forever (T3 run 4, in the headset too).
    public static class GameSettingsImport
    {
        [System.Serializable]
        class Settings
        {
            public string build; public string[] layers; public string[] tags; public long[] matrix; public float[] gravity;
            public float fixedDeltaTime, maximumDeltaTime, bounceThreshold, sleepThreshold, defaultContactOffset;
            public int solverIterations, solverVelocityIterations;
            public bool queriesHitTriggers, queriesHitBackfaces, autoSyncTransforms, reuseCollisionCallbacks;
            public float maxDepenetrationVelocity, maxAngularSpeed;
        }

        const string Path = "Assets/PortTest/Editor/game_settings.json";

        public static void Apply()
        {
            if (!File.Exists(Path)) { Debug.LogWarning("[PortTest] no " + Path + " - game settings not applied"); return; }
            var s = JsonUtility.FromJson<Settings>(File.ReadAllText(Path));

            // layers and tags (TagManager); built-in layers 0,1,2,4,5 are fixed
            var tagManager = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/TagManager.asset")[0]);
            var layers = tagManager.FindProperty("layers");
            for (int i = 0; i < 32 && i < s.layers.Length; i++)
            {
                if (i == 0 || i == 1 || i == 2 || i == 4 || i == 5) continue;
                layers.GetArrayElementAtIndex(i).stringValue = s.layers[i] ?? "";
            }
            var tags = tagManager.FindProperty("tags");
            var have = Enumerable.Range(0, tags.arraySize).Select(i => tags.GetArrayElementAtIndex(i).stringValue).ToList();
            foreach (var t in s.tags.Where(t => !string.IsNullOrEmpty(t) && !have.Contains(t)))
            {
                tags.InsertArrayElementAtIndex(tags.arraySize);
                tags.GetArrayElementAtIndex(tags.arraySize - 1).stringValue = t;
            }
            tagManager.ApplyModifiedProperties();

            // physics (in the editor these setters write ProjectSettings/DynamicsManager.asset)
            for (int i = 0; i < 32; i++)
                for (int j = 0; j < 32; j++)
                    Physics.IgnoreLayerCollision(i, j, ((s.matrix[i] >> j) & 1) == 0);
            Physics.gravity = new Vector3(s.gravity[0], s.gravity[1], s.gravity[2]);
            Physics.bounceThreshold = s.bounceThreshold;
            Physics.sleepThreshold = s.sleepThreshold;
            Physics.defaultContactOffset = s.defaultContactOffset;
            Physics.defaultSolverIterations = s.solverIterations;
            Physics.defaultSolverVelocityIterations = s.solverVelocityIterations;
            Physics.queriesHitTriggers = s.queriesHitTriggers;
            Physics.queriesHitBackfaces = s.queriesHitBackfaces;
            Physics.autoSyncTransforms = s.autoSyncTransforms;
            Physics.reuseCollisionCallbacks = s.reuseCollisionCallbacks;
            Physics.defaultMaxDepenetrationVelocity = s.maxDepenetrationVelocity;
            Physics.defaultMaxAngularSpeed = s.maxAngularSpeed;

            // time (TimeManager)
            var time = new SerializedObject(AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/TimeManager.asset")[0]);
            var fixedStep = time.FindProperty("Fixed Timestep");
            if (fixedStep != null && fixedStep.propertyType == SerializedPropertyType.Float) fixedStep.floatValue = s.fixedDeltaTime;
            else if (fixedStep != null && fixedStep.FindPropertyRelative("m_Count") != null)
            {
                // Unity 6: a rational, m_Count ticks of m_Rate (141120000 / 1 per second)
                var rate = fixedStep.FindPropertyRelative("m_Rate");
                var num = rate?.FindPropertyRelative("m_Numerator"); var den = rate?.FindPropertyRelative("m_Denominator");
                double perSecond = (num != null && den != null && den.longValue != 0) ? (double)num.longValue / den.longValue : 141120000.0;
                fixedStep.FindPropertyRelative("m_Count").longValue = (long)System.Math.Round(s.fixedDeltaTime * perSecond);
            }
            var maxStep = time.FindProperty("Maximum Allowed Timestep");
            if (maxStep != null) maxStep.floatValue = s.maximumDeltaTime;
            time.ApplyModifiedProperties();
            time.Update();
            if (Mathf.Abs(Time.fixedDeltaTime - s.fixedDeltaTime) > 1e-5f) Time.fixedDeltaTime = s.fixedDeltaTime;
            AssetDatabase.SaveAssets();
            Debug.Log($"[PortTest] game settings ({s.build}) applied: layers, {s.tags.Length} tags, collision matrix, gravity {Physics.gravity}, fixed step {Time.fixedDeltaTime:F4}");
        }
    }
}
