using System;
using System.Reflection;
using UnityEngine;

namespace PortTest
{
    // PORT (port/REPAIRS.md #550) - NOT recovered code: the folder the game writes into, for the kit.
    //
    // The game's own helper is Footlong.PortCompat.RecompPaths (port/patches/550_RecompPaths.cs), compiled into
    // I2.Runtime: the lowest recovered assembly that all its users reference (no recovered assembly can reference the
    // kit). This assembly has no I2.Runtime reference (see StringsProbe), so it is found once by reflection.
    //   * Without RecompLauncher it is Application.persistentDataPath, as before.
    //   * Under RecompLauncher (RECOMPLAUNCHER_DATA set) it is <RECOMPLAUNCHER_DATA>\userdata, made at first use;
    //     `-recomp-userdata <folder>` names the folder directly.
    // In a game built before #550 the helper is missing and this is Application.persistentDataPath, which is then
    // where the game itself writes: the kit and the game always agree.
    public static class RecompPaths
    {
        static Func<string> game;
        static bool looked;

        public static string PersistentDataPath
        {
            get
            {
                if (!looked)
                {
                    looked = true;
                    try
                    {
                        var t = Type.GetType("Footlong.PortCompat.RecompPaths, I2.Runtime", false);
                        var getter = t?.GetProperty("PersistentDataPath", BindingFlags.Public | BindingFlags.Static)?.GetGetMethod();
                        if (getter != null)
                            game = (Func<string>)Delegate.CreateDelegate(typeof(Func<string>), getter);
                    }
                    catch (Exception e)
                    {
                        Debug.LogWarning("[Recomp] RecompPaths: the game's helper is not usable (" + e.Message + "); using Application.persistentDataPath");
                    }
                }
                return game != null ? game() : Application.persistentDataPath;
            }
        }
    }
}
