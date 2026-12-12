using UnityEngine.Rendering;

namespace PortTest.Editor
{
    // URP 17.3's URPReflectionProbeSettings does not declare isAvailableInPlayerBuild, so the graphics-settings
    // stripper drops it from player builds: GraphicsSettings.GetRenderPipelineSettings<URPReflectionProbeSettings>()
    // is null in our player and the game's ReflectionProbeLookup.UpdateProbes (Start) threw - no object was ever
    // given its reflection probe (the user saw "no reflections" on the gun). The game's own build evidently ships the
    // setting (its code reads it unconditionally). A stripper that declines removal keeps it in the player build.
    sealed class KeepReflectionProbeSettings : IRenderPipelineGraphicsSettingsStripper<URPReflectionProbeSettings>
    {
        public bool active => true;

        public bool CanRemoveSettings(URPReflectionProbeSettings settings) => false;
    }
}
