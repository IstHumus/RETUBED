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
    public abstract class PortControllerProfile : OpenXRInteractionFeature
    {
        protected enum Hand { Both, Left, Right }

        protected struct Binding
        {
            public string name, usage, path;
            public ActionType type;
            public Hand hand;
            public Binding(string name, ActionType type, string usage, string path, Hand hand = Hand.Both)
            {
                this.name = name; this.type = type; this.usage = usage; this.path = path; this.hand = hand;
            }
        }

        protected abstract string ProfilePath { get; }
        protected abstract string ExtensionName { get; }
        protected abstract string DeviceName { get; }
        protected abstract string Manufacturer { get; }
        protected abstract string MapName { get; }
        protected abstract Binding[] Bindings { get; }

        protected override bool OnInstanceCreate(ulong instance)   // base is protected internal in another assembly
        {
            if (!OpenXRRuntime.IsExtensionEnabled(ExtensionName))
            {
                Debug.Log($"[PortOpenXRProfiles] {ProfilePath}: {ExtensionName} not offered by the runtime - profile not suggested");
                return false;
            }
            return base.OnInstanceCreate(instance);
        }

        protected override void RegisterActionMapsWithRuntime()
        {
            var actions = new List<ActionConfig>();
            // group bindings by action name (an action may bind a left-only and a right-only path, e.g. x/click + a/click)
            var byName = new Dictionary<string, ActionConfig>();
            foreach (var b in Bindings)
            {
                if (!byName.TryGetValue(b.name, out var a))
                {
                    a = new ActionConfig
                    {
                        name = b.name,
                        localizedName = b.name,
                        type = b.type,
                        usages = new List<string> { b.usage },
                        bindings = new List<ActionBinding>(),
                    };
                    byName[b.name] = a;
                    actions.Add(a);
                }
                var ab = new ActionBinding { interactionPath = b.path, interactionProfileName = ProfilePath };
                if (b.hand == Hand.Left) ab.userPaths = new List<string> { UserPaths.leftHand };
                else if (b.hand == Hand.Right) ab.userPaths = new List<string> { UserPaths.rightHand };
                a.bindings.Add(ab);
            }
            AddActionMap(new ActionMapConfig
            {
                name = MapName,
                localizedName = DeviceName,
                desiredInteractionProfile = ProfilePath,
                manufacturer = Manufacturer,
                serialNumber = "",
                deviceInfos = new List<DeviceConfig>
                {
                    new DeviceConfig
                    {
                        characteristics = InputDeviceCharacteristics.HeldInHand | InputDeviceCharacteristics.TrackedDevice | InputDeviceCharacteristics.Controller | InputDeviceCharacteristics.Left,
                        userPath = UserPaths.leftHand
                    },
                    new DeviceConfig
                    {
                        characteristics = InputDeviceCharacteristics.HeldInHand | InputDeviceCharacteristics.TrackedDevice | InputDeviceCharacteristics.Controller | InputDeviceCharacteristics.Right,
                        userPath = UserPaths.rightHand
                    }
                },
                actions = actions
            });
        }

        // shared rows
        protected static Binding[] Common(params Binding[] extra)
        {
            var l = new List<Binding>
            {
                new Binding("primarybutton", ActionType.Binary, "PrimaryButton", "/input/x/click", Hand.Left),
                new Binding("primarybutton", ActionType.Binary, "PrimaryButton", "/input/a/click", Hand.Right),
                new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/y/click", Hand.Left),
                new Binding("secondarybutton", ActionType.Binary, "SecondaryButton", "/input/b/click", Hand.Right),
                new Binding("trigger", ActionType.Axis1D, "Trigger", "/input/trigger/value"),
                new Binding("triggerpressed", ActionType.Binary, "TriggerButton", "/input/trigger/click"),
                new Binding("thumbstick", ActionType.Axis2D, "Primary2DAxis", "/input/thumbstick"),
                new Binding("thumbstickclicked", ActionType.Binary, "Primary2DAxisClick", "/input/thumbstick/click"),
                new Binding("thumbsticktouched", ActionType.Binary, "Primary2DAxisTouch", "/input/thumbstick/touch"),
                new Binding("devicepose", ActionType.Pose, "Device", "/input/grip/pose"),
                new Binding("pointer", ActionType.Pose, "Pointer", "/input/aim/pose"),
                new Binding("haptic", ActionType.Vibrate, "Haptic", "/output/haptic"),
            };
            l.AddRange(extra);
            return l.ToArray();
        }
    }
}
