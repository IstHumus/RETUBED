using System;
using System.Collections.Generic;
using Footlong.Ballistics;
using Unity.Collections;
using Unity.Entities;
using UnityEngine;

namespace PortTest
{
    // -porttest-ballistics: what each fired projectile does (vr3/vr4: shots fire, but no bullet holes / sparks /
    // impact sounds). Every frame, every entity with a ProjectileEvent buffer: new events are logged once (type,
    // position, speed, the collider hit and its layer) until 400 lines; a projectile that never gets past
    // Start/Move is the "no hit detection" case.
    public sealed class BallisticsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-ballistics") < 0) return;
            var go = new GameObject("PortTest.BallisticsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<BallisticsProbe>();
        }

        // every link of SurfaceMaterial.OnHit -> VfxManager.SpawnProjectileImpactEffects -> GetImpactPrefab -> pool, for this hit
        static string ImpactChain(Collider col, ProjectileEvent ev)
        {
            try
            {
                var sm = col.GetComponent<Footlong.SurfaceMaterial>();
                var vfx = typeof(Footlong.VfxManager).GetField("_instance", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static)?.GetValue(null) as Footlong.VfxManager;
                if (sm == null) return "; no SurfaceMaterial";
                var def = sm.Def;
                var fx = def != null ? def.ProjectileImpactEffect : null;
                var prefab = fx != null ? Footlong.VfxManager.GetImpactPrefab(fx, ev.KineticEnergyImparted, false) : null;
                return $"; chain: vfx instance {(vfx != null)}, def {(def != null ? def.name : "NULL")}, vfxDisabled {sm.disableProjectileImpactVFX}, effectDef {(fx != null ? fx.name : "NULL")}, energy {ev.KineticEnergyImparted:F0} J, prefab {(prefab != null ? prefab.name : "NULL")}";
            }
            catch (Exception e) { return "; chain: " + e.GetType().Name + " " + e.Message; }
        }

        readonly Dictionary<Entity, int> seen = new Dictionary<Entity, int>();
        int lines;
        EntityQuery query;
        bool hasQuery;

        float nextCount;
        int peakActive;
        bool reported;

        // logs what GatherAllNewEvents hands the game's event manager each frame, then forwards to it
        sealed class ForwardingManager : BallisticsEventManager
        {
            public BallisticsEventManager inner;
            public int frames, logged;
            protected override void Awake() { }   // do not take Instance on add; the probe sets it
            public override void HandleFrame(NativeArray<NativeArray<ProjectileEvent>> eventStream)
            {
                frames++;
                if (eventStream.Length > 0 && logged < 40)
                {
                    logged++;
                    var types = new List<string>();
                    foreach (var arr in eventStream) foreach (var ev in arr) types.Add(ev.Type.ToString());
                    Debug.Log($"[PortTest] ballistics: HandleFrame #{frames}: {eventStream.Length} stream(s): {string.Join(" ", types)} -> {inner.GetType().Name}");
                }
                try { inner.HandleFrame(eventStream); }
                catch (Exception e) { if (logged++ < 60) Debug.Log("[PortTest] ballistics: HandleFrame threw " + e); }
            }
        }

        ForwardingManager forwarder;

        void Update()
        {
            if (forwarder == null && BallisticsEventManager.Instance != null && !(BallisticsEventManager.Instance is ForwardingManager))
            {
                forwarder = gameObject.AddComponent<ForwardingManager>();
                forwarder.inner = BallisticsEventManager.Instance;
                BallisticsEventManager.Instance = forwarder;
                Debug.Log("[PortTest] ballistics: forwarding HandleFrame to " + forwarder.inner.name);
            }
            if (!reported && Time.unscaledTime > 20f)
            {
                reported = true;
                var mgrs = new System.Collections.Generic.List<string>();
                foreach (var t in FindObjectsByType<Transform>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    if (t.name == "Managers") foreach (Transform c in t) mgrs.Add(c.name);
                Debug.Log($"[PortTest] ballistics: event manager {(BallisticsEventManager.Instance != null ? BallisticsEventManager.Instance.GetType().Name + " on " + BallisticsEventManager.Instance.name : "NONE")}, VfxManagers {FindObjectsByType<Footlong.VfxManager>(FindObjectsInactive.Include, FindObjectsSortMode.None).Length}; Managers children: {string.Join(", ", mgrs)}");
            }
            // impact effects live well under a second: the peak number active over each 2 s window
            int active = 0, total = 0;
            foreach (var fx in FindObjectsByType<Footlong.ProjectileImpactEffect>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                total++;
                if (fx.isActiveAndEnabled) active++;
            }
            peakActive = Mathf.Max(peakActive, active);
            if (Time.unscaledTime > nextCount)
            {
                nextCount = Time.unscaledTime + 2f;
                if (total > 0) Debug.Log($"[PortTest] ballistics: impact effects: peak {peakActive} active of {total} instances (last 2 s)");
                peakActive = 0;
            }
            if (lines > 400) return;
            World world = null;
            try { world = Ballistics.EM.World; } catch { }
            if (world == null || !world.IsCreated) return;
            var em = world.EntityManager;
            if (!hasQuery) { query = em.CreateEntityQuery(ComponentType.ReadOnly<ProjectileEvent>()); hasQuery = true; }
            using (var ents = query.ToEntityArray(Allocator.Temp))
            {
                foreach (var e in ents)
                {
                    var buf = em.GetBuffer<ProjectileEvent>(e, true);
                    seen.TryGetValue(e, out int done);
                    for (int i = done; i < buf.Length && lines <= 400; i++)
                    {
                        var ev = buf[i];
                        string hit = "";
                        if (ev.Type != ProjectileEventType.Start && ev.Type != ProjectileEventType.Move)
                        {
                            var col = ev.Hit.collider;
                            hit = col != null ? $" hit '{col.name}' layer {LayerMask.LayerToName(col.gameObject.layer)} ({col.gameObject.layer}), IGetHit: {string.Join(",", Array.ConvertAll(col.GetComponents<Footlong.Ballistics.IGetHit>(), x => x.GetType().Name))}; default impact def {(Footlong.VfxManager.DefaultImpactEffectDef != null)}" + ImpactChain(col, ev) : " hit collider NULL";
                        }
                        if (ev.Type == ProjectileEventType.Move && i > 1 && i < buf.Length - 1) continue;   // first/last moves only
                        Debug.Log($"[PortTest] ballistics: {e} #{i} {ev.Type} at {ev.Position} speed {ev.Velocity.magnitude:F0} m/s depth {ev.Depth}{hit}");
                        lines++;
                    }
                    seen[e] = buf.Length;
                }
            }
        }
    }
}
