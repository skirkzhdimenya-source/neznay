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

const string contentVersion = "Normal-1.0.0.31-001";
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
    var activePakDir = Path.Combine(pakRoot, contentVersion);
    var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
    var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
    var globalUtoc = Path.Combine(playCoverPakRoot, "global.utoc");
    var aesFile = "/tmp/SilverPalace_AES_Key_All342.txt";
    var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "hlod_textures");

    Console.WriteLine("SILVER PALACE MAIN MAP TEXTURE EXPORT");
    Console.WriteLine("Content root: " + activePakDir);
    Console.WriteLine("Global container: " + globalUtoc);

    if (!Directory.Exists(activePakDir))
    {
        var safeDirectories = Directory.Exists(pakRoot)
            ? Directory.GetDirectories(pakRoot, "Normal-*", SearchOption.TopDirectoryOnly)
                .Select(path => Path.GetFileName(path))
                .Where(name => name is not null && !name.Contains("1.0.0.33-001", StringComparison.OrdinalIgnoreCase))
                .OrderBy(name => name, StringComparer.OrdinalIgnoreCase)
                .ToArray()
            : Array.Empty<string>();
        Console.WriteLine("Available non-.33 content directories: " + string.Join(", ", safeDirectories));
        throw new DirectoryNotFoundException("The previously researched 1.0.0.31 content directory was not found. No other version directory was scanned.");
    }

    RequireFile(globalUtoc, "Global IoStore UTOC");
    RequireFile(aesFile, "Existing 342-entry AES mapping file");

    var keyMatches = Regex.Matches(File.ReadAllText(aesFile), keyPattern);
    var keys = keyMatches.Cast<Match>()
        .Select(match => new
        {
            Guid = match.Groups[1].Value.ToUpperInvariant(),
            Key = match.Groups[2].Value
        })
        .ToArray();

    var uniqueKeyCount = keys.Select(entry => entry.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count();
    if (keys.Length != 342 || uniqueKeyCount != 342)
        throw new InvalidDataException("AES mapping validation failed. Expected 342 unique entries, found " + keys.Length + " entries and " + uniqueKeyCount + " unique GUIDs.");

    var utocCount = Directory.GetFiles(activePakDir, "*.utoc", SearchOption.TopDirectoryOnly).Length;
    if (utocCount == 0)
        throw new InvalidDataException("No UTOC files were found in the pinned 1.0.0.31 directory.");

    var provider = new DefaultFileProvider(
        activePakDir,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);

    provider.Initialize();
    provider.ReadScriptData = true;
    provider.RegisterVfs(globalUtoc);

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

    Console.WriteLine("Content UTOCs: " + utocCount);
    Console.WriteLine("AES mappings loaded: " + keys.Length);
    Console.WriteLine("Initial mounts: " + initialMounts);
    Console.WriteLine("Mounts unlocked by AES mappings: " + mountedByKeys);
    Console.WriteLine("Key submission errors: " + keyErrors.Count);
    Console.WriteLine("Mounted VFS: " + provider.MountedVfs.Count);
    Console.WriteLine("Unloaded VFS: " + provider.UnloadedVfs.Count);
    Console.WriteLine("Indexed files: " + provider.Files.Count);

    const string mainMapPackageName = "/Game/Maps/WP/SP_OW_Main/SP_OW_Main";
    var mainMapPackageId = FPackageId.FromName(mainMapPackageName);
    Console.WriteLine("Main map package name: " + mainMapPackageName);
    Console.WriteLine("Main map package ID: 0x" + mainMapPackageId.id.ToString("X16"));

    var readers = provider.MountedVfs
        .Concat(provider.UnloadedVfs)
        .OfType<IoStoreReader>()
        .Distinct()
        .ToArray();

    var packageNameVariants = new[]
    {
        mainMapPackageName,
        "SilverPalace/Content/Maps/WP/SP_OW_Main/SP_OW_Main",
        "/SilverPalace/Content/Maps/WP/SP_OW_Main/SP_OW_Main",
        "../../../SilverPalace/Content/Maps/WP/SP_OW_Main/SP_OW_Main",
        "/Game/Maps/WP/SP_OW_Main/SP_OW_Main.umap"
    };
    var packageIdsByName = packageNameVariants
        .Select(name => (Name: name, Id: FPackageId.FromName(name)))
        .ToArray();
    var packageNamesById = packageIdsByName
        .GroupBy(item => item.Id.id)
        .ToDictionary(group => group.Key, group => string.Join(" || ", group.Select(item => item.Name)));

    Console.WriteLine("PACKAGE_NAME_HASH_VARIANTS:");
    foreach (var variant in packageIdsByName)
        Console.WriteLine("PACKAGE_NAME_HASH: " + variant.Name + " | 0x" + variant.Id.id.ToString("X16"));

    var mapReaders = readers
        .Where(reader => reader.Name.Contains("mapswpsp_ow_main", StringComparison.OrdinalIgnoreCase))
        .OrderBy(reader => reader.Name, StringComparer.OrdinalIgnoreCase)
        .ToArray();
    var exactPackageIdAnyTypeMatches = 0;

    Console.WriteLine("MAP-SPLIT READERS: " + mapReaders.Length);
    foreach (var reader in mapReaders)
    {
        var ue5Reader = reader.Game >= EGame.GAME_UE5_0;
        var expectedChunkType = ue5Reader
            ? (byte)EIoChunkType5.ExportBundleData
            : (byte)EIoChunkType.ExportBundleData;
        var type = ue5Reader ? typeof(EIoChunkType5) : typeof(EIoChunkType);

        Console.WriteLine(
            "MAP_READER: " + reader.Name +
            " | Game=" + reader.Game +
            " | UE5ChunkLayout=" + ue5Reader +
            " | expectedExportBundleType=" + expectedChunkType +
            " | PackageIdIndex=" + reader.PackageIdIndex.Count +
            " | OptionalSegmentPackageIdIndex=" + reader.OptionalSegmentPackageIdIndex.Count +
            " | chunks=" + reader.TocResource.ChunkIds.Length);

        if (reader.PackageIdIndex.TryGetValue(mainMapPackageId, out var indexedMapFile))
            Console.WriteLine("MAP_PACKAGE_INDEX_MATCH: " + indexedMapFile.Path);
        if (reader.OptionalSegmentPackageIdIndex.TryGetValue(mainMapPackageId, out var optionalMapFile))
            Console.WriteLine("MAP_OPTIONAL_SEGMENT_INDEX_MATCH: " + optionalMapFile.Path);

        for (var index = 0; index < reader.TocResource.ChunkIds.Length; index++)
        {
            var chunk = reader.TocResource.ChunkIds[index];
            var nameHint = packageNamesById.TryGetValue(chunk.ChunkId, out var names)
                ? names
                : "<no candidate-name hash match>";
            var chunkTypeName = Enum.GetName(type, chunk.ChunkType) ?? "UNKNOWN";
            if (chunk.ChunkId == mainMapPackageId.id)
                exactPackageIdAnyTypeMatches++;

            Console.WriteLine(
                "MAP_TOC_CHUNK: " + reader.Name +
                " | tocIndex=" + index +
                " | ChunkId=0x" + chunk.ChunkId.ToString("X16") +
                " | ChunkType=" + chunk.ChunkType + "(" + chunkTypeName + ")" +
                " | ChunkIndex=" + chunk._chunkIndex +
                " | nameHint=" + nameHint);
        }
    }

    Console.WriteLine("Exact main-map PackageId matches across all chunk types in map-split readers: " + exactPackageIdAnyTypeMatches);

    if (args.Contains("--header-diagnostic", StringComparer.Ordinal))
    {
        Console.WriteLine("CONTAINER_HEADER_PROFILE_DIAGNOSTICS:");
        foreach (var reader in mapReaders)
        {
            try
            {
                var headerChunkType = reader.Game >= EGame.GAME_UE5_0
                    ? (byte)EIoChunkType5.ContainerHeader
                    : (byte)EIoChunkType.ContainerHeader;
                var headerChunk = reader.TocResource.ChunkIds.FirstOrDefault(chunk => chunk.ChunkType == headerChunkType);
                if (headerChunk.ChunkType != headerChunkType)
                {
                    Console.WriteLine("HEADER_CHUNK_MISSING: " + reader.Name);
                    continue;
                }
    
                var headerBytes = reader.Read(headerChunk);
                var firstBytes = Convert.ToHexString(headerBytes.AsSpan(0, Math.Min(32, headerBytes.Length)));
                var lastBytes = Convert.ToHexString(headerBytes.AsSpan(Math.Max(0, headerBytes.Length - 64)));
                var rawVersion = headerBytes.Length >= 8 ? BitConverter.ToInt32(headerBytes, 4) : int.MinValue;
    
                TraceContainerHeaderLayout(headerBytes, reader.Name);
    
                Console.WriteLine(
                    "HEADER_RAW: " + reader.Name +
                    " | chunkId=0x" + headerChunk.ChunkId.ToString("X16") +
                    " | bytes=" + headerBytes.Length +
                    " | signature=0x" + (headerBytes.Length >= 4 ? BitConverter.ToUInt32(headerBytes, 0).ToString("X8") : "SHORT") +
                    " | rawVersion=" + rawVersion +
                    " | first32=" + firstBytes +
                    " | last64=" + lastBytes);
    
                try
                {
                    var silverArchive = new FByteArchive(
                        "ContainerHeader_SilverPalace",
                        headerBytes,
                        new VersionContainer(EGame.GAME_SilverPalace));
                    var silverHeader = new FIoContainerHeader(silverArchive);
                    Console.WriteLine(
                        "HEADER_PARSE_SILVERPALACE: OK" +
                        " | version=" + silverHeader.Version +
                        " | packageIds=" + silverHeader.PackageIds.Length +
                        " | storeEntries=" + silverHeader.StoreEntries.Length);
                }
                catch (Exception ex)
                {
                    Console.WriteLine("HEADER_PARSE_SILVERPALACE: FAIL | " + ex.GetType().Name + " | " + ex.Message);
                }
    
                try
                {
                    var standardArchive = new FByteArchive(
                        "ContainerHeader_UE5_4",
                        headerBytes,
                        new VersionContainer(EGame.GAME_UE5_4));
                    var standardHeader = new FIoContainerHeader(standardArchive);
                    Console.WriteLine(
                        "HEADER_PARSE_UE5_4: OK" +
                        " | version=" + standardHeader.Version +
                        " | packageIds=" + standardHeader.PackageIds.Length +
                        " | storeEntries=" + standardHeader.StoreEntries.Length);
                }
                catch (Exception ex)
                {
                    Console.WriteLine("HEADER_PARSE_UE5_4: FAIL | " + ex.GetType().Name + " | " + ex.Message);
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine("HEADER_RAW_READ_ERROR: " + reader.Name + " | " + ex.GetType().Name + " | " + ex.Message);
            }
        }
    
        Console.WriteLine("Header diagnostics complete. Package loading intentionally skipped.");
            return;
    }

    var packageCandidates = new List<(IoStoreReader Reader, uint TocIndex, FIoStoreEntry File, FPackageId PackageId, string IndexedPath)>();
    foreach (var reader in mapReaders)
    {
        var expectedChunkType = reader.Game >= EGame.GAME_UE5_0
            ? (byte)EIoChunkType5.ExportBundleData
            : (byte)EIoChunkType.ExportBundleData;

        var chunks = reader.TocResource.ChunkIds;
        for (var index = 0; index < chunks.Length; index++)
        {
            var chunk = chunks[index];
            if (chunk.ChunkType != expectedChunkType || chunk._chunkIndex != 0)
                continue;

            var packageId = chunk.AsPackageId();
            var tocIndex = checked((uint)index);
            var indexedPath = reader.PackageIdIndex.TryGetValue(packageId, out var indexedFile)
                ? indexedFile.Path
                : "<not present in PackageIdIndex>";
            var candidateFile = indexedFile as FIoStoreEntry ?? new FIoStoreEntry(reader, tocIndex);

            Console.WriteLine(
                "MAP_PACKAGE_INDEX_ENTRY: " + reader.Name +
                " | PackageId=0x" + packageId.id.ToString("X16") +
                " | tocIndex=" + tocIndex +
                " | indexedPath=" + indexedPath);

            packageCandidates.Add((reader, tocIndex, candidateFile, packageId, indexedPath));
        }
    }

    Console.WriteLine("Map-split ExportBundleData package candidates: " + packageCandidates.Count);
    if (packageCandidates.Count == 0)
        throw new InvalidOperationException("The five map-split readers contain no base ExportBundleData package chunks.");

    if (args.Contains("--package-diagnostic", StringComparer.Ordinal))
    {
        Console.WriteLine("PACKAGE_DIAGNOSTIC_READER_STORAGE:");
        foreach (var reader in mapReaders)
        {
            var tocHeader = reader.TocResource.Header;
            var streams = string.Join(";", reader.ContainerStreams.Select(stream =>
                Path.GetFileName(stream.Name) + "=" + stream.Length.ToString(CultureInfo.InvariantCulture)));
            Console.WriteLine(
                "PACKAGE_DIAGNOSTIC_STORAGE: " + reader.Name +
                " | tocVersion=" + tocHeader.Version +
                " | flags=" + tocHeader.ContainerFlags +
                " | onDemand=" + tocHeader.ContainerFlags.HasFlag(EIoContainerFlags.OnDemand) +
                " | tocEntries=" + tocHeader.TocEntryCount +
                " | compressedBlocks=" + tocHeader.TocCompressedBlockEntryCount +
                " | compressionBlockSize=" + tocHeader.CompressionBlockSize +
                " | partitionCount=" + tocHeader.PartitionCount +
                " | partitionSize=" + tocHeader.PartitionSize +
                " | directoryIndexSize=" + tocHeader.DirectoryIndexSize +
                " | streams=" + streams);
        }

        Console.WriteLine("PACKAGE_DIAGNOSTIC_MAP_CHUNKS:");
        foreach (var candidate in packageCandidates.OrderBy(item => item.Reader.Name, StringComparer.OrdinalIgnoreCase)
                     .ThenBy(item => item.TocIndex))
        {
            var chunk = candidate.Reader.TocResource.ChunkIds[checked((int)candidate.TocIndex)];
            var offsetLength = candidate.Reader.TocResource.ChunkOffsetLengths[checked((int)candidate.TocIndex)];
            Console.WriteLine(
                "PACKAGE_DIAGNOSTIC_MAP_CHUNK: " + candidate.Reader.Name +
                " | packageId=0x" + candidate.PackageId.id.ToString("X16") +
                " | tocIndex=" + candidate.TocIndex +
                " | chunkIndex=" + chunk._chunkIndex +
                " | chunkType=" + chunk.ChunkType +
                " | offset=" + offsetLength.Offset +
                " | size=" + offsetLength.Length);
        }

        Console.WriteLine("PACKAGE_DIAGNOSTIC_CROSS_READER_MATCHES:");
        foreach (var candidate in packageCandidates.OrderBy(item => item.Reader.Name, StringComparer.OrdinalIgnoreCase)
                     .ThenBy(item => item.TocIndex))
        {
            foreach (var reader in readers)
            {
                var chunkIds = reader.TocResource.ChunkIds;
                for (var index = 0; index < chunkIds.Length; index++)
                {
                    if (chunkIds[index].ChunkId != candidate.PackageId.id)
                        continue;

                    var offsetLength = reader.TocResource.ChunkOffsetLengths[index];
                    Console.WriteLine(
                        "PACKAGE_DIAGNOSTIC_CROSS_MATCH: packageId=0x" + candidate.PackageId.id.ToString("X16") +
                        " | sourceReader=" + candidate.Reader.Name +
                        " | foundReader=" + reader.Name +
                        " | tocIndex=" + index +
                        " | chunkIndex=" + chunkIds[index]._chunkIndex +
                        " | chunkType=" + chunkIds[index].ChunkType +
                        " | offset=" + offsetLength.Offset +
                        " | size=" + offsetLength.Length);
                }
            }
        }

        Console.WriteLine("PACKAGE_DIAGNOSTIC_CONTAINER_HEADERS:");
        foreach (var reader in mapReaders)
        {
            try
            {
                var headerChunkType = reader.Game >= EGame.GAME_UE5_0
                    ? (byte)EIoChunkType5.ContainerHeader
                    : (byte)EIoChunkType.ContainerHeader;
                var headerChunk = reader.TocResource.ChunkIds.FirstOrDefault(chunk => chunk.ChunkType == headerChunkType);
                if (headerChunk.ChunkType == headerChunkType)
                    TraceContainerHeaderLayout(reader.Read(headerChunk), reader.Name);

                var header = reader.ContainerHeader;
                if (header is null)
                {
                    Console.WriteLine("PACKAGE_DIAGNOSTIC_HEADER: " + reader.Name + " | NULL");
                    continue;
                }

                var softReferences = header.SoftPackageReferences;
                Console.WriteLine(
                    "PACKAGE_DIAGNOSTIC_HEADER: " + reader.Name +
                    " | containerId=0x" + header.ContainerId.Id.ToString("X16") +
                    " | version=" + header.Version +
                    " | packageIds=" + (header.PackageIds?.Length ?? -1) +
                    " | storeEntries=" + (header.StoreEntries?.Length ?? -1) +
                    " | optionalPackageIds=" + (header.OptionalSegmentPackageIds?.Length ?? -1) +
                    " | optionalStoreEntries=" + (header.OptionalSegmentStoreEntries?.Length ?? -1) +
                    " | nameMap=" + (header.ContainerNameMap?.Length ?? -1) +
                    " | localized=" + (header.LocalizedPackages?.Length ?? -1) +
                    " | redirects=" + (header.PackageRedirects?.Length ?? -1) +
                    " | hasSoftPackageReferences=" + softReferences.bContainsSoftPackageReferences +
                    " | softPackageIds=" + (softReferences.PackageIds?.Length ?? -1) +
                    " | softPackageIndices=" + (softReferences.PackageIndices?.Length ?? -1));
            }
            catch (Exception ex)
            {
                Console.WriteLine("PACKAGE_DIAGNOSTIC_HEADER_ERROR: " + reader.Name);
                Console.WriteLine(ex.ToString());
            }
        }

        var diagnosticCandidate = packageCandidates
            .OrderByDescending(item => item.Reader.ReadOrder)
            .First();

        Console.WriteLine(
            "PACKAGE_DIAGNOSTIC_TARGET: " + diagnosticCandidate.Reader.Name +
            " | PackageId=0x" + diagnosticCandidate.PackageId.id.ToString("X16") +
            " | tocIndex=" + diagnosticCandidate.TocIndex +
            " | indexedPath=" + diagnosticCandidate.IndexedPath);

        Console.WriteLine(
            "PACKAGE_DIAGNOSTIC_ENTRY: " + diagnosticCandidate.File.Path +
            " | chunkId=0x" + diagnosticCandidate.File.ChunkId.ChunkId.ToString("X16") +
            " | chunkIndex=" + diagnosticCandidate.File.ChunkId._chunkIndex +
            " | chunkType=" + diagnosticCandidate.File.ChunkId.ChunkType +
            " | offset=" + diagnosticCandidate.File.Offset +
            " | size=" + diagnosticCandidate.File.Size +
            " | encrypted=" + diagnosticCandidate.File.IsEncrypted);

        try
        {
            var rawPackageBytes = diagnosticCandidate.File.Read();
            var firstPackageBytes = rawPackageBytes.AsSpan(0, Math.Min(64, rawPackageBytes.Length));
            var firstPackageU32 = rawPackageBytes.Length >= sizeof(uint)
                ? BitConverter.ToUInt32(rawPackageBytes, 0)
                : uint.MaxValue;
            Console.WriteLine(
                "PACKAGE_DIAGNOSTIC_RAW: length=" + rawPackageBytes.Length +
                " | firstU32=0x" + firstPackageU32.ToString("X8") +
                " | first64=" + Convert.ToHexString(firstPackageBytes));
        }
        catch (Exception ex)
        {
            Console.WriteLine("PACKAGE_DIAGNOSTIC_RAW_READ: FAIL");
            Console.WriteLine(ex.ToString());
        }

        try
        {
            var diagnosticPackage = provider.LoadPackage(diagnosticCandidate.File);
            Console.WriteLine(
                "PACKAGE_DIAGNOSTIC_LOAD: SUCCESS" +
                " | type=" + diagnosticPackage.GetType().FullName);

            if (diagnosticPackage is IoPackage diagnosticIoPackage)
            {
                Console.WriteLine("PACKAGE_DIAGNOSTIC_NAME: " + diagnosticIoPackage.Name);
                Console.WriteLine("PACKAGE_DIAGNOSTIC_EXPORTS: " + diagnosticIoPackage.ExportMap.Length);
            }
        }
        catch (Exception ex)
        {
            Console.WriteLine("PACKAGE_DIAGNOSTIC_LOAD: FAIL");
            Console.WriteLine("PACKAGE_DIAGNOSTIC_EXCEPTION_BEGIN");
            Console.WriteLine(ex.ToString());
            Console.WriteLine("PACKAGE_DIAGNOSTIC_EXCEPTION_END");
        }

        Console.WriteLine("Package diagnostic complete. HLOD image export intentionally skipped.");
        return;
    }

    IPackage? selectedPackage = null;
    IoPackage? selectedIoPackage = null;
    FIoStoreEntry? selectedMapFile = null;

    foreach (var candidate in packageCandidates.OrderByDescending(item => item.Reader.ReadOrder))
    {
        Console.WriteLine(
            "MAP_PACKAGE_CANDIDATE: " + candidate.Reader.Name +
            " | PackageId=0x" + candidate.PackageId.id.ToString("X16") +
            " | readOrder=" + candidate.Reader.ReadOrder +
            " | tocIndex=" + candidate.TocIndex +
            " | indexedPath=" + candidate.IndexedPath +
            " | loadPath=" + candidate.File.Path);

        try
        {
            var candidatePackage = provider.LoadPackage(candidate.File);
            if (candidatePackage is not IoPackage candidateIoPackage)
            {
                Console.WriteLine("CANDIDATE_PACKAGE_TYPE: " + candidatePackage.GetType().FullName);
                continue;
            }

            var hasHlodTextures = Enumerable.Range(0, candidateIoPackage.ExportMap.Length)
                .Select(index => candidateIoPackage.CreateFNameFromMappedName(candidateIoPackage.ExportMap[index].ObjectName).Text)
                .Any(name =>
                    name.StartsWith(tilePrefix, StringComparison.OrdinalIgnoreCase) &&
                    name.EndsWith(tileSuffix, StringComparison.OrdinalIgnoreCase));

            Console.WriteLine("CANDIDATE_PACKAGE_NAME: " + candidateIoPackage.Name);
            Console.WriteLine("CANDIDATE_EXPORTS: " + candidateIoPackage.ExportMap.Length);
            Console.WriteLine("CANDIDATE_HAS_HLOD_BASECOLOR: " + hasHlodTextures);
            if (!hasHlodTextures)
                continue;

            selectedPackage = candidatePackage;
            selectedIoPackage = candidateIoPackage;
            selectedMapFile = candidate.File;
            break;
        }
        catch (Exception ex)
        {
            Console.WriteLine("CANDIDATE_LOAD_ERROR: " + ex.GetType().Name + " | " + ex.Message);
        }
    }

    if (selectedPackage is null || selectedIoPackage is null || selectedMapFile is null)
        throw new InvalidOperationException("None of the base packages in the five map-split containers contained the expected HLOD BaseColor exports. See MAP_PACKAGE_INDEX_ENTRY and CANDIDATE_PACKAGE_NAME diagnostics.");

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
