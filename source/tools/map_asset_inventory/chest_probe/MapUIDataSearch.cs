using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets.Exports.Engine;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using Newtonsoft.Json;

const ulong defaultKeyVirtualAddress = 0x10A8249F8;
const int defaultKeyLength = 32;
const string excludedVersionToken = "1.0.0.33-001";
const long maxScanSize = 32L * 1024 * 1024;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var outputRoot = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "map_ui_data_search");

RequireDirectory(playCoverPakRoot, "PlayCover Paks root");
RequireFile(binaryPath, "SilverPalaceClient executable");
RequireFile(aesFile, "342-entry AES mapping file");
if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

var keys = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value))
    .ToArray();

if (keys.Length != 342 || keys.Select(key => key.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 342)
    throw new InvalidDataException("Expected 342 unique AES GUID mappings; found " + keys.Length + ".");

var projectPath = NormalizePath(Path.Combine(playCoverPakRoot, "pakchunk0-project-iosclient.pak"));
var logicResPath = NormalizePath(Path.Combine(playCoverPakRoot, "pakchunk0-logicres-iosclient.utoc"));
var tableDataPath = NormalizePath(Path.Combine(playCoverPakRoot, "pakchunk0-tabledata-iosclient.pak"));
var externPath = NormalizePath(Path.Combine(playCoverPakRoot, "pakchunk0-extern-iosclient.utoc"));

RequireFile(projectPath, "Project PAK");
RequireFile(logicResPath, "LogicRes UTOC");
RequireFile(Path.ChangeExtension(logicResPath, ".ucas"), "LogicRes UCAS");
RequireFile(tableDataPath, "TableData PAK");
RequireFile(externPath, "Extern UTOC");
RequireFile(Path.ChangeExtension(externPath, ".ucas"), "Extern UCAS");

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;
provider.RegisterVfs(projectPath);
provider.RegisterVfs(logicResPath);
provider.RegisterVfs(tableDataPath);
provider.RegisterVfs(externPath);
var initialMounts = provider.Mount();

var mountedByNamedKeys = 0;
foreach (var key in keys)
    mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));

var keyBytes = ReadStaticKey(binaryPath, defaultKeyVirtualAddress, defaultKeyLength);
if (keyBytes.Length != defaultKeyLength || keyBytes.All(value => value == 0))
    throw new InvalidDataException("Embedded Default key is empty.");
var defaultKeyHex = Convert.ToHexString(keyBytes);
var defaultKeyFingerprint = Convert.ToHexString(SHA256.HashData(keyBytes));
CryptographicOperations.ZeroMemory(keyBytes);

var zeroGuid = new FGuid(0);
var externReader = provider.MountedVfs.Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => NormalizePath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));
if (externReader is null || !externReader.IsEncrypted || externReader.EncryptionKeyGuid != zeroGuid ||
    !externReader.HasDirectoryIndex || !externReader.TestAesKey(new FAesKey(defaultKeyHex)))
    throw new InvalidOperationException("Extern UTOC zero-GUID Default-key validation failed.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, new FAesKey(defaultKeyHex));
provider.Mount();

var readers = provider.MountedVfs.ToArray();
var sources = new[]
{
    ("Project PAK", projectPath, new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        { "json", "bin", "ini", "csv", "txt", "proto", "uplugin" }),
    ("LogicRes", logicResPath, new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        { "uasset" }),
    ("TableData", tableDataPath, new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        { "uasset" }),
    ("Extern", externPath, new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        { })
};

var pathTerms = new[]
{
    "UMG_MapView", "UMG_BigMap", "UMG_MiniMap", "MapView_Bind", "SubModule_MapUI",
    "MiniMap", "BigMap", "MapWidget", "MapConfig", "MapData", "MapOrigin",
    "WorldMap", "DuctMap", "SPMap", "SP_WP", "MainBigWorld"
};

var contentTerms = new[]
{
    "UMG_MapView_Bind", "SubModule_MapUI", "MapView_Bind",
    "SetMapCenterPosInWorld", "SetMapSizeInWorld", "SetMapImageOriginSize",
    "SetPixelSizeRate", "SetScaleValue", "WorldPosToMapLocation",
    "MapCenterPosInWorld", "MapSizeInWorld", "MapImageOriginSize",
    "PixelSizeRate", "MapWidgetSize", "SPMapView",
    "MapCenter", "WorldSize", "ImageOriginSize", "MapScale",
    "img_map_arrow", "SP_WP_1000"
};

var pathExtensions = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
{
    "uasset", "ubulk", "json", "bin", "lua", "luac", "bytes", "dat",
    "script", "ini", "csv", "txt", "proto", "uplugin"
};

var report = new StringBuilder();
var outputFiles = new List<string>();
var scanErrors = 0;
var filesScanned = 0;
var contentMatchFiles = 0;
var pathMatchFiles = 0;
var packageLoads = 0;
var packageLoadErrors = 0;
var dataTables = 0;

Add("SILVER PALACE MAP UI CONFIG / MODULE RESOURCE SEARCH");
Add("====================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Scope: Project PAK + LogicRes UTOC + TableData PAK + Extern path index");
Add("Version 1.0.0.33 excluded: yes");
Add("Initial mounts: " + initialMounts);
Add("VFS mounted by named GUID keys: " + mountedByNamedKeys);
Add("Default key fingerprint SHA-256: " + defaultKeyFingerprint);
Add("Extern zero-GUID Default-key validation: PASS");
Add("VFS mounted by zero-GUID Default key: " + mountedByDefaultKey);
Add("Mounted VFS: " + readers.Length);
Add("");

foreach (var source in sources)
{
    var reader = readers.SingleOrDefault(item =>
        NormalizePath(item.Path).Equals(source.Item2, StringComparison.OrdinalIgnoreCase));
    if (reader is null)
    {
        Add("SOURCE_NOT_MOUNTED: " + source.Item1);
        continue;
    }

    var sourceFiles = reader.Files.Values
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    Add("SOURCE: " + source.Item1 + " | files=" + sourceFiles.Length + " | " + source.Item2);
    Add("EXTENSIONS: " + string.Join(", ", sourceFiles
        .GroupBy(file => file.Extension, StringComparer.OrdinalIgnoreCase)
        .OrderBy(group => group.Key, StringComparer.OrdinalIgnoreCase)
        .Select(group => group.Key + "=" + group.Count())));

    foreach (var file in sourceFiles)
    {
        if (file.Path.Split('/').Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
            continue;

        var pathMatch = pathTerms.Any(term => file.Path.Contains(term, StringComparison.OrdinalIgnoreCase));
        var scanContent = source.Item3.Contains(file.Extension);
        if (!pathMatch && !scanContent)
            continue;
        if (!pathExtensions.Contains(file.Extension))
            continue;
        if (file.Size > maxScanSize)
        {
            if (pathMatch)
                Add("SKIP_OVERSIZE_PATH: " + file.Path + " | bytes=" + file.Size);
            continue;
        }

        try
        {
            var bytes = file.Read();
            filesScanned++;
            var utf8 = Encoding.UTF8.GetString(bytes);
            var utf16 = Encoding.Unicode.GetString(bytes);
            var hits = contentTerms.Where(term =>
                    utf8.Contains(term, StringComparison.OrdinalIgnoreCase) ||
                    utf16.Contains(term, StringComparison.OrdinalIgnoreCase))
                .ToArray();

            if (pathMatch)
                pathMatchFiles++;
            if (hits.Length > 0)
                contentMatchFiles++;

            if (!pathMatch && hits.Length == 0)
                continue;

            Directory.CreateDirectory(outputRoot);
            var outName = SafeName(source.Item1 + "_" + file.Path);
            var outPath = Path.Combine(outputRoot, outName);
            File.WriteAllBytes(outPath, bytes);
            outputFiles.Add(outPath);

            Add("");
            Add("MATCH: " + source.Item1 + " | " + file.Path);
            Add("  EXT=" + file.Extension + " | BYTES=" + bytes.Length +
                " | PATH_MATCH=" + pathMatch + " | CONTENT_MATCHES=" + string.Join("; ", hits));
            foreach (var hit in hits)
            {
                var index = utf8.IndexOf(hit, StringComparison.OrdinalIgnoreCase);
                var sample = index >= 0 ? utf8 : utf16;
                if (index < 0)
                    index = sample.IndexOf(hit, StringComparison.OrdinalIgnoreCase);
                if (index >= 0)
                    Add("  TEXT[" + hit + "]=" + Snippet(sample, index, hit.Length));
            }

            if (file.Extension.Equals("uasset", StringComparison.OrdinalIgnoreCase) && (pathMatch || hits.Length > 0))
                ExportPackage(file, source.Item1);
        }
        catch (Exception exception)
        {
            scanErrors++;
            Add("READ_ERROR: " + source.Item1 + " | " + file.Path + " | " +
                exception.GetType().Name + ": " + exception.Message);
        }
    }

    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Files scanned: " + filesScanned);
Add("Files with path matches: " + pathMatchFiles);
Add("Files with content matches: " + contentMatchFiles);
Add("Raw files saved: " + outputFiles.Count);
Add("UAsset packages loaded: " + packageLoads);
Add("DataTables exported: " + dataTables);
Add("Package load errors: " + packageLoadErrors);
Add("Read errors: " + scanErrors);
Add("Output directory: " + outputRoot);
Add("END OF SEARCH");

Directory.CreateDirectory(outputRoot);
var reportPath = Path.Combine(outputRoot, "MapUIDataSearch_Report.txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

try
{
    using var process = new System.Diagnostics.Process();
    process.StartInfo.FileName = "/usr/bin/pbcopy";
    process.StartInfo.UseShellExecute = false;
    process.StartInfo.RedirectStandardInput = true;
    process.Start();
    process.StandardInput.Write(report.ToString());
    process.StandardInput.Close();
    process.WaitForExit();
}
catch
{
}

Console.WriteLine("Map UI resource search complete.");
Console.WriteLine("Default key validation: PASS");
Console.WriteLine("Files scanned: " + filesScanned);
Console.WriteLine("Path matches: " + pathMatchFiles);
Console.WriteLine("Content matches: " + contentMatchFiles);
Console.WriteLine("Raw files saved: " + outputFiles.Count);
Console.WriteLine("DataTables exported: " + dataTables);
Console.WriteLine("Package load errors: " + packageLoadErrors);
Console.WriteLine("Read errors: " + scanErrors);
Console.WriteLine("Report copied to clipboard when pbcopy was available.");
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

void ExportPackage(CUE4Parse.FileProvider.Objects.GameFile file, string sourceName)
{
    try
    {
        var package = provider.LoadPackage(file);
        packageLoads++;
        Add("  PACKAGE=" + package.Name + " | exports=" + package.ExportMapLength);
        foreach (var export in package.GetExports())
        {
            var className = export.Class?.Name.Text ?? export.ExportType;
            Add("  EXPORT=" + className + " | " + export.Name);
            if (export is UDataTable table)
            {
                var count = table.RowMap?.Count ?? 0;
                Add("  DATATABLE=" + table.Name + " | ROWS=" + count);
                var json = JsonConvert.SerializeObject(table, Formatting.Indented);
                var jsonPath = Path.Combine(outputRoot, SafeName(sourceName + "_" + package.Name + "_" + table.Name) + ".json");
                File.WriteAllText(jsonPath, json, new UTF8Encoding(false));
                dataTables++;
                Add("  DATATABLE_JSON=" + jsonPath);
            }
        }
    }
    catch (Exception exception)
    {
        packageLoadErrors++;
        Add("  PACKAGE_LOAD_ERROR=" + exception.GetType().Name + ": " + exception.Message);
    }
}

void Add(string value = "") => report.AppendLine(value);

static string Snippet(string text, int index, int length)
{
    var start = Math.Max(0, index - 100);
    var end = Math.Min(text.Length, index + length + 180);
    var sample = text.Substring(start, end - start);
    return Regex.Replace(sample, @"[\x00-\x08\x0B\x0C\x0E-\x1F]", " ");
}

static string SafeName(string value) =>
    Regex.Replace(value.Replace('/', '_').Replace('\\', '_'), @"[^A-Za-z0-9._-]+", "_");

static string NormalizePath(string path) => Path.GetFullPath(path);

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
            var end = checked(virtualAddress + (ulong)length);
            if (virtualAddress >= vmAddress &&
                end <= checked(vmAddress + fileSize) &&
                end <= checked(vmAddress + vmSize) &&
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