# Anchors by hash

Patches do not quote the recovered game code they look for. Where a patch used to carry the old text, it carries
an **anchor** instead:

    A1:<line>:<lines>:<offset>:<length>:<first line hash>:<block hash>:<text hash>

The old text is `length` characters at `offset` inside the block of `lines` whole lines that starts at `line`
(1-based, a hint) of the file as the patch reads it. The hashes are SHA-256 (hex, truncated to 16 / 24 / 24
digits) of the block's first line, of the whole block, and of the old text. `_lib.resolve(text, anchor)` finds the
block at the hinted line or wherever its first line has moved, checks both hashes, and returns the old text taken
from the player's own tree, so the rest of the patch works on real text (`s.count(resolve(s, OLD))`,
`s.replace(resolve(s, OLD), new)`, ...). When the anchor does not match (another game build, or an earlier patch
changed those lines), resolve says so on stderr and returns text that occurs nowhere: the patch's own
"found x0" check then stops it. The hand-edit file 069 uses `<<<<<<< OLD-ANCHOR <anchor>` blocks the same way
(`_handedits.py`).

Each anchor in a patch carries a comment naming the file and the member it points into (never the text).

## Seeing the original text on your machine

    python port/patches/anchors.py port/patches/NNN_Name.py --src <converter work>/sanitize/src --src port/src

prints every anchor of a patch with the file, line, and text found in your local trees. The exact place is the
tree as it is just before the patch runs; the converter's sanitize output (or a replay stopped before the patch)
has it for most patches.

## Writing a new patch

Write it with plain text first, test it, then convert it: the conversion tool (`anchorize.py`, run through a
replay of the patch stage) replaces every literal that quotes one place of the tree by its anchor and keeps the
conversion only if the anchored patch leaves every file byte-identical to the plain one.

## Anchored patches

| File | Anchors | Lines no longer quoted | Where (file, member) | Conversion |
|---|---:|---:|---|---|
| 001_ContentLoadManager_InitializeInternalAsync.py | 3 | 20 | ContentLoadManager.cs (CG_Initialize_d__20.SetStateMachine, CG_UninitializeAsync_d__21.UninitializeAsync, receiver.SetStateMachine) | aggressive: 3 anchors, 20 lines |
| 014_Audio_LoadBankInternal.py | 2 | 22 | Audio.cs (OcclusionCurves.LoadBankInternal) | aggressive: 2 anchors, 22 lines |
| 015_Settings_LoadSettings.py | 2 | 2 | Settings.cs (SettingsSaveData.GetIntValue, SettingsSaveData.LoadSettings) | aggressive: 2 anchors, 2 lines |
| 016_Audio_audio_callbacks.py | 1 | 4 | Audio.cs (OcclusionCurves.LoadBank) | conservative: 1 literals, 4 lines |
| 017_Settings_ResetSettings.py | 1 | 1 | Settings.cs (SettingsSaveData.ResetSettings) | aggressive: 1 anchors, 1 lines |
| 018_GraphicsSetter_coroutine.py | 1 | 2 | GraphicsSetter.cs (GraphicsSetter) | aggressive: 1 anchors, 2 lines |
| 020_Audio_ReloadBanks.py | 3 | 7 | Audio.cs (OcclusionCurves.ReloadBanks) | aggressive: 3 anchors, 7 lines |
| 025_ContentSystem_compile_repairs.py | 1 | 4 | ContentLoadManager.cs (CG_UninitializeAsync_d__21.DereferenceExternalAsset) | conservative: 1 literals, 4 lines |
| 026_FootlongAI_cortexquery_generics.py | 6 | 6 | CortexQuery_4.cs (Job.Job); QueryResultSorter_1.cs (QueryResultSorter, QueryResultSorter.Compare); QueryResults.cs (QueryResults.ObsResFrom, QueryResults.Sort); SensorCortex.cs (SensorCortex.Query) | aggressive: 6 anchors, 6 lines |
| 031_FootlongAI_hand_repairs.py | 6 | 9 | AIGizmos.cs (AIGizmos.DrawSensorGizmos); CortexQuery_4.cs (receiver.ProcessInst, receiver.Run); MarkEventsDead.cs (TypeHandle.Resolve, receiver.OnUpdate) | aggressive: 6 anchors, 9 lines |
| 037_global_generic_context_and_lambdas.py | 5 | 5 | SpatialAudioOcclusionProbeGroup.cs (?); ItemFilter.cs (ItemFilter.ContainsAll, ItemFilter.ContainsAllFlags, ItemFilter.ContainsAny, ItemFilter.ContainsAnyFlag) | aggressive: 5 anchors, 5 lines |
| 043_ResolveHitsJob_rebuild.py | 1 | 1 | ResolveHitsJob.cs (InternalCompiler.Execute) | aggressive: 1 anchors, 1 lines |
| 045_Ballistics_hand_repairs.py | 12 | 25 | GatherAllNewEvents.cs (TypeHandle.OnDestroy); InfoTrailExtractionSystem.cs (receiver.OnUpdate); ProjectilePhysicsMoveSystem.cs (TypeHandle.__AssignHandles); ProjectileResolveSystem.cs (receiver.ResizeScratch, receiver.ScheduleBackward, receiver.ScheduleFlight, receiver.ScheduleResolve) | aggressive: 12 anchors, 25 lines |
| 046_global_rewind_placeholders_cleanup.py | 1 | 1 | __UnmanagedPostProcessorOutput__1221673671587648887.cs (?) | aggressive: 1 anchors, 1 lines |
| 048_SensorCortex_UpdateDatabase_rebuild.py | 1 | 1 | SensorCortex.cs (SensorCortex.UpdateDatabase) | aggressive: 1 anchors, 1 lines |
| 059_PlatformsMeta_hand_repairs.py | 2 | 2 | MetaPlatform.cs (CG_InitializeAsync_d__8.MoveNext) | aggressive: 2 anchors, 2 lines |
| 063_global_finisher_ctor_type.py | 1 | 1 |  | aggressive: 1 anchors, 1 lines |
| 066_global_audio_try_get_event_description.py | 1 | 1 | AudioProfile.cs (AudioProfile.LoadSampleData) | aggressive: 1 anchors, 1 lines |
| 069_hand_edits.v200584.txt | 592 | 6267 | AABB3.cs (AABB3, AABB3.GetEdges); AIBuild.cs (AIBuild.WithComponent, AIBuild.WithTransform); AIManager.cs (CG_Release_d__4.MoveNext); ActionLock.cs (ActionLockCyclicEvent.Awake, ActionLockCyclicEvent.Check, ActionLockCyclicEvent.Update); AlertBlockRenderer.cs (AlertBlockRenderer.DefaultRenderKind); AsyncExtensions.cs (of) ... | 069: 592 OLD blocks anchored, 4 kept |
| 071_global_ife_enumerator_state_copy.py | 3 | 5 | GatherAllNewEvents.cs (TypeHandle.OnUpdate) | conservative: 3 literals, 5 lines |
| 077_PC_online_services_offline.py | 2 | 7 | OnlineServices.cs (CG_RunCloudScript_d__36.OnApplicationQuit, CG_RunCloudScript_d__36.OnAwake) | aggressive: 2 anchors, 7 lines |
| 102_Loc_runtime_repairs.py | 1 | 1 | JSONClass.cs (CG_GetEnumerator_d__15.MoveNext) | conservative: 1 literals, 1 lines |
| 106_PCG_vector2int_math.py | 1 | 1 | GridBounds.cs (GridBounds.CheckOverlap) | conservative: 1 literals, 1 lines |
| 108_LevelLayoutUtils_repairs.py | 2 | 2 | LevelLayoutUtils.cs (CG_Generate_d__4.MoveNext, CG_RelaxGraph_d__50.WriteHallway) | conservative: 2 literals, 2 lines |
| 109_PCG_prop_points_and_wearables.py | 1 | 1 | GraphicsSetter.cs (?) | conservative: 1 literals, 1 lines |
| 111_Facility_runtime_occlusion_lasers.py | 2 | 2 | LaserRaycasts.cs (CompleteStep.Schedule); PROcclusionRoom.cs (PROcclusionRoom.DoesBoundsTouchRoom) | aggressive: 2 anchors, 2 lines |
| 112_LootUtils_shuffle_weighted.py | 2 | 2 | LootUtils.cs (CG__c__2.SelectRandomWeighted, CG__c__2.ShuffleArrayWeighted) | aggressive: 2 anchors, 2 lines |
| 113_Sosig_entity_and_write.py | 4 | 4 | Sosig.cs (SavedState.Start, SavedState.Write) | aggressive: 4 anchors, 4 lines |
| 115_GridStorage_repairs.py | 12 | 14 | GridStorage.cs (CG_UpdateAnimsDelayed_d__65.GetHoveringStored, CG_UpdateAnimsDelayed_d__65.GetNearbyGridStored, CG_UpdateAnimsDelayed_d__65.InitGrid, CG_UpdateAnimsDelayed_d__65.Remove, ...) | aggressive: 12 anchors, 14 lines |
| 117_BoxGridRenderer_renderers.py | 3 | 4 | BoxGridRenderer.cs (BoxRenderer.ClearRenderers, BoxRenderer.GetRenderer, BoxRenderer.UpdateRenderers) | aggressive: 3 anchors, 4 lines |
| 118_DoorSlidingPhysical_threshold.py | 1 | 1 | DoorSlidingPhysical.cs (Panel.IsAtTargetPos) | aggressive: 1 anchors, 1 lines |
| 120_AmbientParticles_grid.py | 5 | 6 | AmbientParticleManager.cs (System, System.UpdateSystems, System.UpdateView) | conservative: 5 literals, 6 lines |
| 121_Tween_core_generics.py | 4 | 5 | Tweener.cs (Tweener); TweenerCore_3.cs (TweenerCore); camjank.cs (?) | conservative: 4 literals, 5 lines |
| 123_Tween_plugins.py | 12 | 13 | Color2Plugin.cs (Color2Plugin.EvaluateAndApply); GraphicsSetter.cs (?); PathPlugin.cs (PathPlugin.EvaluateAndApply, PathPlugin.SetOrientation); PureQuaternionPlugin.cs (PureQuaternionPlugin.EvaluateAndApply, PureQuaternionPlugin.GetSpeedBasedDuration); QuaternionPlugin.cs (QuaternionPlugin.ConvertToStartValue, QuaternionPlugin.EvaluateAndApply, QuaternionPlugin.SetFrom); SpecialPluginsUtils.cs (SpecialPluginsUtils.SetLookAt) ... | aggressive: 12 anchors, 13 lines |
| 124_Tween_extensions.py | 2 | 2 | ShortcutExtensions.cs (ShortcutExtensions.DOPath, ShortcutExtensions.LookAt) | conservative: 2 literals, 2 lines |
| 125_Tween_core_misc.py | 6 | 11 | CatmullRomDecoder.cs (CatmullRomDecoder.SetWaypointsLengths); EaseCurve.cs (EaseCurve.Evaluate); PathPlugin.cs (PathPlugin.SetChangeValue); PluginsManager.cs (PluginsManager.GetCustomPlugin, PluginsManager.GetDefaultPlugin); SafeModeReport.cs (SafeModeReport.Add) | aggressive: 6 anchors, 11 lines |
| 126_Tween_remaining.py | 1 | 1 | GraphicsSetter.cs (?) | conservative: 1 literals, 1 lines |
| 127_HandCollider_velocity_limit.py | 1 | 4 | HandCollider.cs (HandCollider.ExecuteFixedUpdate) | aggressive: 1 anchors, 4 lines |
| 128_PC_fixed_step_fallback.py | 1 | 2 | TimeManager.cs (CG__c__DisplayClass50_1.Update) | conservative: 1 literals, 2 lines |
| 129_Tween_ease_inoutcubic.py | 1 | 2 | EaseManager.cs (CG__c.Evaluate) | conservative: 1 literals, 2 lines |
| 130_PROcclusionWorld_relift.py | 7 | 8 | PROcclusionWorld.cs (CullJob.Cull, CullJob.Traverse, CullJob.UpdateGraphInputs, RoomGraph.Contains, ...) | aggressive: 7 anchors, 8 lines |
| 131_PROcclusion_view_projection.py | 1 | 6 | PROcclusion.cs (View) | aggressive: 1 anchors, 6 lines |
| 132_Sirenix_syntax.py | 1 | 5 | BinaryDataReader.cs (Struct256Bit.ReadPrimitiveArray) | aggressive: 1 anchors, 5 lines |
| 133_Sirenix_compile.py | 6 | 8 | ColumnGroupAttribute.cs (ColumnSubGroupAttribute.GetSubGroupAttributes); SelfValidationResult.cs (ResultItemMetaData.Add); ValueDropdownItem_1.cs (ValueDropdownItem.ValueDropdownItem); ValueDropdownList_1.cs (ValueDropdownList.Add) | aggressive: 6 anchors, 8 lines |
| 139_WorkOrderMatrix_ctor.py | 1 | 1 | StoryWorkOrderMatrix.cs (GridCell) | aggressive: 1 anchors, 1 lines |
| 143_StoryWorkOrderManager_matrix.py | 1 | 2 | StoryWorkOrderManager.cs (StoryWorkOrderManager.GetStoryWorkOrders) | conservative: 1 literals, 2 lines |
| 144_OnboardingQuest_receiver.py | 1 | 1 | OnboardingQuest.cs (CG_woScript_d__0.MoveNext) | aggressive: 1 anchors, 1 lines |
| 150_Hull_compile.py | 7 | 18 | Hull.cs (Hull.GenerateCollisionMesh); HullSimplifier.cs (HullSimplifier.PopNextPlane); QuickHull3D.cs (QuickHull3D.checkFaceConvexity, QuickHull3D.doAdjacentMerge) | aggressive: 7 anchors, 18 lines |
| 160_HubPlayerStateSaver_relift.py | 5 | 5 | AutoStoreLooseItems.cs (AutosaveData.ClearAutosave); HubPlayerStateSaver.cs (SavedPlayerHubState.ClearHubPlayerState, SavedPlayerHubState.RestoreHubPlayerState, SavedPlayerHubState.SaveHubPlayerState) | aggressive: 5 anchors, 5 lines |
| 161_AutoStoreLooseItems_relift.py | 5 | 5 | AutoStoreLooseItems.cs (AutosaveData.Autosave, AutosaveData.ClearAutosave, AutosaveData.RestoreAutosave) | aggressive: 5 anchors, 5 lines |
| 162_VersionedJsonSaveComponent_migrate.py | 1 | 13 | VersionedJsonSaveComponent.cs (VersionedData.MigrateForward) | aggressive: 1 anchors, 13 lines |
| 164_Facility_run_save_data.py | 11 | 11 | AutoStoreLooseItems.cs (AutosaveData.ClearAutosave); Facility.cs (CG_RepopulationCoroutine_d__53.ClearInProgressRun, CG_RepopulationCoroutine_d__53.ClearRunHistory, CG_RepopulationCoroutine_d__53.IsRunInProgress, CG_RepopulationCoroutine_d__53.LoadRunHistory, ...) | aggressive: 11 anchors, 11 lines |
| 165_Challenge_Manager_save_data.py | 1 | 1 | Challenge_Manager.cs (of.ClearProgress) | aggressive: 1 anchors, 1 lines |
| 170_ConfiguR_DoInitialize.py | 3 | 5 | ConfiguR.cs (CG_DoInitialize_d__32.MoveNext) | aggressive: 3 anchors, 5 lines |
| 171_RetractableLever_sound.py | 1 | 7 | RetractableLever.cs (RetractableLever.Update) | aggressive: 1 anchors, 7 lines |
| 174_Bag_world_lock_sound.py | 1 | 7 | Bag.cs (BagGridStorage.SetWorldLocked) | aggressive: 1 anchors, 7 lines |
| 176_SosigBehavior_FindBestWeapon_receiver.py | 1 | 2 | SosigBehavior.cs (WeaponChooser.FindBestWeapon) | aggressive: 1 anchors, 2 lines |
| 177_SosigHands_aim_and_deocclusion.py | 3 | 37 | SosigHands.cs (receiver, receiver.EvaluateDeocclusion) | aggressive: 3 anchors, 37 lines |
| 178_SosigBody_damage_and_death.py | 3 | 8 | SosigBody.cs (of.Die, of.TookDamage) | aggressive: 3 anchors, 8 lines |
| 179_ThreatSortMap_neutralized.py | 1 | 2 | ThreatSortMap.cs (ThreatSortMap.Value) | aggressive: 1 anchors, 2 lines |
| 182_Highlight_gaps.py | 1 | 2 | XmlConfiguration.cs (XmlConfiguration.GetMarkupPatternColors) | aggressive: 1 anchors, 2 lines |
| 185_Highlight_default_definitions.py | 1 | 2 | DefaultConfiguration.cs (DefaultConfiguration) | conservative: 1 literals, 2 lines |
| 190_Haptics_repairs.py | 6 | 35 | HapticClipPlayer.cs (HapticClipPlayer, HapticClipPlayer.Dispose); Haptics.cs (Haptics.Dispose, Haptics.MapPriority, Haptics.PlayHapticPlayer) | aggressive: 6 anchors, 35 lines |
| 191_Haptics_pc_callback.py | 2 | 3 | Haptics.cs (Haptics.EnsureInitialized, Haptics.PlayCallback) | aggressive: 2 anchors, 3 lines |
| 192_Haptic_meta_runtime.py | 10 | 35 | Haptic.cs (Haptic, Haptic.StopHaptics) | aggressive: 10 anchors, 35 lines |
| 193_Player_AutoRecenter_OVRManager.py | 1 | 6 | Player.cs (CG_AutoRecenter_d__162.MoveNext) | aggressive: 1 anchors, 6 lines |
| 194_Haptics_callback_as_meta.py | 1 | 1 |  | aggressive: 1 anchors, 1 lines |
| 200_LevelLayoutCreatorStilts_CreateLevelLayout.py | 3 | 4 | LevelLayoutCreatorHabs.cs (CG_CreateLevelLayout_d__35); LevelLayoutCreatorStilts.cs (CG_CreateLevelLayout_d__35.MoveNext) | conservative: 3 literals, 4 lines |
| 201_LevelLayoutCreatorLoop_CreateLevelLayout.py | 4 | 5 | LevelLayoutCreatorLoop.cs (CG_CreateLevelLayout_d__38, CG_CreateLevelLayout_d__38.MoveNext) | conservative: 4 literals, 5 lines |
| 202_LevelLayoutCreatorBunkerFinale_CreateLevelLayout.py | 1 | 1 | LevelLayoutCreatorBunkerFinale.cs (CG_CG_CreateLevelLayout_g__CreateHall_0_d) | conservative: 1 literals, 1 lines |
| 203_LevelLayoutCreatorBitmap.py | 6 | 10 | LevelLayoutCreatorBitmap.cs (CG_CreateLevelLayout_d__11.MoveNext, CG_PreBakeHallLighting_d__12.CG_CreateLevelLayout_g__CanMove_11_1, CG_PreBakeHallLighting_d__12.MoveNext) | aggressive: 6 anchors, 10 lines |
| 204_ChallengeSelectionButton_Refresh.py | 1 | 2 | DebugSettings.cs (CG_CaptureScreenshot_d__15.MoveNext) | aggressive: 1 anchors, 2 lines |
| 205_async_catch_SetException.py | 2 | 17 | FacilityDailyRunMenu.cs (CG_LoadDay_d__26.MoveNext); Store.cs (CG_RestockInventory_d__18.MoveNext) | aggressive: 2 anchors, 17 lines |
| 206_DebugSettings_CaptureScreenshot.py | 1 | 2 | DebugSettings.cs (CG_CaptureScreenshot_d__15.MoveNext) | aggressive: 1 anchors, 2 lines |
| 210_HandGrenade_Update_cap.py | 1 | 2 | HandGrenade.cs (CG_BounceCoroutine_d__63.Update) | aggressive: 1 anchors, 2 lines |
| 212_DamageCalculator_hits.py | 7 | 35 | DamageCalculator.cs (SosigDamage.CalculateBallisticSosigDamage, SosigDamage.CalculateShockwaveSosigDamage, SosigDamage.HitToDamageSummary) | aggressive: 7 anchors, 35 lines |
| 213_SosigLink_TakeHitDamage.py | 4 | 5 | SosigLink.cs (CutState.TakeHitDamage); WeenieComponent.cs (WeenieComponent.OnHit) | aggressive: 4 anchors, 5 lines |
| 214_Player_ProjectileHit.py | 3 | 9 | Player.cs (of.ProjectileHit, of.StatusEffectAdded) | aggressive: 3 anchors, 9 lines |
| 216_hit_receivers_and_status_effects.py | 4 | 10 | SosigWearableDamageTransfer.cs (SosigWearableDamageTransfer.OnHit); WeenieComponent.cs (WeenieComponent.OnHit) | aggressive: 4 anchors, 10 lines |
| 217_SosigLink_EndCut.py | 3 | 3 | SosigLink.cs (CutState.EndCut) | aggressive: 3 anchors, 3 lines |
| 218_SosigBody_muscle_meat_rip.py | 3 | 7 | SosigBody.cs (of.BodyPhysics) | aggressive: 3 anchors, 7 lines |
| 219_Throwable_multigrab_drop_one.py | 2 | 6 | Throwable.cs (ColliderIndexPair.OnUpdate) | aggressive: 2 anchors, 6 lines |
| 220_LevelLayoutCreatorHabs_CreateLevelLayout.py | 2 | 3 | GridLevelGenerator.cs (CG_ComputeHallLightProbesGPU_d__73.MoveNext); LevelLayoutCreatorHabs.cs (CG_CreateLevelLayout_d__35) | aggressive: 2 anchors, 3 lines |
| 221_GridLevelGenerator_GenerateAsync_catch.py | 1 | 1 | GridLevelGenerator.cs (CG_GenerateAsync_d__63) | aggressive: 1 anchors, 1 lines |
| 224_GeneratedLevel_GetPropPoints_fault.py | 1 | 2 | GeneratedLevel.cs (call) | aggressive: 1 anchors, 2 lines |
| 225_LootPoint_AreItemsIntersecting.py | 4 | 6 | LootPoint.cs (CG_SpawnLootAsync_d__23.AreItemsIntersecting, CG_SpawnLootAsync_d__23.CreatePolygon) | aggressive: 4 anchors, 6 lines |
| 226_GridLevelGenerator_FixHallTransitions.py | 2 | 2 | GridLevelGenerator.cs (CG_UpdateRuntimeLighting_d__94.FixHallTransitions) | aggressive: 2 anchors, 2 lines |
| 230_Magazine_MagazineReleaseInteraction_receiver.py | 1 | 2 | Magazine.cs (MagazineReleaseInteraction.Update) | aggressive: 1 anchors, 2 lines |
| 231_MagazinePalming_MagReleaseInteraction_receiver.py | 1 | 2 | MagazinePalming.cs (MagReleaseInteraction.Update) | aggressive: 1 anchors, 2 lines |
| 235_FirearmAiming_two_hand_offset_cache.py | 1 | 21 | FirearmAiming.cs (CG__c__DisplayClass92_2.ApplyAiming) | aggressive: 1 anchors, 21 lines |
| 236_QDMuzzleInteraction_thread_tables.py | 8 | 20 | QDMuzzleInteraction.cs (ThreadedComponent.Update, ThreadedComponent.UpdateTransform) | aggressive: 8 anchors, 20 lines |
| 237_StripperClipSocket_ejection_and_insert.py | 6 | 26 | StripperClipSocket.cs (SavedState.TryInsertClip, SavedState.UpdateClipEjectionByBolt) | aggressive: 6 anchors, 26 lines |
| 238_Barrel_UpdateMuzzles.py | 4 | 11 | Barrel.cs (SavedState.UpdateMuzzles) | aggressive: 4 anchors, 11 lines |
| 239_OpticAnimatedComponent_UpdatePosition.py | 2 | 4 | OpticAnimatedComponent.cs (ComponentPosition.UpdatePosition) | aggressive: 2 anchors, 4 lines |
| 240_Magazine_UpdateButtonRemove_store.py | 2 | 4 | Magazine.cs (result.UpdateButtonRemove) | aggressive: 2 anchors, 4 lines |
| 241_Revolver_KeyframeAnimation_GetValue.py | 2 | 8 | Revolver.cs (Keyframe.GetValue) | aggressive: 2 anchors, 8 lines |
| 242_MagazineCarrierLifter_ReadAnimation.py | 1 | 2 | MagazineCarrierLifter.cs (RoundCarrierData.ReadAnimation) | aggressive: 1 anchors, 2 lines |
| 243_BoltActionFirearm_TryLoad_breech.py | 2 | 9 | BoltActionFirearm.cs (SavedState.TryLoad) | conservative: 2 literals, 9 lines |
| 244_Attachment_threading_and_align.py | 7 | 13 | Attachment.cs (MountedState.AttachmentAlignPoseMod, MountedState.AttachmentEvent, MountedState.Update) | aggressive: 7 anchors, 13 lines |
| 245_Fire_stack_protector_throw_paths.py | 7 | 45 | FirearmBase.cs (FirearmBase.Fire); SimpleGun.cs (CG_delayedDespawn_d__25.Fire) | aggressive: 7 anchors, 45 lines |
| 247_CyclicBolt_GetBoltPose_tilting_travel.py | 1 | 3 | CyclicBolt.cs (SavedState.GetBoltPose) | aggressive: 1 anchors, 3 lines |
| 250_SosigBody_DespawnCoroutine.py | 2 | 2 | HealthPickup.cs (HealthPickup.DespawnCoroutine) | conservative: 2 literals, 2 lines |
| 253_ObjectFinder_Update_sample.py | 4 | 4 | ObjectFinder_1.cs (ObjectFinder.Update) | aggressive: 4 anchors, 4 lines |
| 255_GridLevelGenerator_GenerateSafe_as_compiled.py | 1 | 1 |  | conservative: 1 literals, 1 lines |
| 262_FacilityMenuPage_LoadDailyHighScores_receiver.py | 1 | 1 | FacilityMenuPage.cs (CG_LoadDailyHighScores_d__44.SetModeToDaily) | aggressive: 1 anchors, 1 lines |
| 280_MeleeWeapon_OnCollisionEnter_pooled_list.py | 1 | 4 | MeleeWeapon.cs (AutoAimParams.OnCollisionEnter) | conservative: 1 literals, 4 lines |
| 281_LinkedObjectMenuField_FloatIntArray.py | 2 | 4 | LinkedObjectMenuField_FloatIntArray.cs (LinkedObjectMenuField_FloatIntArray.UpdateUI) | aggressive: 2 anchors, 4 lines |
| 282_LinkedObjectMenuField_FloatInt.py | 7 | 16 | LinkedObjectMenuField_FloatInt.cs (LinkedObjectMenuField_FloatInt.OnSliderValueChanged, LinkedObjectMenuField_FloatInt.UpdateLabel) | aggressive: 7 anchors, 16 lines |
| 283_LinkedObjectMenuField_ColorArray_UpdateUI.py | 2 | 5 | LinkedObjectMenuField_ColorArray.cs (LinkedObjectMenuField_ColorArray.UpdateUI) | aggressive: 2 anchors, 5 lines |
| 285_EnglishObjectiveHumanizer_FormatFlagsEnumName.py | 1 | 1 | EnglishObjectiveHumanizer.cs (EnglishObjectiveHumanizer.FormatFlagsEnumName) | aggressive: 1 anchors, 1 lines |
| 286_WorkOrderObjective_GetDynamicDescription.py | 1 | 2 | WorkOrderDefinition.cs (WorkOrderObjective.GetDynamicDescription) | aggressive: 1 anchors, 2 lines |
| 287_StoryWorkOrderMatrix_and_WorkOrderManager.py | 3 | 8 | StoryWorkOrderMatrix.cs (GridCell); WorkOrderManager.cs (CG_unlockCooldownCoroutine_d__40.OnEventTracked) | aggressive: 3 anchors, 8 lines |
| 289_TippyTerminal_FindNewLoadable.py | 2 | 3 | TippyTerminal.cs (CG_DelayRoundAddVelocity_d__69.FindNewLoadable) | aggressive: 2 anchors, 3 lines |
| 290_Storable_harness.py | 6 | 12 | Storable.cs (Storable.CompoundSplit, Storable.OnUpdate) | aggressive: 6 anchors, 12 lines |
| 293_Triangle2_ChangeOrientation_and_BladeMenu_ProvideData.py | 1 | 9 | BladeMenu_OptionsCategory.cs (BladeMenu_OptionsCategory.ProvideData) | aggressive: 1 anchors, 9 lines |
| 294_hand_drop_into_storage_and_multigrab_transfer.py | 4 | 10 | InteractionHand.cs (CG_PlayHapticTaps_d__147.Drop); MultiGrabInstance.cs (CG_DelayAndDissolve_d__37.Update) | aggressive: 4 anchors, 10 lines |
| 295_VendOS_currency_and_fill_modal.py | 5 | 11 | ItemSpawnerFillableInfo.cs (ItemSpawnerFillableInfo.Update); VendOS.cs (VendOsSaveData.AddCurrency) | aggressive: 5 anchors, 11 lines |
| 300_McDrag_base_drag_supersonic.py | 3 | 3 | DOCurve.cs (CubicBezier.GetPointOnSegment); McDrag.cs (McDrag.EvaluateDragCoefficient) | aggressive: 3 anchors, 3 lines |
| 301_TeleportArc_Subdivide_buffer_size.py | 1 | 6 | TeleportArc.cs (ArcPoint.Subdivide) | aggressive: 1 anchors, 6 lines |
| 302_ScannableSetDef_GetScannables.py | 1 | 1 | ScannableSetDef.cs (ScannableSetDef.GetScannables) | aggressive: 1 anchors, 1 lines |
| 310_VaultLoadoutLoadPanel_GetLoadoutData.py | 3 | 4 | VaultLoadoutLoadPanel.cs (CG_GetLoadoutData_d__9.MoveNext) | aggressive: 3 anchors, 4 lines |
| 312_stack_protector_canary_non_footlong.py | 1 | 1 | GraphicsSetter.cs (?) | aggressive: 1 anchors, 1 lines |
| 313_SerializableTypeUtility_ReadFromString.py | 2 | 2 | SerializableTypeUtility.cs (SerializableTypeUtility.ReadFromString) | aggressive: 2 anchors, 2 lines |
| 314_LootTable_weighted_pick_fallback.py | 1 | 1 | LootTable.cs (LootTableEntry.GetWeightedRandomEntry) | aggressive: 1 anchors, 1 lines |
| 315_GraphicsSetter_OVRManager_wait.py | 1 | 2 | GraphicsSetter.cs (GraphicsSetter.delayedSetting) | aggressive: 1 anchors, 2 lines |
| 316_PCVRPlatform_loading_overlay_quad.py | 1 | 7 | PCVRPlatform.cs (FallbackHandState.ShowOverlay) | aggressive: 1 anchors, 7 lines |
| 317_Interactable_multi_grab_sound_guid.py | 3 | 9 | Interactable.cs (Interactable.Dropped, Interactable.Grabbed) | aggressive: 3 anchors, 9 lines |
| 318_spatialaudio_runtime_repairs.py | 9 | 9 | SpatialAudioVersionCheck.cs (SpatialAudioVersionCheck.OnRuntimeInitialized) | aggressive: 9 anchors, 9 lines |
| 320_Settings_package_identity_on_PC.py | 3 | 8 | Settings.cs (SettingsSaveData.EnglishLocale, SettingsSaveData.ExitRequested, SettingsSaveData.GetAndroidPackageName) | aggressive: 3 anchors, 8 lines |
| 330_viewfade_colorfade.py | 2 | 8 |  | aggressive: 2 anchors, 8 lines |
| 350_PCVRPlatform_ovr_controller_pose.py | 1 | 9 | PCVRPlatform.cs (FallbackHandState.MakePose) | aggressive: 1 anchors, 9 lines |
| 351_Haptic_impulse_zero_duration.py | 1 | 2 |  | aggressive: 1 anchors, 2 lines |
| 352_Haptics_kit_trace.py | 3 | 7 |  | aggressive: 3 anchors, 7 lines |
| 353_PCVRPlatform_controller_profiles.py | 1 | 3 |  | aggressive: 1 anchors, 3 lines |
| 354_Input_controller_profiles.py | 4 | 4 | Input.cs (ConsumableKey.GetInput) | aggressive: 4 anchors, 4 lines |
| 371_SosigLink_BluntHit_sound.py | 3 | 4 | NaniteCube.cs (CG_delayedShatter_d__22.BluntHit); SosigLink.cs (CutState.BluntHit) | conservative: 3 literals, 4 lines |
| 372_SosigLink_UpdateCut_slice_position.py | 4 | 6 | SosigLink.cs (CutState.UpdateCut) | aggressive: 4 anchors, 6 lines |
| 373_Player_MeleeHit_sound_cooldown.py | 1 | 1 | Player.cs (of.MeleeHit) | aggressive: 1 anchors, 1 lines |
| 374_BackgroundFader_DoFadeBackgrounds.py | 2 | 2 | BackgroundFader.cs (CG_DoFadeBackgrounds_d__23.MoveNext) | aggressive: 2 anchors, 2 lines |
| 375_Challenge_Manager_ApplyProgrammaticBullseyes.py | 4 | 4 | Challenge_Manager.cs (of.ApplyProgrammaticBullseyes) | aggressive: 4 anchors, 4 lines |
| 377_SL_Lesson_Update_foreach_finally.py | 2 | 6 | SL_Lesson.cs (CG_delayed_SceneRestore_d__35.Update) | aggressive: 2 anchors, 6 lines |
| 380_small_placeholder_sites.py | 6 | 6 | ChallengeSO.cs (PrefabDefinition.CreateNewChallenge); GridLightmap.cs (CG_SampleHallLightmap_d__56.RecordMarkActiveTiles); RawSphericalHarmonicsL2.cs (RawSphericalHarmonicsL2.Equals); SimpleItemSpawner.cs (CG_SpawnItemAsync_d__15.SpawnItem); SosigBrain.cs (ScavengableWeapon.Null) | aggressive: 6 anchors, 6 lines |
| 381_GrabPoint_AlignShapeOffset_rotation.py | 1 | 1 | GrabPoint.cs (CG__c__DisplayClass69_0.AlignShapeOffset) | conservative: 1 literals, 1 lines |
| 383_WearableSlot_Grabbed_open_bag.py | 1 | 1 | WearableSlot.cs (CG_GetStored_d__42.Grabbed) | aggressive: 1 anchors, 1 lines |
| 390_onboarding_woScript_iterators.py | 2 | 2 | MarkdownObjectExtensions.cs (CG_InlineDescendantsInternal_d__5.Descendants) | aggressive: 2 anchors, 2 lines |
| 401_port_game_events_shots_explosions.py | 2 | 4 | FirearmBase.cs (FirearmBase.Fire); SosigGun.cs (SosigGun.TryToFire) | aggressive: 2 anchors, 4 lines |
| 420_Loc_InitializeIfNeeded_UpdateSources.py | 1 | 8 | LocalizationManager.cs (CG_Delayed_Import_Google_d__63.InitializeIfNeeded) | aggressive: 1 anchors, 8 lines |
| 421_PC_LocLanguages_table.py | 1 | 12 | PCVRPlatform.cs (PCVRPlatform.Arg) | aggressive: 1 anchors, 12 lines |
| 430_SosigLink_StartCut_blade_sound_guid.py | 3 | 6 | SosigLink.cs (CutState.EndCut, CutState.StartCut) | aggressive: 3 anchors, 6 lines |
| 440_GrabPoint_GetHoldPoseOffset_local_function.py | 1 | 1 |  | conservative: 1 literals, 1 lines |
| 460_PORT_InjectRoom_fast_unreachable_hallway.py | 1 | 6 | LevelLayoutUtils.cs (CG_RelaxGraph_d__50.InjectRoom) | aggressive: 1 anchors, 6 lines |
| 490_ResourceExtraction_meat_threshold_int.py | 2 | 4 | ResourceExtractionSection.cs (ResourceExtractionSection.Update) | aggressive: 2 anchors, 4 lines |
| 491_ResourcePooper_TryAdvanceCursor_minX.py | 1 | 8 | ResourcePooper.cs (CG_TryPoopModule_d__45.TryAdvanceCursorForItem) | aggressive: 1 anchors, 8 lines |
| 500_HeaderResourceBar_meat_compare_int.py | 1 | 2 | HeaderResourceBar.cs (HeaderResourceBar.Update) | aggressive: 1 anchors, 2 lines |
| 501_GridStorage_WorldToGrid_y_clamp_signed.py | 1 | 1 | GridStorage.cs (CG_UpdateAnimsDelayed_d__65.WorldToGrid) | aggressive: 1 anchors, 1 lines |
| 502_NavMeshLink_TraverseDrop_direction.py | 1 | 2 | NavMeshLinkExtension.cs (NavMeshLinkExtension.Traverse_Drop) | aggressive: 1 anchors, 2 lines |
| 504_CyclicBoltHandle_InertialCycle_bolt_mass.py | 2 | 8 | CyclicBoltHandle.cs (CyclicEvent.BoltInertialCycle) | aggressive: 2 anchors, 8 lines |
| 505_FireControlGroup_RangeLimit_blocked.py | 1 | 7 | FireControlGroup.cs (SelectorProperty.RangeLimit) | aggressive: 1 anchors, 7 lines |
| 506_StripperClipSocket_posPrev.py | 1 | 2 | StripperClipSocket.cs (SavedState.Update) | aggressive: 1 anchors, 2 lines |
| 507_VfxTrailRenderSystem_bounds_center_y.py | 1 | 2 | VfxTrailRenderSystem.cs (TypeHandle.OnUpdate) | aggressive: 1 anchors, 2 lines |
| 508_CivilianSpawner_SpawnGroup_attempt_counter.py | 1 | 8 | LevelLayoutUtils.cs (CG__c__DisplayClass12_1.CG_Spawn_g__SpawnGroup_12_0) | aggressive: 1 anchors, 8 lines |
| 509_ColliderBoundsCache_Rebuild_stores_LocalBounds.py | 1 | 5 | ColliderBoundsCache.cs (ColliderBounds.Rebuild) | aggressive: 1 anchors, 5 lines |
| 540_ResourcePooper_DoPooping_try_finally.py | 1 | 1 | ResourcePooper.cs (CG_TryPoopModule_d__45.TestPooping) | conservative: 1 literals, 1 lines |
| 541_PneumaticStation_CreateContainer_catch.py | 2 | 2 | GraphicsSetter.cs (?); PneumaticStation.cs (CG_SpawnContainer_d__30.SpawnContainer) | conservative: 2 literals, 2 lines |
