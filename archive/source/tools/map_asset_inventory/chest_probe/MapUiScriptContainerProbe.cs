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

const ulong defaultKeyVirtualAddress = 0x10A8249F8;
const int defaultKeyLength = 32;
const string excludedVersionToken = "1.0.0.33-001";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var outputRoot = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "ui_map_script_container_probe");

RequireDirectory(playCoverPakRoot, "PlayCover Paks root");
RequireFile(binaryPath, "SilverPalaceClient executable");
RequireFile(aesFile, "342-entry AES mapping file");
if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

var sourceSpecs = new[]
{
    (Name: "Project PAK", FileName: "pakchunk0-project-iosclient.pak", ExportAllScriptLike: false),
    (Name: "LogicRes UTOC", FileName: "pakchunk0-logicres-iosclient.utoc", ExportAllScriptLike: false),
    (Name: "Extern UTOC", FileName: "pakchunk0-extern-iosclient.utoc", ExportAllScriptLike: false),
    (Name: "ScriptRelease PAK", FileName: "pakchunk0_scriptrelease-iosclient.pak", ExportAllScriptLike: true),
    (Name: "UIJSON PAK", FileName: "pakchunk0-uijson-iosclient.pak", ExportAllScriptLike: false),
    (Name: "TableData PAK", FileName: "pakchunk0-tabledata-iosclient.pak", ExportAllScriptLike: false)
};

var sourcePaths = sourceSpecs
    .Select(spec => (spec.Name, spec.FileName, spec.ExportAllScriptLike, Path: NormalizePath(Path.Combine(playCoverPakRoot, spec.FileName))))
    .ToArray();

foreach (var source in sourcePaths)
{
    RequireFile(source.Path, source.Name);
    if (source.FileName.EndsWith(".utoc", StringComparison.OrdinalIgnoreCase))
        RequireFile(Path.ChangeExtension(source.Path, ".ucas"), source.Name + " UCAS");
}

var keys = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value))
    .ToArray();

var uniqueGuids = keys.Select(key => key.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count();
if (keys.Length != 342 || uniqueGuids != 342)
    throw new InvalidDataException($"AES validation failed: entries={keys.Length}, unique GUIDs={uniqueGuids}");

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;
foreach (var source in sourcePaths)
    provider.RegisterVfs(source.Path);

var initialMounts = provider.Mount();
var mountedByNamedKeys = 0;
foreach (var key in keys)
    mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));

var defaultKeyBytes = ReadStaticKey(binaryPath, defaultKeyVirtualAddress, defaultKeyLength);
if (defaultKeyBytes.Length != defaultKeyLength || defaultKeyBytes.All(value => value == 0))
    throw new InvalidDataException("Embedded Default key material is empty or invalid.");

var defaultKeyHex = Convert.ToHexString(defaultKeyBytes);
var defaultKeyFingerprint = Convert.ToHexString(SHA256.HashData(defaultKeyBytes));
CryptographicOperations.ZeroMemory(defaultKeyBytes);

var externPath = sourcePaths.Single(source => source.Name == "Extern UTOC").Path;
var externReader = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => NormalizePath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));

if (externReader is null || !externReader.IsEncrypted || externReader.EncryptionKeyGuid != new FGuid(0) || !externReader.HasDirectoryIndex)
    throw new InvalidOperationException("Extern Default-key validation container did not match the expected encrypted zero-GUID UTOC.");

if (!externReader.TestAesKey(new FAesKey(defaultKeyHex)))
    throw new InvalidOperationException("Embedded Default key failed validation against Extern UTOC.");

var zeroGuid = new FGuid(0);
var mountedByDefaultKey = provider.SubmitKey(zeroGuid, new FAesKey(defaultKeyHex));
provider.Mount();

var mountedReaders = provider.MountedVfs.ToArray();
var sourceFiles = sourcePaths.Select(source =>
{
    var reader = mountedReaders.SingleOrDefault(candidate =>
        NormalizePath(candidate.Path).Equals(source.Path, StringComparison.OrdinalIgnoreCase));
    if (reader is null)
        throw new InvalidOperationException(source.Name + " did not mount after Default-key submission: " + source.Path);
    return (Source: source.Name, Reader: reader, ExportAllScriptLike: source.ExportAllScriptLike);
}).ToArray();

var scriptExtensions = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
{
    "lua", "luac", "bytes", "bin", "dat", "script"
};
var textExtensions = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
{
    "json", "txt", "ini", "csv", "uplugin", "uproject"
};
var pathTerms = new[]
{
    "UMG_MapView_Bind",
    "SubModule_MapUI",
    "MapView",
    "MiniMap",
    "MapUI",
    "MapStatus",
    "MapTable",
    "C_MapTable",
    "C_MapRegionInfo_SP",
    "C_MapTile_SP",
    "SPMinimapExtensions",
    "ScriptRelease"
};
var contentTerms = new[]
{
    "UMG_MapView_Bind",
    "SubModule_MapUI",
    "MapView_Bind",
    "UMG_MapView",
    "C_MapTable",
    "C_MapRegionInfo_SP",
    "C_MapTile_SP",
    "CreateMapStatus",
    "GetMapStatus",
    "SetMapCenterPosInWorld",
    "SetPixelSizeRate",
    "SetMapImageOriginSize",
    "USPMapStatus",
    "SPMapView",
    "MapStatusMap"
};
const long maxScanSize = 64L * 1024 * 1024;

var report = new StringBuilder();
Add("SILVER PALACE MAP UI SCRIPT CONTAINER PROBE");
Add("===========================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Source scope: Project PAK + LogicRes UTOC + Extern UTOC + ScriptRelease PAK + UIJSON PAK + TableData PAK");
Add("Version 1.0.0.33 excluded: yes");
Add("Initial mounts: " + initialMounts);
Add("VFS mounted by named GUID keys: " + mountedByNamedKeys);
Add("Default key fingerprint SHA-256: " + defaultKeyFingerprint);
Add("Extern zero-GUID Default-key validation: PASS");
Add("VFS mounted by zero-GUID Default key: " + mountedByDefaultKey);
Add("Mounted VFS: " + mountedReaders.Length);
Add("");

var saved = new List<string>();
var scanErrors = 0;
var scannedScriptFiles = 0;
var scannedTextFiles = 0;
var matchedContentFiles = 0;

foreach (var source in sourceFiles)
{
    Add("SOURCE: " + source.Source + " | " + source.Reader.Path);
    Add("Files: " + source.Reader.Files.Count);

    var extensionCounts = source.Reader.Files.Values
        .GroupBy(file => file.Extension, StringComparer.OrdinalIgnoreCase)
        .OrderBy(group => group.Key, StringComparer.OrdinalIgnoreCase)
        .Select(group => group.Key + "=" + group.Count());
    Add("Extensions: " + string.Join(", ", extensionCounts));

    var files = source.Reader.Files.Values
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    foreach (var file in files)
    {
        if (file.Path.Split('/').Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
            continue;

        var pathMatch = pathTerms.Any(term => file.Path.Contains(term, StringComparison.OrdinalIgnoreCase));
        var scriptLike = scriptExtensions.Contains(file.Extension);
        var textLike = textExtensions.Contains(file.Extension);

        if (!pathMatch && !scriptLike && !textLike)
            continue;

        if (file.Size > maxScanSize)
        {
            if (pathMatch || (source.ExportAllScriptLike && scriptLike))
                Add("SKIP_OVERSIZE: " + source.Source + " | " + file.Path + " | size=" + file.Size);
            continue;
        }

        try
        {
            var bytes = file.Read();
            var contentMatch = false;
            var matchedTerms = Array.Empty<string>();

            if (scriptLike || textLike)
            {
                if (scriptLike)
                    scannedScriptFiles++;
                if (textLike)
                    scannedTextFiles++;

                var text = Encoding.UTF8.GetString(bytes);
                matchedTerms = contentTerms
                    .Where(term => text.Contains(term, StringComparison.OrdinalIgnoreCase))
                    .ToArray();

                if (matchedTerms.Length == 0 && bytes.Length >= 2)
                {
                    var utf16Text = Encoding.Unicode.GetString(bytes);
                    matchedTerms = contentTerms
                        .Where(term => utf16Text.Contains(term, StringComparison.OrdinalIgnoreCase))
                        .ToArray();
                }

                contentMatch = matchedTerms.Length > 0;
            }

            var exportAllScript = source.ExportAllScriptLike && scriptLike;
            if (!pathMatch && !contentMatch && !exportAllScript)
                continue;

            if (contentMatch)
                matchedContentFiles++;

            var reason = string.Join("+", new[]
            {
                pathMatch ? "path" : "",
                contentMatch ? "content" : "",
                exportAllScript ? "scriptrelease-full-export" : ""
            }.Where(value => value.Length > 0));

            var outputName = SafeName(source.Source + "_" + file.Path);
            var outputPath = Path.Combine(outputRoot, outputName);
            Directory.CreateDirectory(outputRoot);
            File.WriteAllBytes(outputPath, bytes);
            saved.Add(outputPath);

            Add("SAVED: " + source.Source + " | " + file.Path + " | ext=" + file.Extension +
                " | bytes=" + bytes.Length + " | reason=" + reason + " | output=" + outputName);

            foreach (var term in matchedTerms)
                Add("  CONTENT_MATCH: " + term);
        }
        catch (Exception exception)
        {
            scanErrors++;
            Add("READ_ERROR: " + source.Source + " | " + file.Path + " | " +
                exception.GetType().Name + ": " + exception.Message);
        }
    }

    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Script-like files scanned: " + scannedScriptFiles);
Add("Text/config files scanned: " + scannedTextFiles);
Add("Files with target content strings: " + matchedContentFiles);
Add("Files saved: " + saved.Count);
Add("Read errors: " + scanErrors);
Add("Output directory: " + outputRoot);
Add("");
Add("END OF PROBE");

Directory.CreateDirectory(outputRoot);
var reportPath = Path.Combine(outputRoot, "MapUiScriptContainerProbe_Report.txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Map UI script container probe complete.");
Console.WriteLine("Default key validation: PASS");
Console.WriteLine("Script-like files scanned: " + scannedScriptFiles);
Console.WriteLine("Text/config files scanned: " + scannedTextFiles);
Console.WriteLine("Files with target content strings: " + matchedContentFiles);
Console.WriteLine("Files saved: " + saved.Count);
Console.WriteLine("Read errors: " + scanErrors);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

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

static string SafeName(string value) =>
    Regex.Replace(value.Replace('/', '_').Replace('\\', '_'), @"[^A-Za-z0-9._-]+", "_");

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

void Add(string value = "") => report.AppendLine(value);
