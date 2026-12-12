using System;
using UnityEngine;

namespace PortTest
{
    // The game's FMOD banks are encrypted: their sample data cannot be decoded without the key. FMOD Unity applies
    // Settings.EncryptionKey when RuntimeManager initializes; the project's FMOD settings carry no key (it must not be
    // committed or written anywhere), so in the game boot path the banks' metadata loaded (unencrypted) but every
    // event's sample data failed (vr2-vr4: events started, 0 channels, total silence). The test tools pass the key
    // in the PORTTEST_FMOD_KEY environment variable (child process only, tools/fmod_key.py); it is set in memory on
    // the settings object before anything touches FMOD. Never logged.
    public static class FmodKeyBoot
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Apply()
        {
            string key = Environment.GetEnvironmentVariable("PORTTEST_FMOD_KEY");
            if (string.IsNullOrEmpty(key))
            {
                Debug.LogWarning("[PortTest] FMOD: no PORTTEST_FMOD_KEY - the game's encrypted bank sample data will not play (start the player with tools/run_boot.py)");
                return;
            }
            FMODUnity.Settings.Instance.EncryptionKey = key;
            // every failing FMOD call reported to the log (RuntimeManager.ERROR_CALLBACK) - works with the release DLL
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-fmod-errors") >= 0)
                FMODUnity.Settings.Instance.EnableErrorCallback = true;
            Debug.Log("[PortTest] FMOD: bank key set from the environment (" + key.Length + " characters)");
        }
    }
}
