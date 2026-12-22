# Silver Palace — актуальное состояние исследования

Последнее обновление: 2026-12-19


> **Поправка по runtime-параметрам карты (2026-12-19):** первый запуск `ProbeCoreMapStatus.py` завершился до сканирования экземпляров из-за ошибки скрипта: он требовал имя сегмента core `__TEXT`, тогда как все 9,736 сегментов в пользовательском core имеют пустой `segname`. Это не означает, что исполняемый образ или SPMapStatus отсутствуют. Исходный отчёт сохранён в `archive/reports/probes/SilverPalace_Core_MapStatus_Probe_Failed_20261219.txt`. Исправленная версия ищет ARM64 Mach-O executable header внутри исполняемых областей core и выводит slide от фактического адреса заголовка; синтетический тест на анонимном сегменте прошёл. Реальный core после исправления ещё не анализировался. Перезапустить обновлённый helper на том же файле; новый core и повтор AES scan запрещены.



> **Актуальная поправка по карте (2026-12-19):** пользователь подтвердил, что полное картографическое изображение уже получено. Более ранние разделы ниже, где сказано, что выгрузки неполные или полная карта ещё не найдена, фиксируют историческое состояние на момент тех проверок и не являются текущей задачей. Не повторять выгрузку/сшивку карты и не просить пользователя снова проверять старые PNG. Текущая задача HUD — прочитать runtime-параметры USPMapStatus из уже существующего `~/sp.multikey.core` (18.12.2026, Silver Palace 1.0.0.31), затем связать их с уже работающим reader XYZ и маркером на полученной карте. Новый core не создавать; прежний AES scan на 1 475 665 кандидатов не повторять.


## 1. Цель и текущий приоритет

Цель — построить независимую интерактивную карту Silver Palace с точками загадок, сейфов, тайников и других POI. Карта должна уметь показывать текущее положение игрока, расстояния, категории объектов и отдельные высотные уровни. Внутриигровой overlay через dylib — возможный следующий этап, но не prerequisite для карты.

**Текущий приоритет:** продолжать исследование уже имеющихся данных и существующего core, ориентируясь на реально используемые клиентом контейнеры. Не тратить время на неиспользуемые .33-файлы.

## 2. Среда и базовые факты

- Игра: Silver Palace, iOS-приложение под PlayCover на macOS Apple Silicon (ARM64).
- Основной исполняемый файл: SilverPalaceClient.
- Движок: Unreal Engine 5. Это подтверждается IoStore-контейнерами .utoc/.ucas, UE5 source-path строками в Mach-O, типами UObject/Blueprint и структурой World Partition.
- Lua-интеграция: присутствуют явные следы UnLua, пути поиска Lua-скриптов, Lua API wrappers и игровые/UI идентификаторы, связанные с Lua.
- Основной статический анализ: IDA Pro 9.4; Ghidra доступна как дополнительный инструмент.
- Разбор cooked assets: CUE4Parse, профиль EGame.GAME_SilverPalace.
- Локальный CUE4Parse checkout: `~/CUE4Parse`, проверенная ревизия `a7e32148515693b0ec6debe4ca69141e2ca8b78c` (short ID `a7e32148`). Source-based `.csproj` must verify this exact `HEAD`; `.Upstream.csproj` uses `CUE4PARSE_SOURCE_ROOT`, and NuGet `PackageReference` projects are a separate route.
- Установлены .NET SDK 8.0.414 и 11.0.101.

## 3. Существующий core и правила работы с версиями

**Существующий core:** ~/sp.multikey.core, размер около 11 733 532 672 байт (примерно 11 GB). Пользователь уточнил, что этот snapshot был снят 18 декабря 2026 года во время игры версии 1.0.0.31.

Правила:
- Использовать существующий core для дальнейшего анализа.
- Не удалять его, не заменять новым и не создавать повторный core без отдельного прямого решения пользователя.
- Не запускать против него сканеры, жёстко привязанные к .33.
- Не смешивать версию приложения из Info.plist, версии каталогов контента Normal-1.0.0.x и фактически загруженные процессом контейнеры: это разные признаки.
- Каталоги Normal-1.0.0.33-001 и относящиеся к ним map-split контейнеры сейчас исключены из расследования по прямому указанию пользователя: клиент их пока не использует. Не искать для них ключи, не ждать их открытия и не использовать их как источник текущих данных.
- Скрипты CaptureCurrent33Core.sh, ProbeCurrent33MapKeys.py и ProbeCurrent33MapKeysFullDump.py, а также .33-ориентированные инструкции в tools/map_asset_inventory/README.md не являются текущим рабочим процессом. Не запускать их для этой задачи; сначала потребуется отдельная адаптация под фактически используемые контейнеры.

Исторический процессный аудит PID 32023 видел открытые package-контейнеры из более ранних Normal-1.0.0.x каталогов и не видел .33. Это согласуется с указанным пользователем ограничением. Не делать из этого самостоятельных выводов о версии исполняемого файла.

## 4. AES и IoStore

- В AES_Key.txt находятся 342 GUID → AES-256 сопоставления, ранее проверенные в ходе CUE4Parse inventory/mount-проходов.
- Ключи подаются в CUE4Parse по точному EncryptionKeyGuid; успешное монтирование соответствующего VFS — критерий подтверждения, а не только правдоподобный результат дешифрования первых байтов.
- Значения ключей не копировать в RESEARCH.md, отчёты, скриншоты или сообщения. В журнале фиксировать только GUID, контейнер, статус и при необходимости короткий fingerprint.
- Не путать Unreal IoStore AES с отдельными API шифрования аудио CRI ADX: похожие имена GetEncryptionKey в бинарнике относились к аудиосистеме, а не к ключам IoStore.

## 5. Карта и World Partition: подтверждённая база

### 5.1. Main world

Главный исследованный пакет: SilverPalace/Content/Maps/WP/SP_OW_Main/SP_OW_Main.umap.

Более полный проход с 342 AES-сопоставлениями дал:
- 54 839 exports в persistent map package;
- 16 885 World Partition cell records;
- 16 883 доступных cell packages и 2 записи без WorldAsset;
- около 475 845 файлов в виртуальной файловой системе CUE4Parse.

Эти числа относятся к исследованному старому набору контента и являются базовой исторической инвентаризацией, а не гарантией состава любого будущего обновления.

### 5.2. Actor extraction

- Полностью обработаны доступные пакеты сеток MainGrid, Middle и Near: 12 161 package.
- Разрешено и сохранено 39 204 actor records; 17 пакетов завершились ошибкой загрузки.
- Ещё 196 пакетов сеток SewerEntrance и AndLogicOperator обработаны без ошибок; получено 781 actor record.
- Неразрешённые actor references не считать отсутствующими акторами: часть ссылок может вести на imports или внешние зависимости.
- Предварительные keyword-фильтры дают много ложных совпадений. Ни один actor нельзя классифицировать как загадку или награду только по совпадению слов в имени.

### 5.3. Текстуры карты

Ранее найдено 99 Texture2D-экспортов с именами вида SP_OW_Main_HLOD1_256m_599m_L0_X..._Y..._Mobile_Texture_BaseColor. Из имён выделяются 84 уникальные пары координат X/Y. Это HLOD BaseColor-текстуры материалов 3D-мира, а не подтверждённый готовый atlas/minimap. Прямая картинка full map пока не найдена. Следующий ограниченный шаг — экспортировать эти Texture2D в PNG и визуально определить, можно ли использовать их для восстановления базовой карты; нельзя склеивать их по X/Y как географические тайлы без проверки.

Следовательно, карту ещё нужно восстановить из реальных текстур/слоёв либо из доступных игровых представлений. Нельзя считать, что в ресурсах обязательно существует один готовый файл карты.

## 6. Puzzle / POI / interaction подсистемы

В Global ScriptObjects было извлечено 71 844 отражённых записей из 751 модулей. Это список типов/метаданных, а не список размещённых в мире экземпляров.

Наиболее значимые собственные roots в SPGameFramework:

- SPPuzzleSystem — runtime-управление puzzle instances, их созданием/удалением, ID/UID, прогрессом, ошибками, параметрами и завершением.
- SPPuzzleComponent — методы доступа к Puzzle ID, контейнеру/transform, blackboard, condition parameters и spline.
- SPGamePOITaskRegionSystem — POI/task-region подсистема-кандидат.
- InteractingObjectManager, InteractingActor, InteractingPhysicsActor, InteractingPlotActor — общая инфраструктура интерактивных объектов.
- SPLockpickingActor и SPLockTargetSystem — система lockpicking/lock targets. Прямая связь с каждым встречающимся в мире сейфом ещё не установлена.
- SPResetPointSystem, SPInteractingResetBoxSystem, SPCaseInspectAlternateLightSystem — дополнительные системы исследования/взаимодействия.
- SPLEPuzzleInstanceActor, SPLEPuzzleObjectActor, SPLEPuzzleChildObjectActor и связанные rule/common-function actors — редакторская инфраструктура создания загадок; не считать их самими размещёнными runtime-точками.

**Ключевое ограничение:** отражённые имена подтверждают существование систем, но не дают координат. Для координат нужны размещённые actor instances из cell packages, Blueprint/Level transforms, DataAssets/tables или runtime actor data. Преобразования относительно parent/LevelInstance нужно учитывать отдельно.

### Пример, который нельзя ошибочно классифицировать как puzzle

В RingTower найдены три экземпляра BP_PD_BLDN_Tower_RingTower_A_MoonPhases. Их Blueprint ReceiveTick умножает RotationSpeed на DeltaSeconds и вызывает AddLocalRotation на DefaultSceneRoot; размещённые экземпляры имеют Yaw speed 5°/с. Это подтверждённая декоративная анимация вращения, а не подтверждённая головоломка.

## 7. Подтверждённая live-цепочка координат игрока

Чтение выполнялось read-only из живого процесса через Mach task API. В наблюдавшейся конфигурации task_for_pid требовал запуск reader с sudo. Позиция читается как три little-endian double (UE5 Large World Coordinates).

Цепочка указателей и проверенные смещения:

| Объект | Смещение | Значение |
|---|---:|---|
| GameEngine | +0xFD0 | WorldContexts array data |
| GameEngine | +0xFD8 | WorldContexts count |
| WorldContext | +0x208 | GameInstance |
| WorldContext | +0x2C0 | UWorld |
| GameInstance | +0x38 | LocalPlayers array data |
| GameInstance | +0x40 | LocalPlayers count |
| LocalPlayer | +0x30 | PlayerController |
| PlayerController | +0x2D0 | текущий Pawn |
| PlayerController | +0x330 | LocalPlayer back-reference |
| PlayerController | +0x348 | PlayerCameraManager |
| Pawn | +0x1A0 | RootComponent |
| RootComponent | +0x210 | FVector: X, Y, Z как три double |

IDA EA глобального слота GameEngine: 0x10D57B620. При расчёте runtime-адреса обязательно учитывать ASLR slide текущего процесса. Heap pointers из core относятся только к тому snapshot и не должны переноситься на другой запуск.

Цепочка проверена:
1. повторные live reads дали изменяющиеся координаты при стабильных верхних указателях;
2. после переключения персонажа PlayerController остался тем же, а Pawn и RootComponent изменились;
3. координаты были успешно прочитаны из нового RootComponent.

### Внешний reader и HUD

В репозитории есть:
- tools/sp_live_position_reader.c — read-only polling reader, повторно разрешает pointer chain и пишет JSON в /tmp/sp_live_position.json;
- hud/SilverPalaceHUD.swift — внешний AppKit HUD;
- HUD_README.md — локальные инструкции.

Reader обновляет данные примерно каждые 200 ms; HUD показывает XYZ, PID, Pawn и live/stale/error. Пользователь сообщил, что HUD работает. Reader не приостанавливает процесс, не пишет в его память и не использует dylib injection. Внешний HUD остаётся полезным источником координат и тестовым инструментом для будущей standalone map.

## 8. Архитектурное решение

Сначала строить standalone interactive map, а не внутриигровой dylib overlay.

План данных:
1. извлечь/идентифицировать map textures, region layers и world/level packages;
2. выделить реальные puzzle/POI actor instances и их transforms;
3. хранить для каждой точки стабильный ID, категорию, XYZ, регион/level, source asset/object, coordinate-space notes, confidence и статус проверки;
4. сопоставить Unreal XY с пикселями карты по нескольким контрольным точкам; проверить scale, translation, rotation, inversion и возможные отдельные transforms для регионов;
5. добавить pan/zoom, поиск, фильтры, карточку точки, completed/discovered state, live player marker, расстояния и отдельную обработку Z/floors.

Не считать координату puzzle подтверждённой только потому, что она найдена в сериализованном transform. Её нужно проверить на предмет parent transform/LevelInstance и по возможности сопоставить с live world или визуальным местом в игре.

После валидации карты можно отдельно исследовать dylib для получения camera state и отрисовки только выбранных маркеров. Render hook, camera projection и стабильная точка интеграции в этой игре пока не подтверждены.

## 9. Правила IDA и фиксации результатов

- Любое неподтверждённое назначение функции должно быть помечено префиксом HYP_ прямо в имени IDA. Убирать префикс только после доказательства назначения.
- Гипотезы и уровень уверенности отмечать отдельно от подтверждённых фактов.
- Не перезаписывать пользовательские имена функций/символов. В частности, сохранить заданное пользователем имя Engine_World_StaticClass по адресу 0x104828FD0.
- Автоматическое переименование допустимо только для стандартных имён IDA (sub_, nullsub_, unk_).
- Для адресов кода отличать IDA EA, file offset и runtime VA; учитывать ASLR.
- Не делать LLDB attach без необходимости: ранее attach влиял на звук игры до её перезапуска.
- Не использовать dylib injection, изменение SIP, code signing или запись в память игры как обходные способы. Все текущие pointer/coordinate probes должны оставаться read-only.
- В конце каждого существенного этапа фиксировать проверенное, отвергнутое, гипотезы и один конкретный следующий шаг. Не выдавать подготовленный скрипт за протестированный.

## 10. Ближайшая точка продолжения

1. Продолжить version-agnostic анализ существующего ~/sp.multikey.core и контейнеров, которые реально относятся к используемому клиентом контенту.
2. Не запускать .33-специфичные скрипты и не возвращаться к отменённому плану замены core.
3. Перейти от широких keyword CSV к выделению конкретных puzzle/POI Blueprint classes и размещённых экземпляров в доступных World Partition cells.
4. Параллельно искать map/minimap/region textures и проверять, можно ли собрать из них цельную базовую карту.
5. Использовать live HUD для проверки координат и калибровки, не смешивая статические actor transforms с runtime world positions.

---

Подробная последовательность старых экспериментов, промежуточных ошибок и исправлений удалена из текущего справочника. Git-история репозитория сохраняет предыдущие версии RESEARCH.md.

## 11. Focused review of the existing actor inventory prepared

Added tools/map_asset_inventory/ReviewActorInventory.py to classify the already extracted Actors.csv without repeating CUE4Parse archive registration or package loading.

The helper:
- detects likely CSV columns from the header and prints the chosen mapping;
- ranks candidate rows using actor class, object name, actor label, package path, property names and component names;
- retains grid, cell, package and XYZ fields in the output CSV;
- excludes obvious technical actor classes unless stronger gameplay-specific signals are present;
- saves a ranked shortlist and a text report, and copies the report to the macOS clipboard when pbcopy is available.

Expected input is the existing /tmp/SilverPalace_MainMiddleNear/Actors.csv. Outputs:
- /tmp/SilverPalace_MainMiddleNear/ReviewActors/GameplayActorShortlist.csv
- /tmp/SilverPalace_MainMiddleNear/ReviewActors/ReviewActors_Report.txt

The helper and revised README were committed and fetched back from GitHub to verify their contents. The helper has not yet been run against the user's local CSV, so no new actor classification result is claimed.

Next action: run ReviewActorInventory.py against the existing actor CSV and review the report's detected columns, candidate classes and top candidate instances. Then choose one concrete Blueprint class/package for a focused CUE4Parse property/component extraction. Do not start another broad archive or memory scan for this review.

## 12. Actor inventory review: TreasureChest placed actor selected for focused inspection

The user ran `ReviewActorInventory.py` against the existing `/tmp/SilverPalace_MainMiddleNear/Actors.csv`.

Confirmed report:
- Source rows: 39,204.
- Detected CSV columns correctly: `Grid`, `Cell`, `PackagePath`, `ActorType`, `ClassName`, `ClassPath`, `ActorName`, `ActorLabel`, `ActorPath`, `RootComponent`, `X_cm`, `Y_cm`, `Z_cm`, `RootRelativeX/Y/Z`, and `PropertyNames`.
- Ranked candidates: 907 (1 high, 221 medium, 685 low). This is only a triage list; most candidates are paintings or interactive water-surface actors, not established puzzles.
- The single HIGH candidate is `AN_INT_OPW_TreasureChest_02_Close`, with actor name `SkeletalMeshActor_UAID_10FFE083E33E098C02_1707409925`, in `MainGrid` cell `C5LWPP9V9I7E9ZNNV0CQWBD0D`.
- Serialized root location from the CSV: X=52099.61 cm, Y=42409.77 cm, Z=38762.55 cm.
- CSV class is `SkeletalMeshActor`; properties listed are `SkeletalMeshComponent` and `RootComponent`.

Interpretation: this proves a placed skeletal-mesh actor whose label names the closed TreasureChest asset. It does NOT prove that this actor owns interaction, that it can be opened, or that its coordinates alone represent the gameplay interaction point. It may be only the visual mesh. The distinction must be resolved from its class/outer/template, component references, skeletal mesh asset and nearby actor exports.

Added focused CUE4Parse tool:
- `tools/map_asset_inventory/chest_probe/ChestProbe.csproj`
- `tools/map_asset_inventory/chest_probe/Program.cs`

The probe registers the installed UTOCs recursively while explicitly excluding `Normal-1.0.0.33-001`, submits the existing 342 AES mappings without printing key bytes, and loads only the target World Partition cell package. It reports mounted container provenance, actor-like exports, the target actor's properties and resolved object references, and any other chest/interaction-named actors in the same cell. It does not inspect or attach to the live process and does not create or alter a core dump.

The helper and README instructions were committed and fetched back from GitHub to verify their contents. The focused probe has not yet been run on the user's Mac, so component/class resolution and the presence of a gameplay interaction object remain unknown.

Next action: run the documented `ChestProbe.csproj` command from `tools/map_asset_inventory/README.md` and review `/tmp/SilverPalace_TreasureChest_Probe.txt`. Determine whether the chest is a visual-only SkeletalMeshActor or is connected to a separate interaction/puzzle actor/component. Then extract only the relevant Blueprint/class package if found.

## 13. TreasureChest cell package inspected; SkeletalMesh import is the next unresolved link

The user ran `ChestProbe` successfully against cell `C5LWPP9V9I7E9ZNNV0CQWBD0D`.

Provider results:
- 520/520 non-.33 UTOCs registered; 0 registration errors.
- 83 initial VFS mounts; 342 VFS mounts added by the existing AES mappings.
- 425 mounted VFS, 96 unloaded VFS, 475,845 virtual files.
- The target cell package was found in `pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc` (ReadOrder 3); package contains 40 exports and 77 imports.
- No `.33` content directory was registered by the probe.

Target actor:
- `SkeletalMeshActor_UAID_10FFE083E33E098C02_1707409925` / label `AN_INT_OPW_TreasureChest_02_Close`.
- Native class `/Script/Engine.SkeletalMeshActor`, Outer is the cell's `PersistentLevel`; no custom Blueprint actor class or actor template was resolved.
- Actor has only two serialized properties: `SkeletalMeshComponent` and `RootComponent`; both point to the same component `SkeletalMeshComponent0`.
- Component is a native `SkeletalMeshComponent`, outer is the actor, and it has seven properties.
- `AnimationMode = EAnimationMode::AnimationSingleNode`; `AnimationData.AnimToPlay = null`.
- Both `SkeletalMesh` and `SkinnedAsset` refer to raw import index `-56`, currently unresolved by CUE4Parse.
- Component `RelativeLocation` = (52099.613, 42409.766, 38762.547) cm; `RelativeRotation` = (Pitch 0, Yaw 114.34744, Roll 0). Since this component is the actor's root, its serialized transform is the best available placed-object coordinate in this cell, but world-space/parent interpretation remains to be validated.

Cell context:
- 40 exports total; nine actor-like exports were identified, including this chest and seven lights.
- No other chest/treasure/puzzle/POI/interaction/safe/lock/door/key/clue/task/loot/container-named actor was found in this cell.
- The seven lights are environmental lighting; they do not evidence chest logic.

Interpretation: current evidence supports a visual placed skeletal-mesh actor, not a proven interactable chest. The actor has no custom class or animation asset assigned in the serialized component data. The unresolved import `-56` is the immediate next target: its ImportMap entry may identify the precise skeletal mesh asset and package even if the asset cannot yet be loaded. Absence of a second gameplay actor in this one cell does not rule out interaction logic in a separate system/actor elsewhere.

Updated `tools/map_asset_inventory/chest_probe/Program.cs` to print the ImportMap record for unresolved negative object-property indices, including ObjectName, ClassPackage, ClassName, PackageName, OuterIndex and reconstructed outer path. Updated README accordingly. These changes were fetched back from GitHub and verified. The follow-up build/run has not yet been performed locally.

The first follow-up report did not contain any `IMPORT_DETAIL` lines. Code review found that the probe attempted to recover the package through `obj.Owner`; that type check prevented the import dumper from running. The probe now passes the already loaded `Package` explicitly through `DumpObject`, so negative object indices are resolved directly against `package.ImportMap`. The same patch also broadens the exclusion filter to reject any UTOC path component containing `1.0.0.33-001`, including `BaseSpecial` as well as `Normal`; the earlier output listed some `.33` BaseSpecial containers as unloaded, so they are now excluded at discovery rather than merely remaining unmounted.

Next action: download the latest Program.cs and rerun the one-cell probe using the updated README commands (which first remove the stale report). Confirm the compile succeeds and inspect `IMPORT_DETAIL SkeletalMesh` / `SkinnedAsset`: especially `Type`, `ImportedPackageIndex`, `ImportedPublicExportHashIndex`, `ImportedPublicExportHash`, `ImportedPackage`, and `ResolvedObject`. If it resolves to an asset, inspect only that referenced mesh/package and then follow related actor/interaction evidence. The first attempt to compile this revision failed because `provider.LoadPackage()` is typed as `IPackage`, while `ImportMap` is exposed only by the concrete `Package` class; the two `DumpObject` calls passed the interface type. The next run showed that this assumption was also wrong: `provider.LoadPackage()` returns `CUE4Parse.UE4.Assets.IoPackage` for this Zen/IoStore cell. `IoPackage` has a different import table: `FPackageObjectIndex[] ImportMap`, with `Type` (Export / ScriptImport / PackageImport / Null), `TypeAndId`, and a package-import reference containing `ImportedPackageIndex` and `ImportedPublicExportHashIndex`. The concrete class exposes `ResolveObjectIndex(FPackageObjectIndex)`, `ImportedPackages`, and `ImportedPublicExportHashes`. The probe now requires `IoPackage`, decodes its Zen import entry, prints those fields plus the corresponding export hash and imported package name if available, and asks CUE4Parse to resolve the referenced object. This replaces the earlier classic `FObjectImport` path reconstruction. The failed cast run did not print actor details, but also did not modify any game files or memory.


## 14. TreasureChest Zen import decoded; map package-store lookup added

The user successfully built and ran the Zen-aware chest probe on macOS. Build succeeded; only three nullable-reference warnings were emitted. The strict version filter reported 517/517 UTOCs registered, 0 registration errors, 425 mounted VFS, 93 unloaded VFS and 475,845 virtual files. The reported filter token was `1.0.0.33-001`, excluding matching path components before registration.

The cell package was identified as an IoStore `IoPackage`. Both `SkeletalMesh` and `SkinnedAsset` properties point to import-map entry 55 (raw index -56):
- Type: `PackageImport`
- TypeAndId: `0x8000001200000009`
- ImportedPackageIndex: 18
- ImportedPublicExportHashIndex: 9
- ImportedPublicExportHash: `0xB442F028C4D9B907`
- CUE4Parse's `package.ImportedPackages[18]` and `ResolveObjectIndex()` returned unresolved.

Interpretation: this is enough to identify the exact package-store slot and export hash, but not yet the mesh package name. In CUE4Parse commit `a7e32148`, `IoPackage` derives the imported package list from the source package's `FFilePackageStoreEntry.ImportedPackages` array. The provider exposes `TryFindStoreEntry(FPackageId)`, `FilesById`, and `TryLoadPackage(FPackageId, out IoPackage)`. The source cell's package ID can be recreated with `FPackageId.FromName(package.Name)`; then element 18 of that store-entry array gives the actual package ID. The target public export hash can be matched against the target package's `ExportMap[].PublicExportHash`.

Updated `tools/map_asset_inventory/chest_probe/Program.cs` to perform exactly that chain: get the source cell store entry, read imported package ID at index 18, report its mounted file path, attempt to load it, and search its export map for hash `B442F028C4D9B907`. If found, it prints the export index/name and dumps its properties. README and this research journal were updated. The code change is committed and fetched back for verification; this latest store-entry lookup revision has not yet been compiled or run on the user's Mac.

Next action: fetch the latest `Program.cs` by its exact commit URL, remove the old report, rerun the focused probe, and inspect `ImportedPackageId`, `ImportedPackageFile`, `ImportedPackage`, `MATCHED_EXPORT` and the mesh export's object detail. If the ID is not in mounted `FilesById`, investigate only the corresponding container store entries / mounted package IDs rather than restarting a full scan.


The user's next build caught one API mismatch: `IoPackage` does not expose `GetExport(int)` as a concrete class member, although the pinned CUE4Parse `IPackage` interface provides that accessor. The probe now calls `((IPackage) importedPackage).GetExport(exportIndex)` after the import package was loaded. The correction is committed and fetched back from GitHub; this specific build has not yet been rerun on macOS.


## 15. Correct the package-store lookup to use the source IoStore container

The user's macOS run of the previous revision built successfully and confirmed the target cell and chest component again. It still did not resolve the mesh import. The report ended with:

`ImportedPackageLoadError=ParserException: Invalid bool value (1799253300)`

The failure occurred before the report could print `SourceImportedPackageCount`, `ImportedPackageId`, or a candidate file path. Therefore the error was in the package-store lookup path, not evidence that the chest mesh itself is corrupt.

Code review of the exact pinned CUE4Parse source (`a7e32148`) identified the unsafe lookup: the probe called `provider.TryFindStoreEntry(FPackageId.FromName(package.Name))`. That method iterates all mounted IoStore readers and accesses each reader's lazy `ContainerHeader` until it finds the package ID. This is unnecessary for a package already loaded from a known `FIoStoreEntry`, and can touch unrelated container headers or a conflicting entry from another mounted patch. The CUE4Parse package loader itself is given the source file's own `IoStoreReader.ContainerHeader`.

Updated `tools/map_asset_inventory/chest_probe/Program.cs` to:
- obtain `sourceIoEntry.IoStoreReader.ContainerHeader` from the exact selected cell file;
- locate the cell's package ID in that container's `PackageIds` / `StoreEntries` arrays (or the optional-segment arrays when applicable);
- read the requested `ImportedPackages[ImportedPackageIndex]` value from that exact store entry;
- search all mounted `IoStoreReader.PackageIdIndex` dictionaries for candidate files with the imported package ID;
- try candidates in descending `ReadOrder`, loading each through its own `GameFile` entry so CUE4Parse uses that candidate's own container header;
- compare each candidate's export map with `ImportedPublicExportHash`, and report candidate-specific failures instead of aborting the whole resolution attempt.

This also avoids relying on the provider-wide package-ID index for the target dependency, which can be ambiguous when several patch containers contain the same package ID. The pinned source confirms that `FIoStoreEntry.IoStoreReader`, `IoStoreReader.ContainerHeader`, `IoStoreReader.PackageIdIndex`, and `FFilePackageStoreEntry.ImportedPackages` are accessible APIs.

The `.33` exclusion remains unchanged. The new probe code, README explanation, and this journal entry have been committed and fetched back for verification. The new revision has not yet been compiled or run on macOS; no mesh package name or export has been claimed.

Next action: run the revised focused probe and inspect `SourceContainer`, `SourceStoreEntryIndex`, `ImportedPackageId`, `ImportedPackageCandidates`, and any `MATCHED_EXPORT` line. Continue only with the package candidate(s) and export hash shown by that run.


## 16. Fix the source-file scope error in the Zen import resolver

The user's run of commit `5dc444e3a86b89511a56905a2cb29f3fea054ad6` failed at compile time with CS0103 because `DumpImport` referenced the local variable `chosen`, which exists only in the later top-level package-loading block and is out of scope inside the local function. The previous revision was not buildable and must not be used.

Corrected `Program.cs` by passing the originating `GameFile` explicitly through the dumper:
- `DumpObject` now receives `GameFile sourceFile` alongside the owning `IoPackage`;
- `DumpImport` receives that same `sourceFile` and derives the `FIoStoreEntry`/`IoStoreReader`/`ContainerHeader` from it;
- recursive component/object dumps preserve the same source file;
- when the matched mesh export is dumped, it receives the candidate package's own `candidate.File`, not the original cell file;
- initial cell actor dumps and sibling candidate actor dumps receive the selected cell `chosen` file at the call site, where that variable is in scope.

This makes the import resolver's source-container context explicit at every object boundary and avoids relying on lexical access to `chosen`. Confirmed the pinned CUE4Parse namespace for `GameFile` is `CUE4Parse.FileProvider.Objects`, which is now imported. The source IoStore APIs and their signatures were checked against the project's pinned CUE4Parse revision `a7e32148`.

Fix commits: `4286b93fad3e02fbd61e26e6eafca375b73f6345` (scope and source-file propagation) and `ae88671cfa5777f42a9480a68f4d063e49609ddf` (diagnostic wording). README was updated to describe source-file propagation. These revisions were fetched back from GitHub and inspected for all `DumpObject` call sites. The environment used to inspect the repository has no .NET SDK, so a local compile could not be performed here; do not claim a verified build. The next local run must use the exact latest immutable commit URL and should first reveal whether any further compile-time API mismatch remains.


## 17. Imported package ID is absent from path indexes; add a raw mounted-TOC fallback

The user's run of the corrected resolver completed and reported, for both `SkeletalMesh` and `SkinnedAsset`:
- source container: `pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc`;
- source store-entry index: `2339`;
- source imported-package array count: `23`;
- imported package ID: `0xB8370B8A4A333DA8`;
- mounted `PackageIdIndex` candidates: `0`.

This confirms the source container/store-entry path now works. A zero `PackageIdIndex` result does not prove that the package data is absent: the package chunk can exist in the IoStore TOC without an indexed virtual path. In the pinned CUE4Parse source, `IoStoreReader.TocResource.ChunkIds` exposes the raw chunk IDs, and `FIoStoreEntry(IoStoreReader, uint tocEntryIndex)` constructs a readable synthetic entry for a TOC item. `FIoChunkId` exposes the 64-bit `ChunkId` and `ChunkType`; for Silver Palace's UE5 IoStore package data the relevant type is `EIoChunkType5.ExportBundleData`.

Updated `tools/map_asset_inventory/chest_probe/Program.cs` so that, only when no path-index candidate exists, it scans the already-mounted IoStore readers' raw TOC arrays for `ChunkId == importedPackageId.id` and `ChunkType == ExportBundleData`. Each match becomes an `FIoStoreEntry` from that exact reader and TOC index, then follows the same candidate load and public-export-hash match path. The report now distinguishes `PackageIdIndexCandidates` from `RawTOCChunkCandidates` and shows `Discovery`, container, read order, TOC index and file path for each candidate. It does not expand the UTOC set or touch `.33` content.

The source APIs were checked against CUE4Parse commit `a7e32148`; the new Program.cs and README were committed and fetched back for verification. This new raw-TOC fallback has not yet been compiled or run on macOS. No claim is made yet that the mesh package has been located.

Next action: build the updated probe, then run it once. Inspect `PackageIdIndexCandidates`, `RawTOCChunkCandidates`, `TARGET_PACKAGE_CANDIDATE Discovery=RawTOC`, `CANDIDATE_LOAD_ERROR`, and `MATCHED_EXPORT`. If raw TOC matches are also zero, the next investigation should be limited to which mounted/unloaded container owns the package ID, not another all-assets scan.


Implementation refinement: the raw-TOC fallback now ignores `FIoStoreEntry.IsOptionalSegmentPackage` chunks and records `IgnoredOptionalSegmentChunks` separately. The import is being resolved against the base package export, so trying optional-segment chunks as independent base package candidates would be misleading. The README documents this filter. This final refinement is committed; the whole fallback is still pending a local build and run.


## 18. Fix List.Length compile error in raw-TOC candidate scan

The user's build of the raw-TOC fallback revision failed with CS1061 at `Program.cs:338`: `targetCandidates` is a `List<(IoStoreReader Reader, GameFile File, string Discovery, int TocEntryIndex)>`, but the truncation diagnostic still used `targetCandidates.Length`. All other references in the new candidate block already used `.Count`.

Changed the remaining check to `targetCandidates.Count > 20`. Fetched the updated `Program.cs` back from GitHub and inspected every `targetCandidates` use: there are no remaining `.Length` or `.LongLength` accesses, and all list-count checks use `.Count`. The raw-TOC scan, `ExportBundleData` filter and optional-segment exclusion are unchanged.

Updated README to note the corrected collection API. Program and README are committed and verified. The user's latest build has not yet been rerun; next action is compile only, then run only after a successful build.

## 19. Correct the raw-TOC search scope: include registered but unloaded containers

The user's successful run of commit `9a585ec20507e8f183ae9381060cded61116c96f` built and executed, but the mesh import remained unresolved:
- source cell container: `pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc`;
- imported package ID: `0xB8370B8A4A333DA8`;
- mounted `PackageIdIndex` candidates: 0;
- raw TOC candidates: 0;
- provider state: 517/517 discovered UTOCs registered, 425 mounted VFS and 93 unloaded VFS (plus the separately registered global reader).

Code review found a concrete scope bug in the raw-TOC fallback: it iterated only `provider.MountedVfs`. The output's 93 unloaded readers were listed for diagnostics but were never searched for the imported package ID. Therefore the zero-candidate result did not establish that the package ID was absent from all registered container TOCs. In particular, the unloaded list included open-world static-mesh resource containers, so excluding those readers from the search was material.

Corrected `tools/map_asset_inventory/chest_probe/Program.cs` to:
- continue to use mounted `PackageIdIndex` entries when present;
- build a deduplicated reader set from both `provider.MountedVfs` and `provider.UnloadedVfs`;
- scan raw `TocResource.ChunkIds` in every registered reader not already represented by a package-index candidate, so raw fallback can also find alternate/unmounted package copies when mounted candidates exist;
- preserve the exact `ExportBundleData` and base-package (non-optional-segment) filters;
- label matches as `RawTOC-Mounted` or `RawTOC-Unloaded`;
- report mounted/unloaded reader counts, match counts, candidate counts, and per-reader/per-entry scan errors separately;
- catch failures per reader and per matching entry so one malformed/unavailable TOC does not abort the remaining scan.

The strict exclusion of all path components containing `1.0.0.33-001` remains unchanged. This fix does not inspect `.33` content, attach to the game, read/write process memory, or create a core dump.

The previous zero result must be treated as incomplete, not as evidence that the mesh package is missing. Next step after committing this revision is only to build and run this narrowed probe, then inspect `TOCReadersScanned`, `RawTOCUnloadedChunkMatches`, `RawTOCReaderErrors`, candidate container paths and the expected public-export-hash match. No new broad asset inventory is warranted.
## 20. Located the chest mesh package in an unloaded external container; AES gate remains

The user's run of the mounted+unloaded TOC revision completed successfully and changed the result materially:
- all 518 registered readers were scanned: 425 mounted and 93 unloaded;
- `RawTOCMountedChunkMatches=0`;
- `RawTOCUnloadedChunkMatches=1`;
- no TOC reader or entry scan errors;
- the exact package ID `0xB8370B8A4A333DA8` is in `pakchunk0-extern-iosclient.utoc`, TOC entry 22025;
- CUE4Parse synthesized path `NonIndexed/0xB8370B8A4A333DA8.uasset` for the raw TOC entry;
- loading the candidate failed with `InvalidAesKeyException: Reading encrypted data requires a valid aes key`.

Thus the package chunk is present in the installed non-.33 container set. The current blocker is decryption, not discovery. The unloaded-container listing printed an all-zero encryption-key GUID for `pakchunk0-extern-iosclient.utoc`, but that fact alone does not establish whether the AES key is absent from the existing 342-key set or whether the container's directory index permits key validation.

Updated the focused probe to inspect only the exact candidate reader before retrying package load. It reports encryption state, encryption-key GUID, directory-index presence, encryption method, whether the 342-key mapping set contains that GUID, and whether the provider/reader currently has a key. When a directory index exists, it tests distinct AES values from the existing 342 mappings using CUE4Parse's public `TestAesKey` check against this reader only. The report emits only successful mapping GUIDs and counts, never key bytes. It assigns a key to the reader for this process only when exactly one distinct AES value validates; it does not guess when there are zero or multiple matches. If there is no directory index, it reports that this validation path is unavailable.

The strict exclusion of all paths containing `1.0.0.33-001` remains unchanged. No new key extraction, process attachment, memory modification, or core dump is performed. Next step is to build/run this focused revision and inspect `AESContainer*`, `AESMappingsForContainerGuid`, `AESUniqueKeysTested`, `AESVerifiedUniqueKeyMatches`, and whether the package now loads and matches public export hash `0xB442F028C4D9B907`.

## 19. TreasureChest mesh package located; zero-GUID Default AES key still unresolved

The raw TOC scan located the imported package ID `0xB8370B8A4A333DA8` in the previously unloaded `pakchunk0-extern-iosclient.utoc`, TOC entry 22025, at `NonIndexed/0xB8370B8A4A333DA8.uasset`. The candidate reader reports `IsEncrypted=true`, `EncryptionMethod=AES`, `HasDirectoryIndex=true`, but `EncryptionKeyGuid=00000000000000000000000000000000`. The 342 existing GUID-labelled AES mappings contain no zero-GUID entry, and testing all 342 unique key values against this reader's directory index produced zero matches.

Unreal treats an invalid/all-zero encryption GUID as the Default key path. Engine documentation identifies `FNamedAESKey` as containing `Guid`, `Key`, and `Name`; Epic's runtime-loading example creates an entry named `Default` with an empty GUID. Relevant references:
- https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/Misc/FNamedAESKey
- https://forums.unrealengine.com/t/knowledge-base-primer-loading-content-and-pak-files-at-runtime/536669

The exploratory probe then scanned the existing `~/sp.multikey.core` read-only for 32-byte candidates at a limited set of offsets after 16-byte zero runs. It generated 1,475,665 unique candidates and tested all of them against the container directory index using CUE4Parse `TestAesKey`; zero candidates passed and there were zero test errors. The scanned core size was 11,733,532,672 bytes. No AES values were printed, written to disk, or committed. No new core was created.

**Interpretation and limitation:** this is a negative result for the scanner's guessed in-memory layouts only. It is not proof that the Default key is absent from the core. The scanner is not a full parser for Unreal's `FNamedAESKey` or `FKeyChain/TMap` object layout, and the callback may derive, copy, or receive the key through a different buffer/layout. Do not repeat the expensive whole-core scan.

**Next step:** inspect the Silver Palace client binary/IDA database for the callback bound to `FCoreDelegates::GetPakEncryptionKeyDelegate()` (or its inlined/delegate registration path), then trace the specific source of the returned 32-byte key. Once a concrete source address/buffer is identified, inspect only that region in the existing core. Do not create a new core, do not repeat broad AES candidate scans, and do not inspect `.33` content.


## 20. Next static-analysis step: locate the Default AES callback

Added \`tools/map_asset_inventory/chest_probe/ida_default_aes_callback.py\`. It is a read-only IDAPython triage helper for the already open SilverPalaceClient database. It inventories xrefs from strings related to Pak/AES/encryption/KeyChain and Default, likely crypto/key imports, and named functions/symbols. It writes a report to \`/tmp/SilverPalace_DefaultAES_Callback_IDA.txt\` and copies it to the clipboard. It does not rename functions, patch bytes, attach to the live process, or inspect/create a core.

The purpose is to identify candidate call sites or registration routines for Unreal's invalid-GUID Default AES callback after the existing-core layout scan yielded 1,475,665 candidate byte arrays and zero CUE4Parse directory-index matches. The IDA report is triage only: the delegate getter may be inlined and the callback may be registered through a game-specific wrapper. No callback address has yet been confirmed.

Next action: run this script in the open SilverPalaceClient IDA database, then inspect the highest-signal function xrefs and trace the 32-byte output buffer back to its source. Preserve existing function names and mark any unconfirmed IDA labels with HYP_. Do not repeat the expensive core scan or create a new core; continue excluding \`.33\`.


## 21. Reframe the Default AES investigation around both Unreal key paths

Reviewed the user's IDA report from the broad `ida_default_aes_callback.py` pass. The report did not find literal `FNamedAESKey` or `GetPakEncryption...` strings. The generic `Default` inventory mostly found unrelated engine/UI/config defaults; the function and symbol sections were also truncated. The `ReadPakEncryptionGuidDigits` xrefs were classified as non-function references at `0x10BE740A8`, `0x10BE747A8`, and `0x10BE74910`; the report did not resolve those references to a function. These are triage observations, not proof that the callback or AES key source is absent.

A review of a published UE 5.4.4 reference implementation shows an important branch that the first investigation over-focused on: during IoStore mounting, the engine first calls `FEncryptionKeyManager::Get().TryGetKey(EncryptionKeyGuid, EncryptionKey)`. Only if that lookup fails, the encryption GUID is invalid, and `FCoreDelegates::GetPakEncryptionKeyDelegate().IsBound()` does it enter the Default callback path. Epic's UE 5.5 API documents the callback type as `TDelegate<void(uint8[32])>`. Therefore both paths must be checked in Silver Palace: a zero-GUID key registered in the manager may be sufficient without any callback, and a callback may supply the key into a caller-provided 32-byte buffer. The reference source and API do not establish which path this exact game build uses; its engine version and binary control flow still need confirmation.

Sources consulted:
- UE 5.4.4 reference implementation, `FPakPlatformFile::Mount`, `IPlatformFilePak.cpp:8550`: https://indxzero.github.io/ue544cvarwiki/articles/pak/index.html
- Epic UE 5.5 `FCoreDelegates` API, including `GetPakEncryptionKeyDelegate` and its `uint8[32]` signature: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/Misc/FCoreDelegates?application_version=5.5

Added `tools/map_asset_inventory/chest_probe/ida_iostore_key_path.py`, a focused read-only IDAPython pass. It targets Pak/IoStore/AES strings and symbols, records function and non-function xrefs plus back-references, resolves crypto-import callsites, builds a caller/callee graph, and disassembles candidate functions. It deliberately omits the generic `Default`-string sweep. It does not rename/patch IDA, attach to the running game, inspect memory, or repeat the 11 GB core scan. File content was fetched back from the new commit and verified. The helper has not yet been run against the user's live IDA database; no callback function, key-manager insertion site, or AES key is claimed as found.

The first broad report should not be used to conclude that the Default callback does not exist. Next step: run the focused helper against the same `SilverPalaceClient` IDA database and inspect the targeted non-function reference chains and candidate functions. Preserve all existing names; use `HYP_` for unconfirmed labels. Continue excluding `1.0.0.33-001`, do not create another core, and do not repeat the broad memory scan.


Implementation follow-up: the focused IDA helper was tightened to explicitly search `TryGetKey`, `ContainsKey`, and `GetPrincipalEncryptionKey` in addition to the callback/registration APIs. This prevents the earlier search from overlooking the manager-first branch described above. Final helper commit: `238f592ddaf0e8eb7fa7dbd0186a6e299528dd41`. The README's immutable download URL was updated to that commit.


## 22. Fix IDA 9.4 segment-class API incompatibility

The user's first execution of `ida_iostore_key_path.py` stopped before the analysis because IDA 9.4 does not expose `idc.get_segm_class()`. Removed both calls to that API. Segment diagnostics now report only the segment name and address range; this information is sufficient for the candidate/xref trace and does not change the search logic.

Fixed helper commit: `7c4f068bd9680e1649b623b0a130d18fc03f87c3`. The file was fetched from that exact commit and verified: no `get_segm_class` references remain and both segment-reporting locations use the compatible output. README download URL was updated. This fixes the reported exception; the helper still needs to be executed in IDA to discover whether any further version-specific API mismatch occurs. No callback or AES key is claimed as found.


## 23. First focused IDA key-path report: engine code confirmed, key route still unresolved

Reviewed the user's `SilverPalace_Pak_IoStore_KeyPath_IDA.txt` output (8,543 lines; `SilverPalaceClient`, ImageBase `0x100000000`).

Confirmed observations:
- The binary contains embedded UE PakFile and IoStore source-path metadata, including `Runtime/PakFile/Private/IPlatformFilePak.cpp` (149 xrefs), `FilePackageStore.cpp`, `IoDispatcherFileBackend.cpp`, and `Runtime/Experimental/IoStoreOnDemand/Private/IoStoreOnDemand.cpp`. This confirms those engine subsystems are linked into this client build; it does not by itself identify encryption-key functions.
- The targeted symbol list includes PakFile/IoStore status/log strings and AES-related names, but it does not expose symbols named `FEncryptionKeyManager`, `TryGetKey`, `RegisterEncryptionKey`, or `GetPakEncryptionKeyDelegate`.
- `ReadPakEncryptionGuidDigits` has three xrefs, but all three point into `__const` data at `0x10BE740A8`, `0x10BE747A8`, and `0x10BE74910`; none is classified as a code xref in this report. This name is not yet a confirmed callable function or key-provider entry point.
- `IoStoreOnDemand` at `0x10A2F875D` is referenced by `sub_104A3DE18` at `0x104A3DF98`. Disassembly shows this function is a general startup/init routine: platform pre-init, command-line/config setup, then IoStoreOnDemand registration/initialization. It is not evidence of an AES callback. Do not rename it as a key function.
- The helper's candidate graph reached 93 functions, but many are unrelated AES/TLS/OpenSSL/SDK functions. The CommonCrypto calls route to SDK code, not proven IoStore decryption. No manager lookup, callback registration or 32-byte key source has been established.

Added `tools/map_asset_inventory/chest_probe/ida_pak_iostore_xrefs.py` to close the missing xref step. The previous report showed Pak/IoStore-related USTRING symbol labels and constant records but did not enumerate references from those symbol names or follow pointer fields in the records back to callers; its function dumps also stopped after 100 instructions. The new helper reads C/UTF-16 strings, follows symbol xrefs and constant-record pointer xrefs, identifies owning functions, and dumps longer functions, including the two known startup candidates. It is read-only and does not inspect the core or attach to the process.

The helper was committed as `95454ed843ae267b6fdc01b6813e0ce23fb28e8f` and the README was updated to its immutable URL. It has not yet been run in the user's IDA database. Next step is to run it and examine code references to actual Pak/IoStore status/error strings and their function owners. Keep all unconfirmed IDA names prefixed with `HYP_`; do not repeat broad memory scanning, create another core, or inspect any `1.0.0.33-001` assets.


## 24. Pak/IoStore xref trace: IAS On-Demand encryption config lead

Reviewed the user's `SilverPalace_Pak_IoStore_Xrefs_IDA.txt` from repository `main` (91,801 lines; `SilverPalaceClient`, ImageBase `0x100000000`). The committed report blob is `0c61dd11cdbe8c0d5b61eec9a906bbc82096beb9`.

New observations:
- The report contains the UTF-16 string `IoStoreOnDemand.ini` at `0x10A9A5E14`. Its code xref is `0x1023BA040`, inside `sub_1023B9E18` (`0x1023B9E18–0x1023BA954`).
- The string `Ias.EncryptionKey=` is at `0x10A9A5EC0`. Its code xref is `0x1023B9F88`, in the same `sub_1023B9E18` function.
- A related message, `The IoStoreOnDemand module has been remotely disabled by the 'ias.SuspendSystemEnabled' cvar`, is referenced through a constant record with a back-reference in `sub_1023BAC8C` at `0x1023BAC8C`. This is consistent with the same IoStore On-Demand / IAS subsystem.
- The report's broad graph reached 2,664 functions but fully disassembled only the top 90. Therefore it did not provide the body of `sub_1023B9E18`; absence of that body from the report is a report-selection limit, not evidence that the function is irrelevant.
- The report does not expose readable names for `FEncryptionKeyManager`, `TryGetKey`, or `GetPakEncryptionKeyDelegate`. The IAS setting is a concrete lead, but its semantics and relationship to the zero-GUID Default AES key for `pakchunk0-extern-iosclient.utoc` remain unconfirmed. Do not treat it as the recovered container key.

Added `tools/map_asset_inventory/chest_probe/ida_iostore_ias_config_trace.py`. This read-only helper targets `sub_1023B9E18` and `sub_1023BAC8C`, records xrefs to the relevant strings and target function starts, lists direct branch/call targets, and emits disassembly plus Hex-Rays pseudocode when available. It does not rename or patch IDA, attach to the running game, inspect the existing core, or scan process memory.

Helper commit: `8087453e1ed5867453f52bae940074ad498d92ab`; verified blob: `a31c9eb1f53fb946f96ae3520830a90749d96780`. README download instructions were added. The helper has only been fetched back and content-checked; it has not yet been run in IDA. Next step is to execute it in the same SilverPalaceClient IDA database and inspect the `Ias.EncryptionKey` value flow. Keep all unconfirmed IDA labels prefixed with `HYP_`; retain the exclusion of `1.0.0.33-001`, do not create another core, and do not repeat broad core scans.


## 25. IAS config trace: the Ias.EncryptionKey value has a dedicated consumer

Reviewed the user's `SILVER PALACE IOSTORE ON-DEMAND IAS CONFIG TRACE` output for `SilverPalaceClient`.

Confirmed control flow:
- `sub_1023B9E18` first queries `Ias.TocUrl=` using `sub_10112CCCC`. If a value exists, it validates an `http://` prefix and an `.iochunktoc` suffix, then processes the URL/path. This is the IAS TOC endpoint path.
- Later, regardless of whether the TOC URL passed validation, it separately queries `Ias.EncryptionKey=` using the same `sub_10112CCCC` helper.
- If the encryption-key setting exists, the code calls `sub_1023BA954(&value)` at `0x1023B9FAC`. The caller does not inspect a return value; treat this as a likely side-effecting handler until its body is understood.
- `sub_1023B9E18` has one caller: `sub_1023BAC8C`. The latter checks a byte flag and, if the system is not disabled, branches to the config routine. The remote-disable log string therefore identifies the gate around this initialization path, not the key itself.
- The code later initializes/updates an IoStoreOnDemand object and file-cache settings. This confirms the strings are part of the IAS/IoStore On-Demand configuration flow.
- Crucially, the report does not yet show the body of `sub_1023BA954`. It remains unproven whether this handler parses a hex/base64 key, sets a global IAS transport key, registers an Unreal container key, or does something else. Therefore `Ias.EncryptionKey` is not yet confirmed as the Default AES key for `pakchunk0-extern-iosclient.utoc`.

Added `tools/map_asset_inventory/chest_probe/ida_iostore_ias_value_trace.py` to inspect exactly the next layer: `sub_1023BA954` (key-value handler), `sub_10112CCCC` (setting lookup), and `sub_1023B8BEC` (IoStoreOnDemand.ini fallback/config loader). The helper records callers, direct branch/call targets, assembly, and Hex-Rays pseudocode when available. It is read-only and does not attach to the game or inspect/scan the core.

Helper commit: `0ced86ca16f6a678ca3cf4c2586495a48c2abd44`; verified blob: `ef751cd4125371c5bb237746548afb53f574adba`. README instructions were updated. The helper has not yet been run in IDA. Next step: run it in the same `SilverPalaceClient` IDA database and inspect the exact transformation/storage performed by `sub_1023BA954`. Continue excluding `1.0.0.33-001`, do not create another core, and do not repeat broad core scans.


## 26. IAS GUID:key parser identified; manager dispatch and zero-GUID path are next

Reviewed the user's SILVER PALACE IAS ENCRYPTION KEY VALUE TRACE report for SilverPalaceClient (ImageBase 0x100000000).

Confirmed behavior of sub_1023BA954:
- It splits the supplied value on ':' and accepts exactly two components.
- It parses the first component as a GUID into a 16-byte/four-word value.
- It parses the second component as hexadecimal key material and accepts exactly 32 bytes.
- It rejects the all-zero GUID: the SIMD reduction checks the parsed GUID words for any nonzero value before setting the valid flag.
- It obtains a global object/list through sub_1010EAE64, then iterates registered entries and makes an indirect virtual call through vtable offset +0x68, passing the parsed GUID and 32-byte key.
- The function is therefore a GUID:key parser plus dispatch into a registry-like collection. It is not the Default zero-GUID key provider for the target container, because the explicit nonzero-GUID validation excludes that input.

Additional confirmed context:
- sub_1023B9E18 calls sub_1023BA954 when Ias.EncryptionKey= is found.
- sub_1023B8BEC parses the Cloud entry in IoStoreOnDemand.ini and independently invokes the same handler for a C field.
- sub_10112CCCC is a generic configuration-string lookup helper; its 119 callers show it is shared broadly, not specific to encryption.
- sub_1023BAC8C checks a global flag and otherwise tail-branches to the On-Demand config routine. The exact semantic identity of the flag remains partly inferred.

Important distinction: this IAS config contains GUID:key pairs for nonzero GUIDs. It may populate a key registry used by some IoStore/IAS path, but there is currently no evidence that it supplies the all-zero-GUID Default key needed by pakchunk0-extern-iosclient.utoc. Do not treat this setting as the recovered AES key.

Added tools/map_asset_inventory/chest_probe/ida_iostore_key_manager_trace.py (commit f29205dfde951fbf299c7f61efc5783e2edbe1f7; verified blob 9267662803d2fde4bb87adf056645904cf56d337). This helper applies five proposed function labels directly in IDA, then traces sub_1010EAE64, sub_10110BC9C, sub_10110B55C, sub_100F9F588, the GUID/hex parsers, the +0x68 virtual-call site, related strings, and relevant symbol names. The rename operation is guarded by the expected image base, exact function start, and an exact match to IDA's auto-generated sub_<EA> name; custom/user names are never overwritten. All new labels retain HYP_ because their semantics are not fully confirmed. The script only changes IDB names and emits a report; it does not patch program bytes, attach to the live process, read live memory, or inspect/scan a core.

README documentation was updated in tools/map_asset_inventory/README.md (commit 0491cf4c98c2b863717b5563d2b35bcfbe8629f3). The helper and README changes were fetched back from GitHub and their content verified. The helper has not yet been executed in IDA, so no rename is claimed as applied locally.

Next step: run ida_iostore_key_manager_trace.py in the same SilverPalaceClient IDA database. First inspect which guarded HYP_ names were applied/skipped. Then examine sub_1010EAE64's callers, the objects' vtable +0x68 implementation, and whether that registry shares implementation with Unreal's FEncryptionKeyManager. Separately continue tracing the all-zero-GUID route through TryGetKey/Default callback registration; the IAS GUID:key parser cannot service a zero GUID. Continue excluding 1.0.0.33-001, do not create another core, and do not repeat broad core scans.


## 27. IAS GUID:key registry chain exposed; still separate from zero-GUID Default key

Reviewed the user's `j.txt` report from `ida_iostore_key_manager_trace.py` (`SilverPalaceClient`, ImageBase `0x100000000`). Confirmed that the five earlier guarded HYP_ renames were applied in the user's IDA database:
- `0x1023BA954` → `HYP_IAS_ParseAndDispatchGuidKey`
- `0x1023B9E18` → `HYP_IoStoreOnDemand_ProcessConfig`
- `0x1023B8BEC` → `HYP_IoStoreOnDemand_ParseConfigEntry`
- `0x1023BAC8C` → `HYP_IoStoreOnDemand_CheckSuspendAndProcessConfig`
- `0x10112CCCC` → `HYP_Config_QueryStringSetting`

### Confirmed registry behavior

`sub_10110BC9C` returns a guarded singleton-like global object at `0x10D1E4560`. The IAS parser passes that object, the parsed 16-byte GUID and the 32-byte key to `sub_10110B55C`.

`sub_10110B55C` is more than a generic helper. Its pseudocode shows it:
1. Acquires a lock on the object.
2. Hashes the 16-byte GUID and checks the object's hash table for an existing identical GUID.
3. If the GUID is already present, it releases the lock and returns without adding a second entry.
4. If absent, it inserts the `{GUID, key}` pair through `sub_10112598C`.
5. It walks a collection of registered objects and calls each object's virtual method at vtable offset `+0x68`, passing the same GUID and key. Expired/invalid collection entries are removed through generic container cleanup.

This supports a provisional interpretation of `sub_10110BC9C` as the singleton accessor for a GUID-key registry and `sub_10110B55C` as its insert-and-notify operation. It does not yet establish the exact C++ class identity or prove that this is Unreal's `FEncryptionKeyManager`; retain `HYP_` on both labels.

`sub_1010EAE64` returns a second guarded global at `0x10D1DF708`. The IAS parser separately iterates a list associated with this second object and also invokes vtable `+0x68` callbacks. Its relationship to the first registry and the exact callback interface remain unknown.

`sub_100F9F588`, previously chosen as a possible registry-update routine, has 3,264 callers and its pseudocode is generic object/array cleanup and removal. Do not give it a key-registry-specific name.

### Why this is not the Default AES key path

`HYP_IAS_ParseAndDispatchGuidKey` checks the parsed GUID words with a vector reduction and rejects the value when all four words are zero. It also requires a decoded key length of exactly 32 bytes. Therefore `Ias.EncryptionKey=GUID:Key` is explicitly a nonzero-GUID secondary-key registration path. It cannot directly provide the zero-GUID Default key required by `pakchunk0-extern-iosclient.utoc`. This registry could still be related to an IAS/IoStore notification subsystem, but the report does not prove that it is Unreal's `FEncryptionKeyManager` or the zero-GUID callback provider.

### Next focused IDA helper

Added `tools/map_asset_inventory/chest_probe/ida_iostore_registry_api_trace.py` (commit `c5d5a0acdb0b2a04eb0fad5f503e286c84e9eeb0`; verified blob SHA pending the final fetch). It applies guarded HYP_ labels to `sub_10110BC9C` and `sub_10110B55C`, then dumps the adjacent registry methods `sub_10110B414`, `sub_10110B79C`, `sub_10110B93C`, generic insertion helper `sub_10112598C`, both global accessors, callers, and xrefs to the two global objects and their initialization guards. It also includes the two observed virtual-call `+0x68` sites.

Proposed names:
- `0x10110BC9C` → `HYP_IAS_GuidKeyRegistry_GetSingleton`
- `0x10110B55C` → `HYP_IAS_GuidKeyRegistry_StoreAndNotify`

Both remain hypotheses pending additional class/API evidence. The script renames only when ImageBase equals `0x100000000`, the function starts exactly at the specified EA, and its current name is IDA's default `sub_<EA>`. Custom/user names are preserved. It changes IDB names only, not program bytes, live process state, or core files.

README documentation was appended to `tools/map_asset_inventory/README.md` (commit `8fbd5e969947afd682e6b20df3d55c2d61ff15ef`). After running the helper, inspect the callers and vtable target evidence to determine the exact consumer interface. Continue excluding `1.0.0.33-001`; do not create another core or repeat the broad core scan. The zero-GUID Default AES path remains unresolved and should be traced independently through the manager's zero-GUID lookup or Default callback registration.


## 28. Zero-GUID 32-byte key source path found in GUID/key registry constructor

Reviewed the user's `SilverPalace_IoStore_Registry_API_Trace.txt` output. The new finding is in `sub_10110B414`, whose only reported code reference is the static initializer thunk at `0x107C06564`; it initializes the global GUID/key registry object returned by `HYP_IAS_GuidKeyRegistry_GetSingleton` at `0x10D1E4560`.

### Observed zero-GUID path

`sub_10110B414` initializes the registry fields and then:
1. Calls `sub_1010EAF38`, a guarded singleton accessor for a second object.
2. Checks that the object exists and that its virtual method at vtable offset `+0x38` returns nonzero.
3. Calls a virtual method at vtable offset `+0x60`, passing a zero-initialized 32-byte stack buffer (`v9` + `v10`) as output.
4. Checks all eight 32-bit words of that output buffer. If every word is zero, it does not register anything; if at least one word is nonzero, it creates a zeroed 16-byte GUID and calls `HYP_IAS_GuidKeyRegistry_StoreAndNotify(registry, &zero_guid, &key32)`.
5. Obtains the separate subscriber collection through `sub_1010EAE64` and registers the registry object itself through `sub_10110B79C`.

This is the first concrete binary path in the investigation that passes a 32-byte nonzero value under an all-zero GUID to the GUID/key registry. It is a strong candidate for the Default AES key source used by the target zero-GUID IoStore container. However, the identity of the provider object returned by `sub_1010EAF38`, the implementation behind its `+0x60` virtual method, and the actual bytes returned remain unknown. No AES key has yet been recovered or verified against `pakchunk0-extern-iosclient.utoc`.

### Separate nonzero-GUID Pak registration route

`sub_104FF9480` is a separate path. Its log format strings referenced in the user's report identify `RegisterPakKey` diagnostics. The function parses a GUID, rejects it if all 128 bits are zero, decodes a key value and requires 32 bytes, notifies subscribers through `sub_1010EAE64` and the `+0x68` interface, then stores the accepted entry via `sub_10109EA80(a1 + 200, &guid, 0)`. This is consistent with ordinary named/nonzero Pak key registration and explains why this function is not the Default/zero-GUID supplier.

### Next helper committed

Added `tools/map_asset_inventory/chest_probe/ida_iostore_default_key_provider_trace.py` at commit `eda628c2e9c39797c15365553dcfbe5756431693` (blob SHA to be confirmed after final fetch). It proposes guarded HYP_ names:
- `0x10110B414` → `HYP_IAS_GuidKeyRegistry_InitializeDefaultKey`
- `0x1010EAF38` → `HYP_IAS_KeyMaterialProvider_GetSingleton`
- `0x104FF9480` → `HYP_Pak_RegisterNonzeroGuidKey`

The helper inspects `sub_1010EAF38`, `sub_107C06564`, `sub_107C06660`, `sub_10109EA80`, `sub_104FAB868`, and the two virtual call sites `+0x38`/`+0x60`, alongside subscriber and key insertion paths. It also examines xrefs to the relevant globals and `RegisterPakKey` diagnostic format objects. ImageBase must match `0x100000000`; a rename occurs only if the current name exactly matches IDA's auto-generated `sub_<EA>`; custom user names are never overwritten. All labels retain `HYP_` pending confirmation.

README documentation was appended at commit `28b6e7a5f4598d7075dcd582e22de6fcf93f4eb3`. The new helper is committed but has not yet been executed in IDA. Run it in the existing SilverPalaceClient database using File → Script file. The report path is `/tmp/SilverPalace_IoStore_DefaultKey_Provider_Trace.txt`. Continue excluding `1.0.0.33-001`; do not create a new core or repeat the wide core scan. After provider identity and method implementation are known, recover/observe its 32-byte output through a permitted offline/static route and test that exact value against the existing target IoStore directory-index validator before claiming success.


## 29. Provider singleton and initialization path narrowed further

Reviewed the user's `SILVER PALACE IOSTORE DEFAULT KEY PROVIDER TRACE` output. The accessor previously called `HYP_IAS_KeyMaterialProvider_GetSingleton` is a standard guarded-static accessor:
- Object/global storage: `0x10D1DF698`.
- Initialization guard: `0x10D1DF418`.
- Accessor: `0x1010EAF38`.
- Static initialization thunk: `0x107C06444`, called when the guard is not initialized.

The provider accessor is called from the zero-GUID registry constructor at `0x10110B470` and `0x10110B49C`, and also from two other non-constructor functions: `sub_10237E650` (`0x10237E6F4`, `0x10237E718`) and `sub_10238D078` (`0x10238D6DC`, `0x10238D700`). The latter also calls the GUID/key registry accessor at `0x10238D258` and `0x10238D6B8`. These two functions are now the first-priority provider consumers to inspect alongside the static constructor.

The zero-GUID construction path is now clear at the interface level: `HYP_IAS_GuidKeyRegistry_InitializeDefaultKey` invokes provider vtable `+0x38` as an availability/check method, then vtable `+0x60` with a 32-byte output buffer. It tests all 32 bytes and, if nonzero, stores the 32-byte value under a zeroed 16-byte GUID through `HYP_IAS_GuidKeyRegistry_StoreAndNotify`. That is a strong candidate for the engine's Default AES key path, but the object class, the actual `+0x60` implementation, the bytes, and their match to the target IoStore directory index are still unverified. Do not claim AES key recovery yet.

Added `tools/map_asset_inventory/chest_probe/ida_iostore_provider_init_consumers.py` at commit `e33a6ead8cd1400bb33f36c2827447aec10ecc62`. It follows branch targets from the provider static-init thunk and adjacent static-init thunks, dumps the two provider consumers and other registry callers, inspects data references to `0x10D1DF698` and guard `0x10D1DF418`, and dumps focused callsite context. Guarded HYP_ rename suggestions:
- `0x107C06444` → `HYP_IAS_KeyMaterialProvider_StaticInitThunk`.
- `0x1010EAE64` → `HYP_IAS_KeySubscriberList_GetSingleton`.
- `0x10110B79C` → `HYP_IAS_GuidKeyRegistry_RegisterObserver`.

Rename logic requires ImageBase `0x100000000`, an exact function start, and the current exact auto-generated `sub_<EA>` name; existing user/custom names are preserved. Added README note at commit `826922bb31ca5ff32485ea17662bab78cfd7501a`. The helper is committed but not yet run by the user in IDA. Do not scan `.33` resources, create a new core, attach LLDB, or repeat the existing broad core scan.


## 30. Provider singleton is an empty lazy slot; static init does not create provider

Reviewed the latest user-posted `j.txt` report (blob SHA `1447b3e59cdc5c57a351c73b3411a6c8f86ba665`). The report establishes:
- `HYP_IAS_KeyMaterialProvider_GetSingleton` at `0x1010EAF38` returns the address `0x10D1DF698`; it does not dereference or populate the provider pointer.
- Its static-init thunk `0x107C06444` branches to `sub_109E6D61C`.
- `sub_109E6D61C` clears `qword_10D1DF698` and `dword_10D1DF6A0`, registers `sub_1010EAF70` as an `__cxa_atexit` callback, then completes the initialization guard. Thus the provider object is not constructed in this static initializer.
- The report shows a non-accessor helper `sub_1010ECB74` as the only other direct code user of `qword_10D1DF698`, with references at `0x1010ECBA0`, `0x1010ECBA8`, `0x1010ECBC8`, `0x1010ECBEC`, and `0x1010ECC2C`. This makes it the next priority to determine whether it lazily constructs, obtains, or cleans up the provider object.
- A second function `sub_109E6D790` also clears the provider pointer and likely participates in a cleanup/initialization path; its exact role is not yet confirmed.

Added `tools/map_asset_inventory/chest_probe/ida_iostore_provider_lazy_factory_trace.py` at commit `79330383e5ef1178d73e3e6b24d59243ddb4aab0`. It dumps `sub_1010EAF70`, `sub_1010ECB74`, `sub_109E6D790`, the main static initializer and accessor, both provider consumers (including the IoStore mount path), exact xrefs to the provider pointer/state/guard, and surrounding instructions for direct pointer xrefs. It does not rename IDA functions, patch bytes, attach to the process, read live memory, or scan the core.

README updated in commit `adcbb90aaa239c72b48ff65c45ecb1a5e87269e9`. Helper not yet run by the user. AES-256 Default key remains unrecovered until a candidate passes the target container directory-index validation. Continue to ignore `.33` content and do not create another core dump.


## 31. Provider wrapper construction is a dispatch object; resolve its virtual methods

Reviewed the user-run provider lazy-factory report. `sub_1010ECB74` is not an AES-key generator: it initializes a wrapper/dispatch object in `qword_10D1DF698`. It manages state in `dword_10D1DF6A0`, invokes `sub_100F832A0` for storage setup, installs temporary vtable `off_10B60EDB8`, calls `sub_100F8F154`, then installs final vtable `off_10B60ED38` and stores the returned value and initializer argument `a1` at object offsets `+0x10` and `+0x18`. Its only direct caller is `InitFunc_83958` at `0x107D15AF8` (call at `0x107D15B34`). The cleanup callback `sub_1010EAF70` destroys/deallocates this wrapper payload.

Important contract from confirmed callsites: code calls the final object's virtual method at vtable byte offset `+0x38` as an availability/boolean test; if true, it calls vtable byte offset `+0x60` with a zero-initialized 32-byte output buffer. This happens in the zero-GUID key path (`sub_10237E650`) and the IoStore mount path (`sub_10238D078`). The target methods in final vtable `off_10B60ED38` are therefore the immediate next targets; their implementations have not yet been resolved. `a1` from `InitFunc_83958` may identify the concrete callback/source object.

Added `tools/map_asset_inventory/chest_probe/ida_iostore_provider_vtable_trace.py` at commit `cc3a468edc5be5fe6da8be8cdb586801a8eae2b7`. It dumps `InitFunc_83958`, wrapper construction/cleanup helpers, both vtables (`off_10B60ED38` and `off_10B60EDB8`), vtable slots 7 and 12 (`+0x38` and `+0x60`), implementation functions, data xrefs, and the mount/consumer callsites. It uses no process attachment, live-memory reads, or core scan. Script not yet run by the user.

Current AES-256 Default key remains unrecovered; no candidate has passed target directory-index validation. Continue to ignore `.33` content and do not create another core dump.


Implementation note for section 31: the current, verified revision of `ida_iostore_provider_vtable_trace.py` is `8f8abb8438d6c17260480a0543fbaedac3cf9768`. It is strictly IDB read-only (no function renames), apart from writing the report and clipboard. The README download command points to this exact revision.


## 32. Provider vtable resolves to a concrete zero-GUID key-material callback

Reviewed the user-run provider vtable trace. The final provider wrapper vtable `off_10B60ED38` has the following confirmed methods:

- Slot 7 / byte offset `+0x38` is `sub_1010FCD80`, which unconditionally returns `1`. The provider availability check therefore always reports true for this wrapper.
- Slot 12 / byte offset `+0x60` is `sub_1010FCF78`. It loads the function pointer stored at wrapper object offset `+0x18` and tail-calls it with the caller-supplied output-buffer pointer.
- `InitFunc_83958` at `0x107D15AF8` passes the address of `sub_107D14EBC` to `sub_1010ECB74`. The wrapper constructor stores that argument at object offset `+0x18`.

This establishes `sub_107D14EBC` as the concrete callback invoked to populate the provider's 32-byte output buffer. It is the next function to inspect to determine whether the zero-GUID Default material is loaded, derived, or otherwise obtained. Do not yet label the callback as the recovered AES key source, and do not claim a key until the produced 32 bytes pass the exact target IoStore directory-index validator.

The previously suspected helper `sub_100F8F154` is not key material: it atomically increments `qword_10D062E50` and returns the incremented counter, which is stored at wrapper offset `+0x10`.

Added `tools/map_asset_inventory/chest_probe/ida_iostore_provider_callback_trace.py` at commit `7f44f9760b5aa6c1ab77d7db7673b07c0a2c2041`. It traces `sub_107D14EBC`, its direct callees, code/data/string references, and the static initializer. The helper is read-only to the IDB and does not attach to the process, read live memory, or scan the core. Awaiting the user-run report at `/tmp/SilverPalace_IoStore_Provider_Callback_Trace.txt`.

Current AES-256 Default key remains unrecovered. Continue to ignore all `.33` content and do not create another core dump.


## 33. Provider callback returns a static 32-byte constant; validate it against the target UTOC

The user-run callback trace resolves `sub_107D14EBC` completely. Its instructions load two consecutive 16-byte vectors from `xmmword_10A8249F8` and store both to the caller's output buffer. There are no calls, branches, runtime inputs, derivation steps, or network/config reads in this function. The bytes are therefore a compile-time constant embedded in the Mach-O `__const` segment, not a value derived at runtime.

The provider wrapper's `+0x60` method forwards the 32-byte output buffer to this callback. The provider availability method `+0x38` always returns true. This establishes the embedded constant as the provider's zero-GUID Default material source. It is a strong AES-256 candidate, but it is not considered a recovered container key until CUE4Parse's `IoStoreReader.TestAesKey` returns true for the exact target `pakchunk0-extern-iosclient.utoc` directory index.

Do not print or commit key bytes. The focused validator reads the constant directly from the installed Mach-O by mapping its virtual address `0x10A8249F8` through the image's `LC_SEGMENT_64` load commands, computes only a SHA-256 fingerprint for the report, and tests the bytes against the exact target reader. It does not create a key file, submit mappings for other GUIDs, scan the process/core, or inspect any `.33` directory. It only searches the two known installed Paks roots for the exact target UTOC name and filters `1.0.0.33-001`.

Added `tools/map_asset_inventory/chest_probe/DefaultKeyProbe.csproj` and `DefaultKeyProbe.cs`. The project excludes the existing broad `Program.cs`, whose previous zero-GUID fallback would repeat the prohibited core scan; do not run the old project for this test. The dedicated validator has been committed and fetched back for verification. It has not been built or executed on the user's Mac yet.

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.csproj" -o DefaultKeyProbe.csproj
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.cs" -o DefaultKeyProbe.cs
    dotnet run --project DefaultKeyProbe.csproj

Expected report fields include target UTOC count, encryption GUID, encrypted/index flags, key SHA-256 fingerprint, directory-index PASS/FAIL, and whether CUE4Parse subsequently mounted the reader. A PASS is the required confirmation; a fingerprint alone is not proof.

Until that exact test passes, record the AES-256 Default key as a candidate, not recovered. Continue excluding all `.33` content and do not create another core dump.


## 34. Fix duplicate IoStoreReader registration in the isolated key validator

The user's first validator run successfully read the 32-byte constant from Mach-O VA `0x10A8249F8`, found exactly one target file named `pakchunk0-extern-iosclient.utoc`, and computed fingerprint `CEFEE79F9788A6A967ADF4CF77C838E3CFD5811B2D0E51BF864971435C6B131B`. It stopped before `TestAesKey`: two IoStoreReader objects with the same filename were returned by the provider.

Cause found in the validator: `DefaultFileProvider.Initialize()` already scans/registers archives in `providerRoot`; the code then explicitly called `provider.RegisterVfs(utocPath)` again. The duplicate explicit registration has been removed. Selection now uses the reader's normalized full `Path`, rather than the filename alone, and reports mounted/unloaded exact-path reader counts. If multiple reader instances for that exact path still exist, it tests the constant against each one and accepts only a positive directory-index result.

Updated `tools/map_asset_inventory/chest_probe/DefaultKeyProbe.cs` in commit `057c481ecc07c4a456a06887d2f09f50c1663969`. The updated file was fetched back and verified. It still reads the static bytes directly from the installed Mach-O, prints only the SHA-256 fingerprint, does not scan `sp.multikey.core`, and excludes all paths containing `1.0.0.33-001`.

The validator has not been built or executed after this correction. The local analysis environment has no `dotnet` executable, so only source-level inspection and GitHub read-back verification were possible. Current recovery status remains candidate pending `TestAesKey` PASS on the exact target UTOC.


### Confirmed: embedded zero-GUID Default material matches the exact target IoStore container

The user's run of `DefaultKeyProbe.cs` resolved the Mach-O constant at VA `0x10A8249F8` and tested its 32 bytes with `IoStoreReader.TestAesKey` against the exact installed `pakchunk0-extern-iosclient.utoc`.

Confirmed output:
- Exactly one matching target UTOC was found in the installed PlayCover Paks root; it is encrypted with AES, has a directory index, and uses the all-zero encryption GUID.
- Exactly one reader matched the exact UTOC path after eliminating the duplicate registration.
- The target reader's directory-index test returned `PASS`.
- Key SHA-256 fingerprint: `CEFEE79F9788A6A967ADF4CF77C838E3CFD5811B2D0E51BF864971435C6B131B`.
- No key bytes are recorded here.

The first mount follow-up assigned `reader.AesKey` directly and then called `provider.Mount()`; this returned zero and left the target reader unloaded. This was an API-use error, not a key failure. In the exact CUE4Parse checkout revision `a7e32148`, `Mount()` skips encrypted readers when `CustomEncryption == null`. The supported `SubmitKey(FGuid, FAesKey)` path selects unloaded readers by GUID and calls `MountTo` with the supplied key.

Updated `chest_probe/DefaultKeyProbe.cs` to use `provider.SubmitKey(new FGuid(0), key)`, report any other unloaded zero-GUID readers, verify that the exact target reader moved to Mounted, locate package ID `0xB8370B8A4A333DA8`, load it, and compare its exports against public export hash `0xB442F028C4D9B907`. The updated probe is committed and fetched back for content verification; it has not yet been run on the user's Mac.

The old next-step note above is superseded: the isolated DefaultKeyProbe was subsequently run successfully, confirmed the zero-GUID key against the exact target UTOC, mounted that reader, and resolved the target mesh package. The completed result is recorded in the confirmed follow-up sections. Continue excluding all `.33` content and do not create another core.


### Default-key probe: target UTOC mounted; resolve non-indexed package via TOC

User-run output after the `SubmitKey` correction:
- The embedded 32-byte material still passes `TestAesKey` for the exact `pakchunk0-extern-iosclient.utoc` (fingerprint unchanged; no key bytes recorded here).
- `provider.SubmitKey` mounted 16 unloaded readers with the all-zero GUID; one zero-GUID reader remained unloaded. The exact target UTOC was confirmed in `MountedVfs`.
- The first post-mount lookup searched `reader.Files.Values` for the package-ID hex string and returned zero matches. This does not invalidate the key or mount: the target package is represented as a non-indexed IoStore chunk (`NonIndexed/0xB8370B8A4A333DA8.uasset`), not necessarily as a Directory Index path.

The follow-up probe now checks the exact reader's `PackageIdIndex` by `FPackageId.id`, then falls back to its public `TocResource.ChunkIds` array for the matching base-realm `ExportBundleData` chunk. It constructs `FIoStoreEntry(reader, tocIndex)` and passes it to `provider.LoadPackage(GameFile)`, then checks `ImportedPublicExportHash = 0xB442F028C4D9B907`. These API signatures were checked against the exact CUE4Parse source revision `a7e32148`; the revised probe commit has been fetched back and source-checked, but it has not yet been built or run locally. Do not mark the chest mesh package as loaded until the next user-run output confirms it.


### Follow-up: compile correction for non-indexed IoStore package lookup

The user's next local build reported two C# errors in the new fallback lookup: `GAME_UE5_0` was referenced as an unqualified identifier, and the local name `match` was redeclared within the enclosing scope. Both were corrected in commit `e6b8f128dc10419456260d95195c6a1e29fd4ea0`: the enum member is now `EGame.GAME_UE5_0`, and the selected tuple is named `selectedChunkMatch`. The enum declaration and member were checked in CUE4Parse revision `a7e32148`; the updated source was fetched back from the new commit and checked for both fixes. This is a source-level verification only; the user must rebuild locally before the next stage can be considered tested.


### Confirmed: target actor's SkeletalMesh package import resolved and export hash matched

User ran the corrected `DefaultKeyProbe.cs` successfully. The exact target UTOC's directory-index AES check passed again (fingerprint unchanged). `provider.SubmitKey` mounted 16 zero-GUID readers; the exact `pakchunk0-extern-iosclient.utoc` reader was present in `MountedVfs`. The target package ID `0xB8370B8A4A333DA8` was found exactly once in that reader's `PackageIdIndex`.

The package loaded as `IoPackage`:
- Path: `/Game/ArtRes/EnvRes/OpenWorld/PeerageDistrict/Interaction/Reward/PD_INT_Box/Meshes/SK_PD_INT_Box_A_Metal_02`
- Export count: 2
- Expected `PublicExportHash` `0xB442F028C4D9B907`: exactly one match
- Matched export: `SK_PD_INT_Box_A_Metal_02`

This confirms the previously unresolved negative `SkeletalMesh` / `SkinnedAsset` package import from the target treasure-chest actor resolves to this concrete mesh export. The package is identified and loaded; the actual geometry has not yet been exported or visually inspected. Next step is a separate, narrowly scoped CUE4Parse-Conversion export to GLB, with materials disabled initially to avoid expanding the dependency set.


### Focused GLB export helper added

Added `tools/map_asset_inventory/chest_probe/ChestMeshExport.csproj` and `ChestMeshExport.cs`. This is separate from the already-tested zero-GUID/package-validation project so the working validator remains unchanged. It uses the same exact installed Mach-O constant, exact target UTOC, zero-GUID `SubmitKey` route, known package ID, and expected public-export hash. It then obtains the matched zero-based export via `IPackage.GetExport(index)`, requires an actual `USkeletalMesh` object, and uses the public `ExportSession.Add(UObject)` / `RunAsync` API from CUE4Parse-Conversion to write binary glTF (GLB) with material export disabled.

The referenced API signatures were checked against CUE4Parse revision `a7e32148`: `IPackage.GetExport(int)`, `USkeletalMesh`, `ExportSession()`, `ExportSession.Add(UObject)`, `ExportSession.RunAsync(string, ExportOptions)`, `ExportOptions(EMeshFormat.Gltf2, exportMaterials:false, socketFormat:None)`, and `ExportResult.DiskFilePaths/Error`. The new project references the conversion project at `tools/CUE4Parse/CUE4Parse-Conversion/CUE4Parse-Conversion.csproj`, alongside the existing CUE4Parse project reference. Source and project files were fetched back from GitHub and inspected. No claim is made that this new helper has compiled or exported on the user's Mac yet.

Expected output folder: `~/SilverPalaceMapInventory/chest_probe/mesh_export`. First pass disables material export and prints the package compression method to keep the test scoped to geometry. No process attachment, live-memory access, core dump, or `.33` content scan is involved.


### GLB exporter compile fix: use the IPackage export accessor

The user's first local build of `ChestMeshExport` successfully restored the project and built `CUE4Parse-Conversion`, but failed at `ioPackage.GetExport(exportIndex)`: `IoPackage` does not expose that method directly. In the exact CUE4Parse revision `a7e32148`, `GetExport(int)` is declared on `IPackage`, and `provider.LoadPackage(GameFile)` returns `IPackage`. Corrected the call to `package.GetExport(exportIndex)` while retaining the `IoPackage` runtime type check. The updated file was fetched back from commit `e8a564358bd8f89d4accaec44e384fdccbc913fd` and checked for the interface call and absence of the invalid class call. It still needs a local rebuild and export run.

The local build also emitted NuGet vulnerability warnings for `SixLabors.ImageSharp 3.1.12` from the external CUE4Parse-Conversion dependency. Those warnings did not cause the single compiler error; they are recorded separately and have not been changed in the user's external `~/CUE4Parse` checkout.


### Confirmed: treasure-chest SkeletalMesh exported successfully to GLB

User ran `ChestMeshExport.csproj` locally. Restore succeeded; `CUE4Parse-Conversion net10.0` and `ChestMeshExport net11.0` both built successfully. The run mounted the exact `pakchunk0-extern-iosclient.utoc` reader with the same verified zero-GUID key, resolved exactly one `PackageIdIndex` entry for package ID `0xB8370B8A4A333DA8`, loaded it as `IoPackage`, and matched exactly one export by `PublicExportHash = 0xB442F028C4D9B907`.

The matched export deserialized as `CUE4Parse.UE4.Assets.Exports.SkeletalMesh.USkeletalMesh` with object name `SK_PD_INT_Box_A_Metal_02`. CUE4Parse-Conversion reported `Mesh export success: True` and one successful result. Output:

```text
~/SilverPalaceMapInventory/chest_probe/mesh_export/SilverPalace/Content/ArtRes/EnvRes/OpenWorld/PeerageDistrict/Interaction/Reward/PD_INT_Box/Meshes/SK_PD_INT_Box_A_Metal_02.glb
```

This first export used binary glTF (GLB) with material export disabled and sockets disabled; geometry export succeeded. The actual GLB has not been uploaded to GitHub and has not yet been visually inspected. The run printed NuGet vulnerability warnings for `SixLabors.ImageSharp 3.1.12` inherited from the user's external CUE4Parse-Conversion checkout; these warnings did not prevent restore, build, or export. No changes were made to that external dependency.


## 35. First map-image extraction pass: inspect the main-world HLOD textures

The existing `SilverPalace_MainMapProbe.txt` contains 99 `Texture2D` exports whose names follow `SP_OW_Main_HLOD1_256m_599m_L0_X..._Y..._Mobile_Texture_BaseColor`. Parsing the names yields 84 unique X/Y coordinate pairs. These are confirmed HLOD BaseColor texture exports, but they are not confirmed to be a top-down map or directly stitchable geographic tiles. No standalone full-map atlas has yet been confirmed.

Added `tools/map_asset_inventory/chest_probe/MainMapTextureExport.csproj` and `MainMapTextureExport.cs` in commit `0f14ff768e879781f36552398abfddfbde3cc43e`; a follow-up source correction is in commit `899e574f4a3ddb0781af577db139bc1499f9954e`. The helper pins its input to `Normal-1.0.0.31-001` and the installed PlayCover `global.utoc`, validates the existing 342-entry AES mapping file, loads `SP_OW_Main.umap`, selects only the named HLOD BaseColor `UTexture2D` exports, and writes PNGs plus a CSV manifest. It does not recurse through other content versions, touch `.33`, attach to the game, read the core, or modify the existing chest exporter.

The source and project were fetched back from the exact commit and inspected. Relevant CUE4Parse APIs were checked against revision `a7e32148`: `DefaultFileProvider`, `SubmitKey`, `provider.Files.Values`, `LoadPackage(GameFile)`, `IoPackage.ExportMap`, `IPackage.GetExport(int)`, `ExportSession.Add(UObject)`, and `RunAsync(string, ExportOptions)`. No local build has been performed; the helper still requires the user's Mac run.

Expected output folder: `~/SilverPalaceMapInventory/map_image_probe/hlod_textures`. The PNGs are for inspection only. Do not assume their X/Y names define a top-down geographic tile grid. If the exported images prove to be UV material atlases rather than map views, the next investigation should target the full-map UI widget/background or a proper top-down reconstruction source.


### Map texture exporter compile fix: import IoPackage namespaces

The user's first local build of `MainMapTextureExport` restored and built `CUE4Parse-Conversion`, then failed with CS0246 for `IoPackage` and two tuple-conversion errors caused by the unresolved package type. Compared the helper's imports against both already working projects, `DefaultKeyProbe.cs` and `ChestMeshExport.cs`. Added `using CUE4Parse.UE4.Assets;` and `using CUE4Parse.UE4.IO.Objects;`, which supply the same `IPackage`/Zen `IoPackage` namespaces used by the successful projects. The corrected file was fetched back from GitHub and verified to contain both imports, the `IoPackage` type check, and `package.GetExport(index)`. The README now pins the corrected source to commit `aa566e69bdee5d6e635f9c37959655949a8f0d44`. This is a source-level correction only; the Mac build and texture export have not yet been rerun.


### Main-map lookup correction: resolve the exact IoStore PackageId instead of Directory Index paths

The user's first local run of `MainMapTextureExport` compiled successfully. The provider registered 10 UTOCs from the pinned `Normal-1.0.0.31-001` directory plus the installed `global.utoc`; all 342 supplied key mappings were accepted, 20 VFS readers mounted, and the provider exposed 45 indexed files. The expected `SP_OW_Main.umap` did not appear in `provider.Files`. The output did include generated World Partition cell .umap paths. This is a package-discovery failure, not a build or AES failure, and no texture export had started.

CUE4Parse source revision `a7e32148` confirms:
- `FPackageId.FromName(string)` computes the Zen package ID from the lowercase package name.
- `IoStoreReader.TocResource.ChunkIds` is the exact chunk-ID array from the container TOC.
- `FIoChunkId.AsPackageId()` returns the chunk's FPackageId.
- `FIoStoreEntry(IoStoreReader, tocIndex)` constructs a loadable non-indexed entry for an IoStore chunk.
- A base package chunk is `ExportBundleData` with `_chunkIndex == 0`.

Updated `MainMapTextureExport.cs` to resolve only the known package name `/Game/Maps/WP/SP_OW_Main/SP_OW_Main`, scan the already registered mounted and unloaded IoStore readers for that exact package ID and base ExportBundleData chunk, then attempt candidate package loads in descending ReadOrder and select only a package that actually contains the expected HLOD BaseColor exports. It no longer depends on `provider.Files` containing an indexed path. The correction is committed as `06cb3b854c0718baf18a0173939394dfdaf51c9b` and the file was fetched back from GitHub for source verification. Local rebuild and run are pending. It still uses only the pinned 1.0.0.31 content directory plus global.utoc, without scanning .33, attaching to the game, reading the core, or performing a broad inventory.


### Map texture exporter compile fix: CSV manifest uses the selected non-indexed entry

The user's next local build compiled `CUE4Parse-Conversion` successfully but reported one source error, CS0103 at the manifest writer: `mapFiles` no longer existed after the exporter switched to direct IoStore PackageId resolution. Replaced the stale `Csv(mapFiles[0].Path)` with `Csv(selectedMapFile.Path)`, which is the exact `FIoStoreEntry` that was resolved, loaded, and checked for HLOD BaseColor exports. Searched the entire updated source and confirmed there are no remaining `mapFiles` identifiers and the manifest path now comes from `selectedMapFile.Path`. The fix is committed as `f40ea04776daf84ee27bce0f1916230fe5a5ab9f` and the file was fetched back from GitHub for verification. This corrects the single compiler error shown by the user's build; the user must rebuild locally before claiming the exporter runs.


### Main-map PackageId mismatch: narrow raw-TOC diagnostic

The latest user run built MainMapTextureExport successfully, mounted 20 VFS entries with zero key-submission errors, and registered 11 distinct IoStore readers. The five mapswpsp_ow_main readers were present and reported as mounted, but calculated package ID 0x5C8E4C274C87368E had zero matches for the base ExportBundleData chunk. No PNG export started. This does not establish that the package is absent: the output did not show raw chunk IDs/types/indices or the package-name spelling represented in container metadata.

Added a narrowly scoped diagnostic to MainMapTextureExport.cs. It prints raw ChunkId, ChunkType, and ChunkIndex only for readers whose names contain mapswpsp_ow_main; reports the UE game profile, expected UE5 chunk type, per-reader PackageIdIndex and optional-segment index counts, and any direct match; hashes a small set of plausible main-map package-name spellings, including /Game/Maps/WP/SP_OW_Main/SP_OW_Main and the repository's recorded cooked path form; and counts exact package-ID matches across all chunk types in these five readers. It does not scan unrelated containers, recurse into other directories, inspect .33, read the core, or attach to the game. Diagnostic source commit: eadbf21032e83fc57d17652f5f2b73962c56a842. User-run evidence is still required before deciding the next step.


### Enumerate the actual package names in the five main-world split containers

The user's latest local run of the raw-TOC diagnostic compiled and executed successfully. It confirmed five mounted `mapswpsp_ow_main` readers and 17 base `ExportBundleData` chunks total, with per-reader `PackageIdIndex` counts of 5, 3, 1, 3, and 5. All 17 chunks had type `ExportBundleData` and chunk index 0; none of their PackageIds matched the guessed package-name hash `0x5C8E4C274C87368E` or the four additional path-spelling hashes. This proves that the failure was not caused by an unexpected chunk type/index in these five containers. It still does not identify their package names because PackageIds are hashes and the prior diagnostic only printed raw hashes.

Changed `MainMapTextureExport.cs` to enumerate every base `ExportBundleData` chunk in only those five `mapswpsp_ow_main` readers, resolve its actual indexed `GameFile` via that reader's `PackageIdIndex`, print its real indexed path and PackageId, then load the package and print the decoded `IoPackage.Name` and export count. The existing HLOD BaseColor export check is retained, so only a loaded package containing the previously documented HLOD texture exports is selected for PNG extraction. No unrelated readers are enumerated as package candidates. The source change is pinned to commit 204bb2002284fa69b9286b15681e0adb9f6afd28. It has been fetched back and source-checked; the user's next run must still verify compilation and package loading.


### Package loads fail while parsing IoStore ContainerHeader

The user ran commit `204bb2002284fa69b9286b15681e0adb9f6afd28`. The helper successfully compiled, found all 17 base `ExportBundleData` package entries across the five mounted `mapswpsp_ow_main` UTOCs, and printed their indexed World Partition cell paths. Every package load then failed with `ParserException: Invalid bool value`, accompanied by `FByteArchive Info: ContainerHeader`. The errors repeat per reader (with different invalid integer values), which shows the failure occurs while CUE4Parse parses the reader's `ContainerHeader`, before it can inspect each package's decoded name or exports. This does not mean the 17 packages are absent or that their package IDs are incorrect.

Source inspection against CUE4Parse revision `a7e32148` established the path: `AbstractFileProvider.LoadPackage(GameFile)` supplies `ioStoreEntry.IoStoreReader.ContainerHeader` to `new IoPackage(...)`; `IoStoreReader.ContainerHeader` is lazily built by `ReadContainerHeader()`; and `FIoContainerHeader` has a Silver Palace-specific `Ar.Position += 8` adjustment immediately before parsing the soft-package-reference section. This is the location to investigate, but it is not yet proven that the custom offset is wrong.

Added a targeted diagnostic to `MainMapTextureExport.cs` in commit `5cbbcc2329bc72f562ea65aff2037230a1ddec25`. It reads only the `ContainerHeader` chunks in the five map-split readers, logs their raw decoded signature/version and bounded first/last byte windows, then attempts to parse each same byte array once with `GAME_SilverPalace` and once with standard `GAME_UE5_4`. It intentionally stops before loading packages. No general file scan, unrelated container scan, .33 access, process attachment, or core scan is involved. The source was fetched back from GitHub and checked for the exact reader filter and both parser paths; the user must now rebuild and run this diagnostic before any change to CUE4Parse parsing behavior is made.


### Trace the exact ContainerHeader field offsets after both parser profiles fail

The user's latest diagnostic run of source commit `5cbbcc2329bc72f562ea65aff2037230a1ddec25` built successfully. All five map-split headers had signature `0x496F436E` and raw version `4`. Parsing the same decoded bytes with both `GAME_SilverPalace` and `GAME_UE5_4` failed at the SoftPackageReferences bool. The standard UE 5.4 parser read invalid bool values 8 or 10; the Silver Palace parser, after its game-specific `Ar.Position += 8`, read large invalid signed integers. Thus simply switching to the standard profile does not resolve the header-layout mismatch.

The final 64-byte windows contain a four-byte zero immediately before the standard parser's current boolean position in the reported examples. This may be the actual false boolean field, which would mean the parser cursor is already four bytes too far forward before the Silver Palace-specific adjustment. This is a lead only, not a confirmed format correction.

Added a field-offset trace to `MainMapTextureExport.cs` (source commit `92ed7c9edfa915b4ce5e30040f865c1cf7e78554`). It mirrors the pinned CUE4Parse `FIoContainerHeader` read order and reports offsets after the fixed header, base package arrays, optional-segment arrays, container name map, localized package table, and redirect table. It then prints the candidate 32-bit value at `beforeSilverAdjustment - 4` alongside the current cursor after the existing Silver Palace +8 adjustment. The trace is explicitly gated by the `--header-diagnostic` program argument so it does not make the normal exporter permanently unreachable or emit CS0162. No CUE4Parse parser code has been modified, and no package load or PNG export is performed in this diagnostic mode.

Next step: run the exact pinned helper with `dotnet run --project MainMapTextureExport.csproj -- --header-diagnostic` and inspect the per-stage offsets and `HEADER_LAYOUT_PROPOSED_BOOL` for all five containers. Only after confirming the common structure should any CUE4Parse offset change be tested. The input remains pinned to `Normal-1.0.0.31-001`; `.33` remains excluded.


The header-layout trace was refined in commit a5d5f7edcecc9963d8bb67f93d2c603169c15362: array tracing now prints both package-ID and store-entry counts, and the alignment step is computed directly rather than relying on an extension method. The helper is intended to compile against the pinned local CUE4Parse checkout; this refinement has not yet been compiled on the user's Mac. It still only reads the five main-world split container headers in diagnostic mode and performs no package loads.

### ContainerHeader: обнаружен дополнительный хвост перед SoftPackageReferences

Пользователь запустил диагностический helper из commit `a5d5f7edcecc9963d8bb67f93d2c603169c15362`. Оба проекта .NET собраны успешно; появились только предупреждения NuGet о версии `SixLabors.ImageSharp 3.1.12`, унаследованной от локального CUE4Parse-Conversion. Диагностический режим отработал на всех пяти main-world split readers.

Все пять ContainerHeader имеют signature `0x496F436E`, raw version `4`, и успешно проходят ручной разбор вплоть до конца PackageRedirects. После этой точки наблюдается единый формат хвоста:

| Контейнер | Первое int32 | Второе int32 | Количество следующих uint64 | Последний int32 |
|---|---:|---:|---:|---:|
| pakchunk10-mapswpsp_ow_main_a_to_m | 10 | 5 | 5 | 0 |
| pakchunk11-mapswpsp_ow_main_n_to_z | 11 | 3 | 3 | 0 |
| pakchunk8aa-mapswpsp_ow_main_zero_and_one | 8 | 1 | 1 | 0 |
| pakchunk8ad-mapswpsp_ow_main_six_and_seven | 8 | 3 | 3 | 0 |
| pakchunk8ae-mapswpsp_ow_main_eight_and_nine | 8 | 5 | 5 | 0 |

Иными словами, после двух 32-битных значений следует массив 64-битных значений, количество элементов которого совпадает со вторым int32; в самом конце каждого заголовка остаётся ещё один 32-битный ноль. Семантика первого int32 и массива пока не установлена.

Проверен исходник CUE4Parse revision `a7e32148`: `FArchive.ReadBoolean()` читает именно int32 и принимает только 0 или 1. Поэтому:
- стандартный профиль UE5_4 ошибочно трактует первое значение хвоста (8, 10 или 11) как boolean;
- профиль GAME_SilverPalace пропускает 8 байт, после чего начинает читать boolean внутри массива 64-битных значений;
- предыдущая метка `HEADER_LAYOUT_PROPOSED_BOOL` была неверной: её offset указывал на уже прочитанное поле количества PackageRedirects. Гипотеза о boolean по адресу `beforeSilverAdjustment - 4` отвергнута.

Последний int32 каждого из пяти заголовков равен 0 и расположен ровно в конце ContainerHeader. Это сильный кандидат на `bContainsSoftPackageReferences = false`, но пока не доказано экспериментом. Следующий ограниченный тест — временно изменить только локальный `FIoContainerHeader.cs` для `GAME_SilverPalace` и версии 4 так, чтобы перед чтением этого флага курсор устанавливался на последние 4 байта заголовка; выполнить штатную загрузку main-world split packages; автоматически восстановить исходник CUE4Parse после запуска. Изменение не считать постоянным, пока package loading не подтвердит результат.

Ни один пакет карты ещё не был загружен этим тестом; PNG экспорт не начинался. Вход всё ещё ограничен `Normal-1.0.0.31-001` и установленным `global.utoc`; .33 не используется.


### Temporary end-of-header boolean test: ContainerHeader parsing proceeds, package loading still fails

The user ran a guarded temporary patch against local CUE4Parse revision `a7e32148`. For `GAME_SilverPalace` / header version `SoftPackageReferences`, the test replaced the existing `Ar.Position += 8` with `Ar.Position = Ar.Length - 4`. The test built and ran; the final four-byte zero in each of the five map-split headers was then consumed as `bContainsSoftPackageReferences = false`, allowing the code to proceed beyond the earlier invalid-boolean failure.

This is not yet a validated header-layout correction. The operation jumps over the entire remaining tail and assumes its last int32 is the boolean. The subsequent attempt to load each of the 17 World Partition package candidates failed with `IndexOutOfRangeException: Index was outside the bounds of the array.` The previous helper catch printed only exception type and message, not the stack trace, so the failing CUE4Parse method and data structure remain unknown. No candidate package name/export count was obtained and no PNG export started.

The shell test reported `CUE4PARSE_SOURCE_RESTORED`; the local parser source was restored after the run. Do not retain the temporary cursor patch or infer that the full package header is now correct. The earlier warning set also contains NuGet advisories for the existing `SixLabors.ImageSharp 3.1.12` dependency; these are separate from the package-load exception.

Added a focused `--package-diagnostic` mode to `MainMapTextureExport.cs` in commit `9883d95590909f6e25cc3a4be293ff733d5977f4`. It reports the parsed container-header array counts and soft-reference fields for the five map-split readers, then attempts exactly one candidate package load and prints `Exception.ToString()` to expose the full stack trace. It exits before HLOD inspection or PNG export. Source fetched back from that commit and checked for the diagnostic flag, full stack trace, and the unchanged .31 content pin.

Next step: run the README's guarded temporary test command and inspect `PACKAGE_DIAGNOSTIC_HEADER`, `PACKAGE_DIAGNOSTIC_TARGET`, and the block between `PACKAGE_DIAGNOSTIC_EXCEPTION_BEGIN/END`. Only the stack trace should determine the next parser change. The active content source remains `Normal-1.0.0.31-001`; `.33` remains excluded.


## Silver Palace main-world ContainerHeader extension trace — 2026-12-19

This investigation remains focused on obtaining the actual full-world map image. The HLOD BaseColor textures are still only candidate assets; no full map image or PNG export has been obtained.

The five mounted `mapswpsp_ow_main` readers contain 17 base `ExportBundleData` package chunks, distributed 5, 3, 1, 3, and 5. Their decoded version-4 ContainerHeader chunks were manually traced through the standard fields: fixed header, base package/store-entry arrays, optional segment arrays, name map, localized package table, and redirects.

The earlier hypothesis that the soft-reference boolean lived at `beforeSilverAdjustment - 4` was incorrect. That position is the zero-count `PackageRedirects` array's count field. The temporary test that set `Ar.Position = Ar.Length - 4` simply jumped to the final four zero bytes and bypassed the intervening data; it did not identify or parse the extension.

The bytes immediately after the standard redirect table show a repeated extension layout:
- one 32-bit prefix value (observed values 10, 11, 8, 8, 8; semantics not identified);
- one 32-bit count;
- exactly that many 64-bit values;
- a final 32-bit zero.

The count is 5, 3, 1, 3, and 5 respectively, exactly matching each reader's number of base `ExportBundleData` TOC entries. Each 64-bit value in the extension exactly matches one of that reader's `ExportBundleData` `ChunkId` values. This strongly indicates the variable-length region is an additional Silver Palace export-bundle chunk-ID table. Do not assign meaning to the first 32-bit prefix value yet.

CUE4Parse's current Silver Palace special case skips only 8 bytes after the redirect table, then reads a boolean. That cursor lands at the first 64-bit chunk ID rather than the trailing zero, explaining the invalid boolean values. A format-aware diagnostic patch for version 4 is therefore to skip the first 32-bit prefix, read the 32-bit chunk count, skip `count * 8` bytes, and then let the existing parser read the trailing boolean. This is diagnostic only; the upstream CUE4Parse source must not be changed permanently until validation.

The temporary EOF-4 bypass allowed the parser to proceed, but all 17 package candidates then failed with `IndexOutOfRangeException`. The output captured in `j.txt` only printed exception type and message, not a stack trace, so it does not identify whether the next failure is in Zen package summary parsing, store-entry lookup, or another CUE4Parse method. The local CUE4Parse source was restored automatically at the end of that run.

The next helper revision now emits:
- the extension prefix, count, 64-bit chunk IDs, and computed trailing-flag offset;
- parsed ContainerHeader array lengths and soft-reference fields for the five readers;
- the full exception stack from loading only the first map-cell package candidate.

The helper and run instructions are documented in `tools/map_asset_inventory/README.md`. Source commit: `3d1be976f496465314fc92209746ca9952209de3`. README commit: `8b5a7dc359561a3fc5c44106f16e3fd63e6597f2`.

Scope remains pinned to `Normal-1.0.0.31-001` plus the installed PlayCover `global.utoc`; the existing 342-entry AES mapping file is reused without printing its key values. No `.33` content is read or scanned. No new core dump, live process attachment, or memory modification is involved. No HLOD texture extraction or full-map claim is made by this diagnostic.


## Raw World Partition package-header diagnostic — 2026-12-19

Latest `j.txt` (228,159 chars; blob `343da1d05d7800ea2f68acd77e0a7ba48686e029`) confirms the Silver Palace version-4 ContainerHeader extension layout is now parsed correctly by the temporary local diagnostic patch:

- The five map-split readers have base PackageIds / StoreEntries counts of 3332, 2388, 2178, 2253, and 2240.
- Optional package arrays, container name maps, localized package tables, and redirect tables are empty in all five.
- Each header extension has a 32-bit prefix value, a 32-bit ExportBundleData chunk count, that many 64-bit ChunkIds, and a final zero boolean.
- The extension counts are 5, 3, 1, 3, and 5, matching the base ExportBundleData TOC entry counts; every listed 64-bit value matches a ChunkId in the same reader.
- Parsed CUE4Parse headers report `hasSoftPackageReferences=False`, with zero soft-reference package IDs and indices.

The previous `Invalid bool` was explained: CUE4Parse's generic Silver Palace `Ar.Position += 8` skipped the first two 32-bit fields but failed to skip the variable-length ChunkId array, leaving the cursor on the first ChunkId. This is now strongly evidenced by all five readers.

With the temporary format-aware header adjustment, loading the first map-cell candidate now reaches `FZenPackageSummary` and fails at `FZenPackageSummary.cs:79` while reading `bHasVersioningInfo` (a 32-bit field). Full stack:
`FZenPackageSummary..ctor -> IoPackage.ReadRealm -> IoPackage..ctor -> AbstractFileProvider.LoadPackage`.
This does not yet establish whether the chunk bytes are empty/truncated, the wrong TOC entry/file mapping is being read, or the package header encoding differs. The diagnostic must inspect the selected `FIoStoreEntry` metadata and the decoded first 64 bytes before making a root-cause claim.

New source commit `2ca9a4e974508b4f1154fd6da514529df2d2fc61` adds `PACKAGE_DIAGNOSTIC_ENTRY` (path, ChunkId/index/type, offset, size, encryption state) and `PACKAGE_DIAGNOSTIC_RAW` (decoded byte length, first uint32, first 64 bytes) before the package load attempt. It still inspects only the first candidate and exports no PNGs. README instructions are in commit `304f50c1542e2765be419cd159c5fb2c021de693`.

Restore caveat discovered from the latest `j.txt`: the log contains `TEMPORARY_HEADER_LAYOUT_PATCH_APPLIED` but no `CUE4PARSE_SOURCE_RESTORED`. In an interactive Terminal shell, `trap restore EXIT` runs when the shell exits, not just when `dotnet run` returns to the prompt. The previous shell's `$BACKUP` variable may therefore still be live and local `FIoContainerHeader.cs` may still be temporarily patched. Before the next test, first restore it from that live `$BACKUP` if available; otherwise verify the original source line is already present. The next documented run does this check, applies a new temporary patch, explicitly calls `restore` immediately after `dotnet run`, and disables the traps.

Scope remains pinned to `Normal-1.0.0.31-001` plus installed PlayCover `global.utoc`; it reuses the 342-entry local AES map without printing key bytes. No `.33` content is read or scanned. No new core dump, live process attachment, or memory modification is involved. No full map image or HLOD PNG export has been obtained.


## Zero-length World Partition package chunk discovered — 2026-12-19

Latest `j.txt` (228,159 chars; blob `343da1d05d7800ea2f68acd77e0a7ba48686e029`) shows that the temporary format-aware ContainerHeader adjustment was successful and the original local CUE4Parse source was restored at the end of the run (`CUE4PARSE_SOURCE_RESTORED`, exit code 0).

All five map-split headers parsed with the expected base package/store-entry array counts; all report `hasSoftPackageReferences=False`. The package load now fails because the first selected World Partition package entry is empty:
- file path: generated World Partition cell under `SP_OW_Main`;
- `ChunkId=0xFD890E08060DED88`, `chunkIndex=0`, `chunkType=1`;
- `offset=0`, `size=0`, `encrypted=True`;
- `PACKAGE_DIAGNOSTIC_RAW length=0`.

The `FZenPackageSummary.cs:79` IndexOutOfRangeException is a downstream effect of attempting to parse the first uint32 from an empty chunk payload. Do not treat this as a Zen versioning/header field error. The chunk path is present in the map reader's package index, but that alone does not establish that the matching payload bytes are available in the local container.

The remaining unknown is where/if the payload data exists. The map-split readers may contain OnDemand placeholder entries, another mounted reader may hold the same package chunk, or the corresponding local UCAS partitions may contain no payload blocks. No one of these explanations is proved yet.

Source commit `5500602a856c008faaae46229e9640d74dcf4137` adds a targeted diagnostic before package loading:
- each map-split UTOC's flags (including OnDemand), version, chunk/compressed-block counts, compression block size, partition count/size, directory index size and opened UCAS stream lengths;
- offset/length for each of the 17 map-split base ExportBundleData chunks;
- matching package-id chunks (all chunk types and indices) across all currently mounted and unloaded IoStore readers, with each matching reader and payload offset/length.

The helper exits before package loads and before PNG export. README instructions are in commit `19eae1bb71b7580cfb53b7c7556cecbc20eb302d`. The diagnostic checks the original CUE4Parse line is restored, applies the proven temporary header skip only for the run, then explicitly restores the source immediately after `dotnet run`; the EXIT trap is only an emergency fallback.

Scope remains pinned to `Normal-1.0.0.31-001` plus installed PlayCover `global.utoc`; it reuses the 342-entry AES map without printing key bytes. No `.33` content is read or scanned. No new core dump, live process attachment, or memory modification is involved. No full map image or HLOD PNG export has been obtained.

## Corrected main-map extraction setup — reproduce the known-good five-key provider — 2026-12-19

The latest `j.txt` (blob `19b873d17b810d2a1e0164f0a1ae7d72a125b328`) was produced with all 342 AES mappings submitted. It reported 20 mounted VFS and only 45 indexed files. Its five `mapswpsp_ow_main` readers contained 17 base ExportBundleData chunk entries whose offset/length values were all zero; their OnDemand flag was false, and their opened UCAS stream lengths were 168,864–253,856 bytes. Cross-reader matching found no alternate nonzero copy of those exact chunk IDs among the readers registered in that run.

**This does not prove that the local game install lacks the map data.** The 342-key run did not reproduce the provider state from the earlier successful `SilverPalace_MainMapProbe.txt`. That report records a much more specific setup:
- exactly five AES GUID mappings were submitted;
- each of the five key submissions mounted two VFS;
- provider state was 10 mounted VFS, one unloaded VFS, and 23,241 indexed files;
- `SP_OW_Main.umap` loaded successfully and exposed 54,797 exports.

The five GUIDs from that successful run are:
`3FEBD8A74EEA2F23693A25AC580E109F`,
`9B33EAD742842A7192AC18ADAF5E8CE7`,
`63563F404F7B05279A0FF283E7093E3B`,
`DFF44F9B4A8BAC7CDCF9BD8667AD5578`,
`827A20E9485DE60D67445CA98363F7F1`.
These are GUID identifiers, not AES key values. The actual key material remains only in the user's local AES mapping file and is never printed or committed.

The previous texture helper took the wrong branch: it submitted every key, mounted a different set of VFS, then attempted to load the generated World Partition cell chunks from the five map-split readers. The zero-length result belongs to that non-equivalent provider setup and must not be used to conclude the map bytes are missing.

Corrected helper source commit: `67f98a8a27cab3a5ea81e747b56e1ee1c8be8ead`. It validates the existing 342-entry local map but submits only the five GUIDs above; then locates `SP_OW_Main.umap` through the indexed PackageId/path entries, reports matching HLOD BaseColor export names, and offers a diagnostic mode that skips PNG export. It no longer selects the 17 generated-cell chunks. The source was fetched back from the exact commit and checked for the five-key filter, main-map lookup, diagnostic mode, HLOD export path, and the .31-only content pin.

Updated run instructions: `tools/map_asset_inventory/README.md`, commit `5f2fd509b5c661d5ff5fa6c0fd819c2f89696705`.

Next action: run the README's `--package-diagnostic` command with the corrected source. Verify the provider is back near the previously observed 10 mounted VFS / 23,241 indexed files and that the main map package reports the expected export inventory before running PNG export. If the mount counts or file counts differ, investigate provider registration/key selection first; do not resume the 17 zero-length generated-cell path.

All content access remains pinned to `Normal-1.0.0.31-001` plus the installed PlayCover `global.utoc`. The unused `.33` directory remains strictly excluded. No new core dump, live process attachment, memory modification, or permanent CUE4Parse patch was made. No full-map image has been extracted or visually confirmed yet.

## Live process resource audit — 2026-12-19

Added `tools/map_asset_inventory/ProcessContainerAudit.sh` (source commit `045f978e121582db7e0b9b974867a050dc3b770e`) to determine which resource containers the currently running `SilverPalaceClient` process actually opens.

The script is observational and read-only. It resolves one target PID (or accepts an explicit PID), takes pre/post `lsof` snapshots for open `.utoc/.ucas/.pak` and Paks paths, checks `vmmap` for file-backed references, and samples PID-filtered `fs_usage` filesystem activity for 20 seconds. Raw and filtered reports are saved under `~/SilverPalaceMapInventory/process_audit/`; the summary is copied to the clipboard. It reads no container bytes, does not inspect game memory, attach a debugger, inject, or modify the process.

The audit intentionally does not filter version labels. The purpose is to establish from actual process file handles and I/O events whether the game opens resources from `Normal-1.0.0.31-001`, another `Normal-1.0.0.x` directory, `.33`, or PlayCover's global Paks directory. It only reports filesystem activity observed during the sample; an absent path in a 20-second trace is not proof of never-used content.

README instructions are in commit `abd00d42f5c6e307584354e97e8460c98f832492`. The user must run the script on the Mac with Silver Palace running; preferably open the in-game world map during the 20-second trace so map-triggered resource reads are observable. The script was fetched back from GitHub and checked for PID selection, both lsof snapshots, vmmap, bounded fs_usage sampling, no version filtering, and clipboard reporting. Shell syntax passed `bash -n` in the working environment; macOS execution has not yet been performed.

This audit supersedes assumptions about the active content root: use its output to decide which container directories to analyze next. Do not infer the full resource set from the install folder name alone.

## Live process open-container audit — 2026-12-19 08:42 +0100

The user ran `tools/map_asset_inventory/ProcessContainerAudit.sh` against the live process `SilverPalaceClient` PID 76913. This is a point-in-time process-handle/VM-map observation, not a full historical record of every asset ever loaded.

### Open package-container handles observed

The pre-trace and post-trace `lsof` snapshots showed matching sets of open `.ucas` files, including:

- `Normal-1.0.0.1-001` through `Normal-1.0.0.1-015`: numerous asset containers. The Main World split set is represented across .1-005 (`pakchunk10`, `pakchunk13`), .1-006 (`pakchunk11`), .1-008 (`pakchunk8aa`), .1-009 (`pakchunk8ad`), .1-010 (`pakchunk8ae`), and .1-011 (`pakchunk8ac`). Other .1 subdirectories expose environment, character, animation, UI, effect, audio, vehicle and other resources.
- `Normal-1.0.0.10-001`: Main World split resources `pakchunk10` and `pakchunk8aa` through `pakchunk8ae`, plus environment/character/effect/animation/extra assets.
- `Normal-1.0.0.11-001`: Main World `pakchunk10`, `pakchunk11`, `pakchunk8aa`, `pakchunk8ab`, plus `artressplit02`.
- `Normal-1.0.0.17-001`: Main World `pakchunk8aa`.
- `Normal-1.0.0.20-001`: NPC, audio and extra resources.
- `Normal-1.0.0.27-001`: Main World `pakchunk11`.
- `BaseSpecial-1.0.0.10-001`, `.12-001`, `.20-001`, `.27-001`, and `.34-001`: extern/logicres/munin/project groups (not all categories exist in each patch).
- `DLC-1.0.0.20-Japanese-001`, `DLC-1.0.0.23-Common-001`, and `DLC-1.0.0.29-Common-001`: chapter/localization containers.
- `Data/Library/SilverPalace/Saved/Paks/BaseResource`: startup resource container.
- PlayCover app `content/paks`: `pakchunk0-extern`, `hugin`, `logicres`, `munin`, and `project` UCAS/Pak files.

### Important negative observations

- No open handle whose path contains `Normal-1.0.0.31-001` appeared in either lsof snapshot.
- No open handle whose path contains `Normal-1.0.0.33-001` appeared in either snapshot.
- The VM map displayed four mappings of PlayCover's `pakchunk0-project-iosclient.pak`; it did not display a .31 or .33 mapped file.
- The process did have open handles to multiple earlier Normal version directories and to BaseSpecial/DLC/PlayCover resources.

These observations prove the process had those file handles open at the sample time. They do **not** prove that every open container was read during this exact 20-second interval, that no recently-read file was already closed, or that .31/.33 are never used in other states. Do not select .31 as the sole content root based on its directory label. The actual Main World package data appears distributed across several incremental `Normal-1.0.0.x` directories; inspect matching UTOC/UCAS pairs across the observed generations.

### Filesystem-event trace limitation

The filesystem-event portion of this run is INVALID. The script invoked `/usr/bin/fs_usage` with the unsupported `-p` option; the macOS binary reported `illegal option -- p`. Its usage requires the target PID as a positional process selector and supports `-t` for the observation duration. The Python wrapper also failed to propagate the child process's exit status, so it could return success even when `fs_usage` exited immediately with a usage error. Consequently, the reported absence of matching resource paths is not a valid trace observation and cannot support any conclusion about which containers were read.

The pre/post `lsof` snapshots and `vmmap` output are separate point-in-time observations and remain valid as such. They do not prove which handles had active reads during the observation window.

Corrected source: `tools/map_asset_inventory/ProcessContainerAudit.sh`, commit `32143391c4beef6b4abb0fd355dac54de1519974`. README instructions were updated in commit `8e89263d755903f6148e8993228d4d11dfe66cdd`. The corrected script uses `fs_usage -w -f filesys -t DURATION PID` and treats a nonzero exit as a trace failure. Report timestamp: 2026-12-19 08:42:48 +0100; PID 76913. Do not infer the full resource set from a single directory or the install folder name alone.


## Valid live filesystem trace identifies active Main World split reads — 2026-12-19 08:53 +0100

The user uploaded the corrected audit report as `j.txt` (blob `4685544abb870bea32fd8db5d78f2a07786634db`; report commit `4a451c7eecf3e9c417e468788fa0d9da726fb6fa`). It records PID 76913, a 30-second observation beginning at 08:53:04 +0100, and a successful `fs_usage` phase with no startup/usage error.

The trace reports 389 resource-path-matching lines overall. Among them are 16 `RdData[A]` events whose paths are Main World map-split UCAS files. They are grouped as follows:

- `Normal-1.0.0.1-006/pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.ucas`: 4 read events.
- `Normal-1.0.0.1-010/pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.ucas`: 1 read event.
- `Normal-1.0.0.1-009/pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.ucas`: 3 read events.
- `Normal-1.0.0.1-011/pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.ucas`: 8 read events.

These are observed data-read events, not merely open handles. In the same sample, the lsof snapshots also listed Main World map-split handles under `Normal-1.0.0.10-001`, `Normal-1.0.0.11-001`, `Normal-1.0.0.17-001`, and `Normal-1.0.0.27-001`, but no map-split `RdData[A]` event from those generations appeared in the 30-second trace. Likewise, the map splits `pakchunk10`, `pakchunk8aa`, and `pakchunk8ab` had open handles in the snapshots but no matching read event in this observation window. Their absence in this short sample is not proof they are unused in other states or windows.

The `fs_usage -w` process-name suffixes such as `.83625969` are thread IDs, not alternate process IDs; the macOS `fs_usage(1)` manual explicitly says wide mode appends the thread ID. The `D=0x...` field is a disk block number, not a byte offset within the UCAS file; `B=0x...` is the byte count. Reference: https://keith.github.io/xcode-man-pages/fs_usage.1.html.

### Consequence for the extraction helper

The current `MainMapTextureExport.cs` still has `contentVersion = "Normal-1.0.0.31-001"` and registers that one directory plus PlayCover's `global.utoc`. This input set does not match the map-split files that produced the observed reads. Do not treat the current helper's .31-only setup as the proven active map source or run it unchanged as the next extraction step.

The next diagnostic should enumerate and register the exact map-related UTOC/UCAS pairs from the observed `Normal-1.0.0.1` split directories (including the map group directories `-001`, `-005`, `-006`, `-008`, `-009`, `-010`, and `-011` where the lsof report lists Main World packages) together with the installed PlayCover `global.utoc`. The five GUID mappings from the earlier successful MainMapProbe must be tested against this different input set; the earlier 10-mounted-VFS / 23,241-indexed-file result does not automatically prove the same mount topology for these containers. First verify UTOC inventory, mounts, reader names and package-index results; only then resume package loading or PNG export.

No full-map image has been extracted or visually confirmed. The 99 HLOD BaseColor exports / 84 coordinate pairs in the earlier report remain candidates, not a complete or correctly aligned map atlas.


## Active Main World container inventory and exporter retarget — 2026-12-19 08:58 +0100

The user ran a read-only inventory of the exact map-related UTOC/UCAS pairs after the valid live-process trace. All eight pairs were present:

| Paks subdirectory | UTOC filename | UTOC bytes | UCAS bytes |
|---|---|---:|---:|
| `Normal-1.0.0.1-001` | `pakchunk8ab-mapswpsp_ow_main_two_and_three-iosclient.utoc` | 460,866 | 308,580,736 |
| `Normal-1.0.0.1-005` | `pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc` | 685,958 | 474,341,024 |
| `Normal-1.0.0.1-005` | `pakchunk13-mapswp-iosclient.utoc` | 250,249 | 183,999,120 |
| `Normal-1.0.0.1-006` | `pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.utoc` | 492,345 | 341,369,248 |
| `Normal-1.0.0.1-008` | `pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient.utoc` | 457,177 | 295,998,112 |
| `Normal-1.0.0.1-009` | `pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.utoc` | 467,423 | 317,691,536 |
| `Normal-1.0.0.1-010` | `pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.utoc` | 461,727 | 313,241,808 |
| `Normal-1.0.0.1-011` | `pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.utoc` | 450,812 | 293,118,144 |

The PlayCover global pair was also present: `global.utoc` 1,055 bytes and `global.ucas` 4,647,008 bytes. The table lists seven `mapswpsp_ow_main` splits plus one `mapswp` container (`pakchunk13`); together they form the eight explicit map UTOCs in the new provider configuration.

### Current source change

Updated `tools/map_asset_inventory/chest_probe/MainMapTextureExport.cs` in commit `92c69a0e3bdf3d030877f29896d27329d481b76c`. The helper no longer pins a single version directory. It now:
- creates `DefaultFileProvider` at the Paks root with `SearchOption.TopDirectoryOnly`;
- checks the eight exact UTOC files and each matching sibling UCAS before registration;
- registers PlayCover `global.utoc` and only the eight explicit map UTOCs (no recursive directory registration);
- validates the existing 342-entry local AES map and submits only the five GUIDs proven by the earlier successful MainMapProbe;
- prints each selected UTOC/UCAS size and each registered IoStore reader's name, path, read order and package-index count;
- retains `--package-diagnostic` to enumerate and attempt loading indexed `SP_OW_Main.umap` candidates and report HLOD BaseColor export names, without exporting PNGs.

Post-write GitHub fetch confirmed all eight explicit filenames, the global registration, the exact registration loop, sibling UCAS checks, reader reporting, and the diagnostic/no-PNG branch. At the time this note was first written, the new provider configuration had not yet been built or run. That status was superseded by the later successful user-run diagnostic and HLOD PNG export documented in the section “HLOD texture export is not the world map” below.

README instructions were replaced with the live-selected eight-container configuration in commit `8c48fcbe2d601e95ba762692a2390f01e503b603`. Current source is not equivalent to the previous one-directory helper; prior VFS/file counts are historical only and should not be imposed as expected results on this new provider.

## HLOD texture export is not the world map — 2026-12-19

The latest user-run `j.txt` diagnostic, generated with the explicit eight-UTOC provider, successfully loaded the persistent main-world package:
- package: `SilverPalace/Content/Maps/WP/SP_OW_Main/SP_OW_Main.umap`;
- source reader: `pakchunk13-mapswp-iosclient.utoc`;
- package export count: 54,797;
- matching `Mobile_Texture_BaseColor` HLOD export names: 84.

The corresponding PNG export produced individual surface/material textures. The user visually confirmed that these are not the in-game world map. This agrees with the earlier inventory: the `SP_OW_Main.umap` package contains 3D-world HLOD assets; the HLOD names and X/Y suffixes do not prove a top-down raster tile scheme, a map atlas, or the correct pixel alignment. **Do not stitch these PNGs by their X/Y suffixes or treat them as the final map background.**

Current provider diagnostic values from `j.txt`:
- 8 explicit map UTOCs registered;
- 5 proven AES GUID mappings loaded;
- 2 mounted VFS, 7 unloaded VFS;
- 4,575 indexed files;
- one `SP_OW_Main.umap` candidate in `pakchunk13-mapswp-iosclient.utoc`, offset 163,512,320, size 78,929,535, encrypted;
- package load succeeded and exposed 54,797 exports.

These results establish that the main-world package is readable and that the exporter selected HLOD texture assets. They do **not** establish that the UI world-map asset is absent: the helper registered only the eight Main World UTOCs plus PlayCover `global.utoc` and inspected the persistent world package, not the set of UI packages loaded when the map screen is opened.

The required screen-open audit has already been performed; do **not** ask the user to repeat it. Historical report: repository-root `j.txt` at commit `4a451c7eecf3e9c417e468788fa0d9da726fb6fa`, timestamp 2026-12-19 08:53:04 +0100, PID 76913, 30-second trace. The user confirmed the in-game world map was opened during that run.

The trace's `RdData[A]` events identify these candidate UI/data sources during that same window:
- `Normal-1.0.0.1-003/pakchunk1-loaduisprites-iosclient.ucas`: 78 reads, 08:53:21.518–08:53:36.134;
- `Normal-1.0.0.1-002/pakchunk1-loaduiicon-iosclient.ucas`: 13 reads, 08:53:21.513–08:53:22.024;
- PlayCover `pakchunk0-uijson-iosclient.pak`: 9 reads, 08:53:21.588–08:53:21.647;
- `BaseSpecial-1.0.0.10-001/pakchunk0-uijson-iosclient_1_p.pak`: 2 reads, 08:53:21.635–08:53:21.669;
- `BaseSpecial-1.0.0.20-001/pakchunk0-uijson-iosclient_8_p.pak`: 1 read, 08:53:21.646;
- PlayCover `pakchunk0-tabledata-iosclient.pak`: 6 reads, 08:53:24.186–08:53:24.369;
- PlayCover `pakchunk0-logicres-iosclient.ucas`: 7 reads, 08:53:24.876–08:53:25.088;
- PlayCover `pakchunk0-extern-iosclient.ucas`: 50 reads, 08:53:21.522–08:53:34.692.

The trace also captured 16 reads from four Main World map-split UCAS containers between 08:53:20.462 and 08:53:24.259. These observations provide a focused asset-source shortlist; they do not prove which individual file inside each container is the map background. Next step is a read-only inventory of these exact UIJSON, load-UI sprite/icon, TableData, logicres and extern containers, then inspect candidate widget definitions, textures and tables. Do not run another process audit unless a later, materially different screen interaction needs a separate trace.

No complete map image or correctly aligned map atlas has been extracted or visually confirmed.

## Map UI resource inventory helper — 2026-12-19

Added a separate read-only inventory project because the previous chest probe and MainMapTextureExport helper did not register the UIJSON/TableData PAKs observed in the completed map-screen filesystem trace.

Source: `tools/map_asset_inventory/chest_probe/MapUiResourceInventory.cs`, final source commit `67deb372f339053b2d931ae6d39718a3b43b4555`.
Project: `tools/map_asset_inventory/chest_probe/MapUiResourceInventory.csproj`, commit `0eb36beeb15d4bbde92c65daba80de13de0701bc`.

The helper registers 18 explicit sources:
- PlayCover `global.utoc`;
- all eight Main World map UTOCs already inventoried;
- `Normal-1.0.0.1-002/pakchunk1-loaduiicon` and `Normal-1.0.0.1-003/pakchunk1-loaduisprites` UTOCs;
- three UIJSON PAKs: PlayCover and BaseSpecial 1.0.0.10 / 1.0.0.20;
- PlayCover TableData and Project PAKs;
- PlayCover LogicRes and Extern UTOCs.

The helper validates the 342-entry local AES map, submits its mappings without printing key bytes, reports unresolved AES GUIDs, and prints reader registration/mount state. It lists all path entries (up to 3,000 each) from the UI icon and sprite indexes, all UIJSON and TableData PAK paths (up to 3,000 each), plus map-related path matches from the remaining IoStore sources. It searches readable JSON/text/CSV/XML/INI/Lua PAK entries for map/navigation/region terms, with a bounded 64 MiB total text-read budget. It also attempts to load map-named UE packages from UI, TableData, Project, LogicRes and Extern sources and records export names/types or full failure messages.

Output path: `~/SilverPalaceMapInventory/map_ui_inventory/MapUiResourceInventory.txt`.

Source and project have been fetched back from GitHub and inspected against the CUE4Parse API revision `a7e32148`. There is no local .NET SDK in the assistant's working environment, so **the helper has not been compiled or run on the user's Mac yet**. The first run must verify the selected archives mount and that the PAK indexes are readable. The process audit itself is already complete and must not be repeated.

This is inventory work only: no game process attachment, core read, memory modification, injection, or content-version-wide recursive scan. The source list has an explicit rejection guard for the excluded `1.0.0.33-001` token. No full map image has been found yet.

## Map UI inventory: first run diagnosis and Default-key correction — 2026-12-19

User supplied the first full `MapUiResourceInventory.txt` report (generated 2026-12-19 09:24:28 +01:00; repo-root file `MapUiResourceInventory.txt`, blob `fe99193a5ab4baa105ae97af37fc8fe2bd64f531`).

Observed:
- All 18 selected sources were registered.
- The eight nonzero-GUID Main World containers mounted successfully and produced 20,307 indexed files.
- Ten remaining readers (global metadata, UI icon/sprite, three UIJSON PAKs, TableData, Project, LogicRes, Extern) remained unloaded.
- Those encrypted UI/data readers reported all-zero `EncryptionKeyGuid`; the sole unresolved GUID was `00000000000000000000000000000000`.
- Text scanning was zero bytes and no UI UE package was loaded. Therefore this run does not show that UI resources or the map background are absent; their encrypted indexes were not mounted.

Root cause: the initial Map UI helper submitted the 342 GUID:key entries only. CUE4Parse `SubmitKeysAsync` selects readers by exact equality between the submitted GUID and `reader.EncryptionKeyGuid`; the 342-key file contains named/nonzero GUID entries, so none can match the zero GUID. The same behavior is visible in the pinned CUE4Parse revision `a7e32148`: `SubmitKeysAsync` filters unloaded readers by submitted GUID before attempting their mount.

The project already has a previously validated separate `DefaultKeyProbe.cs`. It reads 32 bytes from the installed PlayCover `SilverPalaceClient` at VA `0x10A8249F8`, validates them with `IoStoreReader.TestAesKey` against the exact PlayCover `pakchunk0-extern-iosclient.utoc` directory index, then invokes `provider.SubmitKey(new FGuid(0), key)`. An earlier successful run mounted 16 zero-GUID readers and included the exact Extern reader. This is the established Default-key route; do not brute-force the 342 named keys against zero-GUID archives.

Revised `MapUiResourceInventory.cs` now follows that exact validated sequence:
1. Read the 32-byte value from the installed Mach-O using the same VA-to-file-offset method as `DefaultKeyProbe.cs`.
2. Clear the temporary raw byte array immediately after converting it to the in-memory `FAesKey` representation; never print or write the key.
3. Find exactly one registered reader at the full path of the PlayCover Extern UTOC and verify encrypted + zero GUID + directory index.
4. Require `TestAesKey` to return true for that exact reader.
5. Call `provider.SubmitKey(new FGuid(0), key)` once, then inventory all mounted/unmounted reader states and the selected files.

Revised source commit: `39a7c2c9bba0d57734498ca48d9a3986e7346bc9`.
README update commit: `4f1a21fe7f3532a0c2b6554cfb0cfced1c6c1ef0`.
Project file remains `MapUiResourceInventory.csproj` at commit `0eb36beeb15d4bbde92c65daba80de13de0701bc`.

The revised helper has been fetched back from GitHub and statically checked against CUE4Parse `a7e32148` and the existing DefaultKeyProbe implementation. It has not yet been built or run by the user. The process audit remains complete; do not repeat it. The next output must be checked for Default-key validation PASS, mounted zero-GUID UI readers, and nonzero text scanning before deciding which UI asset packages to load further.

## 35. Map-screen UI indexes opened; concrete MapUI / POI / GlobalMap assets identified — 2026-12-19

The user's revised `MapUiResourceInventory` report is repository-root `j.txt`, generated `2026-12-19 09:29:43 +01:00`, file blob `19d4edd3ce9212eddd6126345880fd267265b7d0`.

### Verified mounts and search limits

- Embedded Default key at PlayCover `SilverPalaceClient` VA `0x10A8249F8` passed `TestAesKey` against the exact `pakchunk0-extern-iosclient.utoc` directory index.
- 9 zero-GUID readers mounted; none remained unloaded.
- 17 total VFS readers mounted, 1 metadata-only global reader remained unloaded; 200,959 indexed files.
- 61,926,055 text bytes read; 320 UE packages loaded; 0 package-load errors.

Caution: the broad generic text pattern includes `navigation`, which matched unrelated `SP.UINavigation` widget metadata from AbyssEntrance UI first and hit the global 120-snippet cap. The text reader also scans only the first 2,000 sorted text files per source with a 64 MiB total cap. Likewise, the package loop loads only the first 80 sorted paths matching broad terms such as `atlas`, `mapping`, `navigation` and `map`. Therefore the old helper's lack of a world-map JSON/package result is **not** evidence that the actual map widget or map resources are absent.

### Exact path candidates in mounted sources

The `loaduisprites` index lists 10 entries under:

`SilverPalace/Content/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/Mask/`

Names: `SP_WP_Mask_1000`–`SP_WP_Mask_1005`, and `SP_WP_Mask_1020`–`SP_WP_Mask_1023`. Each listed `.uasset` was 148,497 bytes. This is the first specific world MapUI / World Partition mask resource family found. It is an asset-path finding, not yet a visual identification or a complete atlas.

Other exact map-data candidates:
- `LogicRes/Configs/Data/DT_POITaskRegion.uasset` (156,106 bytes);
- `LogicRes/DevelopGame/WorldSubRegion/DA_WorldSubRegionSystemDataAsset.uasset`;
- `LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable.uasset` (89,242 bytes);
- `LogicRes/DevelopGame/DungeonSubLevel/<id>/DA_RegionData_<id>.uasset`;
- `LogicRes/DevelopGame/WPSewerSubLevel/<id>/DA_SewerRegionData_<id>.uasset`;
- `Extern/ArtRes/EnvRes/Blueprints/BP_LFRegion.uasset` (48,957 bytes);
- `Extern/ArtRes/EnvRes/MatLib/Landscape/Textures/GlobalMap/T_SatMap_D.uasset` (1,993 bytes plus `.ubulk`);
- `Extern/ArtRes/EnvRes/MatLib/Landscape/Textures/GlobalMap/T_NewLandscapeWeight_Mask.uasset` (2,969 bytes plus `.ubulk`).

`AffinityUI/Map/AffinityUI_Img_Map_1`, `_4`, `_5` and `Mask_group-2` also occur in the UI icon index. These belong to the separate Affinity UI tree; do not identify them as the open-world map without visual inspection.

### Targeted export helper

Added `tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs` (source commit `428576b58aed024909c40e225e5c50478228bf84`) and `MapWorldAssetsExport.csproj` (commit `3486a702ac86cda60d639778d8ab0a7d6c1ccd55`).

The helper reuses all 18 selected sources and the proven Default-key check on the exact Extern UTOC, then selects the exact paths above instead of taking the first 80 broad alphabetical matches. It attempts to load each target package, records all export class/name pairs, exports `UTexture2D` objects to PNG via CUE4Parse-Conversion, and writes JSON for DataTables and DataAssets/default objects. Output is `~/SilverPalaceMapInventory/map_image_probe/ui_map_resources/`, with a report and CSV manifest.

The final source was fetched back and statically checked against CUE4Parse revision `a7e32148`. The output directory is created before JSON writes; texture export is conditional without requiring an explicit result-type name. It has not yet been built or run on the user's Mac. A real map background/atlas is not confirmed until the PNGs are opened and their composition checked. No new process audit is needed; continue from these exact resource paths.

## 35. Map-screen UI indexes opened; MapUI / POI / GlobalMap assets identified — 2026-12-19

The revised MapUiResourceInventory report in repository-root `j.txt` was generated at `2026-12-19 09:29:43 +01:00`.

### Verified mounts and limitations of the first search

- Embedded Default key at PlayCover `SilverPalaceClient` VA `0x10A8249F8` passed `TestAesKey` against the exact `pakchunk0-extern-iosclient.utoc` directory index.
- 9 zero-GUID readers mounted; no zero-GUID reader remained unloaded.
- 17 total VFS readers mounted; 1 reader remained unloaded; 200,959 indexed files.
- 61,926,055 text bytes read; 320 UE packages loaded; 0 package-load errors.

Caution: the generic `navigation` text search matched unrelated `SP.UINavigation` widget metadata from AbyssEntrance UI first and hit a global 120-snippet cap. It also read only the first 2,000 sorted text files per source within a 64 MiB total text budget. Likewise, the package selection loaded only the first 80 sorted paths matching broad terms such as `atlas`, `mapping`, `navigation` and `map`. The lack of a world-map JSON/package result in that first inventory does **not** show that the actual map widget or map resources are absent.

### Exact path candidates

The `loaduisprites` index lists 10 entries under:

`SilverPalace/Content/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/Mask/`

Names: `SP_WP_Mask_1000`–`SP_WP_Mask_1005`, and `SP_WP_Mask_1020`–`SP_WP_Mask_1023`. Each listed `.uasset` was 148,497 bytes. This is the first specific MapUI / World Partition mask asset family found. It is a path-level identification, not yet proof that these textures alone form the complete map.

Other exact candidates from mounted indexes:
- `LogicRes/Configs/Data/DT_POITaskRegion.uasset` (156,106 bytes);
- `LogicRes/DevelopGame/WorldSubRegion/DA_WorldSubRegionSystemDataAsset.uasset`;
- `LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable.uasset` (89,242 bytes);
- `LogicRes/DevelopGame/DungeonSubLevel/<id>/DA_RegionData_<id>.uasset`;
- `LogicRes/DevelopGame/WPSewerSubLevel/<id>/DA_SewerRegionData_<id>.uasset`;
- `Extern/ArtRes/EnvRes/Blueprints/BP_LFRegion.uasset` (48,957 bytes);
- `Extern/ArtRes/EnvRes/MatLib/Landscape/Textures/GlobalMap/T_SatMap_D.uasset` (1,993 bytes plus `.ubulk`);
- `Extern/ArtRes/EnvRes/MatLib/Landscape/Textures/GlobalMap/T_NewLandscapeWeight_Mask.uasset` (2,969 bytes plus `.ubulk`).

`AffinityUI/Map/AffinityUI_Img_Map_1`, `_4`, `_5` and `Mask_group-2` also occur in the UI icon index. Those live in the separate Affinity UI tree; do not identify them as the open-world map without visual inspection.

### Targeted export helper

Added `tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs` (source commit `428576b58aed024909c40e225e5c50478228bf84`) and `MapWorldAssetsExport.csproj` (commit `3486a702ac86cda60d639778d8ab0a7d6c1ccd55`).

The helper reuses all 18 selected sources and the proven Default-key check on the exact Extern UTOC, then selects the exact paths above instead of taking the first 80 broad alphabetical matches. It attempts to load each target UE package, records export class/name pairs, exports `UTexture2D` objects to PNG through CUE4Parse-Conversion, and writes JSON for DataTables and relevant DataAssets/default objects. Output directory is `~/SilverPalaceMapInventory/map_image_probe/ui_map_resources/`, with a report and CSV manifest.

The final source was fetched back and statically checked against CUE4Parse revision `a7e32148`. The output directory is created before package JSON writes and texture export is conditional without naming the result type. It has not yet been built or run on the user's Mac. A real complete map background/atlas is not confirmed until the PNGs are opened and their composition checked. No new process audit is needed; continue from these exact resource paths.

## 36. CBT2_Map provenance versus current live-map usage — 2026-12-19

The extracted candidate PNGs live under `UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/Mask/`. The `CBT2_Map` folder name is meaningful evidence of beta-era provenance, but it does not alone prove the textures are unused in the current client: legacy-named assets can remain referenced by a current widget or be reused as masks.

External corroboration checked on 2026-12-19:
- Prydwen's Silver Palace interactive map labels its marker data as based on CBT2: https://www.prydwen.gg/silver-palace/map
- ProGuideGames labels its world-map dataset as CBT2 and explicitly describes a V1.0 live audit, including beta chest locations that shifted or were removed by the December 14, 2026 V1.0 launch. It gives the CBT2 atlas footprint as 2.4 × 1.6 km: https://proguidegames.com/en/map/

These external references establish that CBT2 map data and V1.0 live map data should not be assumed identical. They do **not** establish that the exact exported `SP_WP_Mask_*` images are obsolete, nor that the current live game stopped using them. The 2.4 × 1.6 km value is a community atlas description, not verified internal game metadata.

Interpretation of the local evidence:
- `SP_WP_Mask_1000`–`1005` and `1020`–`1023` are explicitly stored in the `CBT2_Map/Mask` subtree. The `Mask` subfolder and `SP_WP_Mask` naming suggest map masks / partition overlays, not necessarily a complete rendered world-map background. This remains a hypothesis until the actual pixels and references are inspected.
- The apparent smaller footprint of the extracted PNGs is consistent with several possibilities: one or more partial masks/regions, a map composed from multiple layers, a lower-resolution source later scaled by the UI, or genuinely older map coverage. It is not decisive by itself.
- Do not stitch these PNGs by filename/index or treat any one as the current map background yet.

Next validation, in order:
1. Search the complete currently mounted UIJSON/widget configuration and relevant resource metadata for exact references to `SP_WP_Mask_*`, `CBT2_Map`, and the corresponding asset package paths. A direct current widget reference would prove the asset is used by the current client, though it would not prove its map coverage matches V1.0.
2. Inspect every exported mask/GlobalMap PNG's real dimensions, alpha channel, nontransparent bounds, and visual content; keep `T_SatMap_D`, `T_NewLandscapeWeight_Mask`, and the `SP_WP_Mask_*` family distinct until their roles are established.
3. Compare geographic coverage and recognizable coastlines/landmarks against the actual V1.0 in-game map, not the displayed pixel size alone. If masks are partial, inspect IDs and region metadata to determine tiling/layer composition.
4. Only then decide whether to reuse the extracted art, combine layers, or reconstruct the map from current Main World geometry.

This is a research note only. No further process audit is required, and no "old map" conclusion has been proven.


## 37. Follow the installed client's actual large-map UI — 2026-12-19

The user's visual check is decisive for the current exported PNG set: every PNG was checked, the live map contains areas absent from all of them, and the in-game map continues beyond the apparent edge of those images. Therefore the currently exported PNGs are incomplete and must not be stitched or presented as a complete map.

Correction to the research direction: third-party map websites are not evidence for which map resources the installed client currently uses. Do not use website map datasets to identify the current in-game background. The determination must come from the installed Silver Palace client files and their internal references.

New direct findings from the installed-client inventory j.txt:

- The mounted PlayCover UIJSON container is pakchunk0-uijson-iosclient.pak, with 3,080 indexed files.
- The indexed UI JSON paths include a large-map family under SilverPalace/Content/UI/JSONContent/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/.
- Key candidates include UMG_BigMap.json (58,550 bytes), UMG_BigMap_Panel.json (59,848 bytes), UMG_BigMap_Panel_New.json (165,866 bytes), and UMG_BigMap_Mask.json (889 bytes).
- A distinct SubModule_MapUI directory includes UMG_MapView.json and UMG_MapSpline.json. The small-map configs also exist under MainModule_BigWorld/SM_BW_SmallMap and SM_BW_SmallMap_2K.

These are names and sizes from the installed client's container index. They make SubModule_BigMap_2K the strongest current large-map UI candidate, but path names alone do not prove which JSON is instantiated for the open-world map or what its background layers are.

Added focused extractor:

- tools/map_asset_inventory/chest_probe/MapUiConfigExport.cs
- tools/map_asset_inventory/chest_probe/MapUiConfigExport.csproj

The helper registers the same 18 selected installed-client containers, validates the embedded zero-GUID Default key against the exact PlayCover Extern UTOC, and reads actual JSON payload bytes using CUE4Parse SaveAsset(GameFile). It exports every JSON under SubModule_BigMap_2K, SubModule_MapUI, SM_BW_SmallMap, and SM_BW_SmallMap_2K. It then searches each JSON for indexed MapUI sprite names and GlobalMap texture names, including SP_WP_Mask_* and T_SatMap_D / T_NewLandscapeWeight_Mask, and writes a manifest/report.

Source API check: SaveAsset(GameFile) exists in the exact CUE4Parse revision a7e32148 used by this project. The new helper and csproj were fetched back from GitHub and statically checked for expected target paths, key-validation order, and balanced braces/parentheses. It has not been built or run on the user's Mac, so compilation and output remain unverified.

Next step: inspect MapUiConfigExport_Report.txt and the exported UMG_BigMap JSON files. Follow the actual widget/resource references to the exact base-map texture, material, render target, or partition/region composition. Only then identify and export the complete current map. Do not ask the user to recheck the existing PNG set or repeat the process audit.
 
## 38. BigMap UI asset family and container-version collision — 2026-12-19

The user's MapUiConfigExport report confirmed:
- 74 selected UI JSON records were exported and none failed.
- The previous literal asset-name scan reported zero matches.
- The candidate-asset scan at that time contained 79 entries, but it was scoped to CommonSubModule/MapUI and GlobalMap, and did not include the separate `UI/Common/Atlas/Icon/BigMap/` family. Therefore zero references did not prove that the BigMap JSON contains no image references; the relevant candidate names had not all been included in the search.
- `UMG_BigMap_Panel_New.json` appeared three times in the mounted inventory: once in PlayCover UIJSON (165,866 bytes), once in BaseSpecial 1.0.0.10 UIJSON (165,882 bytes), and once in BaseSpecial 1.0.0.20 UIJSON (165,882 bytes). The prior JSON exporter wrote all of these to the same output path; the files could overwrite one another. Treat the prior single output file as source-ambiguous.

Additional installed-client asset paths from the inventory:
- `UI/Common/Atlas/Icon/BigMap/` contains a large family of map UI images, including many `Img_BigMap_Bg_*`; some package sizes are substantially larger than ordinary small icons (for example `Img_BigMap_Bg_3` 100,881 bytes and `Img_BigMap_Bg_32` 172,801 bytes). These are promising candidates but are not yet proven to be the open-world map background.
- `UI/Common/Atlas/Sprites/CommonSubModule/MapUI/` contains assets outside the earlier `CBT2_Map/Mask` subset, including base `SP_WP_*` textures, `Map/SP_WP_Block_Boundary_Line`, `Map/SP_WP_Sub_Regions_Boundary_Line`, and `T_BaseMap_Transparent`.
- The map resource set is therefore broader than the ten mask PNGs previously emphasized. Do not conclude that the complete live map is missing from the client simply because the first mask images have partial coverage.

Tool corrections and scope:
- `MapUiConfigExport.cs` now includes `UI/Common/Atlas/Icon/BigMap/` names in the config reference scan and writes each JSON beneath a directory named for its source container. It records source-container name and SHA-256 to prevent source variants with identical virtual paths from overwriting one another.
- `MapWorldAssetsExport.cs` now exports textures from the full `UI/Common/Atlas/Icon/BigMap/` folder and the full `UI/Common/Atlas/Sprites/CommonSubModule/MapUI/` tree, in addition to prior region/POI/GlobalMap targets. Its default output directory is now `ui_map_resources_expanded`, preserving the older export folder.
- New helper source commits: MapUiConfigExport.cs `d3f7997b6a5511115bbf8414b8aac8b54013c3a8`; MapWorldAssetsExport.cs `b1ce5b75f660ecd8fa3c6e23b2e49a29ff36a545`.
- The exact CUE4Parse a7e32148 source confirms `SaveAsset(GameFile)`, `VfsEntry.Vfs`, and `IVfsReader.Name`. The two helpers were fetched back and statically checked for these API members and basic delimiter/path invariants; neither was built or executed on the user's Mac.

Next: compare the three source-specific `UMG_BigMap_Panel_New.json` copies and follow references to the `Img_BigMap_Bg_*`, `SP_WP_*`, boundary-line, and base-map assets. Inspect the newly exported PNGs from `ui_map_resources_expanded`. Only after identifying which source version and widget is actually active should a texture or assembled layer set be called the current complete map.


## 39. Expanded map texture export results — 2026-12-19

The user's latest repository-root `j.txt` was generated at `2026-12-19 09:56:22 +01:00` and fetched from GitHub blob `787ed31df7aaf622fa426b9eeefd8fc617fdcff4`.

### Export integrity

- 18 selected installed-client sources were registered; the exact embedded Default key passed validation against the installed Extern UTOC.
- 17 VFS readers mounted; 200,959 indexed files.
- The targeted selection found 121 UI icon packages, 74 UI sprite packages, 22 LogicRes packages, and 43 Extern packages.
- Main World split selectors reported 0 targets. This is a limitation of this export's current path-selection rules, not evidence that the mounted Main World containers contain no map data.
- 237 Texture2D objects were found; all 237 PNG exports succeeded, with 0 texture-export failures and 0 package-load errors.
- Two DataTables were serialized: `DT_POITaskRegion` (324 rows) and `DT_WorldSubRegionDataTable` (21 rows). `BP_LFRegion` also produced a default-object JSON dump.

### Strongest visual candidates in the exported set

- `UI/Common/Atlas/Sprites/CommonSubModule/MapUI/Map/SP_WP_Block_Boundary_Line`: 3840 × 1920.
- `UI/Common/Atlas/Sprites/CommonSubModule/MapUI/Map/SP_WP_Sub_Regions_Boundary_Line`: 3840 × 1920.

These are the largest world-map-specific UI textures found in this report and are important full-footprint overlay candidates. Their names indicate boundary-line content; do not assume either is the base terrain image until the pixels are inspected.

Other groups:
- `MapUI/CBT2_Map/SP_WP_1000...` and `SP_WP_Mask_*` textures are 768 × 768 each. The non-mask `SP_WP_*` family must be examined separately from the masks; do not infer its role from the CBT2 folder name alone.
- `UI/Common/Atlas/Icon/BigMap/Img_BigMap_Bg_32` is 700 × 972; `Img_BigMap_Bg_3` is only 158 × 158. The BigMap folder contains many UI assets of varying small dimensions, so names alone do not prove these are map-background tiles.
- `T_NewLandscapeWeight_Mask` is 1024 × 1024; `T_SatMap_D` is 128 × 128. Keep these as landscape/material inputs, not confirmed map art.
- `MapUI/HorseMap/*/T_HorseMap_*` images are separate horse-racing/area map resources, not the open-world map absent a direct widget reference.

### Next verification

1. Inspect the two 3840 × 1920 boundary-line PNGs visually and check alpha/nontransparent bounds.
2. Inspect representative non-mask `SP_WP_1000` images and compare them separately with the previously checked `SP_WP_Mask_*` PNGs.
3. Read the exported `DT_WorldSubRegionDataTable`, `DT_POITaskRegion`, and `BP_LFRegion` JSON for spatial extents, region IDs, transforms, or references to map layers.
4. Use the source-aware `MapUiConfigExport` output to identify which current `UMG_BigMap` variant actually references each candidate. The asset export alone does not prove which images the live widget renders.
5. Extend the Main World search independently; the current report selected no Main World package paths, so its result cannot resolve the missing background art.

No complete V1.0 world-map image has been identified yet. Do not stitch, reclassify, or present the exported candidates as a complete map before these checks.


## 39. Expanded installed-client texture export — 2026-12-19 09:56 +01:00

The user ran the expanded MapWorldAssetsExport successfully against the installed PlayCover client. The uploaded `j.txt` report was generated at 09:56:22 +01:00 and has blob SHA `787ed31df7aaf622fa426b9eeefd8fc617fdcff4`.

Verified exporter result:
- All 18 selected containers registered; 17 mounted; 200,959 indexed files.
- Embedded Default-key validation against the exact PlayCover Extern UTOC: PASS.
- 237 Texture2D objects found; 237 PNG exports succeeded; 0 failed.
- 2 DataTables dumped to JSON; 1 other object dumped to JSON; 0 package-load errors.

Newly verified texture dimensions:
- Base `SP_WP_1000`–`SP_WP_1005`, `1020`–`1025`, `1040`–`1045`, and `1060`–`1065`: 24 textures, each 768 × 768, stored under `MapUI/CBT2_Map/`.
- `SP_WP_Mask_*`: 29 textures, each 768 × 768, under `MapUI/CBT2_Map/Mask/`. The mask family additionally includes IDs `10230`, `10240`, `10430`, `10440`, and `10630` beyond the 24 base-tile IDs.
- `SP_WP_Block_Boundary_Line`: 3840 × 1920.
- `SP_WP_Sub_Regions_Boundary_Line`: 3840 × 1920.
- `Img_BigMap_Bg_32`: 700 × 972.
- `T_NewLandscapeWeight_Mask`: 1024 × 1024.
- `T_SatMap_D`: only 128 × 128.
- `T_BaseMap_Transparent`: 96 × 96.
- `T_HorseMap_06/07/08/10`: each 1536 × 820, clearly stored in separate HorseMap district folders; keep them distinct from the main open-world map until UI references prove otherwise.

Interpretation:
- The 24 square `SP_WP_*` textures, their 29 square masks, and two full 3840 × 1920 boundary-line textures form the strongest installed-client map-art candidate family found so far. The two boundary-line images are likely overlays, not the base terrain/background, based on their names; verify pixels before assigning roles.
- `Img_BigMap_Bg_32` is a candidate UI image but at 700 × 972 is not evidence of a complete map by itself. Most `Img_BigMap_Bg_*` items have UI-sized dimensions.
- `T_SatMap_D` (128 × 128) and `T_BaseMap_Transparent` (96 × 96) cannot reasonably be treated as the full raster map image based on dimensions alone. `T_NewLandscapeWeight_Mask` is a separate 1024 × 1024 landscape mask candidate, not established as UI map background.
- This successful expanded export proves these textures exist in mounted client containers and can be decoded. It does not prove which ones the live BigMap widget uses, how the tile IDs map spatially, or whether the base tile set covers the complete current world map.

Important report gap:
- The uploaded `j.txt` contains the `SILVER PALACE TARGETED MAP WORLD ASSET EXPORT` report, not the separate source-aware `MapUiConfigExport_Report.txt` produced by `MapUiConfigExport`. It therefore does not yet show references from the source-specific `UMG_BigMap_Panel_New.json` copies to these texture families.
- The MapWorldAssets report lists target counts of zero for UIJSON sources because this exporter is exporting texture/data packages; this is not evidence that no UI JSON exists.
- Do not stitch the 24 textures based on lexical ID order. Do not mark the map complete based only on the boundary-line overlays or image dimensions.

Next steps:
1. Obtain the separate `map_ui_configs_by_container/MapUiConfigExport_Report.txt` and inspect the three source-distinguished `UMG_BigMap_Panel_New.json` copies (PlayCover, BaseSpecial 1.0.0.10, BaseSpecial 1.0.0.20). Determine exact referenced sprite names and which JSON source is active for the installed version.
2. Inspect a compact visual contact sheet of the 24 `SP_WP_*` textures, 29 masks, and two boundary-line overlays, preserving filenames, alpha channels, and original dimensions. Compare landmarks with the user's live map observations.
3. Use internal widget references and region/POI data to derive the tile layout, coordinate system, and any omitted/streamed regions. Do not infer the spatial layout from the numeric suffixes alone.
4. Only after the above, identify the active full-map background source/layer set and determine whether any current-map areas are rendered from Main World geometry or other streamed data.

The Mac-side run is now confirmed successful by the pasted report; this supersedes the earlier "not yet built/run" status in section 38 for this expanded exporter version.


## 40. HorseMap versus SP_WP base texture candidates — 2026-12-19

The expanded installed-client export report `j.txt` (generated 2026-12-19 09:56:22 +01:00; blob `787ed31df7aaf622fa426b9eeefd8fc617fdcff4`) establishes the following:

### HorseMap group

Four directory-specific textures exist:
- `MapUI/HorseMap/ChurchNorthDistrict/T_HorseMap_07`
- `MapUI/HorseMap/CompanyArea/T_HorseMap_08`
- `MapUI/HorseMap/FinancialDistrict/T_HorseMap_06`
- `MapUI/HorseMap/TransportationZone/T_HorseMap_10`

Each primary texture is 1536 × 820. Each directory also contains `Normal` and `Disable` variants at 1080 × 768 and `Small` / `Tab` variants around 312 × 200. This variant pattern strongly suggests stateful UI map cards/region views rather than the one continuous open-world map. A separate `UMG_BigMap_HorseRace.json` widget exists in the BigMap UI family (15,791 bytes in the earlier UI JSON export); this is a plausible consumer of the HorseMap set. However, the current evidence does not yet prove the exact inbound references, so record this as a high-confidence hypothesis, not a confirmed use.

### Higher-priority open-world base candidates

The same expanded export contains 24 non-mask textures under `MapUI/CBT2_Map/`:
- `SP_WP_1000`–`SP_WP_1005`
- `SP_WP_1020`–`SP_WP_1025`
- `SP_WP_1040`–`SP_WP_1045`
- `SP_WP_1060`–`SP_WP_1065`

All 24 are 768 × 768. Their IDs form a repeated 4-row × 6-column-looking pattern, and the parallel `Mask/SP_WP_Mask_*` family uses corresponding IDs, with a few additional suffix variants. This is a stronger candidate for tiled base map imagery plus masks than the HorseMap set, but the numeric layout and current-client usage are not yet proven. The earlier inspection of the mask PNGs does not automatically settle the role of these non-mask base textures; keep the two families separate.

### Important negative result / limitation

The UI JSON text scan reported zero literal asset-name matches for all 74 selected JSON files. Therefore neither the `T_HorseMap_*` nor `SP_WP_*` textures have yet been tied to the live large-map widget by a direct literal path/name match. They may be selected indirectly through resource IDs, data tables, atlas metadata, or runtime code. Do not equate folder proximity with an inbound reference.

### Next exact investigation

1. Inspect the 24 non-mask `SP_WP_*` PNGs as a distinct set, ideally in a labeled contact sheet, and compare them against the corresponding masks; do not stitch based on ID order until spatial adjacency is established.
2. Inspect `UMG_BigMap_HorseRace.json` separately. If it contains region/card/texture keys, compare those with the four HorseMap district assets.
3. Search installed-client TableData and LogicRes assets for horse-race map IDs, `SP_WP` IDs, sprite/atlas identifiers, and region coordinate metadata. The current UI JSON literal-name scan did not resolve indirect references.
4. Identify the runtime large-map widget's actual background source before declaring either group to be the current open-world map.

No complete current open-world map is confirmed by this pass.


## 41. User-confirmed opened world regions — 2026-12-19

The user reports that the live world map has gradually unlockable regions and that the following are already open:
- Северный церковный квартал (Northern Church District)
- Феликс (Felix)
- Риверсайд (Riverside)

This is useful in-client evidence for resolving region IDs and separating current open-world map content from unrelated map UI assets.

### Direct name/path correlation

The installed-client texture inventory contains:

`MapUI/HorseMap/ChurchNorthDistrict/T_HorseMap_07`

The directory name is an exact semantic match for the user's opened Northern Church District region. This confirms that the HorseMap set is region-associated, but it does not establish that it is the live open-world map background. The same subtree contains `Normal`, `Disable`, `Small`, and `Tab` variants; the BigMap UI family also contains `UMG_BigMap_HorseRace.json`. Together, these are strong signs that the HorseMap assets may serve a horse-race/region-selection interface or regional previews, not necessarily the continuous world map.

The user-provided names Felix and Riverside are not yet mapped to the other three HorseMap folders. Do not equate CompanyArea, FinancialDistrict, or TransportationZone with those localized names without a data reference.

### Best next evidence

The existing export produced:
- `DT_WorldSubRegionDataTable`, row struct `SPBrushRegionSerializeData`, 21 rows;
- `DT_POITaskRegion`, row struct `SPPOITaskRegionConfig`, 324 rows;
- JSON files for both tables in `ui_map_resources_expanded`.

The highest-value next file is the exported JSON for `DT_WorldSubRegionDataTable`, because its 21 rows may connect internal region IDs, region labels, unlock states, brush/region extents, and/or texture/resource IDs. Inspect that before generating another broad asset dump. Then compare the 21 row entries against the user's three known-open region names and the candidate texture IDs.

### Status

- User-confirmed: these three localized regions are open in the current game.
- Confirmed path correlation: Northern Church District ↔ `HorseMap/ChurchNorthDistrict/T_HorseMap_07` by folder naming.
- Strong hypothesis: `HorseMap` is a region-specific/horse-race UI asset family.
- Unresolved: whether any `T_HorseMap` image feeds the regular live world map, and which internal IDs correspond to Felix and Riverside.
- No complete live world-map base image is confirmed.


## 42. User supplied DT_WorldSubRegionDataTable rows — 2026-12-19

The user supplied the JSON export for `/Game/LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable`, with 21 rows and row struct `SPBrushRegionSerializeData`.

### Schema and what it proves

Each row contains:
- `ID`;
- `OriginData` with X/Y/Z;
- `BoxList`, a list of axis-aligned Min/Max rectangles;
- `RoughBoxData`, an overall Min/Max bound;
- `AverageGroundSurface`;
- `Priority`.

Every displayed rectangle has Z=0 and the XY edges are quantized in increments of 8. This is serialized 2D spatial geometry, not image pixels and not a texture reference. The data can potentially reconstruct region/brush footprints as vector geometry, once the coordinate semantics of `OriginData` and `BoxList` are verified.

A cautious illustrative calculation: row `100001001001` has `OriginData=(1332,200,0)` and `RoughBoxData.Min=(-284,-168,0)`, `Max=(284,168,0)`. If `RoughBoxData` is local to `OriginData`, its translated bounding rectangle would be X=[1048,1616], Y=[32,368]. This is only a coordinate-space hypothesis, not a confirmed UE world-space extent. Do not mix it with the live player LWC coordinates until a transform/scale relationship is established.

### ID families observed

The 21 rows fall into three visible numeric families:
- 15 rows with IDs beginning `100001...`, priorities 101–115 and nonzero `AverageGroundSurface` values around 32k–36k;
- 2 rows beginning `101001...`, priorities 1–2 and zero `AverageGroundSurface`;
- 4 rows beginning `103001...`, priorities 1–4 and zero `AverageGroundSurface`.

The distinct prefixes/priorities/surface values suggest these are not all interchangeable regions in one flat set. Their exact roles remain unknown; do not assign the `101` or `103` family to particular floors, districts, or map modes without tracing the consumers.

### Consequence for map reconstruction

This table is potentially a source of vector region silhouettes and alignment landmarks. It does not contain:
- localized region names (Northern Church District, Felix, Riverside);
- image/texture asset paths;
- an explicit link to `T_HorseMap_*` or `SP_WP_*`;
- a declared pixel scale or transform into the map widget.

Therefore it cannot by itself identify the current map background. The names and unlock-state link likely live in a separate config/table/widget path. The most useful next data source is the exported `DT_POITaskRegion` JSON (324 rows, row struct `SPPOITaskRegionConfig`), followed by the active large-map widget's region/resource binding. Use those to match localized region names or region IDs against the 21 geometry rows.

### Confirmed / hypothesis / unresolved

- Confirmed: 21 rows of `SPBrushRegionSerializeData` with 2D rectangle geometry and rough bounds were supplied by the user.
- Strong hypothesis: rows encode region/brush footprints used by a world-region/map subsystem.
- Unresolved: exact coordinate space, transformation, region display names, unlock-state linkage, and relation to visual map textures.
- No current full-map background is confirmed by this table alone.


## 43. DT_POITaskRegion — 324 task-area geometries — 2026-12-19

The extracted JSON was added to the repository as:

`_Game_LogicRes_Configs_Data_DT_POITaskRegion_DT_POITaskRegion.json`

Source package: `/Game/LogicRes/Configs/Data/DT_POITaskRegion`  
Row struct: `SPPOITaskRegionConfig`  
Rows: 324  
JSON blob SHA: `6e25fe195be495c4023a250ee73055125b5271cb`

### Actual row schema and geometry

Each row contains:
- `InstanceID`;
- `TaskID`;
- `RegionHeight`;
- `MapID`;
- `RegionPoints`: ordered XYZ vertices;
- `InsideRegionPoints`: optional second point set.

This is world-coordinate geometry, not a list of POI marker positions and not map imagery. The 324 rows contain 2,180 outer vertices and 40 `InsideRegionPoints` vertices. Only 7 rows have a non-empty `InsideRegionPoints` array; 317 are empty.

The outer-point coordinate bounds across the full table are:
- X: 34,854.297 to 200,992.39
- Y: 12,222.085 to 131,661.84
- Z: 25,036.979 to 42,500.63

The recorded `RegionHeight` values range from 20 to 8,000. The field name and values suggest a vertical extent/height parameter for the task region, but its exact runtime interpretation and unit have not yet been verified.

Four rows contain exactly two `RegionPoints` vertices and have `RegionHeight=20`. These are line-like/degenerate relative to a polygon and must not be blindly closed and rendered as area polygons.

### MapID distribution

| MapID | Rows |
|---:|---:|
| 100 | 299 |
| 103 | 13 |
| 104 | 1 |
| 105 | 2 |
| 106 | 8 |
| 400 | 1 |

MapID 100 accounts for 299/324 rows (about 92.3%) and has outer-geometry bounds X=34,854.297–200,992.39, Y=12,222.085–131,661.84, Z=29,095.695–42,500.63. This makes MapID 100 the dominant map context in this table. It is not yet proven that every MapID 100 row should be displayed on the same player-facing large map, and the other MapIDs have not been mapped to localized map names.

### Identifier caveat

There are 309 distinct `TaskID` values for 324 rows. Fifteen TaskIDs occur more than once. Examples include:
- TaskID 9018: two rows with different RegionHeight values and different point counts;
- TaskID 11120702: two rows with different RegionHeight values;
- TaskID 11140450: two separate geometries;
- TaskID 11240403 and 11260401: each has a two-point, height-20 record as well as a separate multi-point record.

Therefore `TaskID` is not a unique geometry key. Preserve the full DataTable row key, `InstanceID`, `TaskID`, and `MapID` when exporting or rendering. Do not deduplicate polygons on TaskID alone.

Seven rows have non-empty `InsideRegionPoints`. These may encode an inner contour/inset or another special region boundary, but that meaning is not established by the table alone. Preserve these arrays separately rather than discarding or automatically treating them as polygon holes.

### Relationship to DT_WorldSubRegionDataTable and map reconstruction

This table is much more directly useful for map overlays than the 21-row `DT_WorldSubRegionDataTable`: it supplies explicit XYZ vertices in a much larger coordinate range and a MapID on every row. It can support a vector overlay of task/activity areas after the MapID and coordinate transform for the chosen map are validated.

Do not yet join it to the 21 `SPBrushRegionSerializeData` rows or assume both tables share a coordinate system. The previously supplied `DT_WorldSubRegionDataTable` example uses small OriginData/BoxList values (for example OriginData around 1,332/200 and offsets of a few hundred), while this table uses coordinates in the tens or hundreds of thousands. No transform, shared ID, or direct reference between these two tables has been demonstrated. The corresponding `DT_WorldSubRegionDataTable` JSON is not present in the current GitHub tree, so this pass did not run a numeric cross-table join.

The exported data contains no localized names for Northern Church District, Felix, or Riverside, no explicit link to `T_HorseMap_*` or `SP_WP_*`, and no pixel-space transform into the BigMap widget. It therefore does not identify the map background or establish which task polygons correspond to the three user-confirmed unlocked regions.

### Confirmed / hypothesis / unresolved

- Confirmed: 324 `SPPOITaskRegionConfig` rows with explicit MapID and XYZ point arrays.
- Confirmed: MapID 100 is dominant (299 rows); five other MapIDs also occur.
- Confirmed: these are task-region geometries and are suitable candidates for a separate vector-overlay layer once map context is resolved.
- Confirmed: TaskID is not unique; preserve row identity and all metadata.
- Hypothesis: the seven non-empty `InsideRegionPoints` arrays represent inner contours/insets in at least some cases.
- Unresolved: exact meaning/units of RegionHeight, localized region mapping, live BigMap use, and relationship to the 21 brush-region records and candidate map textures.
- No complete current open-world map background is confirmed by this table.

## 44. Follow-up task/config discovery pass — 2026-12-19

A review of the prior MapWorldAssetsExport.cs and its 09:56 export report found a concrete extraction gap.

### What the prior report already contained

The mounted LogicRes PlayCover source had 25,543 indexed files and the mounted TableData PlayCover PAK had 87,401 indexed files. The prior exporter's target-path regex did not search TableData at all and selected only the explicit DT_POITaskRegion table plus a small set of named region assets from LogicRes.

The prior report did identify these potentially useful data assets:
- /Game/LogicRes/DevelopGame/WorldSubRegion/DA_WorldSubRegionSystemDataAsset, exported class SPWorldSubRegionSystemDataAsset;
- /Game/LogicRes/DevelopGame/DungeonSubLevel/*/DA_RegionData_*, class SPSubLevelRegionDataAsset;
- /Game/LogicRes/DevelopGame/WPSewerSubLevel/*/DA_SewerRegionData_*, class SPWPSewerNetworkRegionDataAsset.

However, only the BP_LFRegion default object was written as OBJECT_JSON. The Data Asset exports were reported as object=UObject, so the old predicate export.GetType().Name.Contains("DataAsset") did not recognize their actual export classes. Thus the relevant Data Assets were loaded but their contents were omitted from JSON.

### Corrected exporter

Updated:
tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs

New source blob SHA:
8b925d9d68753961bad245a58e985cbb607cbc2e

Commit:
f2d14189eb6d296708ef5566b7ae46fbe0ea53af

The change:
1. detects Data Assets using the resolved Unreal export class name (className) as well as the runtime CUE4Parse wrapper type;
2. expands package-path discovery to semantic table/asset names containing Task, POI, Region, World, Map, Quest, Mission, Unlock, OpenWorld, Activity, Chapter, Area, City, Localization, or Language;
3. thereby searches the already-mounted TableData and LogicRes indexes for likely task/config/region/localization tables, in addition to the prior map UI assets.

The source was fetched back from GitHub after commit and the changed regex and Data Asset predicate were verified. It has not yet been compiled or run on the user's Mac; no new Data Asset JSON or task-name mapping is claimed at this stage.

### Next evidence required

Run the updated MapWorldAssetsExport.cs against the same installed-client sources. Review the resulting MapWorldAssetsExport_Report.txt for newly found TableData/LogicRes candidate packages, DATATABLE_JSON, OBJECT_JSON, and any package/serialization errors. The highest-priority object JSON is DA_WorldSubRegionSystemDataAsset; after that, inspect SPSubLevelRegionDataAsset and SPWPSewerNetworkRegionDataAsset only to determine whether their fields cross-reference the MapID/TaskID domains. Do not equate dungeon/sublevel or sewer MapIDs with open-world map regions without an explicit mapping.

No new localized region-name-to-TaskID association is confirmed by this source-only update.


## 45. World-subregion pointer, TaskGuideLine splines, and ResetPoint coordinates — 2026-12-19

### Correction / completion of §44

The corrected exporter was subsequently run successfully. The committed `j.txt` report (blob SHA `ec6c254276bdfc6b608c1d286ceefd26e6f57323`) is timestamped 2026-12-19 10:25:01 +01:00 and records:
- 18 registered source containers;
- 17 mounted VFS containers and 1 unloaded container;
- 200,959 indexed files;
- exact Extern UTOC default-key validation: PASS;
- LogicRes PlayCover target scan: 180 candidates.

Therefore §44's statement that the corrected exporter had not yet been run became stale after that report was generated. This section records the subsequent result; the earlier section is retained as a chronological note.

### Newly committed JSON files

The following files are now present in the repository root:

| File | Blob SHA | Bytes |
|---|---|---:|
| `_Game_LogicRes_DevelopGame_WorldSubRegion_DA_WorldSubRegionSystemDataAsset_DA_WorldSubRegionSystemDataAsset.json` | `deb61073ac3ee4df30e757d9a8b026e593717fc1` | 726 |
| `_Game_LogicRes_DevelopGame_TaskGuideLine_DA_TaskGuideLineConfig_DA_TaskGuideLineConfig.json` | `cc208b1fb02743466988e3fa75270e0a75b0af23` | 664 |
| `_Game_LogicRes_Configs_Data_DT_TaskGuideLine_DT_TaskGuideLine.json` | `bd580f8c593d882ca3504057f590364aef38bc98` | 738,532 |
| `_Game_LogicRes_Configs_Data_DT_ResetPoint_DT_ResetPoint.json` | `97fdb6694d5d3d28d1cfddb2bfd507ae14918030` | 141,168 |

### Data Asset references

`DA_WorldSubRegionSystemDataAsset` is a `SPWorldSubRegionSystemDataAsset`. Its `SubRegionData` property explicitly references:

`/Game/LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable.0`

It also contains `UpdateDistanceInterval=10.0` and `WorldOceanHorizonDataMap={"100":{"WorldOceanHorizon":32100.0}}`.

This is a direct runtime object reference to the 21-row `DT_WorldSubRegionDataTable` discussed earlier. It confirms that this table is assigned to the world-subregion system; it does not by itself establish the table's coordinate transform into the BigMap image.

`DA_TaskGuideLineConfig` is a `SPTaskGuidelineConfigDataAsset`. It references `DT_TaskGuideLine` through `TaskGuidelineDTClass` and references `/Game/ArtRes/TaskGuideLine/BP_TaskGuideLine.0` through `TaskGuideActorClass`. Thus the table is wired into the task-guideline system, rather than being an unrelated spline export.

### DT_TaskGuideLine — 8 spline records

Source package: `/Game/LogicRes/Configs/Data/DT_TaskGuideLine`  
Row struct: `TaskGuideLineData`  
Rows: 8

Every row contains `SplineID`, `CoreSplineData`, and `CompletedSplineData`. The eight SplineIDs are:
`1`, `2`, `110031200`, `1100206000`, `1101101100`, `1100203400`, `1100202800`, and `1100203100`.

Stored `CompletedSplineData.SplineLength` values:
- SplineID 1: -1 (not a completed/usable length value);
- SplineID 2: 1,984.1704;
- SplineID 110031200: 4,206.627;
- SplineID 1100206000: 10,577.941;
- SplineID 1101101100: 8,269.808;
- SplineIDs 1100203400 / 1100202800 / 1100203100: 10,578.203 / 10,578.001 / 10,578.072.

The three final records are near-duplicate variants: they share the same 17 local position points, XY transform, quaternion rotation, and scale, while their transform Z is 100 units lower than row 1100206000. Their stored lengths differ only slightly. Preserve them as separate SplineIDs; do not deduplicate them based only on their similar shape.

The local spline points must be transformed by `SplineTransform`. The transforms have unit scale; several have non-identity Z-axis quaternions. Applying the transform to the stored control points gives these approximate control-point bounds in world coordinates (not a bound of the continuously interpolated curve):

| SplineID | World X bounds | World Y bounds | World Z bounds |
|---:|---:|---:|---:|
| 2 | 134,169–135,418 | 33,401–34,502 | 32,199 |
| 110031200 | 131,534–133,741 | 31,357–32,396 | 32,452–33,067 |
| 1100206000 | 140,642–146,142 | 39,538–45,343 | 33,333–34,684 |
| 1101101100 | 50,034–53,919 | 75,029–78,239 | 33,999–34,796 |
| 1100203400 / 1100202800 / 1100203100 | 140,642–146,142 | 39,538–45,343 | 33,233–34,584 |

These transformed positions are in the same broad coordinate magnitude as `DT_POITaskRegion` MapID 100 and several `DT_ResetPoint` groups. This makes a shared world-coordinate frame plausible, but there is no explicit cross-table coordinate-system declaration or common map-image transform in these JSONs.

No SplineID equals any `DT_POITaskRegion.TaskID`. One spatial near-match was checked carefully: the control-point bounding box of SplineID 1100206000 and its three variants overlaps the bounding box of `InstanceID=90210203 / TaskID=9021 / MapID=100`. However, none of the spline control points is inside that polygon, and a 200-sample-per-segment Hermite approximation using the stored tangents also produced no point inside it. Treat this as a bounding-box proximity only, not a confirmed route-to-task-region association.

### DT_ResetPoint — 185 records

Source package: `/Game/LogicRes/Configs/Data/DT_ResetPoint`  
Row struct: `SPResetPointData`  
Rows: 185

Volume-type distribution:
- `ResetPoint`: 70;
- `DeathVolume`: 77;
- `PointData`: 38.

The table contains 30 distinct values across `MapIDList`. These identifiers are long values such as `206001001001`; they are not the small `MapID` values (100, 103, 104, etc.) used by `DT_POITaskRegion`. Do not equate the two identifier domains without another explicit mapping.

Some records occupy the same broad world-coordinate magnitude as MapID 100 task geometry. For example, the 22 records under `MapIDList=206001001001` have reset positions spanning approximately X=119,814–144,044, Y=37,526–65,450, Z=32,139–33,385. Additional high-coordinate clusters occur under `209001001001`, `219001001001`, `213001001001`, and `267001001001`. Other MapIDList groups use small or negative local-looking coordinates, so the table mixes multiple coordinate contexts.

These are respawn/reset points, death volumes, and generic point data, not confirmed player-facing POI markers. The table can provide spatial anchors and coordinate-domain evidence, but it should not be rendered wholesale as map markers.

### Repository status and next evidence

At the current `main` branch, the recursive Git tree contains 60 entries and only one branch (`main`). It contains the four JSON files listed above, but does not contain:
- `_Game_LogicRes_DevelopGame_WorldSubRegion_DT_WorldSubRegionDataTable_DT_WorldSubRegionDataTable.json`;
- `_Game_LogicRes_Configs_Data_DT_BattleArea_DT_BattleArea.json`.

The export report confirms that `DT_WorldSubRegionDataTable` (21 rows, `SPBrushRegionSerializeData`) and `DT_BattleArea` (1,021 rows, `SPGameBattleAreaConfig`) were discovered and their JSON output paths were generated locally. Their JSON contents are not present in the current GitHub tree. The 77 MB BattleArea file is not required for the next analysis pass; the smaller `DT_WorldSubRegionDataTable` JSON is the higher-priority missing repository artifact because the world-subregion Data Asset explicitly references it.

### Confirmed / hypothesis / unresolved

- Confirmed: the world-subregion Data Asset directly references `DT_WorldSubRegionDataTable`.
- Confirmed: the task-guideline Data Asset directly references `DT_TaskGuideLine` and `BP_TaskGuideLine_C`.
- Confirmed: the task-guideline table has 8 spline records, including three near-duplicate variants with distinct SplineIDs.
- Confirmed: SplineID does not directly join to `DT_POITaskRegion.TaskID`; the examined TaskID 9021 overlap is only bounding-box proximity.
- Confirmed: `DT_ResetPoint` has 185 records, 30 MapIDList values, and three different volume/point types.
- Hypothesis: the transformed spline coordinates and some reset-point clusters use the same broad world-coordinate frame as `DT_POITaskRegion` MapID 100.
- Unresolved: exact shared coordinate-system declaration, spline-to-task association, MapIDList-to-MapID mapping, world-subregion local-to-world transform, map-image pixel transform, localized region names, and the active BigMap background.
- No complete player-facing map background or Northern Church District / Felix / Riverside name-to-geometry mapping is established by these files.


## 46. DT_WorldSubRegionDataTable JSON received and inspected — 2026-12-19

The previously missing file is now present in the repository:

`_Game_LogicRes_DevelopGame_WorldSubRegion_DT_WorldSubRegionDataTable_DT_WorldSubRegionDataTable.json`

Blob SHA: `329ecb76ad3faa06eb5385a153e3563bd610eb0e`  
Size: 138,062 bytes  
Package: `/Game/LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable`  
Row struct: `SPBrushRegionSerializeData`  
Rows: 21

This fills the missing-table item listed in §45. The file is a structured data table, not a texture/image and contains no image bytes or texture-object reference.

### Actual contents

Each row contains:
- `ID` (also used as its DataTable row key in this dump);
- `OriginData` (XYZ);
- `BoxList`, a list of axis-aligned XY rectangles represented by `Min` and `Max` vectors;
- `RoughBoxData`, an overall min/max extent;
- `AverageGroundSurface`;
- `Priority`.

Across 21 rows there are 610 rectangles. Every rectangle has Z=0 at both endpoints. The row's BoxList coordinates are offsets around a small 2D coordinate domain; `OriginData` is a separate per-row origin field. The fields/class name strongly indicate a serialized brush/region footprint representation, likely used by the world-subregion system. It is suitable for reconstructing a coarse 2D region mask/footprint for analysis. Exact runtime interpretation of the origin/offset combination and the transform into world XY or map-image pixels remains unverified.

Rows form three visible ID-prefix groups:
- Prefix 100: 15 rows, 581 rectangles, Priority 101–115; most `AverageGroundSurface` values are between 32,248 and 36,127, while row 100001005002 has value 0.
- Prefix 101: 2 rows, 4 rectangles, Priority 1–2; `AverageGroundSurface=0`.
- Prefix 103: 4 rows, 25 rectangles, Priority 1–4; `AverageGroundSurface=0`.

For the 15 prefix-100 rows, OriginData X spans 92–1,816 and Y spans 200–1,668. BoxList offsets are generally a few hundred units around each row origin. This coordinate magnitude is dramatically smaller than the tens/hundreds-of-thousands XY values in `DT_POITaskRegion` MapID 100. Do not combine these directly or assume OriginData is a map-pixel position without discovering the relevant conversion.

### What these JSON files are — asset roles, not image files

The inspected files fall into distinct roles:

| Asset | What the extracted data represents | What it does not provide |
|---|---|---|
| `DA_WorldSubRegionSystemDataAsset` | Configuration object that points the subregion system at `DT_WorldSubRegionDataTable`; also stores update interval and ocean-horizon data | Map picture |
| `DT_WorldSubRegionDataTable` | 21 coarse region/brush footprints encoded as rectangles plus per-row origin/metadata | Textured map/background or confirmed pixel transform |
| `DT_POITaskRegion` | 324 task/activity region geometries with explicit XYZ vertices and small MapID values | Background image or POI marker catalogue |
| `DA_TaskGuideLineConfig` | Configuration object that points at the task-guide table and actor Blueprint | Route picture |
| `DT_TaskGuideLine` | 8 spline/path definitions, with local control points and transforms | Map background or labels |
| `DT_ResetPoint` | Reset/respawn points, death volumes, and generic spatial records | Confirmed player-facing map markers |
| `DT_BattleArea` | Export report identifies 1,021 rows of `SPGameBattleAreaConfig`; JSON content has not yet been inspected in this repository | No conclusion about its contents beyond the exported row struct/count |

These JSONs are the *data/logic/overlay side* of a map reconstruction. A player-facing map normally also needs a raster/vector visual asset (texture/material/widget brush), plus the UI logic that places it and projects game coordinates onto it. Those image resources are separate assets and are not contained inside these JSON dumps.

Previously discovered image candidates remain unconfirmed:
- `SP_WP_*` textures in `MapUI/CBT2_Map` (24 non-mask 768×768 textures and separate mask textures);
- the two `SP_WP_*Boundary_Line` textures (3840×1920), which look like boundary overlays rather than the base map;
- `T_HorseMap_*` images (1536×820) associated with the horse-race UI family, not yet proven to be the normal BigMap background;
- smaller UI map assets such as `Img_BigMap_Bg_32`.

No direct widget-brush reference from the active `UMG_BigMap` chain to one of these candidate textures has yet been confirmed. Therefore the correct statement is not “the game has no map picture”; it is “the map picture has not yet been identified and tied to the active BigMap widget.” The JSON files inspected so far describe configuration, region geometry, route geometry, and spatial gameplay points, rather than the rendered background image.

### Confirmed / hypothesis / unresolved

- Confirmed: the newly committed 21-row table is the exact DataTable referenced by `DA_WorldSubRegionSystemDataAsset`.
- Confirmed: it stores 610 XY rectangles, all with Z=0, plus per-row origin, rough bounds, priority, and average-ground-surface metadata.
- Strongly suggested by schema/class/field names: the rectangles encode coarse brush/subregion footprints for the world-subregion system.
- Unresolved: whether `OriginData` is local-world, map-space, or another subsystem coordinate; the exact box-to-world transform; ID-prefix meanings; names of the 21 regions; and the active BigMap's base image/texture reference.
- The newly supplied file is useful for region geometry, but it is not itself the map picture.
