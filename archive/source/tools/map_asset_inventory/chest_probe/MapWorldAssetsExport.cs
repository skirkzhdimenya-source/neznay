using System.Buffers.Binary;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports.Engine;
using CUE4Parse.UE4.Assets.Exports.Texture;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse_Conversion;
using CUE4Parse_Conversion.Options;
using Newtonsoft.Json;

const ulong defaultKeyVirtualAddress = 0x10A8249F8;
const int defaultKeyLength = 32;
const string defaultKeyValidationContainer = "pakchunk0-extern-iosclient.utoc";
const string excludedVersionToken = "1.0.0.33-001";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var outputRoot = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "ui_map_resources_expanded");
var miniMapMarkerOnly = args.Any(value => value.Equals("--minimap-marker-only", StringComparison.OrdinalIgnoreCase));
var bigMapPointerTexturesOnly = args.Any(value => value.Equals("--bigmap-pointer-textures-only", StringComparison.OrdinalIgnoreCase));
var bigMapPointerTextureNames = new[] { "bg_map_prompt_06", "Img_BigMap_Select_1", "img_map_zhizhen" };

if (miniMapMarkerOnly && bigMapPointerTexturesOnly)
    throw new ArgumentException("Choose only one focused export mode.");

RequireDirectory(pakRoot, "PersistentDownloadDir Paks root");
RequireDirectory(playCoverPakRoot, "PlayCover Paks root");
RequireFile(binaryPath, "SilverPalaceClient executable");
RequireFile(aesFile, "342-entry AES mapping file");

var keyMatches = Regex.Matches(
    File.ReadAllText(aesFile),
    @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$");

var keys = keyMatches.Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value))
    .ToArray();

if (keys.Length != 342 ||
    keys.Select(key => key.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 342)
{
    throw new InvalidDataException(
        "AES validation failed: expected 342 unique GUID mappings, found " +
        keys.Length + " entries and " +
        keys.Select(key => key.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() + " unique GUIDs.");
}

var sources = new List<ArchiveSource>();

AddSource("PlayCover global", playCoverPakRoot, "global.utoc");
AddSource("Main World split 8ab", pakRoot, Path.Combine("Normal-1.0.0.1-001", "pakchunk8ab-mapswpsp_ow_main_two_and_three-iosclient.utoc"));
AddSource("Main World split 10", pakRoot, Path.Combine("Normal-1.0.0.1-005", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc"));
AddSource("Main World map package", pakRoot, Path.Combine("Normal-1.0.0.1-005", "pakchunk13-mapswp-iosclient.utoc"));
AddSource("Main World split 11", pakRoot, Path.Combine("Normal-1.0.0.1-006", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.utoc"));
AddSource("Main World split 8aa", pakRoot, Path.Combine("Normal-1.0.0.1-008", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient.utoc"));
AddSource("Main World split 8ad", pakRoot, Path.Combine("Normal-1.0.0.1-009", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.utoc"));
AddSource("Main World split 8ae", pakRoot, Path.Combine("Normal-1.0.0.1-010", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.utoc"));
AddSource("Main World split 8ac", pakRoot, Path.Combine("Normal-1.0.0.1-011", "pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.utoc"));
AddSource("UI icon resources", pakRoot, Path.Combine("Normal-1.0.0.1-002", "pakchunk1-loaduiicon-iosclient.utoc"));
AddSource("UI sprite resources", pakRoot, Path.Combine("Normal-1.0.0.1-003", "pakchunk1-loaduisprites-iosclient.utoc"));
AddSource("UIJSON PlayCover", playCoverPakRoot, "pakchunk0-uijson-iosclient.pak");
AddSource("UIJSON BaseSpecial 1.0.0.10", pakRoot, Path.Combine("BaseSpecial-1.0.0.10-001", "pakchunk0-uijson-iosclient_1_p.pak"));
AddSource("UIJSON BaseSpecial 1.0.0.20", pakRoot, Path.Combine("BaseSpecial-1.0.0.20-001", "pakchunk0-uijson-iosclient_8_p.pak"));
AddSource("TableData PlayCover", playCoverPakRoot, "pakchunk0-tabledata-iosclient.pak");
AddSource("Project PAK PlayCover", playCoverPakRoot, "pakchunk0-project-iosclient.pak");
AddSource("LogicRes PlayCover", playCoverPakRoot, "pakchunk0-logicres-iosclient.utoc");
AddSource("Extern PlayCover", playCoverPakRoot, "pakchunk0-extern-iosclient.utoc");

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;

foreach (var source in sources)
    provider.RegisterVfs(source.FullPath);

var initialMounts = provider.Mount();
var mountedByNamedKeys = 0;
var keyErrors = new List<string>();

foreach (var key in keys)
{
    try
    {
        mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));
    }
    catch (Exception exception)
    {
        keyErrors.Add(key.Guid + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var zeroGuid = new FGuid(0);
var defaultKeyBytes = ReadStaticKey(binaryPath, defaultKeyVirtualAddress, defaultKeyLength);
if (defaultKeyBytes.Length != defaultKeyLength || defaultKeyBytes.All(value => value == 0))
    throw new InvalidDataException("The embedded zero-GUID Default key material is empty or invalid.");

var defaultKeyHex = Convert.ToHexString(defaultKeyBytes);
var defaultKeyFingerprint = Convert.ToHexString(SHA256.HashData(defaultKeyBytes));
CryptographicOperations.ZeroMemory(defaultKeyBytes);

var defaultKeyTargetPath = NormalizePath(Path.Combine(playCoverPakRoot, defaultKeyValidationContainer));
var defaultKeyReaders = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .Where(reader => NormalizePath(reader.Path).Equals(defaultKeyTargetPath, StringComparison.OrdinalIgnoreCase))
    .ToArray();

if (defaultKeyReaders.Length != 1)
    throw new InvalidOperationException("Expected exactly one registered reader for the Default-key validation container; found " + defaultKeyReaders.Length + ".");

var defaultKeyReader = defaultKeyReaders[0];
if (!defaultKeyReader.IsEncrypted || defaultKeyReader.EncryptionKeyGuid != zeroGuid || !defaultKeyReader.HasDirectoryIndex)
    throw new InvalidOperationException("The exact Extern UTOC does not have the expected encrypted zero-GUID directory index.");

var defaultKeyValidated = defaultKeyReader.TestAesKey(new FAesKey(defaultKeyHex));
if (!defaultKeyValidated)
    throw new InvalidOperationException("The embedded Default key failed validation against the exact Extern UTOC.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, new FAesKey(defaultKeyHex));
provider.Mount();

var mountedReaders = provider.MountedVfs.ToArray();
var unloadedReaders = provider.UnloadedVfs.ToArray();
var mountedPaths = new HashSet<string>(
    mountedReaders.Select(reader => NormalizePath(reader.Path)),
    StringComparer.OrdinalIgnoreCase);

var outputReportPath = Path.Combine(outputRoot, "MapWorldAssetsExport_Report.txt");
var report = new StringBuilder();
var targetFiles = new List<(string Source, GameFile File)>();
var targetPackagePattern = new Regex(
    @"(?i)(/UI/Common/Atlas/Icon/BigMap/|/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/|/UI/Common/Atlas/Sprites/(?:MainModule/)?MainModule_BigWorld/BW_SmallMap/MiniMap/|/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap(?:_2K)?/|/Configs/Data/DT_POITaskRegion\.uasset$|/WorldSubRegion/(DA_WorldSubRegionSystemDataAsset|DT_WorldSubRegionDataTable)\.uasset$|/DungeonSubLevel/\d+/DA_RegionData_\d+\.uasset$|/WPSewerSubLevel/\d+/DA_SewerRegionData_\d+\.uasset$|/EnvRes/Blueprints/BP_LFRegion\.uasset$|/Textures/GlobalMap/(T_SatMap_D|T_NewLandscapeWeight_Mask)\.uasset$|/(DT|DA|BP)_[^/]*(Task|POI|Region|World|Map|Quest|Mission|Unlock|OpenWorld|Activity|Chapter|Area|City|Localization|Language)[^/]*\.uasset$)",
    RegexOptions.Compiled | RegexOptions.IgnoreCase);

Add(report, "SILVER PALACE TARGETED MAP WORLD ASSET EXPORT");
Add(report, "=============================================");
Add(report, "Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add(report, "Source containers: " + sources.Count);
Add(report, "Initial mounts: " + initialMounts);
Add(report, "VFS mounted by named GUID keys: " + mountedByNamedKeys);
Add(report, "Default key fingerprint SHA-256: " + defaultKeyFingerprint);
Add(report, "Exact Extern UTOC Default-key validation: " + (defaultKeyValidated ? "PASS" : "FAIL"));
Add(report, "VFS mounted by zero-GUID Default key: " + mountedByDefaultKey);
Add(report, "Mounted VFS: " + mountedReaders.Length);
Add(report, "Unloaded VFS: " + unloadedReaders.Length);
Add(report, "Indexed files: " + provider.Files.Count);
Add(report, "MiniMap marker-only mode: " + miniMapMarkerOnly);
Add(report, "BigMap pointer textures-only mode: " + bigMapPointerTexturesOnly);
Add(report, "");

Add(report, "MOUNTED SOURCE STATUS");
Add(report, "---------------------");
foreach (var source in sources)
{
    var reader = mountedReaders.Concat(unloadedReaders).FirstOrDefault(candidate =>
        NormalizePath(candidate.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase));
    Add(report,
        "SOURCE: " + source.Label +
        " | registered=" + (reader is not null) +
        " | mounted=" + mountedPaths.Contains(source.FullPath) +
        " | files=" + (reader?.FileCount ?? 0) +
        " | path=" + source.FullPath);
}
Add(report, "");

Add(report, "TARGET PACKAGE PATHS");
Add(report, "--------------------");

foreach (var source in sources)
{
    var reader = mountedReaders.FirstOrDefault(candidate =>
        NormalizePath(candidate.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase));
    if (reader is null)
        continue;

    var matches = reader.Files.Values
        .Where(file => targetPackagePattern.IsMatch(file.Path))
        .Where(file => !bigMapPointerTexturesOnly || IsBigMapPointerTexturePath(file.Path))
        .Where(file => !miniMapMarkerOnly ||
            file.Path.Contains("/MainModule_BigWorld/BW_SmallMap/MiniMap/", StringComparison.OrdinalIgnoreCase) ||
            file.Path.Contains("/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/", StringComparison.OrdinalIgnoreCase) ||
            file.Path.Contains("/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap_2K/", StringComparison.OrdinalIgnoreCase))
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    Add(report, "SOURCE_TARGETS: " + source.Label + " | count=" + matches.Length);
    foreach (var file in matches)
    {
        Add(report,
            "TARGET_FILE: " + file.Extension +
            " | size=" + file.Size +
            " | encrypted=" + file.IsEncrypted +
            " | source=" + reader.Name +
            " | path=" + file.Path);

        if (file.IsUePackage)
            targetFiles.Add((source.Label, file));
    }
}
Add(report, "");

if (bigMapPointerTexturesOnly)
{
    foreach (var textureName in bigMapPointerTextureNames)
    {
        var matchingPackages = targetFiles
            .Where(item => AssetNameFromPath(item.File.Path).Equals(textureName, StringComparison.OrdinalIgnoreCase))
            .ToArray();
        Add(report, "BIGMAP_POINTER_PACKAGE: " + textureName +
            " | packages=" + matchingPackages.Length +
            " | sources=" + string.Join("; ", matchingPackages.Select(item => item.Source).Distinct(StringComparer.OrdinalIgnoreCase)));
    }
}

Directory.CreateDirectory(outputRoot);

var textureExports = new List<(string Source, string Package, string Export, UTexture2D Texture)>();
var targetDataTables = 0;
var packageErrors = 0;
var objectJsonExports = 0;

Add(report, "TARGET PACKAGE LOADS");
Add(report, "--------------------");

foreach (var target in targetFiles
    .GroupBy(item => item.Source + "|" + item.File.Path, StringComparer.OrdinalIgnoreCase)
    .Select(group => group.First())
    .OrderBy(item => item.File.Path, StringComparer.OrdinalIgnoreCase))
{
    try
    {
        var package = provider.LoadPackage(target.File);
        Add(report,
            "PACKAGE: " + package.Name +
            " | source=" + target.Source +
            " | exports=" + package.ExportMapLength +
            " | imports=" + package.ImportMapLength);

        foreach (var export in package.GetExports())
        {
            var className = export.Class?.Name.Text ?? export.ExportType;
            Add(report, "  EXPORT: " + className + " | " + export.Name + " | object=" + export.GetType().Name);

            if (export is UTexture2D texture)
            {
                Add(report,
                    "  TEXTURE_META: " + texture.Name +
                    " | width=" + texture.PlatformData.SizeX +
                    " | height=" + texture.PlatformData.SizeY +
                    " | format=" + texture.Format);

                textureExports.Add((target.Source, package.Name, texture.Name, texture));
            }

            if (export is UDataTable dataTable)
            {
                var rowCount = dataTable.RowMap?.Count ?? 0;
                Add(report, "  DATATABLE: " + dataTable.Name + " | rowStruct=" + dataTable.RowStructName + " | rows=" + rowCount);

                if (rowCount > 0)
                {
                    try
                    {
                        var jsonPath = Path.Combine(outputRoot, SafeName(package.Name + "_" + dataTable.Name) + ".json");
                        File.WriteAllText(jsonPath, JsonConvert.SerializeObject(dataTable, Formatting.Indented), new UTF8Encoding(false));
                        Add(report, "  DATATABLE_JSON: " + jsonPath);
                        targetDataTables++;
                    }
                    catch (Exception exception)
                    {
                        Add(report, "  DATATABLE_JSON_ERROR: " + dataTable.Name + " | " + exception.GetType().Name + ": " + exception.Message);
                    }
                }
            }

            var isDataAssetExport =
                className.Contains("DataAsset", StringComparison.OrdinalIgnoreCase) ||
                export.GetType().Name.Contains("DataAsset", StringComparison.OrdinalIgnoreCase);

            if (export.Name.StartsWith("Default__", StringComparison.OrdinalIgnoreCase) ||
                isDataAssetExport)
            {
                try
                {
                    var jsonPath = Path.Combine(outputRoot, SafeName(package.Name + "_" + export.Name) + ".json");
                    File.WriteAllText(jsonPath, JsonConvert.SerializeObject(export, Formatting.Indented), new UTF8Encoding(false));
                    Add(report, "  OBJECT_JSON: " + jsonPath);
                    objectJsonExports++;
                }
                catch (Exception exception)
                {
                    Add(report, "  OBJECT_JSON_ERROR: " + export.Name + " | " + exception.GetType().Name + ": " + exception.Message);
                }
            }
        }
    }
    catch (Exception exception)
    {
        packageErrors++;
        Add(report, "PACKAGE_LOAD_ERROR: " + target.File.Path + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

Directory.CreateDirectory(outputRoot);
var manifest = new StringBuilder();
manifest.AppendLine("Source,Package,Export,Width,Height,PixelFormat");
foreach (var item in textureExports
    .GroupBy(item => item.Package + "|" + item.Export, StringComparer.OrdinalIgnoreCase)
    .Select(group => group.First()))
{
    manifest.AppendLine(string.Join(",",
        Csv(item.Source),
        Csv(item.Package),
        Csv(item.Export),
        item.Texture.PlatformData.SizeX.ToString(CultureInfo.InvariantCulture),
        item.Texture.PlatformData.SizeY.ToString(CultureInfo.InvariantCulture),
        Csv(item.Texture.Format.ToString())));
}

var manifestPath = Path.Combine(outputRoot, "MapWorldAssets_Manifest.csv");
File.WriteAllText(manifestPath, manifest.ToString(), new UTF8Encoding(false));

var exportSession = new ExportSession();
foreach (var item in textureExports
    .GroupBy(item => item.Package + "|" + item.Export, StringComparer.OrdinalIgnoreCase)
    .Select(group => group.First()))
{
    exportSession.Add(item.Texture);
}

var exportResultCount = 0;
var successfulExports = 0;
var successfulBigMapPointerTextureExports = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
var bigMapPointerFailures = new List<string>();

if (textureExports.Count > 0)
{
    var exportResults = await exportSession.RunAsync(outputRoot, new ExportOptions(exportMaterials: false));
    exportResultCount = exportResults.Count;
    successfulExports = exportResults.Count(result => result.Success);

    foreach (var result in exportResults)
    {
        Add(report, "EXPORT_RESULT: " + result.Success + " | " + result.ObjectPath);
        if (result.Success)
        {
            var resultFiles = result.DiskFilePaths is null ? string.Empty : string.Join(" ", result.DiskFilePaths);
            var resultIdentity = result.ObjectPath + " " + resultFiles;
            foreach (var textureName in bigMapPointerTextureNames)
            {
                if (resultIdentity.Contains(textureName, StringComparison.OrdinalIgnoreCase))
                    successfulBigMapPointerTextureExports.Add(textureName);
            }
        }
        if (result.DiskFilePaths is not null)
        {
            foreach (var filePath in result.DiskFilePaths)
                Add(report, "EXPORTED_FILE: " + filePath);
        }
        if (result.Error is not null)
            Add(report, "EXPORT_ERROR: " + result.Error);
    }
}

if (bigMapPointerTexturesOnly)
{
    foreach (var textureName in bigMapPointerTextureNames)
    {
        var packageFound = targetFiles.Any(item =>
            AssetNameFromPath(item.File.Path).Equals(textureName, StringComparison.OrdinalIgnoreCase));
        var textureFound = textureExports.Any(item =>
            item.Export.Equals(textureName, StringComparison.OrdinalIgnoreCase));
        var pngFound = successfulBigMapPointerTextureExports.Contains(textureName);

        if (!packageFound) bigMapPointerFailures.Add(textureName + ": package not found in selected UI sources");
        if (!textureFound) bigMapPointerFailures.Add(textureName + ": Texture2D export not found");
        if (!pngFound) bigMapPointerFailures.Add(textureName + ": successful PNG export not confirmed");

        Add(report, "BIGMAP_POINTER_TEXTURE_STATUS: " + textureName +
            " | package=" + packageFound +
            " | Texture2D=" + textureFound +
            " | PNG=" + pngFound);
    }
}

Add(report, "");
Add(report, "TEXTURE EXPORT SUMMARY");
Add(report, "----------------------");
Add(report, "Texture2D objects found: " + textureExports.Count);
Add(report, "PNG export results: " + exportResultCount);
Add(report, "Successful PNG exports: " + successfulExports);
Add(report, "Failed PNG exports: " + (exportResultCount - successfulExports));
Add(report, "DataTables with JSON dumps: " + targetDataTables);
Add(report, "Other object JSON dumps: " + objectJsonExports);
Add(report, "Package load errors: " + packageErrors);
if (bigMapPointerTexturesOnly)
{
    Add(report, "BigMap pointer texture verification: " + (bigMapPointerFailures.Count == 0 ? "PASS" : "FAIL"));
    foreach (var failure in bigMapPointerFailures)
        Add(report, "BIGMAP_POINTER_TEXTURE_FAILURE: " + failure);
}
Add(report, "Manifest: " + manifestPath);
Add(report, "Output directory: " + outputRoot);

Add(report, "");
Add(report, "END OF TARGETED MAP WORLD ASSET EXPORT");

File.WriteAllText(outputReportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Targeted map-world asset export complete.");
Console.WriteLine("Default key validation: " + (defaultKeyValidated ? "PASS" : "FAIL"));
Console.WriteLine("Mounted VFS: " + mountedReaders.Length);
Console.WriteLine("Indexed files: " + provider.Files.Count);
Console.WriteLine("Target packages: " + targetFiles.Count);
Console.WriteLine("Texture2D objects: " + textureExports.Count);
Console.WriteLine("PNG export results: " + exportResultCount);
Console.WriteLine("Successful PNG exports: " + successfulExports);
Console.WriteLine("DataTables with JSON dumps: " + targetDataTables);
Console.WriteLine("Other object JSON dumps: " + objectJsonExports);
Console.WriteLine("Package load errors: " + packageErrors);
Console.WriteLine("Report: " + outputReportPath);
Console.WriteLine("Output: " + outputRoot);
if (bigMapPointerTexturesOnly && bigMapPointerFailures.Count > 0)
    throw new InvalidDataException("One or more required BigMap pointer textures were not fully exported. See " + outputReportPath);

void AddSource(string label, string root, string relativePath)
{
    if (bigMapPointerTexturesOnly &&
        label != "PlayCover global" &&
        label != "UI icon resources" &&
        label != "UI sprite resources" &&
        label != "Extern PlayCover")
        return;

    var fullPath = NormalizePath(Path.Combine(root, relativePath));
    RequireFile(fullPath, label);

    if (fullPath.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase))
        throw new InvalidOperationException("Excluded content token detected in selected source.");

    if (fullPath.EndsWith(".utoc", StringComparison.OrdinalIgnoreCase))
        RequireFile(Path.ChangeExtension(fullPath, ".ucas"), label + " sibling UCAS");

    sources.Add(new ArchiveSource(label, fullPath));
}

static long ResolveMachOFileOffset(string path, ulong virtualAddress, int length)
{
    using var stream = File.OpenRead(path);
    using var reader = new BinaryReader(stream);

    if (stream.Length < 32)
        throw new InvalidDataException("Mach-O header is truncated.");

    var header = reader.ReadBytes(32);
    if (BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(0, 4)) != 0xFEEDFACF)
        throw new InvalidDataException("Expected a little-endian 64-bit Mach-O image.");

    var commandCount = BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(16, 4));
    var commandBytes = BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(20, 4));
    var commandStart = 32L;

    if (commandStart + commandBytes > stream.Length)
        throw new InvalidDataException("Mach-O load-command area exceeds file size.");

    for (uint i = 0; i < commandCount; i++)
    {
        stream.Position = commandStart;
        var prefix = reader.ReadBytes(8);
        if (prefix.Length != 8)
            throw new InvalidDataException("Truncated Mach-O load command.");

        var command = BinaryPrimitives.ReadUInt32LittleEndian(prefix.AsSpan(0, 4));
        var commandSize = BinaryPrimitives.ReadUInt32LittleEndian(prefix.AsSpan(4, 4));

        if (commandSize < 8 || commandStart + commandSize > stream.Length)
            throw new InvalidDataException("Invalid Mach-O load-command size.");

        if (command == 0x19 && commandSize >= 72)
        {
            stream.Position = commandStart;
            var segment = reader.ReadBytes(72);
            var vmAddress = BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(24, 8));
            var vmSize = BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(32, 8));
            var fileOffset = BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(40, 8));
            var fileSize = BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(48, 8));

            var requestedEnd = checked(virtualAddress + (ulong)length);
            if (virtualAddress >= vmAddress &&
                requestedEnd <= checked(vmAddress + fileSize) &&
                requestedEnd <= checked(vmAddress + vmSize) &&
                fileOffset + (virtualAddress - vmAddress) + (ulong)length <= (ulong)stream.Length)
            {
                return checked((long)(fileOffset + virtualAddress - vmAddress));
            }
        }

        commandStart += commandSize;
    }

    throw new InvalidDataException("No file-backed Mach-O segment contains VA 0x" + virtualAddress.ToString("X") + ".");
}

static byte[] ReadStaticKey(string path, ulong virtualAddress, int length)
{
    var offset = ResolveMachOFileOffset(path, virtualAddress, length);
    using var stream = File.OpenRead(path);
    stream.Position = offset;
    var bytes = new byte[length];
    stream.ReadExactly(bytes);
    return bytes;
}

static bool IsBigMapPointerTexturePath(string path)
{
    var normalized = path.Replace('\\', '/');
    return normalized.EndsWith("/UI/Common/Atlas/Icon/BigMap/bg_map_prompt_06.uasset", StringComparison.OrdinalIgnoreCase) ||
           normalized.EndsWith("/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Select_1.uasset", StringComparison.OrdinalIgnoreCase) ||
           normalized.EndsWith("/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_zhizhen.uasset", StringComparison.OrdinalIgnoreCase);
}

static string AssetNameFromPath(string path) =>
    Path.GetFileNameWithoutExtension(path.Replace('\\', '/'));

static string NormalizePath(string path) => Path.GetFullPath(path);

static string SafeName(string value) =>
    Regex.Replace(value.Replace('/', '_').Replace('\\', '_'), @"[^A-Za-z0-9._-]+", "_");

static string Csv(string value) => "\"" + value.Replace("\"", "\"\"") + "\"";

static void RequireFile(string path, string label)
{
    if (!File.Exists(path))
        throw new FileNotFoundException(label + " not found", path);
}

static void RequireDirectory(string path, string label)
{
    if (!Directory.Exists(path))
        throw new DirectoryNotFoundException(label + " not found: " + path);
}

static void Add(StringBuilder builder, string value = "")
{
    builder.AppendLine(value);
}

sealed record ArchiveSource(string Label, string FullPath);
