using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.VirtualFileSystem;

const ulong defaultKeyVirtualAddress = 0x10A8249F8;
const int defaultKeyLength = 32;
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
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "map_ui_configs_by_container");
var miniMapMarkerOnly = args.Any(value => value.Equals("--minimap-marker-only", StringComparison.OrdinalIgnoreCase));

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

foreach (var key in keys)
    mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));

var keyBytes = ReadStaticKey(binaryPath, defaultKeyVirtualAddress, defaultKeyLength);
if (keyBytes.Length != defaultKeyLength || keyBytes.All(value => value == 0))
    throw new InvalidDataException("Embedded Default key material is empty or invalid.");

var keyHex = Convert.ToHexString(keyBytes);
var keyFingerprint = Convert.ToHexString(SHA256.HashData(keyBytes));
CryptographicOperations.ZeroMemory(keyBytes);

var zeroGuid = new FGuid(0);
var expectedExtern = NormalizePath(Path.Combine(playCoverPakRoot, "pakchunk0-extern-iosclient.utoc"));
var defaultReaders = provider.MountedVfs.Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .Where(reader => NormalizePath(reader.Path).Equals(expectedExtern, StringComparison.OrdinalIgnoreCase))
    .ToArray();

if (defaultReaders.Length != 1)
    throw new InvalidOperationException("Expected exactly one registered Extern UTOC; found " + defaultReaders.Length + ".");

var defaultReader = defaultReaders[0];
if (!defaultReader.IsEncrypted || defaultReader.EncryptionKeyGuid != zeroGuid || !defaultReader.HasDirectoryIndex)
    throw new InvalidOperationException("Extern UTOC does not match the expected encrypted zero-GUID container.");

var defaultKeyValidated = defaultReader.TestAesKey(new FAesKey(keyHex));
if (!defaultKeyValidated)
    throw new InvalidOperationException("Embedded Default key failed validation against Extern UTOC.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, new FAesKey(keyHex));
provider.Mount();

Directory.CreateDirectory(outputRoot);

var relevantFiles = provider.Files.Values
    .Where(file => file.Extension.Equals("json", StringComparison.OrdinalIgnoreCase))
    .Where(file => IsTargetUiJson(file.Path, miniMapMarkerOnly))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var candidateAssets = provider.Files.Values
    .Where(file => file.Extension.Equals("uasset", StringComparison.OrdinalIgnoreCase))
    .Where(file =>
        file.Path.Contains("/CommonSubModule/MapUI/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/MainModule_BigWorld/BW_SmallMap/MiniMap/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap_2K/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/Atlas/Icon/BigMap/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/Textures/GlobalMap/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.EndsWith("/T_SatMap_D.uasset", StringComparison.OrdinalIgnoreCase) ||
        file.Path.EndsWith("/T_NewLandscapeWeight_Mask.uasset", StringComparison.OrdinalIgnoreCase))
    .Where(file => !miniMapMarkerOnly ||
        file.Path.Contains("/MainModule_BigWorld/BW_SmallMap/MiniMap/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/", StringComparison.OrdinalIgnoreCase) ||
        file.Path.Contains("/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap_2K/", StringComparison.OrdinalIgnoreCase))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var report = new StringBuilder();
Add(report, "SILVER PALACE CURRENT MAP UI CONFIG EXPORT");
Add(report, "==========================================");
Add(report, "Read-only extraction from installed game containers.");
Add(report, "No process attachment, memory read, injection, patch, or game-file write.");
Add(report, "Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add(report, "AES mappings loaded: " + keys.Length + " (key bytes are not printed)");
Add(report, "Initial VFS mounts: " + initialMounts);
Add(report, "VFS mounted by named GUID keys: " + mountedByNamedKeys);
Add(report, "Embedded Default key fingerprint SHA-256: " + keyFingerprint);
Add(report, "Exact Extern UTOC Default-key validation: " + (defaultKeyValidated ? "PASS" : "FAIL"));
Add(report, "VFS mounted by zero-GUID Default key: " + mountedByDefaultKey);
Add(report, "Mounted VFS: " + provider.MountedVfs.Count);
Add(report, "Unloaded VFS: " + provider.UnloadedVfs.Count);
Add(report, "Indexed files: " + provider.Files.Count);
Add(report, "MiniMap marker-only mode: " + miniMapMarkerOnly);
Add(report, "Selected UI JSON files: " + relevantFiles.Length);
Add(report, "Candidate map texture/sprite/widget assets indexed: " + candidateAssets.Length);
Add(report, "");

var csv = new StringBuilder();
csv.AppendLine("SourceContainer,WidgetPath,Bytes,SHA256,AssetNameMatches,SpecialMapReferences");
var savedCount = 0;
var failedCount = 0;

foreach (var file in relevantFiles)
{
    var sourceContainer = file is VfsEntry sourceEntry ? sourceEntry.Vfs.Name : file.GetType().Name;
    try
    {
        var bytes = provider.SaveAsset(file);
        var digest = Convert.ToHexString(SHA256.HashData(bytes));
        var text = Encoding.UTF8.GetString(bytes);
        var relative = file.Path;
        const string marker = "/UI/JSONContent/";
        var markerIndex = relative.IndexOf(marker, StringComparison.OrdinalIgnoreCase);
        if (markerIndex >= 0)
            relative = relative[(markerIndex + marker.Length)..];

        relative = relative.Replace('\\', '/');
        var sourceDirectory = Regex.Replace(sourceContainer, @"[^A-Za-z0-9._-]+", "_");
        var sourceRoot = Path.GetFullPath(Path.Combine(outputRoot, sourceDirectory));
        var destination = Path.GetFullPath(Path.Combine(sourceRoot, relative));
        if (!destination.StartsWith(sourceRoot + Path.DirectorySeparatorChar, StringComparison.Ordinal))
            throw new InvalidOperationException("Resolved output path escaped source directory.");

        Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
        File.WriteAllBytes(destination, bytes);
        savedCount++;

        var assetMatches = new List<string>();
        foreach (var asset in candidateAssets)
        {
            var assetName = Path.GetFileNameWithoutExtension(asset.Path);
            if (assetName.Length >= 5 && text.Contains(assetName, StringComparison.OrdinalIgnoreCase))
            {
                var assetContainer = asset is VfsEntry assetEntry ? assetEntry.Vfs.Name : asset.GetType().Name;
                assetMatches.Add(asset.Path + " [" + assetContainer + "]");
                Add(report, "ASSET_NAME_REFERENCE: " + sourceContainer + " | " + file.Path + " -> " +
                    asset.Path + " | assetContainer=" + assetContainer);
            }
        }

        var specialMatches = Regex.Matches(
                text,
                @"(?i)\b(?:SP_WP_[A-Za-z0-9_]+|T_[A-Za-z0-9_]*(?:Map|Mask)[A-Za-z0-9_]*|Img_BigMap_[A-Za-z0-9_]+|bg_map_[A-Za-z0-9_]+|icon_map_world_[A-Za-z0-9_]+|img_map_[A-Za-z0-9_]+|UMG_MiniMap_(?:Icon|Pointer)(?:_2K)?)\b")
            .Cast<Match>()
            .Select(match => match.Value)
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(value => value, StringComparer.OrdinalIgnoreCase)
            .ToArray();

        foreach (var match in specialMatches)
            Add(report, "MAP_TEXTURE_TOKEN: " + sourceContainer + " | " + file.Path + " -> " + match);

        Add(report, "JSON_EXPORTED: " + sourceContainer + " | " + file.Path + " | bytes=" + bytes.Length +
            " | SHA256=" + digest +
            " | assetNameMatches=" + assetMatches.Count +
            " | specialMapReferences=" + specialMatches.Length);

        csv.AppendLine(string.Join(",",
            Csv(sourceContainer),
            Csv(file.Path),
            bytes.Length.ToString(System.Globalization.CultureInfo.InvariantCulture),
            digest,
            assetMatches.Count.ToString(System.Globalization.CultureInfo.InvariantCulture),
            Csv(string.Join(";", assetMatches.Concat(specialMatches)))));
    }
    catch (Exception exception)
    {
        failedCount++;
        Add(report, "JSON_EXPORT_ERROR: " + sourceContainer + " | " + file.Path + " | " +
            exception.GetType().Name + ": " + exception.Message);
    }
}
Add(report, "");
Add(report, "CANDIDATE MAP TEXTURE / SPRITE ASSETS");
Add(report, "-------------------------------------");
foreach (var asset in candidateAssets)
    Add(report, "ASSET_INDEXED: " +
        (asset is VfsEntry assetEntry ? assetEntry.Vfs.Name : asset.GetType().Name) +
        " | " + asset.Path + " | bytes=" + asset.Size + " | encrypted=" + asset.IsEncrypted);

Add(report, "");
Add(report, "EXPORT SUMMARY");
Add(report, "--------------");
Add(report, "JSON files selected: " + relevantFiles.Length);
Add(report, "JSON files saved: " + savedCount);
Add(report, "JSON files failed: " + failedCount);
Add(report, "Candidate map texture/sprite/widget assets: " + candidateAssets.Length);
Add(report, "Output directory: " + outputRoot);
Add(report, "CSV manifest: " + Path.Combine(outputRoot, "MapUiConfig_Manifest.csv"));
Add(report, "Report: " + Path.Combine(outputRoot, "MapUiConfigExport_Report.txt"));

File.WriteAllText(Path.Combine(outputRoot, "MapUiConfig_Manifest.csv"), csv.ToString(), new UTF8Encoding(false));
File.WriteAllText(Path.Combine(outputRoot, "MapUiConfigExport_Report.txt"), report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Map UI config export complete.");
Console.WriteLine("Default key validation: " + (defaultKeyValidated ? "PASS" : "FAIL"));
Console.WriteLine("Mounted VFS: " + provider.MountedVfs.Count);
Console.WriteLine("Indexed files: " + provider.Files.Count);
Console.WriteLine("Selected/saved/failed JSON: " + relevantFiles.Length + "/" + savedCount + "/" + failedCount);
Console.WriteLine("Candidate map texture/sprite/widget assets: " + candidateAssets.Length);
Console.WriteLine("Output: " + outputRoot);
Console.WriteLine("Report: " + Path.Combine(outputRoot, "MapUiConfigExport_Report.txt"));

bool IsTargetUiJson(string path, bool markerOnly)
{
    if (!path.Contains("/UI/JSONContent/", StringComparison.OrdinalIgnoreCase))
        return false;

    if (markerOnly)
        return path.Contains("/SM_BW_SmallMap/", StringComparison.OrdinalIgnoreCase) ||
               path.Contains("/SM_BW_SmallMap_2K/", StringComparison.OrdinalIgnoreCase);

    return path.Contains("/SubModule_BigMap_2K/", StringComparison.OrdinalIgnoreCase) ||
           path.Contains("/SubModule_MapUI/", StringComparison.OrdinalIgnoreCase) ||
           path.Contains("/SM_BW_SmallMap/", StringComparison.OrdinalIgnoreCase) ||
           path.Contains("/SM_BW_SmallMap_2K/", StringComparison.OrdinalIgnoreCase);
}

void AddSource(string label, string root, string relativePath)
{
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
        throw new InvalidDataException("Expected little-endian 64-bit Mach-O image.");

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
                return checked((long)(fileOffset + virtualAddress - vmAddress));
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

static string NormalizePath(string path) => Path.GetFullPath(path);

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

static string Csv(string value) => "\"" + value.Replace("\"", "\"\"") + "\"";

sealed record ArchiveSource(string Label, string FullPath);