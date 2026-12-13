// RETUBED mod test: a small BepInEx 5 plugin for the self-test's "mods" probe (recomp/player/selftest.py --only mods).
// It is not part of the game or of a release. build_modtest.py compiles it against a game's Managed folder and
// BepInEx's core folder.
//
// What it checks, in the Hub (the probe starts the game there):
//   loaded       BepInEx loaded this plugin and ran its Awake
//   patched      both Harmony patches were applied
//   content      the prefix on Footlong.Content.ContentLoadManager.Initialize ran (the game's content start)
//   hub          the postfix on Footlong.HubMusicController.Start ran (a game object of the Hub, an instance method)
//   update       Unity called the plugin's Update 60 times
// When all have passed, or after Deadline seconds, it logs one line through BepInEx (LogOutput.log and the game's log):
//   mods: N passed, M failed
// with a line per failed check before it.
using System;
using System.Collections.Generic;
using BepInEx;
using HarmonyLib;
using UnityEngine;

[BepInPlugin("retubed.modtest", "RETUBED ModTest", "1.0.0")]
public class ModTest : BaseUnityPlugin
{
    const float Deadline = 150f;          // seconds after the plugin loaded
    static BepInEx.Logging.ManualLogSource log;
    static bool contentInit, hubMusic;
    int patched, updates;
    float began;
    bool said;

    void Awake()
    {
        log = Logger;
        began = Time.realtimeSinceStartup;
        Logger.LogInfo("loaded: Unity " + Application.unityVersion + ", CLR " + Environment.Version);
        var harmony = new Harmony("retubed.modtest");
        patched += Patch(harmony, "Footlong.Content.ContentLoadManager", "Initialize", "BeforeContentInit", true);
        patched += Patch(harmony, "Footlong.HubMusicController", "Start", "AfterHubMusicStart", false);
    }

    int Patch(Harmony harmony, string type, string method, string with, bool prefix)
    {
        try
        {
            var target = AccessTools.Method(AccessTools.TypeByName(type), method);
            if (target == null) { Logger.LogError("not found: " + type + "." + method); return 0; }
            var patch = new HarmonyMethod(typeof(ModTest), with);
            if (prefix) harmony.Patch(target, prefix: patch);
            else harmony.Patch(target, postfix: patch);
            Logger.LogInfo("patched " + type + "." + method + (prefix ? " (prefix)" : " (postfix)"));
            return 1;
        }
        catch (Exception e)
        {
            Logger.LogError("patching " + type + "." + method + " failed: " + e);
            return 0;
        }
    }

    static void BeforeContentInit(string contentPath, string[] allowedModules)
    {
        contentInit = true;
        log.LogInfo("prefix ContentLoadManager.Initialize: " + contentPath + ", modules "
                    + (allowedModules == null ? "(none)" : string.Join(",", allowedModules)));
    }

    static void AfterHubMusicStart(object __instance)
    {
        hubMusic = true;
        log.LogInfo("postfix HubMusicController.Start on " + __instance);
    }

    void Update()
    {
        updates++;
        if (said) return;
        bool all = patched == 2 && contentInit && hubMusic && updates >= 60;
        if (!all && Time.realtimeSinceStartup - began < Deadline) return;
        said = true;
        var checks = new List<KeyValuePair<string, bool>>
        {
            new KeyValuePair<string, bool>("loaded", true),
            new KeyValuePair<string, bool>("patched", patched == 2),
            new KeyValuePair<string, bool>("content", contentInit),
            new KeyValuePair<string, bool>("hub", hubMusic),
            new KeyValuePair<string, bool>("update", updates >= 60),
        };
        int pass = 0, fail = 0;
        foreach (var c in checks)
        {
            if (c.Value) pass++;
            else { fail++; Logger.LogError("check failed: " + c.Key); }
        }
        Logger.LogMessage("mods: " + pass + " passed, " + fail + " failed");
    }
}
