// Port-added (port/REPAIRS.md #355): OpenXR interaction profiles the Unity OpenXR package (1.16.1) does not ship:
// HTC Vive Cosmos, HTC Vive Focus 3, ByteDance PICO 4 and PICO Neo 3 controllers. Without suggested bindings for its
// own profile a runtime that cannot remap (a vendor PC runtime) would give the game no controller at all; runtimes that
// can remap (SteamVR, Virtual Desktop) keep presenting these controllers as Touch when the feature is off or its
// extension is missing. Component paths: OpenXR 1.1 specification, semantic_paths.adoc ("Provided by XR_VERSION_1_1";
// originally XR_HTC_vive_cosmos_controller_interaction, XR_HTC_vive_focus3_controller_interaction,
// XR_BD_controller_interaction). SteamVR advertises both XR_HTC_* extensions (bin/vrclient_x64.dll strings).
// Legacy usages follow Unity's Oculus Touch profile, so Footlong.Input reads them unchanged (x/a = PrimaryButton,
// y/b = SecondaryButton, thumbstick = Primary2DAxis, grip pose = Device, aim pose = Pointer).
// No Input System layout: the game reads the legacy XR devices only.
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR;
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features;
#if UNITY_EDITOR
using UnityEditor;
#endif

namespace PortTest.OpenXR
{
#if UNITY_EDITOR
    [UnityEditor.XR.OpenXR.Features.OpenXRFeature(UiName = "Port: PICO Neo 3 Controller Profile",
        BuildTargetGroups = new[] { BuildTargetGroup.Standalone },
        Company = "PortTest", Desc = "/interaction_profiles/bytedance/pico_neo3_controller for the PC port",
        OpenxrExtensionStrings = "XR_BD_controller_interaction", Version = "0.0.1",
        Category = UnityEditor.XR.OpenXR.Features.FeatureCategory.Interaction, FeatureId = featureId)]
#endif
    public class PortPicoNeo3Profile : PortControllerProfile
    {
        public const string featureId = "com.porttest.openxr.feature.input.piconeo3";
        protected override string ProfilePath => "/interaction_profiles/bytedance/pico_neo3_controller";
        protected override string ExtensionName => "XR_BD_controller_interaction";
        protected override string DeviceName => "PICO Neo3 Controller OpenXR (port)";
        protected override string Manufacturer => "ByteDance";
        protected override string MapName => "portpiconeo3";
        protected override Binding[] Bindings => Common(
            new Binding("menu", ActionType.Binary, "MenuButton", "/input/menu/click"),
            new Binding("primarytouched", ActionType.Binary, "PrimaryTouch", "/input/x/touch", Hand.Left),
            new Binding("primarytouched", ActionType.Binary, "PrimaryTouch", "/input/a/touch", Hand.Right),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/y/touch", Hand.Left),
            new Binding("secondarytouched", ActionType.Binary, "SecondaryTouch", "/input/b/touch", Hand.Right),
            new Binding("grip", ActionType.Axis1D, "Grip", "/input/squeeze/value"),
            new Binding("grippressed", ActionType.Binary, "GripButton", "/input/squeeze/click"),
            new Binding("triggertouched", ActionType.Binary, "TriggerTouch", "/input/trigger/touch"));
    }
}
