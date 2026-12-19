using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets.Exports.Texture;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Readers;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Objects.UObject;
using CUE4Parse.UE4.Versions;
using CUE4Parse_Conversion;
using CUE4Parse_Conversion.Options;

var mapUtocRelativePaths = new[]
{
    Path.Combine("Normal-1.0.0.1-001", "pakchunk8ab-mapswpsp_ow_main_two_and_three-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-005", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-005", "pakchunk13-mapswp-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-006", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-008", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-009", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-010", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.utoc"),
    Path.Combine("Normal-1.0.0.1-011", "pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.utoc")
};
const string tilePrefix = "SP_OW_Main_HLOD1_256m_599m_L0_";
const string tileSuffix = "_Mobile_Texture_BaseColor";
const string keyPattern = @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$";
var coordinatePattern = new Regex(@"_X(?<x>-?\d+)_Y(?<y>-?\d+)_", RegexOptions.Compiled);

static void RequireFile(string path, string label)
{
    if (!File.Exists(path))
        throw new FileNotFoundException(label + " not found", path);
}

static string Csv(string value) => "\"" + value.Replace("\"", "\"\"") + "\"";

static void TraceContainerHeaderLayout(byte[] bytes, string label)
{
    var archive = new FByteArchive(label + "_LayoutTrace", bytes, new VersionContainer(EGame.GAME_SilverPalace));

    void Report(string stage)
    {
        Console.WriteLine("HEADER_LAYOUT: " + label + " | stage=" + stage + " | pos=" + archive.Position);
    }

    void ReadPackageArrays(string stage, EIoContainerHeaderVersion version)
    {
        var start = archive.Position;
        var packageIds = archive.ReadArray<FPackageId>();
        var storeEntriesSize = archive.Read<int>();
        var storeEntriesEnd = checked(archive.Position + storeEntriesSize);
        var storeEntries = archive.ReadArray(packageIds.Length, () => new FFilePackageStoreEntry(archive, version));
        archive.Position = storeEntriesEnd;
        Console.WriteLine(
            "HEADER_LAYOUT_ARRAY: " + label +
            " | stage=" + stage +
            " | start=" + start +
            " | packageIds=" + packageIds.Length +
            " | storeEntries=" + storeEntries.Length +
            " | storeEntriesSize=" + storeEntriesSize +
            " | end=" + archive.Position);
    }

    try
    {
        Report("start");
        var signature = archive.Read<uint>();
        var version = archive.Read<EIoContainerHeaderVersion>();
        var containerId = archive.Read<FIoContainerId>();
        Console.WriteLine(
            "HEADER_LAYOUT_FIXED: " + label +
            " | signature=0x" + signature.ToString("X8") +
            " | version=" + (int)version + "(" + version + ")" +
            " | containerId=0x" + containerId.Id.ToString("X16"));
        Report("after-fixed-header");

        ReadPackageArrays("base", version);
        Report("after-base-package-arrays");
        if (version >= EIoContainerHeaderVersion.OptionalSegmentPackages)
        {
            ReadPackageArrays("optional", version);
            Report("after-optional-package-arrays");
        }

        if (version >= EIoContainerHeaderVersion.Initial)
        {
            var nameMapStart = archive.Position;
            var nameMap = FNameEntrySerialized.LoadNameBatch(archive);
            Console.WriteLine(
                "HEADER_LAYOUT_NAMES: " + label +
                " | start=" + nameMapStart +
                " | count=" + nameMap.Length +
                " | end=" + archive.Position);
        }
        Report("after-container-name-map");

        if (version >= EIoContainerHeaderVersion.AlignedArrays)
        {
            var padding = (sizeof(ulong) - archive.Position % sizeof(ulong)) % sizeof(ulong);
            archive.Position += padding;
            var localizedCount = archive.Read<int>();
            var redirectCount = archive.Read<int>();
            var refOnlyCount = archive.Read<int>();
            archive.Position += sizeof(uint);
            archive.Position += localizedCount * 16L;
            archive.Position += redirectCount * 24L;
            archive.Position += refOnlyCount * 8L;
            Console.WriteLine("HEADER_LAYOUT_ALIGNED_TABLES: " + label + " | localized=" + localizedCount + " | redirects=" + redirectCount + " | refOnly=" + refOnlyCount);
        }
        else
        {
            if (version >= EIoContainerHeaderVersion.LocalizedPackages)
            {
                var localizedStart = archive.Position;
                var localized = archive.ReadArray<FIoContainerHeaderLocalizedPackage>();
                Console.WriteLine("HEADER_LAYOUT_LOCALIZED: " + label + " | start=" + localizedStart + " | count=" + localized.Length + " | end=" + archive.Position);
            }

            var redirectsStart = archive.Position;
            var redirects = archive.ReadArray<FIoContainerHeaderPackageRedirect>();
            Console.WriteLine("HEADER_LAYOUT_REDIRECTS: " + label + " | start=" + redirectsStart + " | count=" + redirects.Length + " | end=" + archive.Position);
            if (version >= EIoContainerHeaderVersion.RefOnlyPackages)
            {
                var refOnlyStart = archive.Position;
                var refOnly = archive.ReadArray<FPackageId>();
                Console.WriteLine("HEADER_LAYOUT_REF_ONLY: " + label + " | start=" + refOnlyStart + " | count=" + refOnly.Length + " | end=" + archive.Position);
            }
        }

        var beforeSilverAdjustment = archive.Position;
        Report("before-silver-adjustment");

        if (archive.Game is EGame.GAME_SilverPalace)
        {
            var extensionPrefix = BitConverter.ToInt32(bytes, checked((int)beforeSilverAdjustment));
            var extensionCount = BitConverter.ToInt32(bytes, checked((int)(beforeSilverAdjustment + sizeof(int))));
            var extensionIdsOffset = beforeSilverAdjustment + 2 * sizeof(int);
            var expectedBooleanOffset = extensionIdsOffset + (long)extensionCount * sizeof(ulong);
            var validExtension = extensionCount >= 0 &&
                extensionCount <= 1024 &&
                expectedBooleanOffset >= extensionIdsOffset &&
                expectedBooleanOffset + sizeof(uint) <= bytes.Length;

            Console.WriteLine(
                "HEADER_LAYOUT_SILVERPALACE_EXTENSION: " + label +
                " | prefixInt32=" + extensionPrefix +
                " | exportBundleChunkCount=" + extensionCount +
                " | chunkIdsOffset=" + extensionIdsOffset +
                " | expectedBooleanOffset=" + expectedBooleanOffset +
                " | valid=" + validExtension);

            if (validExtension)
            {
                var chunkIds = Enumerable.Range(0, extensionCount)
                    .Select(index => "0x" + BitConverter.ToUInt64(bytes, checked((int)(extensionIdsOffset + (long)index * sizeof(ulong)))).ToString("X16"));
                Console.WriteLine(
                    "HEADER_LAYOUT_SILVERPALACE_CHUNK_IDS: " + label +
                    " | ids=" + string.Join(",", chunkIds));

                Console.WriteLine(
                    "HEADER_LAYOUT_EXPECTED_BOOL: " + label +
                    " | offset=" + expectedBooleanOffset +
                    " | int32=" + BitConverter.ToInt32(bytes, checked((int)expectedBooleanOffset)) +
                    " | bytes=" + Convert.ToHexString(bytes.AsSpan(checked((int)expectedBooleanOffset), sizeof(uint))));
            }
        }

        if (archive.Game is EGame.GAME_SilverPalace)
            archive.Position += 8;
        Report("after-existing-silver-adjustment");

        var existingCursorOffset = archive.Position;
        var existingCursorValue = existingCursorOffset >= 0 && existingCursorOffset + 4 <= bytes.Length
            ? BitConverter.ToInt32(bytes, checked((int)existingCursorOffset))
            : int.MinValue;
        Console.WriteLine(
            "HEADER_LAYOUT_AFTER_EXISTING_SILVER_SKIP: " + label +
            " | offset=" + existingCursorOffset +
            " | int32=" + existingCursorValue +
            " | bytes=" + (existingCursorOffset >= 0 && existingCursorOffset + 4 <= bytes.Length
                ? Convert.ToHexString(bytes.AsSpan(checked((int)existingCursorOffset), 4))
                : "OUT_OF_RANGE"));
        Report("before-soft-package-reference-bool");
    }
    catch (Exception ex)
    {
        Console.WriteLine("HEADER_LAYOUT_TRACE_ERROR: " + label + " | " + ex.GetType().Name + " | " + ex.Message);
        Report("trace-error");
    }
}

try
{
    var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
    var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
    var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
    var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
    var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
    var globalUtoc = Path.Combine(playCoverPakRoot, "global.utoc");
    var aesFile = "/tmp/SilverPalace_AES_Key_All342.txt";
    var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "hlod_textures");
    var mapUtocPaths = mapUtocRelativePaths.Select(path => Path.Combine(pakRoot, path)).ToArray();

    Console.WriteLine("SILVER PALACE MAIN MAP TEXTURE EXPORT");
    Console.WriteLine("Map container root: " + pakRoot);
    Console.WriteLine("Global container: " + globalUtoc);

    if (!Directory.Exists(pakRoot))
        throw new DirectoryNotFoundException("PersistentDownloadDir Paks root not found: " + pakRoot);

    RequireFile(globalUtoc, "Global IoStore UTOC");
    RequireFile(Path.ChangeExtension(globalUtoc, ".ucas"), "Global IoStore UCAS");
    RequireFile(aesFile, "Existing 342-entry AES mapping file");

    foreach (var utocPath in mapUtocPaths)
    {
        RequireFile(utocPath, "Map IoStore UTOC");
        RequireFile(Path.ChangeExtension(utocPath, ".ucas"), "Map IoStore UCAS");
        var utocInfo = new FileInfo(utocPath);
        var ucasInfo = new FileInfo(Path.ChangeExtension(utocPath, ".ucas"));
        Console.WriteLine(
            "MAP_SOURCE_CONTAINER: " + Path.GetRelativePath(pakRoot, utocPath) +
            " | UTOC=" + utocInfo.Length +
            " | UCAS=" + ucasInfo.Length);
    }

    var keyMatches = Regex.Matches(File.ReadAllText(aesFile), keyPattern);
    var allKeys = keyMatches.Cast<Match>()
        .Select(match => new
        {
            Guid = match.Groups[1].Value.ToUpperInvariant(),
            Key = match.Groups[2].Value
        })
        .ToArray();

    var uniqueKeyCount = allKeys.Select(entry => entry.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count();
    if (allKeys.Length != 342 || uniqueKeyCount != 342)
        throw new InvalidDataException("AES mapping validation failed. Expected 342 unique entries, found " + allKeys.Length + " entries and " + uniqueKeyCount + " unique GUIDs.");

    var provenMapKeyGuids = new[]
    {
        "3FEBD8A74EEA2F23693A25AC580E109F",
        "9B33EAD742842A7192AC18ADAF5E8CE7",
        "63563F404F7B05279A0FF283E7093E3B",
        "DFF44F9B4A8BAC7CDCF9BD8667AD5578",
        "827A20E9485DE60D67445CA98363F7F1"
    };

    var keysByGuid = allKeys.ToDictionary(entry => entry.Guid, StringComparer.OrdinalIgnoreCase);
    var keys = provenMapKeyGuids
        .Select(guid => keysByGuid.TryGetValue(guid, out var entry)
            ? entry
            : throw new InvalidDataException("A GUID from the previously successful MainMapProbe is missing from the 342-entry AES map."))
        .ToArray();

    if (keys.Length != 5)
        throw new InvalidDataException("Expected exactly the five AES mappings used by the successful MainMapProbe.");

    var provider = new DefaultFileProvider(
        pakRoot,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);

    provider.Initialize();
    provider.ReadScriptData = true;
    provider.RegisterVfs(globalUtoc);
    foreach (var utocPath in mapUtocPaths)
    {
        try
        {
            provider.RegisterVfs(utocPath);
            Console.WriteLine("REGISTERED_MAP_UTOC: " + utocPath);
        }
        catch (Exception ex)
        {
            throw new InvalidOperationException("Failed to register selected map UTOC: " + utocPath, ex);
        }
    }

    var initialMounts = provider.Mount();
    var mountedByKeys = 0;
    var keyErrors = new List<string>();

    foreach (var entry in keys)
    {
        try
        {
            mountedByKeys += provider.SubmitKey(new FGuid(entry.Guid), new FAesKey(entry.Key));
        }
        catch (Exception ex)
        {
            keyErrors.Add(entry.Guid + " | " + ex.GetType().Name);
        }
    }

    provider.Mount();

    Console.WriteLine("Explicit map UTOCs registered: " + mapUtocPaths.Length);
    Console.WriteLine("AES mappings loaded: " + keys.Length);
    Console.WriteLine("Initial mounts: " + initialMounts);
    Console.WriteLine("Mounts unlocked by AES mappings: " + mountedByKeys);
    Console.WriteLine("Key submission errors: " + keyErrors.Count);
    Console.WriteLine("Mounted VFS: " + provider.MountedVfs.Count);
    Console.WriteLine("Unloaded VFS: " + provider.UnloadedVfs.Count);
    Console.WriteLine("Indexed files: " + provider.Files.Count);

    const string mainMapPackageName = "/Game/Maps/WP/SP_OW_Main/SP_OW_Main";
    var mainMapPackageId = FPackageId.FromName(mainMapPackageName);
    var readers = provider.MountedVfs
        .Concat(provider.UnloadedVfs)
        .OfType<IoStoreReader>()
        .Distinct()
        .ToArray();

    Console.WriteLine("PROVEN_MAIN_MAP_KEY_COUNT: " + keys.Length);
    Console.WriteLine("MAIN_MAP_EXPECTED_PRIOR_MOUNTS: 10");
    Console.WriteLine("MAIN_MAP_EXPECTED_PRIOR_INDEXED_FILES: 23241");
    Console.WriteLine("MAIN_MAP_CURRENT_MOUNTS: " + provider.MountedVfs.Count);
    Console.WriteLine("MAIN_MAP_CURRENT_INDEXED_FILES: " + provider.Files.Count);
    Console.WriteLine("MAIN_MAP_PACKAGE_ID: 0x" + mainMapPackageId.id.ToString("X16"));
    foreach (var reader in readers.OrderBy(reader => reader.Name, StringComparer.OrdinalIgnoreCase))
    {
        Console.WriteLine(
            "MAP_PROVIDER_READER: " + reader.Name +
            " | readOrder=" + reader.ReadOrder +
            " | indexedPackages=" + reader.PackageIdIndex.Count +
            " | path=" + reader.Path);
    }

    var mapFileCandidates = new List<FIoStoreEntry>();
    foreach (var reader in readers)
    {
        if (reader.PackageIdIndex.TryGetValue(mainMapPackageId, out var indexedById) &&
            indexedById is FIoStoreEntry ioFileById)
            mapFileCandidates.Add(ioFileById);

        foreach (var file in reader.PackageIdIndex.Values.OfType<FIoStoreEntry>())
        {
            if (Path.GetFileName(file.Path).Equals("SP_OW_Main.umap", StringComparison.OrdinalIgnoreCase))
                mapFileCandidates.Add(file);
        }
    }

    foreach (var file in provider.Files.Values.OfType<FIoStoreEntry>())
    {
        if (Path.GetFileName(file.Path).Equals("SP_OW_Main.umap", StringComparison.OrdinalIgnoreCase))
            mapFileCandidates.Add(file);
    }

    mapFileCandidates = mapFileCandidates
        .GroupBy(file => file.IoStoreReader.Name + "|" + file.Path, StringComparer.OrdinalIgnoreCase)
        .Select(group => group.First())
        .OrderByDescending(file => file.IoStoreReader.ReadOrder)
        .ToList();

    Console.WriteLine("MAIN_MAP_FILE_CANDIDATES: " + mapFileCandidates.Count);
    foreach (var file in mapFileCandidates)
    {
        Console.WriteLine(
            "MAIN_MAP_FILE_CANDIDATE: " + file.IoStoreReader.Name +
            " | readOrder=" + file.IoStoreReader.ReadOrder +
            " | path=" + file.Path +
            " | offset=" + file.Offset +
            " | size=" + file.Size +
            " | encrypted=" + file.IsEncrypted);
    }

    if (mapFileCandidates.Count == 0)
    {
        var relatedFiles = readers
            .SelectMany(reader => reader.PackageIdIndex.Values)
            .Where(file => file.Path.Contains("SP_OW_Main", StringComparison.OrdinalIgnoreCase))
            .Select(file => file.Path)
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(value => value, StringComparer.OrdinalIgnoreCase)
            .Take(100)
            .ToArray();

        foreach (var file in relatedFiles)
            Console.WriteLine("RELATED_MAIN_MAP_FILE: " + file);

        throw new InvalidOperationException("The five-key MainMapProbe configuration did not expose SP_OW_Main.umap through its package indexes.");
    }

    IPackage? selectedPackage = null;
    IoPackage? selectedIoPackage = null;
    FIoStoreEntry? selectedMapFile = null;

    if (args.Contains("--package-diagnostic", StringComparer.Ordinal))
    {
        foreach (var candidate in mapFileCandidates)
        {
            try
            {
                var candidatePackage = provider.LoadPackage(candidate);
                if (candidatePackage is not IoPackage candidateIoPackage)
                {
                    Console.WriteLine("MAIN_MAP_PACKAGE_DIAGNOSTIC: unexpected package type " + candidatePackage.GetType().FullName);
                    continue;
                }

                var candidateTextures = Enumerable.Range(0, candidateIoPackage.ExportMap.Length)
                    .Select(index => candidateIoPackage.CreateFNameFromMappedName(candidateIoPackage.ExportMap[index].ObjectName).Text)
                    .Where(name =>
                        name.StartsWith(tilePrefix, StringComparison.OrdinalIgnoreCase) &&
                        name.EndsWith(tileSuffix, StringComparison.OrdinalIgnoreCase))
                    .ToArray();

                Console.WriteLine(
                    "MAIN_MAP_PACKAGE_DIAGNOSTIC: " + candidate.Path +
                    " | packageName=" + candidateIoPackage.Name +
                    " | exports=" + candidateIoPackage.ExportMap.Length +
                    " | hlodBaseColorExports=" + candidateTextures.Length);

                foreach (var name in candidateTextures)
                    Console.WriteLine("MAIN_MAP_HLOD_CANDIDATE: " + name);
            }
            catch (Exception ex)
            {
                Console.WriteLine("MAIN_MAP_PACKAGE_DIAGNOSTIC_ERROR: " + candidate.Path + " | " + ex);
            }
        }

        Console.WriteLine("Main-map package diagnostic complete. PNG export intentionally skipped.");
        return;
    }

    foreach (var candidate in mapFileCandidates)
    {
        try
        {
            var candidatePackage = provider.LoadPackage(candidate);
            if (candidatePackage is not IoPackage candidateIoPackage)
                continue;

            var hasHlodTextures = Enumerable.Range(0, candidateIoPackage.ExportMap.Length)
                .Select(index => candidateIoPackage.CreateFNameFromMappedName(candidateIoPackage.ExportMap[index].ObjectName).Text)
                .Any(name =>
                    name.StartsWith(tilePrefix, StringComparison.OrdinalIgnoreCase) &&
                    name.EndsWith(tileSuffix, StringComparison.OrdinalIgnoreCase));

            Console.WriteLine("MAIN_MAP_PACKAGE_NAME: " + candidateIoPackage.Name);
            Console.WriteLine("MAIN_MAP_EXPORTS: " + candidateIoPackage.ExportMap.Length);
            Console.WriteLine("MAIN_MAP_HAS_HLOD_BASECOLOR: " + hasHlodTextures);

            if (!hasHlodTextures)
                continue;

            selectedPackage = candidatePackage;
            selectedIoPackage = candidateIoPackage;
            selectedMapFile = candidate;
            break;
        }
        catch (Exception ex)
        {
            Console.WriteLine("MAIN_MAP_CANDIDATE_LOAD_ERROR: " + candidate.Path + " | " + ex.GetType().Name + " | " + ex.Message);
        }
    }

    if (selectedPackage is null || selectedIoPackage is null || selectedMapFile is null)
        throw new InvalidOperationException("No indexed SP_OW_Main.umap package in the five-key provider contained the known HLOD BaseColor exports.");

    var package = selectedPackage;
    var ioPackage = selectedIoPackage;

    Console.WriteLine("Main map file: " + selectedMapFile.Path);
    Console.WriteLine("Main map source container: " + selectedMapFile.IoStoreReader.Name);
    Console.WriteLine("Main map package type: " + package.GetType().Name);
    Console.WriteLine("Main map exports: " + ioPackage.ExportMap.Length);

    var textureCandidates = new List<(int Index, string Name, int X, int Y, UTexture2D Texture)>();
    var nonTextureCandidates = new List<(int Index, string Name, string Type)>();

    for (var index = 0; index < ioPackage.ExportMap.Length; index++)
    {
        var name = ioPackage.CreateFNameFromMappedName(ioPackage.ExportMap[index].ObjectName).Text;
        if (!name.StartsWith(tilePrefix, StringComparison.OrdinalIgnoreCase) ||
            !name.EndsWith(tileSuffix, StringComparison.OrdinalIgnoreCase))
            continue;

        var coordinateMatch = coordinatePattern.Match(name);
        if (!coordinateMatch.Success)
            continue;

        var x = int.Parse(coordinateMatch.Groups["x"].Value, CultureInfo.InvariantCulture);
        var y = int.Parse(coordinateMatch.Groups["y"].Value, CultureInfo.InvariantCulture);
        var exportObject = package.GetExport(index);

        if (exportObject is UTexture2D texture)
            textureCandidates.Add((index, name, x, y, texture));
        else
            nonTextureCandidates.Add((index, name, exportObject?.GetType().FullName ?? "<null>"));
    }

    var uniqueCoordinates = textureCandidates
        .Select(item => (item.X, item.Y))
        .Distinct()
        .Count();

    Console.WriteLine("HLOD BaseColor export candidates: " + textureCandidates.Count);
    Console.WriteLine("Unique X/Y coordinate pairs: " + uniqueCoordinates);
    Console.WriteLine("Matching exports with unexpected object type: " + nonTextureCandidates.Count);

    foreach (var item in textureCandidates)
        Console.WriteLine("TEXTURE: " + item.Name + " | X=" + item.X + " Y=" + item.Y + " | export=" + item.Index);

    if (textureCandidates.Count == 0)
        throw new InvalidOperationException("No HLOD BaseColor Texture2D exports matched the known names.");

    Directory.CreateDirectory(outputRoot);

    var manifest = new StringBuilder();
    manifest.AppendLine("ExportIndex,TextureName,GridX,GridY,PackagePath");
    foreach (var item in textureCandidates)
    {
        manifest.AppendLine(string.Join(",",
            item.Index.ToString(CultureInfo.InvariantCulture),
            Csv(item.Name),
            item.X.ToString(CultureInfo.InvariantCulture),
            item.Y.ToString(CultureInfo.InvariantCulture),
            Csv(selectedMapFile.Path)));
    }

    var manifestPath = Path.Combine(outputRoot, "HLOD_Texture_Manifest.csv");
    File.WriteAllText(manifestPath, manifest.ToString(), new UTF8Encoding(false));

    var exportSession = new ExportSession();
    foreach (var item in textureCandidates)
        exportSession.Add(item.Texture);

    var results = await exportSession.RunAsync(
        outputRoot,
        new ExportOptions(exportMaterials: false));

    var successful = results.Count(result => result.Success);
    Console.WriteLine("Texture export results: " + results.Count);
    Console.WriteLine("Successful PNG exports: " + successful);
    Console.WriteLine("Failed texture exports: " + (results.Count - successful));
    Console.WriteLine("Manifest: " + manifestPath);
    Console.WriteLine("Export directory: " + outputRoot);

    foreach (var result in results)
    {
        Console.WriteLine("EXPORT_RESULT: " + result.Success + " | " + result.ObjectPath);
        if (result.DiskFilePaths is not null)
        {
            foreach (var path in result.DiskFilePaths)
                Console.WriteLine("EXPORTED_FILE: " + path);
        }
        if (result.Error is not null)
            Console.WriteLine("EXPORT_ERROR: " + result.Error);
    }

    Console.WriteLine("Result: HLOD BaseColor texture extraction finished. These textures are candidates, not a confirmed full-map background.");
}
catch (Exception ex)
{
    Console.WriteLine("MAP TEXTURE EXPORT ERROR:");
    Console.WriteLine(ex);
    Environment.ExitCode = 1;
}
