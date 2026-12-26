local s_BW_CO_WorldCollectionSystem = _SP.MakeClass(_SP.CommonDefine.LuaFilePath.SubModuleSystemBase)
local LogPrefixStr = "[CollectionObjSystem][World]"
local SubModuleConfig = require("Module/MainModule_BigWorld/SM_BW_CollectionObject/SMC_BW_CollectionObject")
local lt_BW_CO_InstanceRecycler = require("Module/MainModule_BigWorld/SM_BW_CollectionObject/ModuleSystem/lt_BW_CO_InstanceRecycler")
local Util = require("Module/MainModule_BigWorld/SM_BW_CollectionObject/ModuleSystem/lt_BW_CO_CollectionUtil")
function s_BW_CO_WorldCollectionSystem:OnConstruct(WaitingList)
  self.Recycler = lt_BW_CO_InstanceRecycler:New(self, SubModuleConfig.DestroyQueueSize)
  self.Timer_StaticItem = _SP.DeclarationUtil.LuaTimerEvent()
  self.StaticServerItemMap = {}
  self.ActiveCollectionInstanceIDs = {}
  self.CollectionStatisticsIDs = {}
  self.CollectionStatisticsStatus = {}
  self.CollectionObjList = {}
  self.RadarObjList = {}
  self.PendingLockObjects = {}
  self.PendingCreateObjects = {}
  self.PendingCreateObjectList = {}
  self.PendingCalcDistanceIds = {}
  self.FindNearByRegionRange = 12800
  self.FindNearByRegionTime = 4.0
  self.FindNearByRegionTimer = 0
  self.IsDoTask = false
  self.IsPrepareCollectionAsset = false
  self.SkyCollectionCfgIds = {}
  self.CoreCollectionInfo = {}
  self.CurrentScalePlatform = nil
  self.CurrentScaleLevel = nil
  self.NearLoadRadius = 0
  self.NearLoadRadiusSqr = 0
  self.FarUnloadFactor = 1.2
  self.FarUnloadRadiusSqr = 0
  self.SkyNearLoadRadius = 0
  self.SkyNearLoadRadiusSqr = 0
  self.CalcDistanceMaxNum = 0
  self.StaticItemUpdateTime = 0
end
function s_BW_CO_WorldCollectionSystem:OnInitialize(WaitingList)
  self.CollectionSystem = self:GetSubModuleOtherSystem("CollectionSystem")
  self.CollectionObjectTable = self.CollectionSystem.CollectionObjectTable
  self.WorldClientDataTable = self.CollectionSystem.WorldClientDataTable
  self.WorldCollectObjTable = self.CollectionSystem.WorldCollectObjTable
  self.SystemNameIndex = UE.ESPLESystemType.CollectionObjectEditMode
  self.WorldRegionSubModule = self.ParentSubModule.MainModule:GetSubModule("WorldRegionModule")
  self.InstanceSystem = self.ParentSubModule.MainModule:GetSubModule("InstanceSystemModule")
  self.DynamicScaleChangeEventID = _SP.DynamicScaleSystem:RegisterCurrentScaleLevelChangedDelegate(self, self.OnDynamicScaleChange)
  self:OnDynamicScaleChange()
  self:InitSkyCollectionCfgIds()
  self:InitStaticServerItemMap()
  self:InitCollectionStatistics()
  self:InitCoreCollectionInfo()
  self.Recycler:InitializeInstancePool(SubModuleConfig.EntityPoolSize)
  self.Timer_StaticItem:Bind(self, self.OnStaticItemUpdate)
  if self.InstanceSystem ~= nil then
    self.InstanceStateChangedEventID = self.InstanceSystem:RegisterOnInstanceStateChangeEvent(self.SystemNameIndex, self, self.OnInstanceStateChanged)
    local tmpLoadingRange = self.InstanceSystem:GetLoadingRange(self.SystemNameIndex)
    self:SetInstanceSystemParams(self.SystemNameIndex, tmpLoadingRange)
  end
end
function s_BW_CO_WorldCollectionSystem:OnActive(WaitingList)
  if self.Timer_StaticItem ~= nil then
    self.Timer_StaticItem:Start(true, self.StaticItemUpdateTime)
  end
end
function s_BW_CO_WorldCollectionSystem:OnClear(waitingList)
  if self.Timer_StaticItem ~= nil then
    self.Timer_StaticItem:Reset()
  end
  self:Log(string.format("Clear all %d", #self.CollectionObjList))
  for uuid, _v0 in pairs(self.CollectionObjList) do
    self:DestroyObjectInternal(uuid, true)
  end
  self.CollectionObjList = {}
  self.RadarObjList = {}
  self.ActiveCollectionInstanceIDs = {}
  self.StaticServerItemMap = {}
  self.PendingCreateObjects = {}
  self.CollectionStatisticsIDs = {}
  self.CollectionStatisticsStatus = {}
  self.PendingCreateObjectList = {}
  self.PendingCalcDistanceIds = {}
  self.PendingLockObjects = {}
  self.Recycler:Clear()
  self.IsPrepareCollectionAsset = false
  self.IsDoTask = false
  self.SkyCollectionCfgIds = {}
  self.CoreCollectionInfo = {}
end
function s_BW_CO_WorldCollectionSystem:OnUnInitialize()
  if self.DynamicScaleChangeEventID ~= nil then
    _SP.DynamicScaleSystem:UnRegisterCurrentScaleLevelChangedDelegate(self.DynamicScaleChangeEventID)
    self.DynamicScaleChangeEventID = nil
  end
  if self.InstanceSystem ~= nil then
    if self.InstanceStateChangedEventID ~= nil then
      self.InstanceSystem:UnRegisterOnInstanceStateChangeEvent(self.SystemNameIndex, self.InstanceStateChangedEventID)
      self.InstanceStateChangedEventID = nil
    end
  end
  if self.Timer_StaticItem ~= nil then
    self.Timer_StaticItem:UnBind()
    self.Timer_StaticItem:Reset()
    self.Timer_StaticItem = nil
  end
  self.CollectionSystem = nil
  self.CollectionObjectTable = nil
  self.WorldClientDataTable = nil
  self.WorldCollectObjTable = nil
  self.WorldRegionSubModule = nil
  self.InstanceSystem = nil
end
function s_BW_CO_WorldCollectionSystem:GetCollectionSystem()
  if self.CollectionSystem == nil then
    self.CollectionSystem = self:GetSubModuleOtherSystem("CollectionSystem")
  end
  return self.CollectionSystem
end
function s_BW_CO_WorldCollectionSystem:OnDynamicScaleChange()
  local ScalePlatform = _SP.DynamicScaleSystem:GetScalePlatform()
  local ScaleLevel = _SP.DynamicScaleSystem:GetCurrentScaleLevel()
  self:Log(string.format("OnDynamicScaleChange %s %s", ScaleLevel, ScalePlatform))
  local LevelConfig = nil
  local PlatformConfig = SubModuleConfig.DynamicScaleConfig[ScalePlatform]
  if PlatformConfig == nil then
    self:LogWarn(string.format("Not found %d scale platform config, Use default config ", ScalePlatform))
  else
    LevelConfig = PlatformConfig[ScaleLevel]
    if LevelConfig == nil then
      self:LogWarn(string.format("Not found %d scale platform config, Use default config", ScaleLevel))
    end
  end
  if LevelConfig == nil then
    LevelConfig = SubModuleConfig.DynamicScaleConfig[-1]
  end
  self.CurrentScalePlatform = ScalePlatform
  self.CurrentScaleLevel = ScaleLevel
  self.NearLoadRadius = LevelConfig.NearLoadRadius
  self.NearLoadRadiusSqr = LevelConfig.NearLoadRadius * LevelConfig.NearLoadRadius
  self.FarUnloadFactor = LevelConfig.FarUnloadFactor
  self.FarUnloadRadiusSqr = self.NearLoadRadiusSqr * self.FarUnloadFactor * self.FarUnloadFactor
  self.SkyNearLoadRadius = LevelConfig.SkyNearLoadRadius
  self.SkyNearLoadRadiusSqr = LevelConfig.SkyNearLoadRadius * LevelConfig.SkyNearLoadRadius
  self.CalcDistanceMaxNum = LevelConfig.CalcDistanceMaxNum
  self:SetCalcDistanceTimeInterval(LevelConfig.StaticItemUpdateTime)
  self:Log(string.format("OnDynamicScaleChange Set Param %s %s Sky:%s %s %s", LevelConfig.NearLoadRadius, self.FarUnloadFactor, LevelConfig.SkyNearLoadRadius, self.CalcDistanceMaxNum, self.StaticItemUpdateTime))
end
function s_BW_CO_WorldCollectionSystem:InitSkyCollectionCfgIds()
  self.SkyCollectionCfgIds = {}
  if self.CollectionObjectTable ~= nil then
    for cfgId, TableData in pairs(self.CollectionObjectTable) do
      if TableData.IsSkyCollection == true then
        self.SkyCollectionCfgIds[cfgId] = true
      end
    end
  end
end
function s_BW_CO_WorldCollectionSystem:InitStaticServerItemMap()
  self.StaticServerItemMap = {}
  if self.WorldClientDataTable == nil then
    self:LogError("InitStaticServerItemMap WorldClientDataTable is nil")
    return
  end
  if self.WorldCollectObjTable == nil then
    self:LogError("InitStaticServerItemMap WorldCollectObjTable is nil")
    return
  end
  for StaticID, _v0 in pairs(self.WorldCollectObjTable) do
    local StaticItemInfo = self:BuildStaticItemInfo(StaticID)
    if StaticItemInfo ~= nil then
      self.StaticServerItemMap[StaticID] = StaticItemInfo
    end
  end
end
function s_BW_CO_WorldCollectionSystem:BuildStaticItemInfo(StaticID)
  local WorldData = self.WorldCollectObjTable and self.WorldCollectObjTable[StaticID]
  if WorldData == nil then
    self:LogError(string.format("BuildStaticItemInfo static config not found ID=%s", tostring(StaticID)))
    return nil
  end
  local ClientData = self.WorldClientDataTable and self.WorldClientDataTable[StaticID]
  if ClientData == nil then
    self:LogError(string.format("BuildStaticItemInfo client config not found ID=%s", tostring(StaticID)))
    return nil
  end
  local Status = SubModuleConfig.EnmCollectionStatus.ECS_CAN_COLLECT
  if ClientData.InitialState == SubModuleConfig.ServerLockState then
    Status = SubModuleConfig.EnmCollectionStatus.ECS_LOCK
  elseif ClientData.InitialState ~= SubModuleConfig.ServerUnlockState then
    self:LogError(string.format("Unknown static collection initial state ID=%s state=%s", tostring(StaticID), tostring(ClientData.InitialState)))
  end
  return {uniq_id = StaticID, cfg_id = WorldData.TemplateID, status = Status, status_time = 0, block_id = WorldData.BlockID, location = {x = WorldData.PosX, y = WorldData.PosY, z = WorldData.PosZ}, rotation = {pitch = WorldData.Pitch, yaw = WorldData.Direction, roll = WorldData.Roll}, from_type = SubModuleConfig.EnmCollectionFromType.ECOLLECT_FROM_TABLE, from_id = 0, from_location = {x = WorldData.PosX, y = WorldData.PosY, z = WorldData.PosZ}}
end
function s_BW_CO_WorldCollectionSystem:GetStaticItemInfo(StaticID)
  return self.StaticServerItemMap[StaticID]
end
function s_BW_CO_WorldCollectionSystem:InitCollectionStatistics()
  self.CollectionStatisticsIDs = {}
  self.CollectionStatisticsStatus = {}
  for StaticID, WorldData in pairs(self.WorldCollectObjTable) do
    local MapID = WorldData.BlockID
    local CollectionData = self.CollectionObjectTable[WorldData.TemplateID]
    if CollectionData == nil then
      self:LogError(string.format("InitCollectionStatistics collection config not found StaticID=%s TemplateID=%s", tostring(StaticID), tostring(WorldData.TemplateID)))
    end
    local Category = CollectionData and CollectionData.CollectionCategory
    if Category then
      local MapCategories = self.CollectionStatisticsIDs[MapID]
      if MapCategories == nil then
        MapCategories = {}
        if self.CollectionStatisticsIDs[MapID] == nil then
          self.CollectionStatisticsIDs[MapID] = MapCategories
        end
      end
      local IDs = MapCategories[Category]
      if IDs == nil then
        IDs = {}
        MapCategories[Category] = IDs
      end
      IDs[#IDs + 1] = StaticID
    end
  end
end
function s_BW_CO_WorldCollectionSystem:GetCollectionStatistics(MapID, Category, StatusMap)
  local MapCategories = self.CollectionStatisticsIDs[MapID]
  local IDs = MapCategories and MapCategories[Category]
  if IDs == nil then
    return 0, 0
  end
  local Status = StatusMap or self.CollectionStatisticsStatus
  local CompletedCount = 0
  for _k0, StaticID in ipairs(IDs) do
    if Util.IsCompletedStatus(Status[StaticID]) then
      CompletedCount = CompletedCount + 1
    end
  end
  return #IDs, CompletedCount
end
function s_BW_CO_WorldCollectionSystem:InitCoreCollectionInfo()
  self.CoreCollectionInfo = {}
  if self.CollectionObjectTable == nil then
    return
  end
  if self.WorldCollectObjTable == nil then
    return
  end
  local TemplateIdToCoreCollectionID = {}
  for _k0, TableData in pairs(self.CollectionObjectTable) do
    if TableData.DropCoreCollectionID ~= nil then
      if 0 < TableData.DropCoreCollectionID then
        TemplateIdToCoreCollectionID[TableData.ID] = TableData.DropCoreCollectionID
      end
    end
  end
  for _k1, WorldTableData in pairs(self.WorldCollectObjTable) do
    local CoreCollectionID = TemplateIdToCoreCollectionID[WorldTableData.TemplateID]
    if CoreCollectionID ~= nil then
      if self.CoreCollectionInfo[CoreCollectionID] == nil then
        self.CoreCollectionInfo[CoreCollectionID] = {}
      end
      table.insert(self.CoreCollectionInfo[CoreCollectionID], WorldTableData.ID)
    end
  end
end
function s_BW_CO_WorldCollectionSystem:IsWorldItem(itemInfo)
  local _v0
  if itemInfo == nil then
    _v0 = false
  elseif itemInfo.uniq_id == nil then
    _v0 = false
  else
    _v0 = Util.IsStaticCollectionUID(itemInfo.uniq_id)
  end
  return _v0
end
function s_BW_CO_WorldCollectionSystem:IsOwnedUUID(uuid)
  return self.StaticServerItemMap[uuid] ~= nil and true or self.CollectionObjList[uuid] ~= nil
end
function s_BW_CO_WorldCollectionSystem:GetOrCreateServerItem(StaticID)
  local StaticItemInfo = self.StaticServerItemMap[StaticID]
  if StaticItemInfo == nil then
    local StaticItemInfo_2 = self:BuildStaticItemInfo(StaticID)
    if StaticItemInfo_2 ~= nil then
      self.StaticServerItemMap[StaticID] = StaticItemInfo_2
    end
    return StaticItemInfo_2
  end
  return StaticItemInfo
end
function s_BW_CO_WorldCollectionSystem:RemoveServerItem(uuid)
  self.StaticServerItemMap[uuid] = nil
end
function s_BW_CO_WorldCollectionSystem:RemoveCollectionObjectMapTag(StaticID)
  local UISystem = self:GetSubModuleOtherSystem("CollectionUISystem")
  if UISystem ~= nil then
    UISystem:RemoveCollectionObjectMapTag(StaticID)
  end
end
function s_BW_CO_WorldCollectionSystem:UpdateServerItemData(uuid, itemInfo)
  if itemInfo == nil then
    return
  end
  if Util.IsStaticCollectionUID(uuid) then
    self.CollectionStatisticsStatus[uuid] = itemInfo.status
    local StaticItemInfo = self.StaticServerItemMap[uuid]
    if StaticItemInfo ~= nil then
      StaticItemInfo.status = itemInfo.status
    end
    return
  end
end
function s_BW_CO_WorldCollectionSystem:OnStaticStatusChanged(StaticID, Status)
  self.CollectionStatisticsStatus[StaticID] = Status
  local EnrichmentAreaTrack = self:GetSubModuleOtherSystem("EnrichmentAreaTrack")
  if Util.IsCompletedStatus(Status) then
    self:RemoveCollectionObjectMapTag(StaticID)
  end
  if Util.IsDestroyedStatus(Status) then
    if EnrichmentAreaTrack ~= nil then
      EnrichmentAreaTrack:OnCollectionObjectStatusChanged(StaticID, Status)
    end
    self:DestroyObjectInternal(StaticID, true)
    return
  end
  local StaticItemInfo = self.StaticServerItemMap[StaticID]
  if StaticItemInfo == nil then
    self:LogError(string.format("Static collection config not found ID=%s", tostring(StaticID)))
    return
  end
  StaticItemInfo.status = Status
  if EnrichmentAreaTrack ~= nil then
    EnrichmentAreaTrack:OnCollectionObjectStatusChanged(StaticID, Status)
  end
  if self.CollectionObjList[StaticID] ~= nil then
    local ItemInfo = self:GetStaticItemInfo(StaticID)
    if ItemInfo ~= nil then
      self:UpdateCollectionObjectInfo(StaticID, ItemInfo)
    end
  end
end
function s_BW_CO_WorldCollectionSystem:OnCollectionNtfItem(itemInfo)
  if self:IsWorldItem(itemInfo) then
    if itemInfo.status == nil then
      return
    end
    local uuid = itemInfo.uniq_id
    if self:GetOrCreateServerItem(uuid) == nil then
      self:LogError(string.format("OnCollectionNtfItem static item create failed, ID=%s", tostring(uuid)))
      return
    end
    self:OnStaticStatusChanged(uuid, itemInfo.status)
    return
  end
end
function s_BW_CO_WorldCollectionSystem:IsCreatedOrPending(UniqueID)
  return self.CollectionObjList[UniqueID] ~= nil and true or self.PendingCreateObjects[UniqueID] ~= nil
end
function s_BW_CO_WorldCollectionSystem:TryCreateObject(ItemInfo)
  if ItemInfo ~= nil then
    if self:IsCreatedOrPending(ItemInfo.uniq_id) == false then
      self.PendingCreateObjects[ItemInfo.uniq_id] = ItemInfo
    end
  end
end
function s_BW_CO_WorldCollectionSystem:CreateCollectionObject(ItemInfo)
  _SP.SPUtil.BeginProfile("WorldCollectionSystem_CreateCollectionObject")
  if Util.IsDestroyedStatus(ItemInfo.status) then
    return nil
  end
  local CollectionConfig = self.CollectionObjectTable[ItemInfo.cfg_id]
  local ClientConfig, instance, InteractingObjectSystem
  if CollectionConfig == nil then
    ClientConfig = self.WorldClientDataTable[ItemInfo.uniq_id]
    instance = self.Recycler:AllocateInstance()
    InteractingObjectSystem = self:GetInteractingObjectSystem()
    instance:Initialize(ItemInfo, ClientConfig, InteractingObjectSystem)
    instance.Delegate_OnEnterOperateState:Bind(self, self.OnCollectObjEnterOperateState)
    instance.Delegate_OnEnterDestroyState:Bind(self, self.OnCollectObjEnterDestroyState)
    instance.Delegate_OnStartSpawnFly:Bind(self, self.OnCollectObjStartSpawnFly)
    self:OnNewItemCreated(ItemInfo.uniq_id, instance)
    _SP.SPUtil.EndProfile()
    return instance
  end
  if Util.IsCollectedStatus(ItemInfo.status) then
    if CollectionConfig.AutoDestroy == true then
      return nil
    end
    ClientConfig = self.WorldClientDataTable[ItemInfo.uniq_id]
    instance = self.Recycler:AllocateInstance()
    InteractingObjectSystem = self:GetInteractingObjectSystem()
    instance:Initialize(ItemInfo, ClientConfig, InteractingObjectSystem)
    instance.Delegate_OnEnterOperateState:Bind(self, self.OnCollectObjEnterOperateState)
    instance.Delegate_OnEnterDestroyState:Bind(self, self.OnCollectObjEnterDestroyState)
    instance.Delegate_OnStartSpawnFly:Bind(self, self.OnCollectObjStartSpawnFly)
    self:OnNewItemCreated(ItemInfo.uniq_id, instance)
    _SP.SPUtil.EndProfile()
    return instance
  end
  ClientConfig = self.WorldClientDataTable[ItemInfo.uniq_id]
  instance = self.Recycler:AllocateInstance()
  InteractingObjectSystem = self:GetInteractingObjectSystem()
  instance:Initialize(ItemInfo, ClientConfig, InteractingObjectSystem)
  instance.Delegate_OnEnterOperateState:Bind(self, self.OnCollectObjEnterOperateState)
  instance.Delegate_OnEnterDestroyState:Bind(self, self.OnCollectObjEnterDestroyState)
  instance.Delegate_OnStartSpawnFly:Bind(self, self.OnCollectObjStartSpawnFly)
  self:OnNewItemCreated(ItemInfo.uniq_id, instance)
  _SP.SPUtil.EndProfile()
  return instance
end
function s_BW_CO_WorldCollectionSystem:OnNewItemCreated(uuid, NewItem)
  if NewItem ~= nil then
    self.CollectionObjList[uuid] = NewItem
    if 0 < NewItem.RadarID then
      self.RadarObjList[uuid] = NewItem
    end
    local CollectionSystem = self:GetCollectionSystem()
    if CollectionSystem.ShouldLockAllInstances == true then
      if CollectionSystem.InWantedPoster == false then
        self:LockSingleObject(NewItem)
      end
    end
  end
end
function s_BW_CO_WorldCollectionSystem:DestroyObjectInternal(uuid, clearData)
  if self.PendingCreateObjects[uuid] ~= nil then
    self.PendingCreateObjects[uuid] = nil
  end
  local IsOperateExceedLimit = false
  if self.CollectionObjList[uuid] ~= nil then
    local CollectionObj = self.CollectionObjList[uuid]
    IsOperateExceedLimit = CollectionObj.OperateExceedLimit
    self.Recycler:ReleaseInstance(CollectionObj)
    self.CollectionObjList[uuid] = nil
    self.RadarObjList[uuid] = nil
    self.PendingLockObjects[uuid] = nil
  end
  if clearData then
    if IsOperateExceedLimit == false then
      self:RemoveServerItem(uuid)
    end
  end
  self.Recycler:ClearPendingForceDestroy(uuid)
end
function s_BW_CO_WorldCollectionSystem:ScheduleDestroy(uuid, clearData)
  self.Recycler:ScheduleDestroy(uuid, clearData)
end
function s_BW_CO_WorldCollectionSystem:AddPendingCreate(instance)
  table.insert(self.PendingCreateObjectList, instance)
end
function s_BW_CO_WorldCollectionSystem:CreateCollectionObjectInternal()
  if #self.PendingCreateObjectList <= 0 then
    return
  end
  for _k0, Object in ipairs(self.PendingCreateObjectList) do
    if Object ~= nil then
      Object:CreateCollectionObject()
    end
  end
  self.PendingCreateObjectList = {}
end
function s_BW_CO_WorldCollectionSystem:GetInteractingObjectSystem()
  if self.CachedInteractingObjectSystem == nil then
    local InteractingSubModule = self.ParentSubModule.MainModule:GetSubModule("InteractingObjectSubModule")
    if InteractingSubModule ~= nil then
      self.CachedInteractingObjectSystem = InteractingSubModule:GetSubModuleSystem("ObjectLoaderSystem")
    end
    return self.CachedInteractingObjectSystem
  end
  return self.CachedInteractingObjectSystem
end
function s_BW_CO_WorldCollectionSystem:OnCoreTick(DeltaTime)
  if self.ParentSubModule:IsGlobalSystemPauseActive(UE.ESPGameSystemPauseType.UIOpen) then
    return
  end
  self:CreateCollectionObjectInternal()
  self.IsDoTask = false
  if self.IsDoTask == true then
    return
  end
  self.Timer_StaticItem:TickEvent(DeltaTime)
  self.Recycler:Tick(DeltaTime)
  local SpawnedObjectNum = 0
  for uuid, Item in pairs(self.PendingCreateObjects) do
    local SpawnedObject = self:CreateCollectionObject(Item)
    self.PendingCreateObjects[uuid] = nil
    if SpawnedObject ~= nil then
      SpawnedObjectNum = SpawnedObjectNum + 1
      if SubModuleConfig.SpawnQueueSize <= SpawnedObjectNum then
        break
      end
    end
  end
end
function s_BW_CO_WorldCollectionSystem:OnStaticItemUpdate()
  local CollectionSystem = self:GetCollectionSystem()
  if CollectionSystem:IsInFight() then
    return
  end
  if CollectionSystem:IsGlobalHide() then
    return
  end
  for locateid, _v0 in pairs(self.ActiveCollectionInstanceIDs) do
    if self.StaticServerItemMap[locateid] ~= nil then
      if self.PendingCalcDistanceIds[locateid] == nil then
        self.PendingCalcDistanceIds[locateid] = false
      end
    end
  end
  local VisibilityModule = self.ParentSubModule.MainModule:GetSubModule("VisibilityModule")
  if VisibilityModule == nil then
    return
  end
  local CalcDistanceNum = 0
  local CalcDistanceCompleted = true
  for locateid_2, isCompleted in pairs(self.PendingCalcDistanceIds) do
    if isCompleted == false then
      self.PendingCalcDistanceIds[locateid_2] = true
      local ServerItem = self:GetStaticItemInfo(locateid_2)
      if ServerItem == nil then
        self.PendingCalcDistanceIds[locateid_2] = nil
      else
        local uuid = ServerItem.uniq_id
        local loadRadius = self.NearLoadRadius
        if self.SkyCollectionCfgIds[ServerItem.cfg_id] then
          loadRadius = self.SkyNearLoadRadius
        end
        local IsVisibility, CameraDistance = VisibilityModule:CheckStaticObjectVisibility(ServerItem.uniq_id, self.SystemNameIndex, ServerItem.location.x, ServerItem.location.y, ServerItem.location.z, loadRadius)
        if CameraDistance < SubModuleConfig.VisibilitySafeDistance then
          IsVisibility = true
        end
        if IsVisibility then
          if self:IsCreatedOrPending(uuid) == false then
            self:TryCreateObject(ServerItem)
          elseif self.CollectionObjList[uuid] ~= nil then
            local CurrentCollection = self.CollectionObjList[uuid]
            CurrentCollection:ActiveObject()
            CurrentCollection.DistanceToPlayer = CameraDistance
          end
        elseif self:IsCreatedOrPending(uuid) == true then
          if self.CollectionObjList[uuid] ~= nil then
            self.CollectionObjList[uuid]:DeActiveObject()
            self.CollectionObjList[uuid].DistanceToPlayer = CameraDistance
          end
        end
        CalcDistanceNum = CalcDistanceNum + 1
        if self.CalcDistanceMaxNum < CalcDistanceNum then
          CalcDistanceCompleted = false
          break
        end
      end
    else
      self.PendingCalcDistanceIds[locateid_2] = true
    end
  end
  if CalcDistanceCompleted then
    for uuid_2 in pairs(self.PendingCalcDistanceIds) do
      self.PendingCalcDistanceIds[uuid_2] = nil
    end
  end
  self.IsDoTask = true
end
function s_BW_CO_WorldCollectionSystem:OnInstanceStateChanged(InstanceState, SystemNameIndex, InstanceIDs)
  local CollectionSystem = self:GetCollectionSystem()
  if not self.IsPrepareCollectionAsset then
    self.IsPrepareCollectionAsset = true
    self:PrepareCollectionAsset()
  end
  if SystemNameIndex == self.SystemNameIndex then
    if InstanceState == 0 then
      for _k0, ID in pairs(InstanceIDs) do
        if self.ActiveCollectionInstanceIDs[ID] ~= nil then
          self.ActiveCollectionInstanceIDs[ID] = nil
          local msg_item = self:GetStaticItemInfo(ID)
          if msg_item ~= nil then
            self:ScheduleDestroy(msg_item.uniq_id, false)
          end
        end
      end
    elseif InstanceState == 2 then
      for _k1, ID_2 in pairs(InstanceIDs) do
        if self.ActiveCollectionInstanceIDs[ID_2] == nil then
          self.ActiveCollectionInstanceIDs[ID_2] = true
        end
      end
    end
  end
end
function s_BW_CO_WorldCollectionSystem:SetInstanceSystemParams(SystemNameIndex, FindNearByRegionRange)
  if FindNearByRegionRange ~= nil then
    if 0 < FindNearByRegionRange then
      self.FindNearByRegionRange = FindNearByRegionRange
    end
  end
end
function s_BW_CO_WorldCollectionSystem:SetCalcDistanceTimeInterval(InValue)
  self.StaticItemUpdateTime = InValue
  if self.Timer_StaticItem ~= nil then
    if self.Timer_StaticItem:IsStart() == true then
      self.Timer_StaticItem:Reset()
      self.Timer_StaticItem:Start(true, InValue)
    end
  end
end
function s_BW_CO_WorldCollectionSystem:SetCollectObjLoadDist(InDist)
  self.NearLoadRadius = InDist
  self.NearLoadRadiusSqr = InDist * InDist
  self.FarUnloadRadiusSqr = self.NearLoadRadiusSqr * self.FarUnloadFactor * self.FarUnloadFactor
end
function s_BW_CO_WorldCollectionSystem:SetSkyCollectObjLoadDist(InDist)
  self.SkyNearLoadRadius = InDist
  self.SkyNearLoadRadiusSqr = InDist * InDist
end
function s_BW_CO_WorldCollectionSystem:SetCalcDistanceMaxNum(InValue)
  self.CalcDistanceMaxNum = InValue
end
function s_BW_CO_WorldCollectionSystem:LockAllObjects()
  for _k0, v in pairs(self.CollectionObjList) do
    if v:IsNeedLock() == true then
      self:LockSingleObject(v)
    end
  end
end
function s_BW_CO_WorldCollectionSystem:UnlockAllObjects()
  for _k0, v in pairs(self.PendingLockObjects) do
    if v ~= nil then
      v:TryUnLockObject()
    end
  end
  self.PendingLockObjects = {}
end
function s_BW_CO_WorldCollectionSystem:LockSingleObject(Object)
  if Object ~= nil then
    if Object:TryLockObject() then
      self.PendingLockObjects[Object.ServerID] = Object
    end
  end
end
function s_BW_CO_WorldCollectionSystem:OnGlobalHide(bHide)
  if bHide then
    for _k0, v in pairs(self.CollectionObjList) do
      if v ~= nil then
        v:DeActiveObject()
      end
    end
  end
end
function s_BW_CO_WorldCollectionSystem:UpdateCollectionObjectInfo(uuid, itemInfo)
  if self:IsWorldItem(itemInfo) then
    self:UpdateServerItemData(uuid, itemInfo)
    if Util.IsCompletedStatus(itemInfo.status) then
      self:RemoveCollectionObjectMapTag(uuid)
    end
    if self.CollectionObjList[uuid] ~= nil then
      local tmp_co = self.CollectionObjList[uuid]
      if tmp_co ~= nil then
        if Util.IsCollectedStatus(itemInfo.status) then
          if tmp_co.AutoDestroy == true then
            tmp_co:RefreshCollectionItemInfo(itemInfo)
            self.Recycler:ScheduleForceDestroy(uuid, SubModuleConfig.ForceDestroyTime)
          elseif Util.IsDestroyedStatus(itemInfo.status) then
            self:DestroyObjectInternal(uuid, true)
          else
            tmp_co:RefreshCollectionItemInfo(itemInfo)
          end
        elseif Util.IsDestroyedStatus(itemInfo.status) then
          self:DestroyObjectInternal(uuid, true)
        else
          tmp_co:RefreshCollectionItemInfo(itemInfo)
        end
      end
    end
    return
  end
end
function s_BW_CO_WorldCollectionSystem:OperateCollectionObjectInfo(uuid, itemInfo)
  if Util.IsStaticCollectionUID(uuid) then
    if itemInfo == nil then
      return
    end
    if itemInfo.status == nil then
      return
    end
    self.CollectionStatisticsStatus[uuid] = itemInfo.status
    local StaticItemInfo = self:GetStaticItemInfo(uuid)
    if StaticItemInfo == nil then
      self:LogError(string.format("Static collection config not found ID=%s", tostring(uuid)))
      return
    end
    StaticItemInfo.status = itemInfo.status
    self:UpdateServerItemData(uuid, StaticItemInfo)
    local EnrichmentAreaTrack = self:GetSubModuleOtherSystem("EnrichmentAreaTrack")
    if EnrichmentAreaTrack ~= nil then
      EnrichmentAreaTrack:OnCollectionObjectStatusChanged(uuid, itemInfo.status)
    end
    if Util.IsCompletedStatus(StaticItemInfo.status) then
      self:RemoveCollectionObjectMapTag(uuid)
    end
    if self.CollectionObjList[uuid] ~= nil then
      local tmp_co = self.CollectionObjList[uuid]
      if tmp_co ~= nil then
        if Util.IsCompletedStatus(StaticItemInfo.status) then
          if tmp_co.AutoDestroy == true then
            tmp_co:OperateCollectionItemInfo(StaticItemInfo)
            self.Recycler:ScheduleForceDestroy(uuid, SubModuleConfig.ForceDestroyTime)
          else
            tmp_co:OperateCollectionItemInfo(StaticItemInfo)
          end
        else
          tmp_co:OperateCollectionItemInfo(StaticItemInfo)
        end
      end
    end
    return
  end
end
function s_BW_CO_WorldCollectionSystem:OnCollectObjEnterDestroyState(InServerID)
  self:Log(string.format("OnCollectObjEnterDestroyState Obj:%d", InServerID))
  local tempCO = self.CollectionObjList[InServerID]
  if tempCO == nil then
    self:LogWarn(string.format("OnCollectObjEnterDestroyState Obj:%d is nil", InServerID))
  elseif tempCO.AutoDestroy == true then
    tempCO.Delegate_OnEnterDestroyState:UnBind()
    self:ScheduleDestroy(InServerID, true)
  end
end
function s_BW_CO_WorldCollectionSystem:OnOperateExceedLimit(uuid)
  if self:IsOwnedUUID(uuid) then
    if self.CollectionObjList[uuid] ~= nil then
      self.CollectionObjList[uuid]:SetOperateExceedLimit()
    end
    self.Recycler:ScheduleForceDestroy(uuid, 5)
    return
  end
end
function s_BW_CO_WorldCollectionSystem:OnOperateFailed(uuid)
  if self:IsOwnedUUID(uuid) then
    if self.CollectionObjList[uuid] ~= nil then
      self.CollectionObjList[uuid]:ResetOnOperateFailed()
      self.CollectionObjList[uuid].Delegate_OnEnterOperateState:Bind(self, self.OnCollectObjEnterOperateState)
    end
    return
  end
end
function s_BW_CO_WorldCollectionSystem:OnOperateServerFail(uuid)
  if self:IsOwnedUUID(uuid) then
    if self.CollectionObjList[uuid] ~= nil then
      local CollectionObject = self.CollectionObjList[uuid]
      CollectionObject:ReturnToPreviousStateOnFaild()
      CollectionObject.Delegate_OnEnterOperateState:Bind(self, self.OnCollectObjEnterOperateState)
    end
    return
  end
end
function s_BW_CO_WorldCollectionSystem:OnRetryPendingOperateObject(InServerID)
  if self:IsOwnedUUID(InServerID) then
    self:OnCollectObjEnterOperateState(InServerID)
  end
end
function s_BW_CO_WorldCollectionSystem:OnCollectObjEnterOperateState(InServerID)
  self:Log(string.format("Try Claim Collect Obj:%d", InServerID))
  local CollectionObject = self.CollectionObjList[InServerID]
  if CollectionObject == nil then
    self:GetCollectionSystem():ClearPendingOperateObject(InServerID)
    self:LogWarn(string.format("OnCollectObjEnterOperateState Obj:%d is nil", InServerID))
  else
    self:GetCollectionSystem():Send_CS_COLLECTION_OPERATE_Req(CollectionObject)
  end
end
function s_BW_CO_WorldCollectionSystem:OnCollectObjStartSpawnFly(InServerID)
  if self.CollectionObjList[InServerID] ~= nil then
    self.CollectionObjList[InServerID].Delegate_OnStartSpawnFly:UnBind()
  end
end
function s_BW_CO_WorldCollectionSystem:GetNearestCandidate()
  local ResultTrans = nil
  local MinDist = nil
  for _k0, v in pairs(self.CollectionObjList) do
    if v ~= nil then
      if v:IsAvailable() == true then
        local Dist = v:GetDistanceToPlayer()
        if 0 <= Dist then
          if MinDist == nil then
            MinDist = Dist
            ResultTrans = v:GetObjectTransform()
          elseif Dist < MinDist then
            MinDist = Dist
            ResultTrans = v:GetObjectTransform()
          end
        end
      end
    end
  end
  return ResultTrans, MinDist
end
function s_BW_CO_WorldCollectionSystem:GetNearestRadarCandidate()
  local ResultInstanceID = nil
  local MinDist = nil
  for _k0, v in pairs(self.RadarObjList) do
    if v ~= nil then
      if v:IsAvailable() == true then
        local Dist = v:GetDistanceToPlayer()
        if 0 <= Dist then
          if MinDist == nil then
            MinDist = Dist
            ResultInstanceID = v:GetInteractingObjectInstanceID()
          elseif Dist < MinDist then
            MinDist = Dist
            ResultInstanceID = v:GetInteractingObjectInstanceID()
          end
        end
      end
    end
  end
  return ResultInstanceID, MinDist
end
function s_BW_CO_WorldCollectionSystem:GetNearestCoreCollectionLocation(InCoreCollectionID)
  if self.CoreCollectionInfo == nil then
    return false
  end
  if self.CoreCollectionInfo[InCoreCollectionID] == nil then
    return false
  end
  local RoleManagerModule = _SP.ModuleManager:GetSubModule("RoleManager")
  if RoleManagerModule == nil then
    _SP.Logger.LogWarn(string.format("s_BW_CO_WorldCollectionSystem GetNearestCoreCollectionLocation RoleManager is nil"))
    return false
  end
  local ResultLocation = nil
  local ResultData = nil
  local MinDist = nil
  local X, Y, Z = RoleManagerModule:GetCharacterLocation()
  for _k0, id in ipairs(self.CoreCollectionInfo[InCoreCollectionID]) do
    local WorldCollectionData = self.WorldCollectObjTable[id]
    if WorldCollectionData ~= nil then
      if self:CanTrackCoreCollectionLocation(id) then
        local DistSqr = self:GetItemDistanceSqr(X, Y, Z, WorldCollectionData)
        if MinDist == nil then
          MinDist = DistSqr
          ResultData = WorldCollectionData
        elseif DistSqr < MinDist then
          MinDist = DistSqr
          ResultData = WorldCollectionData
        end
      end
    end
  end
  if ResultData == nil then
    return false
  end
  local ResultLocation_2 = {
    x = ResultData.PosX,
    y = ResultData.PosY,
    z = ResultData.PosZ,
  }
  return true, ResultLocation_2, ResultData.ID
end
function s_BW_CO_WorldCollectionSystem:CanTrackCoreCollectionLocation(InLocateID)
  local ServerItem = self:GetStaticItemInfo(InLocateID)
  if ServerItem == nil then
    return false
  end
  local collectionStatus = SubModuleConfig.EnmCollectionStatus
  if Util.IsCompletedStatus(ServerItem.status) then
    return false
  end
  if self.Recycler:HasPendingForceDestroy(ServerItem.uniq_id) then
    return false
  end
  return true
end
function s_BW_CO_WorldCollectionSystem:GetCollectionLocationFromInstanceID(InCollectionInstanceID)
  if self.WorldCollectObjTable == nil then
    return false, nil
  end
  local WorldCollectData = self.WorldCollectObjTable[InCollectionInstanceID]
  if WorldCollectData == nil then
    return false, nil
  end
  local location = {
    x = WorldCollectData.PosX,
    y = WorldCollectData.PosY,
    z = WorldCollectData.PosZ,
  }
  return true, location
end
function s_BW_CO_WorldCollectionSystem:GetCollectionObjectCompletionState(locateID)
  local serverItem = self:GetStaticItemInfo(locateID)
  if serverItem == nil then
    return false, false, nil, nil, false
  end
  local uniqueID = serverItem.uniq_id
  local status = serverItem.status
  local isInstanceLoaded = false
  if uniqueID ~= nil then
    local collectionObject = self.CollectionObjList[uniqueID]
    if collectionObject ~= nil then
      isInstanceLoaded = true
      if collectionObject.CollectStatus ~= nil then
        status = collectionObject.CollectStatus
      end
    end
  end
  local isCompleted = Util.IsCompletedStatus(status)
  return true, isCompleted, status, uniqueID, isInstanceLoaded
end
function s_BW_CO_WorldCollectionSystem:GetObjTransformByLocateID(InLocateID)
  local CollectionObject = self.CollectionObjList[InLocateID]
  if CollectionObject == nil then
    local StaticItem = self:GetStaticItemInfo(InLocateID)
    if StaticItem == nil then
      return nil
    end
    return _SP.TypeConversion.NewTransform(_SP.BaseType.FVector:new(StaticItem.location.x, StaticItem.location.y, StaticItem.location.z), _SP.BaseType.FRotator:new(0, 0, 0))
  end
  return CollectionObject:GetObjectTransform()
end
function s_BW_CO_WorldCollectionSystem:IsActiveObject(uuid)
  if self.CollectionObjList[uuid] == nil then
    return false
  end
  return not self.CollectionObjList[uuid].IsDeActive
end
function s_BW_CO_WorldCollectionSystem:GetCollectionObjByUUID(uuid)
  return self.CollectionObjList[uuid]
end
function s_BW_CO_WorldCollectionSystem:GetGMInfo()
  return {CurrentScalePlatform = self.CurrentScalePlatform, CurrentScaleLevel = self.CurrentScaleLevel, NearLoadRadius = self.NearLoadRadius, SkyNearLoadRadius = self.SkyNearLoadRadius, CalcDistanceMaxNum = self.CalcDistanceMaxNum, StaticItemUpdateTime = self.StaticItemUpdateTime}
end
function s_BW_CO_WorldCollectionSystem:PrepareCollectionAsset()
  self:Log("PrepareCollectionAsset")
  local loadTagStr = SubModuleConfig.ModuleName
  for AssetPath in string.gmatch(SubModuleConfig.PreloadAssetPath, "([^;]+)") do
    _SP.LoadManager:AsyncLoadAsset(AssetPath, self, self.PrepareCollectionAssetFinish, {}, loadTagStr)
  end
end
function s_BW_CO_WorldCollectionSystem:PrepareCollectionAssetFinish(DelegateID, LoadedAsset, ErrorCode)
  if ErrorCode == nil then
    if LoadedAsset == nil then
      self:LogError(string.format("PrepareCollectionAssetFinish LoadedAsset is nil, DelegateID=%s", tostring(DelegateID)))
    end
  elseif ErrorCode == _SP.LoadManager.LoadError.Success then
    if LoadedAsset == nil then
      self:LogError(string.format("PrepareCollectionAssetFinish LoadedAsset is nil, DelegateID=%s", tostring(DelegateID)))
    end
  else
    self:LogError(string.format("PrepareCollectionAssetFinish load failed, DelegateID=%s, ErrorCode=%s", tostring(DelegateID), tostring(ErrorCode)))
  end
end
function s_BW_CO_WorldCollectionSystem:GetItemDistanceSqr(X, Y, Z, InWorldCollectionData)
  local distX = X - InWorldCollectionData.PosX
  local distY = Y - InWorldCollectionData.PosY
  local distZ = Z - InWorldCollectionData.PosZ
  return distX * distX + distY * distY + distZ * distZ
end
function s_BW_CO_WorldCollectionSystem:Log(LogString)
  _SP.Logger.LogWithGFrameNumber(LogPrefixStr .. " " .. LogString)
end
function s_BW_CO_WorldCollectionSystem:LogWarn(LogString)
  _SP.Logger.LogWarn(LogPrefixStr .. " " .. LogString)
end
function s_BW_CO_WorldCollectionSystem:LogError(LogString)
  _SP.Logger.LogError(LogPrefixStr .. " " .. LogString)
end
return s_BW_CO_WorldCollectionSystem