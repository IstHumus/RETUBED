using System;
using Footlong.PROcclusion;
using UnityEngine;

namespace PortTest
{
    // -porttest-occlusion-stats: every 2 s, what the game's portal occlusion (PROcclusionWorld, REPAIRS #130) decided:
    // the camera's room, rooms marked visible / total, occludables whose renderers it forced off / total, and the main
    // camera's position, and the camera room's portals. "[PortTest] occlusion: ..."
    // -porttest-occlusion-open (with it): holds every portal open, so the traversal through portals can be checked
    public sealed class OcclusionStats : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-occlusion-stats") < 0) return;
            var go = new GameObject("PortTest.OcclusionStats");
            DontDestroyOnLoad(go);
            go.AddComponent<OcclusionStats>();
        }

        float next;
        int reported;

        static readonly bool OpenAll = Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-occlusion-open") >= 0;

        void LateUpdate()
        {
            if (OpenAll)
                foreach (var p in FindObjectsByType<PROcclusionPortal>(FindObjectsSortMode.None)) p.closed = false;
            if (Time.unscaledTime < next) return;
            next = Time.unscaledTime + 2f;
            var rooms = PROcclusionRoom.rooms;
            if (rooms == null || rooms.Count == 0) return;
            int visibleRooms = 0;
            foreach (var r in rooms) if (r != null && r.visible) visibleRooms++;
            int occl = 0, hidden = 0;
            if (PROccludable.All != null)
                foreach (var o in PROccludable.All)
                {
                    if (o == null) continue;
                    occl++;
                    if (o.renderers != null && o.renderers.Count > 0 && o.renderers[0] != null && o.renderers[0].forceRenderingOff) hidden++;
                }
            string cam = "-";
            foreach (var c in FindObjectsByType<PROcclusionCamera>(FindObjectsSortMode.None))
                cam = c.currentRoom != null ? $"{c.currentRoom.name} (#{c.currentRoom.index})" : "none";
            var main = Camera.main;
            Debug.Log($"[PortTest] occlusion: camera room {cam}, rooms visible {visibleRooms}/{rooms.Count}, occludables hidden {hidden}/{occl}, camera at {(main != null ? main.transform.position.ToString("F1") : "-")}");
            // the camera room's portals: closed, the rooms they join (visible?), their center in the view
            PROcclusionRoom camRoom = null;
            foreach (var c in FindObjectsByType<PROcclusionCamera>(FindObjectsSortMode.None)) camRoom = c.currentRoom;
            if (camRoom == null || main == null || reported >= 6) return;
            reported++;
            foreach (var p in FindObjectsByType<PROcclusionPortal>(FindObjectsSortMode.None))
            {
                if (p.roomA != camRoom && p.roomB != camRoom) continue;
                var other = p.roomA == camRoom ? p.roomB : p.roomA;
                var corners = p.GetCorners();
                Vector3 center = Vector3.zero; foreach (var k in corners) center += k; center /= Mathf.Max(1, corners.Length);
                var vp = main.WorldToViewportPoint(center);
                bool inView = vp.z > 0 && vp.x >= 0 && vp.x <= 1 && vp.y >= 0 && vp.y <= 1;
                Debug.Log($"[PortTest] occlusion:   portal #{p.index} {p.name} closed {p.closed} -> room {(other != null ? other.name + " #" + other.index + " visible " + other.visible : "none")}, center {center.ToString("F1")} viewport {vp.ToString("F2")} in view {inView}");
            }
        }
    }
}
