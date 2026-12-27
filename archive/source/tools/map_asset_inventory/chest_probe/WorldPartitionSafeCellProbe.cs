using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets.Exports.Actor;
using CUE4Parse.UE4.Assets.Exports.Component;
using CUE4Parse.UE4.Assets.Exports.WorldPartition;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Math;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Objects.Engine;
using CUE4Parse.UE4.Objects.UObject;
using CUE4Parse.UE4.Versions;

const string excludedVersionToken = "1.0.0.33-001";
const string targetParentPackageSuffix = "Maps/WP/SP_OW_Main/SP_OW_Main.umap";
const double targetX = 63577.0;
const double targetY = 98120.0;
const double targetZ = 36434.0;
const double actorReportRadius = 6000.0;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var playCoverPakRoot = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app", "cookeddata", "silverpalace", "content", "paks");
var aesFile = args.Length > 0
    ? Path.GetFullPath(args[0])
    : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var output = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "neznay", "archive", "reports", "probes",
        "WorldPartitionSafeProbe_" + DateTime.Now.ToString("yyyyMMdd_HHmmss", CultureInfo.InvariantCulture) + ".txt");

if (!File.Exists(aesFile))
    throw new FileNotFoundException("Canonical AES mapping file not found.", aesFile);
if (File.Exists(output))
    throw new IOException("Refusing to overwrite an existing report: " + output);

var report = new List<string>();
void Add(string value = "") => report.Add(value);

string Vec(FVector value) =>
    string.Format(CultureInfo.InvariantCulture, "({0:F2}, {1:F2}, {2:F2})", value.X, value.Y, value.Z);

string BoxText(FBox box) =>
    "Min=" + Vec(box.Min) + " Max=" + Vec(box.Max) + " IsValid=" + box.IsValid;

string NormalizePath(string path) => Path.GetFullPath(path);

bool IsSamePath(string left, string right)
{
    try
    {
        return NormalizePath(left).Equals(NormalizePath(right), StringComparison.OrdinalIgnoreCase);
    }
    catch
    {
        return false;
    }
}

bool IsCandidateName(string value)
{
    var normalized = value.Replace('_', ' ').Replace('-', ' ').Replace('/', ' ');
    normalized = Regex.Replace(normalized, "([a-z0-9])([A-Z])", "$1 $2");
    return Regex.IsMatch(normalized,
        "(?i)(?:^|[^a-z0-9])(?:safe|vault|lock|lockpick|lockpicking|keypad|combination|puzzle|interact|container|treasure|chest|door|security|resetbox)(?:$|[^a-z0-9])");
}

var keys = new List<(string Guid, string Hex)>();
var seenGuids = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
var zeroGuid = "00000000000000000000000000000000";
var malformedLines = new List<int>();

foreach (var entry in File.ReadLines(aesFile).Select((text, index) => (Text: text.Trim(), Line: index + 1)))
{
    if (entry.Text.Length == 0 || entry.Text.StartsWith("#", StringComparison.Ordinal))
        continue;

    var match = Regex.Match(entry.Text, "^([0-9A-Fa-f]{32})\\s*=\\s*([0-9A-Fa-f]{64})$");
    if (!match.Success)
    {
        malformedLines.Add(entry.Line);
        continue;
    }

    var guid = match.Groups[1].Value.ToUpperInvariant();
    var hex = match.Groups[2].Value.ToUpperInvariant();
    if (!seenGuids.Add(guid))
        throw new InvalidDataException("Duplicate AES GUID at line " + entry.Line + ": " + guid);

    keys.Add((guid, hex));
}

var defaultEntries = keys.Where(item => item.Guid == zeroGuid).ToArray();
var nonzeroEntries = keys.Where(item => item.Guid != zeroGuid).ToArray();

Add("SILVER PALACE WORLD PARTITION SAFE CELL / ACTOR PROBE");
Add("=====================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz", CultureInfo.InvariantCulture));
Add("Target world position: " + Vec(new FVector(targetX, targetY, targetZ)));
Add("Target parent package suffix: " + targetParentPackageSuffix);
Add("AES file: " + aesFile);
Add("AES records parsed: " + keys.Count);
Add("Nonzero GUID records: " + nonzeroEntries.Length);
Add("Zero-GUID Default records: " + defaultEntries.Length);
Add("Duplicate GUIDs: 0");
Add("Malformed non-comment lines: " + malformedLines.Count);
Add("AES values are never printed.");
Add("Excluded container version path token: " + excludedVersionToken);
Add("");

var succeeded = false;

try
{
    if (malformedLines.Count != 0)
        throw new InvalidDataException("Malformed AES mapping lines: " + string.Join(",", malformedLines.Take(20)));
    if (defaultEntries.Length != 1)
        throw new InvalidDataException("Expected exactly one zero-GUID Default record; found " + defaultEntries.Length + ".");
    if (nonzeroEntries.Length == 0)
        throw new InvalidDataException("No nonzero GUID mappings were parsed.");

    if (!Directory.Exists(pakRoot))
        throw new DirectoryNotFoundException("PersistentDownloadDir Paks root not found: " + pakRoot);
    if (!Directory.Exists(playCoverPakRoot))
        throw new DirectoryNotFoundException("PlayCover Paks root not found: " + playCoverPakRoot);

    var globalUtoc = Path.Combine(playCoverPakRoot, "global.utoc");
    var externUtoc = Path.Combine(playCoverPakRoot, "pakchunk0-extern-iosclient.utoc");
    var logicResUtoc = Path.Combine(playCoverPakRoot, "pakchunk0-logicres-iosclient.utoc");
    var tableDataPak = Path.Combine(playCoverPakRoot, "pakchunk0-tabledata-iosclient.pak");
    var projectPak = Path.Combine(playCoverPakRoot, "pakchunk0-project-iosclient.pak");

    var mainWorldUtocs = new[]
    {
        Path.Combine(pakRoot, "Normal-1.0.0.1-001", "pakchunk8ab-mapswpsp_ow_main_two_and_three-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-005", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-005", "pakchunk13-mapswp-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-006", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-008", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-009", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-010", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.utoc"),
        Path.Combine(pakRoot, "Normal-1.0.0.1-011", "pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.utoc")
    };

    var supportingContainers = new[] { logicResUtoc, tableDataPak, projectPak };

    foreach (var path in new[] { globalUtoc, externUtoc }.Concat(supportingContainers).Concat(mainWorldUtocs))
    {
        if (!File.Exists(path))
            throw new FileNotFoundException("Required known map container not found.", path);
        if (path.Split(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
            .Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
            throw new InvalidOperationException("Refusing to inspect excluded 1.0.0.33-001 content: " + path);
    }

    Add("KNOWN INPUT CONTAINERS");
    Add("PlayCover global: " + globalUtoc);
    Add("Default-key validation container: " + externUtoc);
    foreach (var path in supportingContainers)
        Add("Supporting PlayCover container: " + path);
    foreach (var path in mainWorldUtocs)
        Add("Main World container: " + path);
    Add("");

    var provider = new DefaultFileProvider(
        pakRoot,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);

    provider.Initialize();
    provider.ReadScriptData = true;
    provider.RegisterVfs(globalUtoc);
    provider.RegisterVfs(externUtoc);
    foreach (var path in supportingContainers)
        provider.RegisterVfs(path);
    foreach (var path in mainWorldUtocs)
        provider.RegisterVfs(path);

    var initialMounts = provider.Mount();
    var mountedByNonzeroKeys = 0;
    var keyErrors = new List<string>();

    foreach (var item in nonzeroEntries)
    {
        try
        {
            mountedByNonzeroKeys += provider.SubmitKey(new FGuid(item.Guid), new FAesKey(item.Hex));
        }
        catch (Exception exception)
        {
            keyErrors.Add(item.Guid + " | " + exception.GetType().Name + ": " + exception.Message);
        }
    }

    provider.Mount();

    var defaultReaders = provider.MountedVfs
        .Concat(provider.UnloadedVfs)
        .OfType<IoStoreReader>()
        .Where(reader => IsSamePath(reader.Path, externUtoc))
        .ToArray();

    Add("AES / PROVIDER VALIDATION");
    Add("Initial mounts: " + initialMounts);
    Add("Nonzero-GUID mappings submitted: " + nonzeroEntries.Length);
    Add("VFS mounted by nonzero keys: " + mountedByNonzeroKeys);
    Add("Exact Extern UTOC reader matches: " + defaultReaders.Length);

    if (defaultReaders.Length != 1)
        throw new InvalidOperationException("Expected one exact-path Extern IoStore reader; found " + defaultReaders.Length + ".");

    var defaultReader = defaultReaders[0];
    Add("Extern EncryptionKeyGuid: " + defaultReader.EncryptionKeyGuid);
    Add("Extern encrypted: " + defaultReader.IsEncrypted);
    Add("Extern directory index available: " + defaultReader.HasDirectoryIndex);

    if (!defaultReader.IsEncrypted || defaultReader.EncryptionKeyGuid != new FGuid(0) || !defaultReader.HasDirectoryIndex)
        throw new InvalidOperationException("The exact Extern UTOC is not an encrypted zero-GUID reader with a directory index.");

    var defaultKey = new FAesKey(defaultEntries[0].Hex);
    var defaultKeyPass = defaultReader.TestAesKey(defaultKey);
    Add("Canonical zero-GUID Default key TestAesKey: " + (defaultKeyPass ? "PASS" : "FAIL"));
    if (!defaultKeyPass)
        throw new InvalidOperationException("The canonical zero-GUID key did not validate against the exact Extern UTOC.");

    var mountedByDefaultKey = provider.SubmitKey(new FGuid(0), defaultKey);
    provider.Mount();

    Add("VFS mounted by Default key submission: " + mountedByDefaultKey);
    Add("Mounted VFS after keys: " + provider.MountedVfs.Count);
    Add("Unloaded VFS after keys: " + provider.UnloadedVfs.Count);
    Add("Virtual files indexed: " + provider.Files.Count);
    Add("Key submission errors: " + keyErrors.Count);
    foreach (var error in keyErrors.Take(20))
        Add("KEY_SUBMISSION_ERROR " + error);
    Add("");

    var mapCandidates = provider.Files.Values
        .Where(file => file.Extension.Equals("umap", StringComparison.OrdinalIgnoreCase))
        .Where(file => file.Path.Replace('\\', '/').Contains("Maps/WP/SP_OW_Main/", StringComparison.OrdinalIgnoreCase))
        .Where(file => !file.Path.Replace('\\', '/').Contains("/_Generated_/", StringComparison.OrdinalIgnoreCase))
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    Add("PARENT WORLD PACKAGE SEARCH");
    Add("SP_OW_Main non-generated UMAP candidates: " + mapCandidates.Length);
    foreach (var file in mapCandidates.Take(40))
        Add("PARENT_CANDIDATE " + file.Path + " | " + file.Extension + " | " + file.Size);
    if (mapCandidates.Length > 40)
        Add("PARENT_CANDIDATES_TRUNCATED at 40");

    var preferredParents = mapCandidates
        .Where(file => file.Path.Replace('\\', '/').EndsWith(targetParentPackageSuffix, StringComparison.OrdinalIgnoreCase))
        .ToArray();

    GameFile parentFile;
    if (preferredParents.Length == 1)
    {
        parentFile = preferredParents[0];
    }
    else if (preferredParents.Length == 0 && mapCandidates.Length == 1)
    {
        parentFile = mapCandidates[0];
    }
    else
    {
        throw new InvalidOperationException(
            "Could not uniquely select the parent SP_OW_Main UMAP. Exact suffix matches=" +
            preferredParents.Length + ", all candidates=" + mapCandidates.Length + ".");
    }

    Add("Selected parent world package: " + parentFile.Path);
    var parentPackage = provider.LoadPackage(parentFile);
    var parentExports = parentPackage.GetExports().ToArray();
    Add("Parent package exports materialized: " + parentExports.Length);

    var parentWorld = parentExports.OfType<UWorld>().FirstOrDefault();
    if (parentWorld is null)
        throw new InvalidOperationException("The selected parent map package contains no typed UWorld export.");

    if (!parentWorld.PersistentLevel.TryLoad<ULevel>(out var persistentLevel))
        throw new InvalidOperationException("Could not load the parent UWorld persistent level.");
    if (!persistentLevel.WorldSettings.TryLoad<AWorldSettings>(out var worldSettings))
        throw new InvalidOperationException("Could not load AWorldSettings from the parent persistent level.");
    if (worldSettings.WorldPartition is null ||
        !worldSettings.WorldPartition.TryLoad<UWorldPartition>(out var worldPartition))
        throw new InvalidOperationException("AWorldSettings has no loadable WorldPartition object.");
    if (worldPartition.RuntimeHash is null ||
        !worldPartition.RuntimeHash.TryLoad<UWorldPartitionRuntimeHash>(out var runtimeHash))
        throw new InvalidOperationException("WorldPartition has no loadable RuntimeHash.");

    Add("");
    Add("WORLD PARTITION ROOT");
    Add("Parent UWorld: " + parentWorld.Name);
    Add("WorldSettings: " + worldSettings.Name);
    Add("WorldPartition: " + worldPartition.Name);
    Add("RuntimeHash: " + runtimeHash.Name + " | " + runtimeHash.GetType().Name);

    var target = new FVector(targetX, targetY, targetZ);
    var cells = new List<CellCandidate>();
    var seenCellReferences = new HashSet<FPackageIndex>();
    var unresolvedCellReferences = 0;

    void AddCellReference(FPackageIndex index, string gridName, int gridIndex, int levelIndex, int layerIndex)
    {
        if (index is null || index.IsNull || !seenCellReferences.Add(index))
            return;

        if (!index.TryLoad<UWorldPartitionRuntimeCell>(out var cell))
        {
            unresolvedCellReferences++;
            return;
        }

        UWorldPartitionRuntimeCellData? data = null;
        if (cell.RuntimeCellData is not null &&
            cell.RuntimeCellData.TryLoad<UWorldPartitionRuntimeCellData>(out var loadedCellData))
            data = loadedCellData;

        var validBounds = new List<FBox>();
        if (data is not null)
        {
            if (data.CellBounds.HasValue && data.CellBounds.Value.IsValid != 0)
                validBounds.Add(data.CellBounds.Value);
            if (data.ContentBounds.IsValid != 0)
                validBounds.Add(data.ContentBounds);
            if (data is UWorldPartitionRuntimeCellDataSpatialHash spatialData &&
                spatialData.Extent > 0 &&
                float.IsFinite(spatialData.Extent))
            {
                var extent = new FVector(spatialData.Extent);
                validBounds.Add(new FBox(spatialData.Position - extent, spatialData.Position + extent));
            }
        }

        var distanceSquared = validBounds.Count == 0
            ? double.PositiveInfinity
            : validBounds.Min(box => (double)box.ComputeSquaredDistanceToPoint(target));
        FBox? displayBounds = validBounds.Count == 0 ? null : validBounds[0];

        string? worldAssetPath = null;
        string? streamingClass = null;
        string? streamingName = null;
        string? levelPackageName = null;

        if (cell is UWorldPartitionRuntimeLevelStreamingCell streamingCell &&
            streamingCell.LevelStreaming is not null &&
            streamingCell.LevelStreaming.TryLoad<ULevelStreaming>(out var streamingLevel))
        {
            streamingClass = streamingLevel.GetType().Name;
            streamingName = streamingLevel.Name;
            worldAssetPath = streamingLevel.WorldAsset?.ToString();
            levelPackageName = streamingLevel.PackageName?.Text;
        }

        cells.Add(new CellCandidate
        {
            Reference = index,
            Cell = cell,
            Data = data,
            GridName = gridName,
            GridIndex = gridIndex,
            LevelIndex = levelIndex,
            LayerIndex = layerIndex,
            DistanceSquared = distanceSquared,
            Bounds = displayBounds,
            WorldAssetPath = worldAssetPath,
            StreamingClass = streamingClass,
            StreamingName = streamingName,
            LevelPackageName = levelPackageName
        });
    }

    switch (runtimeHash)
    {
        case UWorldPartitionRuntimeSpatialHash spatialHash:
        {
            for (var gridIndex = 0; gridIndex < spatialHash.StreamingGrids.Length; gridIndex++)
            {
                var grid = spatialHash.StreamingGrids[gridIndex];
                var gridName = grid.GridName.Text;
                for (var levelIndex = 0; levelIndex < grid.GridLevels.Length; levelIndex++)
                {
                    var level = grid.GridLevels[levelIndex];
                    for (var layerIndex = 0; layerIndex < level.LayerCells.Length; layerIndex++)
                    {
                        foreach (var cellIndex in level.LayerCells[layerIndex].GridCells)
                            AddCellReference(cellIndex, gridName, gridIndex, levelIndex, layerIndex);
                    }
                }
            }
            break;
        }
        case UWorldPartitionRuntimeHashSet hashSet:
        {
            for (var streamIndex = 0; streamIndex < hashSet.RuntimeStreamingData.Length; streamIndex++)
            {
                var stream = hashSet.RuntimeStreamingData[streamIndex];
                var streamName = stream.Name.Text;
                foreach (var cellIndex in stream.SpatiallyLoadedCells)
                    AddCellReference(cellIndex, streamName, streamIndex, 0, 0);
                foreach (var cellIndex in stream.NonSpatiallyLoadedCells)
                    AddCellReference(cellIndex, streamName + ":NonSpatial", streamIndex, 0, 1);
            }
            break;
        }
        default:
            throw new InvalidOperationException("Unsupported RuntimeHash type: " + runtimeHash.GetType().FullName);
    }

    Add("");
    Add("WORLD PARTITION CELL INDEX");
    Add("Unique cell references: " + seenCellReferences.Count);
    Add("Loadable runtime cells: " + cells.Count);
    Add("Unresolved cell references: " + unresolvedCellReferences);
    Add("Cells with usable bounds: " + cells.Count(cell => !double.IsPositiveInfinity(cell.DistanceSquared)));
    var containingCells = cells.Where(cell => cell.DistanceSquared <= 0.01).ToArray();
    Add("Cells whose recorded 3D bounds contain the target: " + containingCells.Length);

    var selectedCells = new List<CellCandidate>();
    selectedCells.AddRange(containingCells);
    foreach (var candidate in cells
        .Where(cell => !double.IsPositiveInfinity(cell.DistanceSquared) && !selectedCells.Contains(cell))
        .OrderBy(cell => cell.DistanceSquared)
        .Take(12))
    {
        selectedCells.Add(candidate);
    }

    Add("Selected cells (all containing + up to 12 nearest): " + selectedCells.Count);
    foreach (var cell in selectedCells.OrderBy(item => item.DistanceSquared))
    {
        var distance = double.IsPositiveInfinity(cell.DistanceSquared)
            ? "unknown"
            : Math.Sqrt(cell.DistanceSquared).ToString("F2", CultureInfo.InvariantCulture);
        Add("CELL " + cell.Cell.Name +
            " | Grid=" + cell.GridName +
            " | GridIndex=" + cell.GridIndex +
            " | Level=" + cell.LevelIndex +
            " | Layer=" + cell.LayerIndex +
            " | Class=" + cell.Cell.GetType().Name +
            " | Data=" + (cell.Data?.Name ?? "(none)") +
            " | DataDebugName=" + (cell.Data?.DebugName ?? "(none)") +
            " | DataGrid=" + (cell.Data?.GridName.Text ?? "(none)") +
            " | Priority=" + (cell.Data?.Priority.ToString(CultureInfo.InvariantCulture) ?? "(none)") +
            " | HierarchicalLevel=" + (cell.Data?.HierarchicalLevel.ToString(CultureInfo.InvariantCulture) ?? "(none)") +
            " | DistanceToBounds=" + distance);
        if (cell.Bounds.HasValue)
            Add("  Bounds " + BoxText(cell.Bounds.Value));
        Add("  WorldAsset=" + (cell.WorldAssetPath ?? "(unavailable)"));
        Add("  StreamingLevel=" + (cell.StreamingName ?? "(unavailable)") +
            " | StreamingClass=" + (cell.StreamingClass ?? "(unavailable)") +
            " | PackageName=" + (cell.LevelPackageName ?? "(unavailable)"));
    }

    Add("");
    Add("ACTORS IN SELECTED WORLD PARTITION CELL PACKAGES");
    var loadedCellPackages = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    var actorHits = new List<ActorHit>();
    var cellActorErrors = new List<string>();
    var actorsScanned = 0;
    var cellWorldsLoaded = 0;

    foreach (var cell in selectedCells)
    {
        if (string.IsNullOrWhiteSpace(cell.WorldAssetPath))
        {
            cellActorErrors.Add(cell.Cell.Name + " | no LevelStreaming.WorldAsset path");
            continue;
        }

        if (cell.Cell is not UWorldPartitionRuntimeLevelStreamingCell streamingCell ||
            streamingCell.LevelStreaming is null ||
            !streamingCell.LevelStreaming.TryLoad<ULevelStreaming>(out var streamingLevel) ||
            streamingLevel.WorldAsset is null)
        {
            cellActorErrors.Add(cell.Cell.Name + " | no loadable ULevelStreaming.WorldAsset");
            continue;
        }

        if (!loadedCellPackages.Add(streamingLevel.WorldAsset.ToString()))
            continue;

        if (!streamingLevel.WorldAsset.TryLoad<UWorld>(out var cellWorld))
        {
            cellActorErrors.Add(cell.Cell.Name + " | WorldAsset failed to load: " + streamingLevel.WorldAsset);
            continue;
        }

        cellWorldsLoaded++;
        if (!cellWorld.PersistentLevel.TryLoad<ULevel>(out var cellLevel))
        {
            cellActorErrors.Add(cell.Cell.Name + " | cell UWorld persistent level failed to load");
            continue;
        }

        var cellActorCount = 0;
        var genericObjectCount = 0;
        var unresolvedIndexCount = 0;
        var actorIndexCount = cellLevel.Actors?.Length ?? 0;
        var detailedCell = cell.DistanceSquared <= 0.01 &&
            cell.Bounds.HasValue &&
            Math.Max(
                Math.Max(cell.Bounds.Value.Max.X - cell.Bounds.Value.Min.X, cell.Bounds.Value.Max.Y - cell.Bounds.Value.Min.Y),
                cell.Bounds.Value.Max.Z - cell.Bounds.Value.Min.Z) <= 15000.0;

        foreach (var actorIndex in cellLevel.Actors ?? [])
        {
            if (actorIndex is null || actorIndex.IsNull)
                continue;

            CUE4Parse.UE4.Assets.Exports.UObject? loadedObject = null;
            var loadError = "";
            try
            {
                loadedObject = actorIndex.Load();
            }
            catch (Exception exception)
            {
                loadError = exception.GetType().Name + ": " + exception.Message.Replace("\r", " ").Replace("\n", " ");
            }

            var actor = loadedObject as AActor;
            if (actor is not null)
            {
                actorsScanned++;
                cellActorCount++;
            }
            else if (loadedObject is not null)
            {
                genericObjectCount++;
            }
            else
            {
                unresolvedIndexCount++;
            }

            var resolvedName = "(unavailable)";
            var resolvedPath = "(unavailable)";
            var mappedType = "(unmapped)";
            try
            {
                var resolved = actorIndex.ResolvedObject;
                if (resolved is not null)
                {
                    resolvedName = resolved.Name.Text;
                    resolvedPath = resolved.GetFullName();
                }

                mappedType = actorIndex.GetObjectType()?.FullName ?? "(unmapped)";
            }
            catch (Exception exception)
            {
                if (loadError.Length == 0)
                    loadError = "Resolve: " + exception.GetType().Name + ": " + exception.Message.Replace("\r", " ").Replace("\n", " ");
            }

            var className = actor?.Class?.Name.Text ??
                loadedObject?.Class?.Name.Text ??
                mappedType;
            var objectName = actor?.Name ?? loadedObject?.Name ?? resolvedName;
            var label = actor?.ActorLabel ?? "";

            USceneComponent? root = null;
            var rootReference = "(none)";
            try
            {
                var rootIndex = loadedObject?.Get<FPackageIndex>("RootComponent");
                if (rootIndex is not null && !rootIndex.IsNull)
                {
                    rootReference = rootIndex.ResolvedObject?.GetFullName() ?? rootIndex.ToString();
                    if (rootIndex.TryLoad<USceneComponent>(out var loadedRoot))
                        root = loadedRoot;
                }
            }
            catch
            {
            }

            FVector? location = null;
            if (root is not null)
            {
                try
                {
                    location = root.GetComponentTransform().Translation;
                }
                catch
                {
                }
            }

            var meshInfo = "(none)";
            if (root is not null)
            {
                foreach (var meshProperty in new[] { "StaticMesh", "SkeletalMesh", "SkinnedAsset" })
                {
                    try
                    {
                        var meshIndex = root.Get<FPackageIndex>(meshProperty);
                        if (meshIndex is not null && !meshIndex.IsNull)
                        {
                            meshInfo = meshIndex.ResolvedObject?.GetFullName() ?? meshIndex.ToString();
                            break;
                        }
                    }
                    catch
                    {
                    }
                }
            }

            var distance = location.HasValue
                ? Math.Sqrt(
                    Math.Pow(location.Value.X - targetX, 2) +
                    Math.Pow(location.Value.Y - targetY, 2) +
                    Math.Pow(location.Value.Z - targetZ, 2))
                : double.PositiveInfinity;

            var hasSemanticName = IsCandidateName(objectName + " " + className + " " + label);
            var rootInfo = root is null
                ? rootReference
                : root.Name + " [" + (root.Class?.Name.Text ?? root.ExportType) + "]";
            var properties = loadedObject is null
                ? "(not loaded)"
                : string.Join(", ", loadedObject.Properties.Select(property => property.Name.Text).Take(100));

            if (actor is not null && (distance <= actorReportRadius || hasSemanticName))
            {
                actorHits.Add(new ActorHit
                {
                    Id = streamingLevel.WorldAsset + "|" + actor.Name,
                    CellPackage = streamingLevel.WorldAsset.ToString(),
                    Name = actor.Name,
                    ClassName = className,
                    Label = label,
                    Location = location,
                    Distance = distance,
                    Root = rootInfo,
                    Mesh = meshInfo,
                    Properties = properties,
                    SemanticNameMatch = hasSemanticName
                });
            }

            if (detailedCell)
            {
                var distanceText = double.IsPositiveInfinity(distance)
                    ? "unknown"
                    : distance.ToString("F2", CultureInfo.InvariantCulture);
                Add("ACTOR_INDEX_DETAIL " + cell.Cell.Name +
                    " | Index=" + actorIndex.Index +
                    " | Name=" + objectName +
                    " | Class=" + className +
                    " | MappedType=" + mappedType +
                    " | LoadedAs=" + (actor is not null ? "AActor" : loadedObject is not null ? "UObject" : "NULL") +
                    " | ExportType=" + (loadedObject?.ExportType ?? "(none)") +
                    " | Distance=" + distanceText +
                    " | Location=" + (location.HasValue ? Vec(location.Value) : "(unavailable)") +
                    " | Root=" + rootInfo +
                    " | Mesh=" + meshInfo);
                Add("  Resolved=" + resolvedPath + " | LoadError=" + (loadError.Length == 0 ? "(none)" : loadError));
                Add("  Properties=" + properties);
            }
            else if (actor is null && (distance <= actorReportRadius || hasSemanticName))
            {
                Add("ACTOR_INDEX_NEAR " + cell.Cell.Name +
                    " | Index=" + actorIndex.Index +
                    " | Name=" + objectName +
                    " | Class=" + className +
                    " | MappedType=" + mappedType +
                    " | LoadedAs=" + (loadedObject is null ? "NULL" : "UObject") +
                    " | Distance=" + (double.IsPositiveInfinity(distance) ? "unknown" : distance.ToString("F2", CultureInfo.InvariantCulture)) +
                    " | Location=" + (location.HasValue ? Vec(location.Value) : "(unavailable)") +
                    " | Root=" + rootInfo +
                    " | Mesh=" + meshInfo +
                    " | LoadError=" + (loadError.Length == 0 ? "(none)" : loadError));
            }
        }

        Add("CELL_ACTORS " + streamingLevel.WorldAsset +
            " | Cell=" + cell.Cell.Name +
            " | ActorIndices=" + actorIndexCount +
            " | LoadableAActors=" + cellActorCount +
            " | GenericObjects=" + genericObjectCount +
            " | UnresolvedIndices=" + unresolvedIndexCount +
            " | Detailed=" + (detailedCell ? "yes" : "no"));
    }

    var nearbyActors = actorHits
        .Where(actor => actor.Distance <= actorReportRadius)
        .OrderBy(actor => actor.Distance)
        .Take(180);
    var semanticallyNamedActors = actorHits
        .Where(actor => actor.SemanticNameMatch)
        .OrderBy(actor => actor.Distance)
        .Take(80);

    var outputActors = nearbyActors
        .Concat(semanticallyNamedActors)
        .GroupBy(actor => actor.Id, StringComparer.OrdinalIgnoreCase)
        .Select(group => group.First())
        .OrderBy(actor => actor.Distance)
        .Take(220)
        .ToArray();

    Add("Selected cell packages loaded as UWorld: " + cellWorldsLoaded);
    Add("AActor objects scanned: " + actorsScanned);
    Add("Actors within " + actorReportRadius.ToString("F0", CultureInfo.InvariantCulture) + " units or with semantic name match: " + actorHits.Count);
    Add("Actor-index diagnostics: generic UObject refs and unresolved refs are included for small target-containing cells.");
    Add("Actor records printed: " + outputActors.Length);

    foreach (var actor in outputActors)
    {
        var distanceText = double.IsPositiveInfinity(actor.Distance)
            ? "unknown"
            : actor.Distance.ToString("F2", CultureInfo.InvariantCulture);
        Add((actor.SemanticNameMatch ? "[NAME_MATCH] " : "") +
            actor.ClassName + " | " + actor.Name +
            " | Label=" + (actor.Label.Length == 0 ? "(none)" : actor.Label) +
            " | Distance=" + distanceText +
            " | Location=" + (actor.Location.HasValue ? Vec(actor.Location.Value) : "(unavailable)"));
        Add("  CellPackage=" + actor.CellPackage);
        Add("  Root=" + actor.Root);
        Add("  ComponentMesh=" + actor.Mesh);
        Add("  ActorProperties=" + actor.Properties);
    }

    Add("");
    Add("CELL / ACTOR LOAD ERRORS: " + cellActorErrors.Count);
    foreach (var error in cellActorErrors.Take(60))
        Add("CELL_ACTOR_ERROR " + error);

    Add("");
    Add("PROVIDER / CONTAINER STATUS");
    foreach (var reader in provider.MountedVfs.OrderBy(reader => reader.Name, StringComparer.OrdinalIgnoreCase))
        Add("MOUNTED " + reader.Name + " | " + reader.Path);
    foreach (var reader in provider.UnloadedVfs.OrderBy(reader => reader.Name, StringComparer.OrdinalIgnoreCase))
        Add("UNLOADED " + reader.Name + " | GUID=" + reader.EncryptionKeyGuid + " | " + reader.Path);

    Add("");
    Add("RESULT BOUNDARIES");
    Add("This report searches only the selected World Partition cell packages and actors listed by their ULevel.Actors arrays.");
    Add("The candidate list is proximity/name triage, not proof that any one actor is the safe.");
    Add("No map/minimap icons, MapTag records, WorldCollectObjTable-only inference, process memory, or core dump was used.");
    succeeded = true;
}
catch (Exception exception)
{
    Add("");
    Add("PROBE FAILED");
    Add(exception.GetType().FullName + ": " + exception.Message);
    Add(exception.StackTrace ?? "");
}

var outputDirectory = Path.GetDirectoryName(output)
    ?? throw new InvalidOperationException("Report path must be inside an existing directory.");
if (!Directory.Exists(outputDirectory))
    throw new DirectoryNotFoundException("Refusing to create a report directory: " + outputDirectory);
File.WriteAllText(output, string.Join(Environment.NewLine, report) + Environment.NewLine, new UTF8Encoding(false));

Console.WriteLine(succeeded ? "World Partition safe probe completed." : "World Partition safe probe failed.");
Console.WriteLine("Target: " + Vec(new FVector(targetX, targetY, targetZ)));
Console.WriteLine("Report lines: " + report.Count);
Console.WriteLine("Report: " + output);

return succeeded ? 0 : 1;

sealed class CellCandidate
{
    public required FPackageIndex Reference { get; init; }
    public required UWorldPartitionRuntimeCell Cell { get; init; }
    public UWorldPartitionRuntimeCellData? Data { get; init; }
    public required string GridName { get; init; }
    public required int GridIndex { get; init; }
    public required int LevelIndex { get; init; }
    public required int LayerIndex { get; init; }
    public required double DistanceSquared { get; init; }
    public FBox? Bounds { get; init; }
    public string? WorldAssetPath { get; init; }
    public string? StreamingClass { get; init; }
    public string? StreamingName { get; init; }
    public string? LevelPackageName { get; init; }
}

sealed class ActorHit
{
    public required string Id { get; init; }
    public required string CellPackage { get; init; }
    public required string Name { get; init; }
    public required string ClassName { get; init; }
    public required string Label { get; init; }
    public FVector? Location { get; init; }
    public required double Distance { get; init; }
    public required string Root { get; init; }
    public required string Mesh { get; init; }
    public required string Properties { get; init; }
    public required bool SemanticNameMatch { get; init; }
}
