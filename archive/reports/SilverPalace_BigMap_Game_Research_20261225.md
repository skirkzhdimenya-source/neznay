# Silver Palace BigMap — подтверждённые игровые факты

Дата среза: 2026-12-25

Этот документ содержит сведения об оригинальной игре. Реализация нашей dylib и инструкции по её сборке вынесены в отдельный репозиторий `skirkzhdimenya-source/SpMap`.

## 1. Данные и конфигурация меток

Целевой штатный значок коллекционного объекта:

- `C_CollectionObjectIconInfo`, запись `ID=3`: `TagType=41`, `MapIconID=101033`.
- `C_MapIconTable`, запись `ID=101033`: текстура `T_Navigation_Regional_Box.png`; HUD-вариант `T_Navigation_Hud_Regional_Box`.
- `C_MapTagTable`, запись `ID=41`: `LayerType=2`, `ZoomType=5`, `OrderType=8`, `TagIconType=10`, `ShowInBigMap=False`, `ShowInMiniMap=True`.

Целевой тип ограничен условием `TagType == 41 && IconID == 101033`. Остальные игровые теги относятся к другим системам и не должны смешиваться с ним.

## 2. Штатный BigMap pipeline

В декомпилированном `s_CSM_M_Map` подтверждено:

- `QueryBigMapTagData` получает активный MapStatus, преобразует viewport карты в мировые координаты и вызывает `WorldMapData:QueryWorldMapTagsData`.
- `GetTagInfoWrap` применяет `IsNeedRefreshTag` перед созданием UI wrapper.
- `IsNeedRefreshTag` проверяет `TagInfo:IsLocationValid()`, `MapTagUnlock:IsTagUnlockCanShow(TagInfo)` и настройку `TagCfg.ShowInBigMap`.
- Для TagType 41 настройка `ShowInBigMap` штатно выключена. В самой функции не обнаружен общий радиус игрока, который ограничивал бы все BigMap-метки.
- `GetWorldPosAndSizeFromMap` переводит область viewport в world coordinates и расширяет её на коэффициент 1.1.

В `lt_Common_Map_WorldMapData:QueryWorldMapTagsData` игра запрашивает подходящие LayerData по текущему Zoom и viewport-прямоугольнику, получает TagUID и разрешает его через `MapSys.TagUniqueMap`, после чего вызывает `GetTagInfoWrap`.

В `lt_Common_Map_MapLayerBase`:

- `BuildLayerGrids` строит C++ spatial grid для каждого настроенного zoom-уровня.
- В grid добавляются записи, прошедшие `IsInCurZoomLevel` и `IsLocationValid`.
- `QueryLayerTagsData` выбирает grid текущего zoom и вызывает `CppMapSystem:QueryTagsData(GridID, PosX, PosY, SizeX, SizeY)`.
- Фильтр выбранных пользователем слоёв применяется выше — в `QueryWorldMapTagsData` через `CurFilterLayerMap`.
- Миникарта использует отдельный путь `TryAddTagToMiniMap` и `ShowInMiniMap`.

## 3. Общий запрос данных для BigMap

В `s_CSM_M_Map:BuildBigMapSystemData` подтверждён следующий порядок:

1. `SetNeedQueue(false)`.
2. `SetNeedSetTagInMiniMap(false)`.
3. `HandleAllQueueTag()`.
4. Для каждой зарегистрированной записи `ParentSubModule.SetTagNotifyMap` выполняется `Delegate:Broadcast(true, {})`.
5. `SetNeedSetTagInMiniMap(true)`.
6. Выполняется `Delegate_OnOpenBigMap`.
7. Вызывается `BuildMapGrid()`.
8. После этого выставляется `bInBigMap = true`.

Следовательно, во время callback массового запроса `bInBigMap` ещё false. Пара `bNeedSetTagInMiniMap == false` и `bNeedQueue == false` характеризует именно фазу массового запроса, а не универсальное состояние открытого UI.

## 4. Система коллекционных объектов

Основной производитель штатной метки — Lua-модуль:

`Module/MainModule_BigWorld/SM_BW_CollectionObject/ModuleSystem/s_BW_CO_CollectionUISystem.lua`.

Подтверждённое runtime-значение: `SystemIndex=6`, что соответствует `UE.ESPLESystemType.CollectionObjectEditMode`; наблюдавшийся `MapID=100`.

В `OnSetMapTagNotify(self, bSetAll, InstanceIDs)` исходная логика обрабатывает список только при `bSetAll == false`: для каждого ID вызывает `SetCollectionObjectMapTag`. При `bSetAll == true` штатный callback не перечисляет записи и не создаёт метки.

`SetCollectionObjectMapTag` получает параметры через `GetMiniMapTagData(id, true)`, формирует TagParam с SystemIndex, координатами, SubRegionID и IconID и передаёт его в MapModule.

`GetMiniMapTagData` использует:

- `WorldCollectionSystem.WorldCollectObjTable[id]`;
- `CollectionObjectTable[WorldData.TemplateID]`;
- `WorldCollectionSystem:GetStaticItemInfo(id)`;
- `WorldRegionModule:GetWorldID(WorldData.ClientBlockID)`;
- `StaticItemInfo.location`.

При `bCheckStatus=true` функция исключает завершённые объекты через `Util.IsCompletedStatus`.

## 5. Статический реестр и стриминг акторов — разные вещи

В `s_BW_CO_WorldCollectionSystem`:

- `WorldCollectObjTable` берётся из CollectionSystem и служит статическим реестром ID.
- `InitStaticServerItemMap` обходит ключи этого реестра, вызывает `BuildStaticItemInfo` и сохраняет валидные записи в `StaticServerItemMap`.
- `BuildStaticItemInfo` формирует запись из статических данных: template ID, block ID, XYZ, rotation и исходный статус.
- `GetStaticItemInfo` читает статическую запись.
- Отдельный actor streaming управляется `ActiveCollectionInstanceIDs`, `OnInstanceStateChanged`, `PendingCalcDistanceIds`, `NearLoadRadius` и `OnStaticItemUpdate`.

Итак, `WorldCollectObjTable` — статический набор данных коллекционных объектов; `CollectionObjList` и `ActiveCollectionInstanceIDs` относятся к активным/созданным экземплярам. Для анализа мирового набора нужно ориентироваться на статический реестр.

## 6. Удаление метки после завершения объекта

Runtime-диагностика оригинальной игры подтвердила штатное удаление меток при переходе объекта в завершённый статус:

- `OnStaticStatusChanged(StaticID, Status)`: при `Util.IsCompletedStatus(Status)` вызывает `RemoveCollectionObjectMapTag(StaticID)` до обновления сохранённого статуса в `StaticServerItemMap`.
- `OperateCollectionObjectInfo(uuid, itemInfo)`: обновляет запись статуса и также удаляет метку, если статус завершён.
- `UpdateCollectionObjectInfo(uuid, itemInfo)`: обновляет серверную запись и удаляет метку при завершённом статусе.
- `RemoveCollectionObjectMapTag` делегирует удаление в CollectionUISystem.

В пользовательском runtime trace были зафиксированы события:
- ID 110115: старый статус 1, новый статус 3; удаление прошло через `OnStaticStatusChanged`.
- ID 110110: старый статус 1, входящий статус 3; удаление прошло через `OperateCollectionObjectInfo`.

Это два разных ID; без дополнительной корреляции нельзя утверждать, что оба события относятся к одному и тому же сундуку.

## 7. Подтверждённые runtime-наблюдения

Во время проверки массовой выдачи были получены:

- `WorldCollectObjTable`: 3 531 записей.
- Кандидаты целевого типа и вызовы добавления: сначала 471, затем 470 и 469.
- Последний наблюдавшийся результат: `total=3531 targetCandidates=469 setCalls=469 dataErrors=0 setErrors=0`.
- В bulk trace появились записи `SOURCE phase=BIGMAP_BULK` с `SystemIndex=6`.
- После сбора объектов число кандидатов уменьшалось; это согласуется с исключением завершённых записей через штатный `GetMiniMapTagData(..., true)`.

## 8. Lua-модули и байткод

Все следующие модули извлечены из AppBundle Script Release и имеют Lua 5.4 bytecode:

| Модуль | Размер | SHA-256 |
|---|---:|---|
| `s_CSM_M_MapStreaming.luac` | 4,742 B | `c858a68484db0851a11960cb067515438d651ac3ef962148e8bddc3d5a29cbc7` |
| `s_BW_CO_CollectionUISystem.luac` | 14,599 B | `c3eeb1dc1527f73a267e788e714b251b4f79a94c20a1b03df2ed45c2727c34f1` |
| `s_BW_CO_WorldCollectionSystem.luac` | 29,278 B | `e167eb0b83ff31b036fb8aeecd358160ae4ce20936e148a5608be29325b6fe1b1` |

Decompiled `s_CSM_M_MapStreaming` управляет MiniMap range и событиями InstanceSystem. Он не содержит BigMap grid/viewport query и не является прямой причиной BigMap-ограничения.

Декомпилятор: Rust Lua decompiler, закреплённый на commit `feef0240126d8b0e34db0dff4c63608ccb2aa265`; для подтверждённого CLI использовалась опция `--deobfuscate`.

## 9. Формат AppBundle Script Release PAK

Проверенная карта AES-соответствий имеет 343 уникальные строки: 342 ненулевых GUID для именованных контейнеров и одну запись zero-GUID Default key. Не путать 342 именованных ключа с общим количеством записей 343. Значения ключей не включать в отчёты.

Для Script Release PAK подтверждены:

- PAK footer version 11, zero GUID и encrypted index.
- В CUE4Parse generic parser поля IndexOffset и IndexSize прочитываются как сырые значения, замаскированные XOR-константой `0x8B3C9F2A5E1D7046`.
- Корректная нормализация для CUE4Parse выполнялась только в памяти: присваивались проверенные raw footer Offset/Size; сами PAK-файлы не изменялись.
- После нормализации все 29 исследованных PAK-кандидатов прошли footer validation и смонтировались; AppBundle Script Release содержал 7 293 файла.

## 10. Границы достоверности

- Не считать отсутствие вызова в одном trace доказательством отсутствия другой игровой ветки.
- Различать статический реестр объектов и активные игровые экземпляры.
- Различать статус, сохранённый до события, и входящий статус callback.
- Не путать данные о штатном поведении игры с реализацией нашей dylib. Реализация модификации, её исходники, сборки и runtime-тесты описываются в `skirkzhdimenya-source/SpMap`.


## 11. Native UI panel and UnLua ownership facts

IDA findings about the original game UI:

- `SMapTagPanel` string at image VA `0x10A41E536`; the initializer candidate is `sub_106B7E3F4` at `0x106B7E3F4`, size `0x4F4`.
- `UMapTagPanel` registration/binding helper: `sub_106BAD950`; it binds `AddTagChildWidget` to `sub_106B7D030` and `RemoveTagChildWidget` to `sub_106B7D6B0`.
- `ESPSystemSubFunctionType::BigMapPanel` string exists at `0x10A3F8AFE`, but only a data reference was observed. It is not yet a confirmed BigMap root/open function.
- These are game-side UI leads. They do not prove that SMapTagPanel is the BigMap root or that its panel is the correct host for a user-created controller.

IDA findings about the original UnLua VM ownership model:

- `sub_104CFE570` constructs an UnLua VM owner, creates a Lua state using `lua_newstate`, and stores the state at owner offset `+0x08`.
- The owner registers its state in global registry `qword_10D580228` using `sub_104D7DE20`.
- Registry records are 0x18 bytes: `+0x00 lua_State*`, `+0x08 owner pointer`, `+0x10 chain index`, `+0x14 bucket index`.
- The owner destructor closes the Lua state and removes it from the registry using `sub_104D7E678`.
- Reflected locator singleton: `qword_10D57FF18`; `LuaEnvLocator_ByGameInstance`: `qword_10D57FF30`.
- Base `LuaEnvLocator` vtable slot `+0x2C0` dispatches to `sub_104D03340`; derived `LuaEnvLocator_ByGameInstance` dispatches to `sub_104D0366C`.
- `sub_104D03340` lazily creates/caches a default owner. `sub_104D0366C` performs context-sensitive lookup/creation and may fall back to `sub_104D03A14`.
- `sub_104D8A5C8` is one Engine/UnLua path that selects/constructs the configured locator and dispatches through slot `+0x2C0`, then another virtual method at `+0x20`.

Open question: these findings identify VM-owner and locator mechanics, but they do not prove which Lua state services BigMap or which thread/lifetime constraints apply to a particular BigMap callback. Keep those conclusions unconfirmed until the exact BigMap call path is traced.

## 12. Earlier target inventory snapshot

An earlier configuration inventory reported 377 target collection objects: 342 ordinary chests, 22 mailboxes and 13 locked chests. This is a dated inventory snapshot, not the later world-wide runtime count. The later static registry enumeration observed 3,531 total records and 469 current target candidates after completion filtering. Do not mix the two counts as if they were measured from the same data set or point in time.

## 12. Collected-chest ghost-marker rendering investigation (2026-12-26)

Confirmed Lua-side facts:

- `lt_Common_Map_TagInfo:UpdateParam` copies every key/value from `Param` into the TagInfo instance using `pairs(Param)`. A custom marker flag can therefore survive the normal TagInfo construction/update path; this alone does not make the renderer use it.
- `lt_Common_Map_MapLayerBase:SetLayerTagData` creates or updates the TagInfo, stores it in `LayerTags`, registers it in `MapSys.TagUniqueMap`, and updates the MiniMap grid only through the separate `MiniMapTags` path.
- Collection completion still removes the native map tag through `RemoveCollectionObjectMapTag`; the stock collection path must not be globally suppressed.

Confirmed native UI facts:

- Reflected `/Script/SPGameFramework/MapTagPanel` has `SlotPoolMaxNum` at offset 412 and `SlotPool` at offset 416.
- Reflected `MapTagPanelSlot` has `LayoutData` at offset 56, `bAutoSize` at 120, `ZOrder` at 124, `TagZOrder` at 128, and a `Parent` property following these fields.
- `UMapTagPanel` registration binds `AddTagChildWidget` to native callback `sub_106B7D030`, `RemoveTagChildWidget` to `sub_106B7D6B0`, and `SetSlotPoolNum` to `sub_106B7D808`.
- `UMG_BattleRadarUI_MiniMap_C` exposes `CanvasPanel_TagPool` at offset 904, typed as `MapTagPanel`. This is evidence for the MiniMap widget, not proof that the BigMap uses this exact widget instance/class.

Unresolved:

- The bodies/ABI of `sub_106B7D030`, `sub_106B7D6B0`, and `sub_106B7D808` have not yet been traced in the current IDA report.
- The current SDK metadata report does not contain a `UMG_BigMap_C` class entry and does not establish the BigMap's concrete `MapTagPanel` owner.
- A per-marker 50% opacity operation is not yet confirmed. The next read-only IDA trace targets the add/remove callbacks, slot pool callback, their callers, and reflected opacity/color methods.

Research script: `handoff/ida/20261226_collected_chest_tag_widget_trace.py`.

## 13. Lua marker-widget path for collected-chest ghosts (2026-12-26)

### Collection status parameter semantics

- `s_BW_CO_CollectionUISystem:GetMiniMapTagData(InCollectionID, bCheckStatus)` reads `StaticItemInfo = WorldCollectionSystem:GetStaticItemInfo(InCollectionID)` and its `status` field.
- Bytecode control flow confirms that `bCheckStatus == true` performs `Util.IsCompletedStatus(StaticItemInfo.status)` and returns nil for completed objects; `false` skips this completed-status filter. Thus `GetMiniMapTagData(id, false)` is the correct data lookup for a collected marker.
- The stock `SetCollectionObjectMapTag` calls `GetMiniMapTagData(id, true)`, so simply routing a ghost through the unmodified setter will still filter completed entries. The ghost path must build/submit TagParam itself or use a wrapper with an explicit status-check flag.
- `GetMiniMapTagData` uses `GetStaticItemInfo` and reads `status` from the returned static item record; this establishes the required status field is part of the static lookup result. Missing-record behavior still needs a runtime counter for far/unloaded targets.

### Data propagation and reuse

- `s_CSM_M_Map:SetTagData` merges new `TagParam` into an existing queued cache item's `TagParam` via `SPUtil.MergeTable`. Any custom marker flag must therefore be explicitly written as both `true` and `false`; omitting it on later ordinary updates can leave a stale value.
- `lt_Common_Map_TagInfo:UpdateParam` copies every key/value from `TagParam` into the TagInfo instance using `pairs(Param)`. A custom `bSPGhost` field therefore propagates into TagInfo without a native struct change.
- `s_CSM_M_Map:MakeTagInfoWrap` reuses a wrapper from `TagWrapPool` and writes the current `TagInfo` into `TagInfoWrap.TagInfo`. The wrapper itself is cached by MapType/TagSign.

### Identified Lua UI files

- Main map-view manager: `map_lua_priority/ScriptRelease_PAK_SilverPalace_Content_ScriptBytecode_MOBILE_lt_Common_MapUI_MapViewMgr.luac`. Its string table names `TryCreateAndInitTagWidget`, `RefreshTag`, `HandleTagWrapRelease`, `GetTagWidget`, `SetTagWidget`, and `TagWidgetTable`; it is the central creation/refresh/pooling path for map tag widgets. This module does not appear in the literal `TagInfoWrap|QueryBigMapTagData` grep list because its strings use the manager/pool method names instead.
- Base marker widget: `ui_map_script_container_probe_upstream_7d38ec3/ScriptRelease_PAK_SilverPalace_Content_ScriptBytecode_MOBILE_lt_MUI_Icon_Base.luac`. Strings include `TagInfoWrap`, `TagInfo`, `WidgetParent`, `AddTagChildWidget`, `RemoveTagChildWidget`, and widget creation/visibility methods.
- Likely default marker widget: `..._lt_MUI_Icon_Default.luac`. It extends `lt_MUI_Icon_Base`, receives `TagInfoWrap`, and exposes `RefreshWidget`, `ResetWidget`, `SetTagWidget`, and icon state methods. Confirm the TagIconType-to-class mapping by decompiling MapViewMgr before editing.
- Other marker classes found by literal TagInfoWrap search: `lt_MUI_Icon_CircleRange`, `lt_MUI_Icon_Indoor`, `lt_MUI_Icon_Landmark`, `lt_MUI_Icon_Monster`, `lt_MUI_Icon_Region`, `lt_MUI_Icon_SubRegion`, `lt_MUI_Icon_ViewIcon`, `lt_MUI_Icon_WantedNPC`, plus `lt_MUI_IconState_Base`, `lt_MUI_IconState_Teleport`, `lt_MUI_IconState_UrbanMemory`, and `lt_MUI_IconState_WantedNPC`.
- Control/data files found by the same search: `s_CSM_M_Map.luac` (`QueryBigMapTagData`, `GetTagInfoWrap`, `MakeTagInfoWrap`), `lt_Common_Map_WorldMapData.luac`, `lt_Common_MUI_IndoorUIMgr.luac`, and `c_UMG_BigMap_Task_List.luac`.
- `c_UMG_MiniMap.luac` has `MapViewMgr`, `CanvasPanel_TagPool`, `SetTagParent`, and `BigMapPanel`; `c_UMG_BigMap_Main.luac` calls `BuildBigMapSystemData` and wires MapViewMgr for BigMap. These are controller/host paths, not the marker icon renderer itself.

### Existing opacity API evidence

- `lt_MUI_Icon_Indoor.luac` contains a `SetRenderOpacity` call site (string offset 0x785).
- `lt_MUI_Icon_Monster.luac` contains `SetImageColorAndOpacity` (0xD02) and `SetRenderOpacity` call sites (0xE93 and 0x11C1). This proves Lua marker widgets can call the opacity APIs, but these are not the target default chest widget.
- The generic/default marker widget's opacity path has not yet been decompiled. Next step is to decompile `lt_Common_MapUI_MapViewMgr`, `lt_MUI_Icon_Base`, and `lt_MUI_Icon_Default`; use the Indoor/Monster methods only as API-pattern references.

### Literal grep result

The `TagInfoWrap|QueryBigMapTagData` scan returns 18 module filenames (the map module occurs in two scanned source roots): `s_CSM_M_Map`, `c_UMG_BigMap_Task_List`, `lt_Common_Map_WorldMapData`, `lt_Common_MUI_IndoorUIMgr`, `lt_MUI_Icon_Base`, `lt_MUI_Icon_CircleRange`, `lt_MUI_Icon_Default`, `lt_MUI_Icon_Indoor`, `lt_MUI_Icon_Landmark`, `lt_MUI_Icon_Monster`, `lt_MUI_Icon_Region`, `lt_MUI_Icon_SubRegion`, `lt_MUI_Icon_ViewIcon`, `lt_MUI_Icon_WantedNPC`, `lt_MUI_IconState_Base`, `lt_MUI_IconState_Teleport`, `lt_MUI_IconState_UrbanMemory`, and `lt_MUI_IconState_WantedNPC`.

No IDA investigation is currently required for the Lua-side marker opacity path.
