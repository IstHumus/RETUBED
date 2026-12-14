using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.VendOS.UI;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using ConfiguRApp = Footlong.VendOS.ConfiguR.ConfiguR;
using VendOSApp = Footlong.VendOS.VendOS;

namespace PortTest
{
    // -porttest-uiinput (Hub, desktop): RecompUiInput, the game's menus limited to the headset's controllers, on the
    // game's own EventSystem and whatever UI module it runs with (XRUIInputModule in the Hub; the Input System's
    // InputSystemUIInputModule is handled too), with made-up Input System devices (a gamepad and a mouse, made current
    // before each use, as a real device becomes current when it is used) and the Recomp tab's rows.
    //   switch      -pcvr-desktop-ui on lets the desktop devices in; off, anything else, or nothing keeps them out
    //   as 0.2.10   without the limit: a made-up mouse click at the point of the game window where the Window Mode row is
    //               seen through the menu's camera changes Window Mode (the player's report); the gamepad's stick on the
    //               selected Window Mode row moves it; the gamepad's south button on the selected VSync button presses it
    //   headset     the limit as with a headset in use. The probe has no headset, so it sets RecompUiInput.TestOverride =
    //               true, which stands in for the play-time condition (XRSettings.isDeviceActive); everything after that
    //               is the play-time code. The module: XRUIInputModule's mouse, touch, gamepad, and joystick input off,
    //               its XR input on, its XR interactors still registered (Input System module: its actions hold no desktop
    //               device); the same click, stick, and button change nothing; a switch turned on again by someone else
    //               is off again at the next poll
    //   no headset  TestOverride back to null: the real condition is false on the desktop and nothing is limited (the
    //               module's switches are back as they were)
    // The Input System is told to ignore the window's focus during the probe (made-up devices stay on in a background
    // window); everything is put back at the end. Logs "[PortTest] uiinput: <check>: PASS|FAIL ..." and
    // "[PortTest] uiinput: N passed, M failed".
    public sealed class RecompUiInputProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-uiinput") < 0) return;
            var go = new GameObject("PortTest.RecompUiInputProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompUiInputProbe>();
        }

        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] uiinput: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        // ---- the Input System and the XR Interaction Toolkit, by reflection (the kit references neither)
        static readonly Type tInputSystem = Type.GetType("UnityEngine.InputSystem.InputSystem, Unity.InputSystem", false);
        static readonly Type tGamepadState = Type.GetType("UnityEngine.InputSystem.LowLevel.GamepadState, Unity.InputSystem", false);
        static readonly Type tMouseState = Type.GetType("UnityEngine.InputSystem.LowLevel.MouseState, Unity.InputSystem", false);
        static readonly Type tInputDevice = Type.GetType("UnityEngine.InputSystem.InputDevice, Unity.InputSystem", false);
        static readonly Type tUiModule = Type.GetType("UnityEngine.InputSystem.UI.InputSystemUIInputModule, Unity.InputSystem", false);
        static readonly Type tXrUiModule = Type.GetType("UnityEngine.XR.Interaction.Toolkit.UI.XRUIInputModule, Unity.XR.Interaction.Toolkit", false);
        const BindingFlags Pub = BindingFlags.Public | BindingFlags.Instance;
        const uint SouthBit = 1u << 6;   // GamepadButton.South
        static readonly string[] Switches = { "enableMouseInput", "enableTouchInput", "enableGamepadInput", "enableJoystickInput" };

        static object Prop(object o, string name)
        {
            if (o == null) return null;
            try { return o.GetType().GetProperty(name, Pub)?.GetValue(o); } catch (Exception) { return null; }
        }

        static object AddDevice(string layout, string name)
        {
            try
            {
                var m = tInputSystem.GetMethod("AddDevice", new[] { typeof(string), typeof(string), typeof(string) });
                return m.Invoke(null, new object[] { layout, name, null });
            }
            catch (Exception ex) { Log($"adding a made-up {layout} threw {(ex.InnerException ?? ex)}"); return null; }
        }

        static void RemoveDevice(object device)
        {
            if (device == null) return;
            try { tInputSystem.GetMethod("RemoveDevice", new[] { tInputDevice }).Invoke(null, new[] { device }); }
            catch (Exception) { }
        }

        static void MakeCurrent(object device)
        {
            try { device?.GetType().GetMethod("MakeCurrent", Pub, null, Type.EmptyTypes, null)?.Invoke(device, null); }
            catch (Exception) { }
        }

        static void Queue(object device, Type stateType, Action<object> fill)
        {
            MakeCurrent(device);   // XRUIInputModule reads Mouse.current / Gamepad.current
            object state = Activator.CreateInstance(stateType);
            fill(state);
            var m = tInputSystem.GetMethods(BindingFlags.Public | BindingFlags.Static)
                .First(x => x.Name == "QueueStateEvent" && x.IsGenericMethodDefinition && x.GetParameters().Length == 3);
            m.MakeGenericMethod(stateType).Invoke(null, new[] { device, state, (object)(-1.0) });
        }

        static void SetField(object boxed, string field, object value) => boxed.GetType().GetField(field, Pub).SetValue(boxed, value);

        static void Pad(object pad, Vector2 stick, bool south) => Queue(pad, tGamepadState, s =>
        {
            SetField(s, "leftStick", stick);
            SetField(s, "buttons", south ? SouthBit : 0u);
        });

        static void MouseAt(object mouse, Vector2 pos, bool left) => Queue(mouse, tMouseState, s =>
        {
            SetField(s, "position", pos);
            SetField(s, "buttons", (ushort)(left ? 1 : 0));
        });

        // the devices of the controls an action (InputActionReference) is bound to now (Input System module)
        static List<object> Devices(object reference)
        {
            var list = new List<object>();
            if (Prop(Prop(reference, "action"), "controls") is IEnumerable controls)
                foreach (var c in controls)
                {
                    var d = Prop(c, "device");
                    if (d != null && !list.Contains(d)) list.Add(d);
                }
            return list;
        }

        static string Names(List<object> devices) => devices.Count == 0 ? "none" : string.Join(", ", devices.Select(d => (Prop(d, "name") ?? "?").ToString()));

        static int RegisteredInteractors(BaseInputModule m)
        {
            for (var t = m.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField("m_RegisteredInteractors", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
                if (f != null) return f.GetValue(m) is ICollection c ? c.Count : -1;
            }
            return -1;
        }

        static string SwitchText(BaseInputModule m) => string.Join(", ", Switches.Select(s => $"{s} {Prop(m, s)}")) + $", enableXRInput {Prop(m, "enableXRInput")}";

        static bool AllSwitches(BaseInputModule m, bool value) => Switches.All(s => Prop(m, s) is bool b && b == value);

        // ---- the menu (as RecompPsvr2Probe brings it up), on the Recomp tab
        VendOSApp vendOS;
        ConfiguRApp conf;

        IEnumerator BringUpMenu()
        {
            float t0 = Time.realtimeSinceStartup;
            while (vendOS == null && Time.realtimeSinceStartup - t0 < 20f)
            {
                foreach (var v in FindObjectsByType<VendOSApp>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    if (v != null && v.gameObject.scene.IsValid() && (vendOS == null || (v.gameObject.activeInHierarchy && !vendOS.gameObject.activeInHierarchy))) vendOS = v;
                if (vendOS == null) yield return null;
            }
            if (vendOS == null) yield break;
            for (var t = vendOS.transform; t != null; t = t.parent) if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
            if (!vendOS.enabled) vendOS.enabled = true;
            t0 = Time.realtimeSinceStartup;
            while ((vendOS.AllApps.Count == 0 || vendOS.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            if (vendOS.AllApps.Count == 0)
            {
                try { typeof(VendOSApp).GetMethod("Start", BindingFlags.Instance | BindingFlags.NonPublic)?.Invoke(vendOS, null); }
                catch (Exception ex) { Log("VendOS.Start threw: " + (ex.InnerException ?? ex).Message); }
                yield return null;
                yield return null;
            }
            if (vendOS.CurrentApp == null && vendOS.AllApps.Count > 0)
            {
                try { vendOS.NavigateHome(); } catch (Exception ex) { Log("NavigateHome threw: " + ex.Message); }
                yield return null;
                yield return null;
            }
            foreach (var a in vendOS.AllApps) if (a is ConfiguRApp c) conf = c;
            if (conf == null) yield break;
            try { vendOS.NavigateAppState(conf, null); }
            catch (Exception ex) { Log("opening Configure threw: " + ex.Message); }
            t0 = Time.realtimeSinceStartup;
            while (!conf.PortInitialized && Time.realtimeSinceStartup - t0 < 30f) yield return null;
            yield return Frames(3);
            try { vendOS.NavigateAppState(conf, new ConfiguRApp.SettingsAppState(RecompPage.Key)); }
            catch (Exception ex) { Log("opening the Recomp tab threw: " + ex.Message); }
            yield return Frames(3);
        }

        // ---- made-up input on the Recomp tab

        Slider slider;              // Window Mode
        VendOSToggle vsyncRow;      // VSync
        Transform canvasRoot;
        Vector3 canvasPos;
        Quaternion canvasRot;

        static int WindowMode => RecompSettings.Current.windowMode;

        static void SetWindowMode(int v)
        {
            if (RecompSettings.Current.windowMode == v) return;
            RecompSettings.Current.windowMode = v;
            RecompSettings.NotifyChanged(saveNow: true);
        }

        static void SetVSync(bool v)
        {
            if (RecompSettings.Current.vsync == v) return;
            RecompSettings.Current.vsync = v;
            RecompSettings.NotifyChanged(saveNow: true);
        }

        // the row placed 0.8 m in front of the menu's camera; a made-up mouse pressed and released where the other end
        // of the row is seen on the game window (the click that focuses the window, in the report)
        IEnumerator Click(object mouse, Action<string> result)
        {
            int was = WindowMode, target = was == 0 ? 2 : 0;
            var canvas = slider.GetComponentInParent<Canvas>();
            var cam = canvas != null && canvas.worldCamera != null ? canvas.worldCamera : Camera.main;
            if (canvas == null || cam == null || canvasRoot == null) { result("GAP: no canvas or camera"); yield break; }
            var area = slider.handleRect != null ? slider.handleRect.parent as RectTransform : slider.transform as RectTransform;
            Vector3 Point()
            {
                var r = area.rect;
                float n = slider.maxValue > slider.minValue ? (target - slider.minValue) / (slider.maxValue - slider.minValue) : 0f;
                if (slider.direction == Slider.Direction.RightToLeft) n = 1f - n;
                return area.TransformPoint(new Vector3(Mathf.Lerp(r.xMin, r.xMax, n), r.center.y, 0f));
            }
            Vector2 screen = default;
            string where = null;
            for (int i = 0; i < 12; i++)
            {
                // keep the row in front of the camera (the camera may move)
                canvasRoot.rotation = Quaternion.LookRotation(cam.transform.forward, cam.transform.up);
                canvasRoot.position += cam.transform.position + cam.transform.forward * 0.8f - Point();
                var sp = cam.WorldToScreenPoint(Point());
                screen = new Vector2(sp.x, sp.y);
                where = $"screen ({sp.x:F0}, {sp.y:F0}) of {Screen.width}x{Screen.height}, depth {sp.z:F2}, camera '{cam.name}'";
                MouseAt(mouse, screen + new Vector2(i % 2, 0f), false);   // moving: the module's pointer follows the mouse
                yield return null;
            }
            for (int i = 0; i < 4; i++) { MouseAt(mouse, screen, true); yield return null; }
            MouseAt(mouse, screen, false);
            yield return Frames(4);
            int now = WindowMode;
            result(now != was ? $"Window Mode {was} -> {now} ({where})" : null);
            if (now == was) Log($"click: nothing changed at {where}");
            EventSystem.current?.SetSelectedGameObject(null);
            SetWindowMode(was);
            yield return Frames(2);
        }

        // the stick held toward the other end of the selected Window Mode row for 1.5 s (navigation repeats; the row's
        // value moves in steps, or the selection moves on)
        IEnumerator Navigate(object pad, Action<string> result)
        {
            var es = EventSystem.current;
            int was = WindowMode;
            es.SetSelectedGameObject(slider.gameObject);
            yield return Frames(2);
            var selected = es.currentSelectedGameObject;
            Vector2 dir = was == 0 ? Vector2.right : Vector2.left;
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 1.5f)
            {
                Pad(pad, dir, false);
                yield return null;
            }
            Pad(pad, Vector2.zero, false);
            yield return Frames(3);
            var after = es.currentSelectedGameObject;
            int now = WindowMode;
            result(now != was ? $"Window Mode {was} -> {now}" : after != selected ? $"selection {(selected != null ? selected.name : "none")} -> {(after != null ? after.name : "none")}" : null);
            es.SetSelectedGameObject(null);
            SetWindowMode(was);
            yield return Frames(2);
        }

        // the VSync row's button that would switch it (persistent ToggleOn / ToggleOff call), else the row's own button
        Button SubmitTarget(bool turnOn)
        {
            string want = turnOn ? "ToggleOn" : "ToggleOff";
            foreach (var b in vsyncRow.GetComponentsInChildren<Button>(true))
                for (int i = 0; i < b.onClick.GetPersistentEventCount(); i++)
                    if (b.onClick.GetPersistentMethodName(i) == want) return b;
            return vsyncRow.GetComponent<Button>();
        }

        // the south button pressed and released with that button selected (submit)
        IEnumerator Submit(object pad, Action<string> result)
        {
            var es = EventSystem.current;
            bool was = RecompSettings.Current.vsync;
            var target = SubmitTarget(!was);
            if (target == null) { result("GAP: no button on the VSync row"); yield break; }
            es.SetSelectedGameObject(target.gameObject);
            Pad(pad, Vector2.zero, false);
            yield return Frames(3);
            for (int i = 0; i < 3; i++) { Pad(pad, Vector2.zero, true); yield return null; }
            Pad(pad, Vector2.zero, false);
            yield return Frames(4);
            bool now = RecompSettings.Current.vsync;
            result(now != was ? $"VSync {was} -> {now} (button '{target.name}')" : null);
            if (now == was) Log($"submit: nothing changed (button '{target.name}', selected {(es.currentSelectedGameObject != null ? es.currentSelectedGameObject.name : "none")})");
            es.SetSelectedGameObject(null);
            SetVSync(was);
            yield return Frames(2);
        }

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Camera.main == null && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            yield return Wait(4f);

            Check("switch: -pcvr-desktop-ui on lets the desktop devices in; off, anything else, or nothing keeps them out",
                !RecompUiInput.ParseSwitch(new[] { "game.exe", "-pcvr-desktop-ui", "on" }) && !RecompUiInput.ParseSwitch(new[] { "-PCVR-Desktop-UI", "ON" })
                && !RecompUiInput.ParseSwitch(new[] { "-pcvr-desktop-ui" }) && !RecompUiInput.ParseSwitch(new[] { "-pcvr-desktop-ui", "-other" })
                && RecompUiInput.ParseSwitch(new[] { "-pcvr-desktop-ui", "off" }) && RecompUiInput.ParseSwitch(new[] { "game.exe" }) && RecompUiInput.ParseSwitch(null),
                "on / ON / alone / before another switch: in; off / absent / none: out");

            if (tInputSystem == null || tGamepadState == null || tMouseState == null)
            {
                Check("setup: the Input System", false, "its types are not there");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            yield return BringUpMenu();
            var es = EventSystem.current;
            BaseInputModule module = es != null ? es.currentInputModule : null;
            if (module == null && es != null) module = es.GetComponent<BaseInputModule>();
            bool xrUi = module != null && tXrUiModule != null && tXrUiModule.IsInstanceOfType(module);
            bool isUi = module != null && tUiModule != null && tUiModule.IsInstanceOfType(module);
            RecompPage.Page page = null;
            foreach (var p in RecompPage.Pages) if (p.Key == RecompPage.Key && p.Alive) page = p;
            slider = page != null && page.WindowMode != null ? page.WindowMode.GetComponentInChildren<Slider>(true) : null;
            vsyncRow = page != null ? page.VSync : null;
            Log($"setup: EventSystem {(es != null ? es.name : "none")}, its module {(module != null ? module.GetType().Name : "none")} ({(module != null ? SwitchText(module) : "")}; " +
                $"XR interactors registered {(module != null ? RegisteredInteractors(module) : -1)}), menu {(conf != null)}, Window Mode row {(slider != null && slider.isActiveAndEnabled)}, VSync row {(vsyncRow != null && vsyncRow.isActiveAndEnabled)}; " +
                $"headset in use {RecompUiInput.HeadsetInUse}; devices: {RecompUiInput.DeviceList}");
            if (es == null || !(xrUi || isUi) || slider == null || !slider.isActiveAndEnabled || vsyncRow == null)
            {
                Check("setup: the game's EventSystem, its UI module, and the Recomp tab's rows in an open menu", false, "missing (see the setup line)");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            var cv = slider.GetComponentInParent<Canvas>();
            canvasRoot = cv != null ? cv.rootCanvas.transform : null;
            if (canvasRoot != null) { canvasPos = canvasRoot.position; canvasRot = canvasRoot.rotation; }
            int interactors = RegisteredInteractors(module);
            var switchesBefore = Switches.Select(s => Prop(module, s)).ToArray();

            // the window's focus is ignored while the probe runs (made-up devices stay on in a background window)
            object settings = tInputSystem.GetProperty("settings", BindingFlags.Public | BindingFlags.Static)?.GetValue(null);
            var pBackground = settings?.GetType().GetProperty("backgroundBehavior");
            object background = pBackground?.GetValue(settings);
            try { pBackground?.SetValue(settings, Enum.Parse(pBackground.PropertyType, "IgnoreFocus")); }
            catch (Exception ex) { Log("background behavior not set: " + ex.Message); }

            object pad = AddDevice("Gamepad", "PortTestGamepad");
            object mouse = AddDevice("Mouse", "PortTestMouse");
            yield return Frames(5);
            int startMode = WindowMode;
            bool startVSync = RecompSettings.Current.vsync;

            // ---- as 0.2.10: no limit
            RecompUiInput.TestOverride = false;
            RecompUiInput.PollNow();
            yield return Frames(3);
            string clickBefore = null, navBefore = null, submitBefore = null;
            if (mouse != null) yield return Click(mouse, r => clickBefore = r);
            bool clickReproduced = clickBefore != null && !clickBefore.StartsWith("GAP");
            Check("as 0.2.10: a made-up mouse click on the game window presses the Window Mode row seen through the camera (the report)",
                clickReproduced, clickBefore ?? "nothing changed");
            if (pad != null) yield return Navigate(pad, r => navBefore = r);
            Check("as 0.2.10: the made-up gamepad's stick moves the selected Window Mode row", navBefore != null, navBefore ?? "nothing moved");
            if (pad != null) yield return Submit(pad, r => submitBefore = r);
            bool submitReproduced = submitBefore != null && !submitBefore.StartsWith("GAP");
            Check("as 0.2.10: the made-up gamepad's south button presses the selected VSync button", submitReproduced, submitBefore ?? "nothing changed");

            // ---- a headset in use: TestOverride = true stands in for XRSettings.isDeviceActive (there is no headset here)
            RecompUiInput.TestOverride = true;
            RecompUiInput.PollNow();
            yield return Frames(3);
            if (xrUi)
                Check("headset: XRUIInputModule's mouse, touch, gamepad, and joystick input off; its XR input on; its XR interactors still registered",
                    RecompUiInput.Limited && AllSwitches(module, false) && Prop(module, "enableXRInput") is bool xin && xin && RegisteredInteractors(module) == interactors,
                    $"limited {RecompUiInput.Limited}; {SwitchText(module)}; XR interactors {RegisteredInteractors(module)} (were {interactors})");
            else
            {
                var desktop = new List<object>();
                foreach (var n in new[] { "point", "move", "submit", "leftClick" })
                    foreach (var d in Devices(Prop(module, n))) if (!RecompUiInput.IsXr(d) && !desktop.Contains(d)) desktop.Add(d);
                Check("headset: the Input System module's actions hold no desktop device", RecompUiInput.Limited && desktop.Count == 0, $"limited {RecompUiInput.Limited}; desktop devices: {Names(desktop)}");
            }
            string clickAfter = "not tried", navAfter = "not tried", submitAfter = "not tried";
            if (clickReproduced)
            {
                yield return Click(mouse, r => clickAfter = r);
                Check("headset: the same click changes nothing", clickAfter == null, clickAfter ?? "nothing changed");
            }
            else Log("headset: the click: GAP (it did not reach the row without the limit either)");
            if (pad != null) yield return Navigate(pad, r => navAfter = r);
            Check("headset: the same stick moves nothing", navAfter == null, navAfter ?? "nothing moved");
            if (submitReproduced)
            {
                yield return Submit(pad, r => submitAfter = r);
                Check("headset: the same south button presses nothing", submitAfter == null, submitAfter ?? "nothing changed");
            }
            else Log("headset: the south button: GAP (it did not press the button without the limit either)");
            if (xrUi)
            {
                module.GetType().GetProperty("enableMouseInput")?.SetValue(module, true);   // someone turns one on again
                RecompUiInput.PollNow();
                Check("headset: a switch turned on again is off again at the next poll", Prop(module, "enableMouseInput") is bool mi && !mi, SwitchText(module));
            }

            // ---- no headset, as in play: the real condition is false here, nothing is limited
            RecompUiInput.TestOverride = null;
            RecompUiInput.PollNow();
            yield return Frames(3);
            var switchesAfter = Switches.Select(s => Prop(module, s)).ToArray();
            Check("no headset: the real condition is false on the desktop and nothing is limited (the module as it was)",
                !RecompUiInput.HeadsetInUse && !RecompUiInput.Limited && (!xrUi || switchesAfter.SequenceEqual(switchesBefore)),
                $"headset in use {RecompUiInput.HeadsetInUse}; limited {RecompUiInput.Limited}; {SwitchText(module)}");

            // back as found
            RemoveDevice(pad);
            RemoveDevice(mouse);
            try { if (pBackground != null && background != null) pBackground.SetValue(settings, background); } catch (Exception) { }
            if (canvasRoot != null) { canvasRoot.position = canvasPos; canvasRoot.rotation = canvasRot; }
            SetWindowMode(startMode);
            SetVSync(startVSync);
            Log($"{passed} passed, {failed} failed");
        }
    }
}
