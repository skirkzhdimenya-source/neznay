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
const long maxDataFileSize = 16L * 1024 * 1024;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var outputRoot = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "map_ui_parameter_asset_trace");
var bigMapPointerSlotsOnly = args.Any(argument =>
    argument.Equals("--bigmap-pointer-slots-only", StringComparison.OrdinalIgnoreCase));

RequireDirectory(playCoverPakRoot, "PlayCover Paks root");
RequireDirectory(pakRoot, "PersistentDownloadDir Paks root");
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

var sources = new List<ArchiveSource>();
if (bigMapPointerSlotsOnly)
{
    AddSource("PlayCover global", playCoverPakRoot, "global.utoc");
    AddSource("Extern PlayCover", playCoverPakRoot, "pakchunk0-extern-iosclient.utoc");
}
else
{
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
}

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
    throw new InvalidDataException("Embedded Default key is empty.");
var defaultKeyHex = Convert.ToHexString(keyBytes);
var defaultKeyFingerprint = Convert.ToHexString(SHA256.HashData(keyBytes));
CryptographicOperations.ZeroMemory(keyBytes);

var zeroGuid = new FGuid(0);
var externPath = sources.Single(source => source.Label == "Extern PlayCover").FullPath;
var externReader = provider.MountedVfs.Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => NormalizePath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));

if (externReader is null || !externReader.IsEncrypted || externReader.EncryptionKeyGuid != zeroGuid ||
    !externReader.HasDirectoryIndex || !externReader.TestAesKey(new FAesKey(defaultKeyHex)))
    throw new InvalidOperationException("Extern UTOC zero-GUID Default-key validation failed.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, new FAesKey(defaultKeyHex));
provider.Mount();

var mountedReaders = provider.MountedVfs.ToArray();
var externMountedPath = sources.Single(source => source.Label == "Extern PlayCover").FullPath;
var externMountedReader = mountedReaders.SingleOrDefault(reader =>
    NormalizePath(reader.Path).Equals(externMountedPath, StringComparison.OrdinalIgnoreCase));

if (externMountedReader is null)
    throw new InvalidOperationException("Extern UTOC is not mounted after key submission.");

if (bigMapPointerSlotsOnly)
{
    if (provider.GlobalData is null)
        throw new InvalidOperationException(
            "CUE4Parse IoStore GlobalData is missing; PlayCover global.utoc was not loaded.");

    const string targetSuffix = "/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap_2K/UMG_MiniMap_Pointer.uasset";
    var targetFiles = externMountedReader.Files.Values
        .Where(file => file.Path.Replace('\\', '/').EndsWith(targetSuffix, StringComparison.OrdinalIgnoreCase))
        .ToArray();

    if (targetFiles.Length != 1)
    {
        var candidates = externMountedReader.Files.Values
            .Where(file => file.Path.Contains("UMG_MiniMap_Pointer", StringComparison.OrdinalIgnoreCase))
            .Select(file => file.Path)
            .OrderBy(path => path, StringComparer.OrdinalIgnoreCase);
        throw new InvalidOperationException(
            "Expected exactly one BigMap 2K Pointer package; matches=" + targetFiles.Length +
            Environment.NewLine + "Candidates:" + Environment.NewLine + string.Join(Environment.NewLine, candidates));
    }

    var targetFile = targetFiles[0];
    var targetPackage = provider.LoadPackage(targetFile);
    var slotReport = new StringBuilder();
    slotReport.AppendLine("SILVER PALACE BIGMAP 2K POINTER CANVASPANELSLOT TRACE");
    slotReport.AppendLine("====================================================");
    slotReport.AppendLine("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
    slotReport.AppendLine("Mode: one exact Widget package; PlayCover global + Extern UTOCs only");
    slotReport.AppendLine("IoStore GlobalData: initialized from PlayCover global.utoc");
    slotReport.AppendLine("Package: " + targetPackage.Name);
    slotReport.AppendLine("File: " + targetFile.Path);
    slotReport.AppendLine("Exports in package: " + targetPackage.ExportMapLength);
    slotReport.AppendLine("Registered VFS sources: " + sources.Count);
    slotReport.AppendLine("Mounted VFS readers: " + mountedReaders.Length);
    slotReport.AppendLine("Extern zero-GUID Default-key validation: PASS");
    slotReport.AppendLine();

    var exportIndex = 0;
    var slotCount = 0;
    foreach (var export in targetPackage.GetExports())
    {
        var currentIndex = exportIndex++;
        var className = export.Class?.Name.Text ?? export.ExportType;
        if (!className.Equals("CanvasPanelSlot", StringComparison.OrdinalIgnoreCase))
            continue;

        slotCount++;
        var json = JsonConvert.SerializeObject(export, Formatting.Indented);
        var objectJson = Newtonsoft.Json.Linq.JObject.Parse(json);
        // Use JToken.ToString(); Value<T>(object key) is the keyed lookup overload in this project dependency.
        var outerPath = objectJson.SelectToken("Outer.ObjectPath")?.ToString() ?? "(missing)";
        var parentPath = objectJson.SelectToken("Properties.Parent.ObjectPath")?.ToString() ?? "(missing)";
        var contentPath = objectJson.SelectToken("Properties.Content.ObjectPath")?.ToString() ?? "(missing)";

        slotReport.AppendLine("========== CANVASPANELSLOT " + slotCount + " ==========");
        slotReport.AppendLine("EXPORT_INDEX_ZERO_BASED=" + currentIndex);
        slotReport.AppendLine("EXPORT_NAME=" + export.Name);
        slotReport.AppendLine("EXPORT_CLASS=" + className);
        slotReport.AppendLine("PACKAGE_NAME=" + targetPackage.Name);
        slotReport.AppendLine("OUTER_OBJECT_PATH=" + outerPath);
        slotReport.AppendLine("PARENT_OBJECT_PATH=" + parentPath);
        slotReport.AppendLine("CONTENT_OBJECT_PATH=" + contentPath);
        slotReport.AppendLine("OBJECT_JSON:");
        slotReport.AppendLine(json);
    }

    slotReport.AppendLine("SUMMARY");
    slotReport.AppendLine("-------");
    slotReport.AppendLine("CanvasPanelSlot exports: " + slotCount);
    slotReport.AppendLine("Exports enumerated: " + exportIndex);
    slotReport.AppendLine("End of trace");

    if (slotCount == 0)
        throw new InvalidDataException("No CanvasPanelSlot exports were found in the target package.");

    Directory.CreateDirectory(outputRoot);
    var slotReportPath = Path.Combine(outputRoot, "BigMapPointer_CanvasPanelSlot_Trace.txt");
    File.WriteAllText(slotReportPath, slotReport.ToString(), new UTF8Encoding(false));

    try
    {
        using var process = new System.Diagnostics.Process();
        process.StartInfo.FileName = "/usr/bin/pbcopy";
        process.StartInfo.UseShellExecute = false;
        process.StartInfo.RedirectStandardInput = true;
        process.Start();
        process.StandardInput.Write(slotReport.ToString());
        process.StandardInput.Close();
        process.WaitForExit();
    }
    catch
    {
    }

    Console.WriteLine("BigMap 2K Pointer CanvasPanelSlot trace complete.");
    Console.WriteLine("Package exports: " + exportIndex);
    Console.WriteLine("CanvasPanelSlot exports: " + slotCount);
    Console.WriteLine("Report copied to clipboard when pbcopy was available.");
    Console.WriteLine("Report: " + slotReportPath);
    return;
}

var tableDataPath = sources.Single(source => source.Label == "TableData PlayCover").FullPath;
var tableDataReader = mountedReaders.SingleOrDefault(reader =>
    NormalizePath(reader.Path).Equals(tableDataPath, StringComparison.OrdinalIgnoreCase));

if (tableDataReader is null)
    throw new InvalidOperationException("TableData PAK is not mounted after key submission.");

var report = new StringBuilder();
var outputFiles = new List<string>();
var filesScanned = 0;
var dataPathMatches = 0;
var dataContentMatches = 0;
var dataOversizeSkipped = 0;
var dataReadErrors = 0;
var packagesLoaded = 0;
var packageErrors = 0;
var packageExports = 0;
var dataTableExports = 0;

var dataPathTerms = new[]
{
    "Map", "World", "City", "Duct", "Position", "Coordinate", "BigMap",
    "MiniMap", "Minimap", "SP_WP", "Region", "Place", "Point", "Floor"
};

var dataContentTerms = new[]
{
    "MapCenterPosInWorld", "MapSizeInWorld", "MapImageOriginSize",
    "PixelSizeRate", "MapWidgetSize", "WorldPosToMapLocation",
    "SetMapCenterPosInWorld", "SetMapSizeInWorld", "SetMapImageOriginSize",
    "MapCenter", "WorldSize", "ImageOriginSize", "MapScale", "MapOffset",
    "BigMap", "MiniMap", "WorldMap", "DuctMap", "SP_WP", "MapPos",
    "MapType", "MapData", "WorldPos", "Coordinate", "Position"
};

Add("SILVER PALACE MAP UI TABLEDATA AND BLUEPRINT TRACE");
Add("===================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Scope: same 18 VFS sources as successful Blueprint export; TableData .data scan; focused Extern widget package loads");
Add("Version 1.0.0.33 excluded: yes");
Add("Sources registered: " + sources.Count);
Add("Initial mounts: " + initialMounts);
Add("VFS mounted by named GUID keys: " + mountedByNamedKeys);
Add("Default key fingerprint SHA-256: " + defaultKeyFingerprint);
Add("Extern zero-GUID Default-key validation: PASS");
Add("VFS mounted by zero-GUID Default key: " + mountedByDefaultKey);
Add("Mounted VFS: " + mountedReaders.Length);
Add("TableData files: " + tableDataReader.Files.Count);
Add("Extern files: " + externMountedReader.Files.Count);
Add("");

Add("MOUNT STATUS");
Add("------------");
foreach (var source in sources)
{
    var mounted = mountedReaders.Any(reader =>
        NormalizePath(reader.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase));
    Add((mounted ? "MOUNTED: " : "NOT_MOUNTED: ") + source.Label + " | " + source.FullPath);
}
Add("");

Add("TABLEDATA .DATA SEARCH");
Add("----------------------");
var dataFiles = tableDataReader.Files.Values
    .Where(file => file.Extension.Equals("data", StringComparison.OrdinalIgnoreCase))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

Add("Data files indexed: " + dataFiles.Length);
foreach (var file in dataFiles)
{
    if (file.Path.Split('/').Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
        continue;

    if (file.Size > maxDataFileSize)
    {
        dataOversizeSkipped++;
        if (dataPathTerms.Any(term => file.Path.Contains(term, StringComparison.OrdinalIgnoreCase)))
            Add("OVERSIZE_PATH_MATCH: " + file.Path + " | bytes=" + file.Size);
        continue;
    }

    try
    {
        var bytes = file.Read();
        filesScanned++;
        var utf8 = Encoding.UTF8.GetString(bytes).Replace("\0", "");
        var utf16 = Encoding.Unicode.GetString(bytes).Replace("\0", "");
        var paths = dataPathTerms.Where(term => file.Path.Contains(term, StringComparison.OrdinalIgnoreCase)).ToArray();
        var content = dataContentTerms.Where(term =>
            utf8.Contains(term, StringComparison.OrdinalIgnoreCase) ||
            utf16.Contains(term, StringComparison.OrdinalIgnoreCase)).ToArray();

        if (paths.Length > 0)
            dataPathMatches++;
        if (content.Length > 0)
            dataContentMatches++;

        if (paths.Length == 0 && content.Length == 0)
            continue;

        Add("");
        Add("DATA_MATCH: " + file.Path);
        Add("  BYTES=" + bytes.Length);
        Add("  PATH_TERMS=" + string.Join("; ", paths));
        Add("  CONTENT_TERMS=" + string.Join("; ", content));

        foreach (var term in content)
        {
            var sample = utf8;
            var index = sample.IndexOf(term, StringComparison.OrdinalIgnoreCase);
            if (index < 0)
            {
                sample = utf16;
                index = sample.IndexOf(term, StringComparison.OrdinalIgnoreCase);
            }
            if (index >= 0)
                Add("  CONTEXT[" + term + "]=" + Snippet(sample, index, term.Length));
        }

        Directory.CreateDirectory(Path.Combine(outputRoot, "TableData"));
        var outPath = Path.Combine(outputRoot, "TableData", SafeName(file.Path));
        File.WriteAllBytes(outPath, bytes);
        outputFiles.Add(outPath);
        Add("  SAVED=" + outPath);
    }
    catch (Exception exception)
    {
        dataReadErrors++;
        Add("DATA_READ_ERROR: " + file.Path + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}
Add("");

Add("FOCUSED WIDGET PACKAGE LOADS");
Add("----------------------------");
var widgetFilePattern = new Regex(
    @"(?i)/UIBP_P/(?:[^/]+/)*UMG_(?:MapView|BigMap|MiniMap(?:_Pointer)?|MapSpline)(?:_[^/]*)?\.uasset$",
    RegexOptions.Compiled | RegexOptions.IgnoreCase);

var widgetFiles = externMountedReader.Files.Values
    .Where(file => widgetFilePattern.IsMatch(file.Path))
    .Where(file => !file.Path.Split('/').Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

Add("Focused widget packages found: " + widgetFiles.Length);
foreach (var file in widgetFiles)
{
    try
    {
        var package = provider.LoadPackage(file);
        packagesLoaded++;
        Add("");
        Add("PACKAGE: " + package.Name + " | path=" + file.Path + " | exports=" + package.ExportMapLength);

        foreach (var export in package.GetExports())
        {
            packageExports++;
            var className = export.Class?.Name.Text ?? export.ExportType;
            Add("  EXPORT: " + className + " | " + export.Name + " | object=" + export.GetType().Name);

            if (export is UDataTable dataTable)
            {
                var jsonPath = Path.Combine(outputRoot, "WidgetJSON", SafeName(package.Name + "_" + dataTable.Name) + ".json");
                Directory.CreateDirectory(Path.GetDirectoryName(jsonPath)!);
                File.WriteAllText(jsonPath, JsonConvert.SerializeObject(dataTable, Formatting.Indented), new UTF8Encoding(false));
                dataTableExports++;
                Add("  DATATABLE_JSON: " + jsonPath + " | rows=" + (dataTable.RowMap?.Count ?? 0));
            }

            try
            {
                var json = JsonConvert.SerializeObject(export, Formatting.Indented);
                if (json.Length > 2_000_000)
                    json = json.Substring(0, 2_000_000) + "\n/* truncated */";
                var jsonPath = Path.Combine(outputRoot, "WidgetJSON", SafeName(package.Name + "_" + export.Name) + ".json");
                Directory.CreateDirectory(Path.GetDirectoryName(jsonPath)!);
                File.WriteAllText(jsonPath, json, new UTF8Encoding(false));
                Add("  OBJECT_JSON: " + jsonPath + " | chars=" + json.Length);
            }
            catch (Exception exception)
            {
                Add("  OBJECT_JSON_ERROR: " + export.Name + " | " + exception.GetType().Name + ": " + exception.Message);
            }
        }
    }
    catch (Exception exception)
    {
        packageErrors++;
        Add("");
        Add("PACKAGE_LOAD_ERROR: " + file.Path + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

Add("");
Add("SUMMARY");
Add("-------");
Add("TableData .data files indexed: " + dataFiles.Length);
Add("TableData .data files scanned: " + filesScanned);
Add("TableData path matches: " + dataPathMatches);
Add("TableData content matches: " + dataContentMatches);
Add("Oversize .data files skipped: " + dataOversizeSkipped);
Add("TableData read errors: " + dataReadErrors);
Add("Focused widget packages found: " + widgetFiles.Length);
Add("Focused widget packages loaded: " + packagesLoaded);
Add("Widget exports enumerated: " + packageExports);
Add("Widget DataTables serialized: " + dataTableExports);
Add("Widget package load errors: " + packageErrors);
Add("Candidate files saved: " + outputFiles.Count);
Add("Output directory: " + outputRoot);
Add("END OF TRACE");

Directory.CreateDirectory(outputRoot);
var reportPath = Path.Combine(outputRoot, "MapUIParameterAssetTrace_Report.txt");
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

Console.WriteLine("Map UI TableData and Blueprint trace complete.");
Console.WriteLine("Default key validation: PASS");
Console.WriteLine("Sources registered: " + sources.Count + " | mounted: " + mountedReaders.Length);
Console.WriteLine("TableData .data files scanned: " + filesScanned + " / " + dataFiles.Length);
Console.WriteLine("TableData path matches: " + dataPathMatches);
Console.WriteLine("TableData content matches: " + dataContentMatches);
Console.WriteLine("Focused widget packages loaded: " + packagesLoaded + " / " + widgetFiles.Length);
Console.WriteLine("Widget package load errors: " + packageErrors);
Console.WriteLine("Candidate files saved: " + outputFiles.Count);
Console.WriteLine("Read errors: " + dataReadErrors);
Console.WriteLine("Report copied to clipboard when pbcopy was available.");
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

void AddSource(string label, string root, string relativePath)
{
    var fullPath = NormalizePath(Path.Combine(root, relativePath));
    RequireFile(fullPath, label);
    if (fullPath.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase))
        throw new InvalidOperationException("Excluded content token detected in selected source: " + fullPath);
    if (fullPath.EndsWith(".utoc", StringComparison.OrdinalIgnoreCase))
        RequireFile(Path.ChangeExtension(fullPath, ".ucas"), label + " sibling UCAS");
    sources.Add(new ArchiveSource(label, fullPath));
}

void Add(string value = "") => report.AppendLine(value);

static string Snippet(string text, int index, int length)
{
    var start = Math.Max(0, index - 120);
    var end = Math.Min(text.Length, index + length + 220);
    return Regex.Replace(text.Substring(start, end - start), @"[\x00-\x08\x0B\x0C\x0E-\x1F]", " ");
}

static string SafeName(string value) =>
    Regex.Replace(value.Replace('/', '_').Replace('\\', '_'), @"[^A-Za-z0-9._-]+", "_");

static string NormalizePath(string path) => Path.GetFullPath(path);

static byte[] ReadStaticKey(string path, ulong virtualAddress, int length)
{
    var offset = ResolveMachOFileOffset(path, virtualAddress, length);
    using var stream = File.OpenRead(path);
    stream.Position = offset;
    var bytes = new byte[length];
    stream.ReadExactly(bytes);
    return bytes;
}

static long ResolveMachOFileOffset(string path, ulong virtualAddress, int length)
{
    using var stream = File.OpenRead(path);
    using var reader = new BinaryReader(stream);
    if (stream.Length < 32)
        throw new InvalidDataException("Mach-O header is truncated.");
    var header = reader.ReadBytes(32);
    if (System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(0, 4)) != 0xFEEDFACF)
        throw new InvalidDataException("Expected a little-endian 64-bit Mach-O image.");
    var commandCount = System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(16, 4));
    var commandBytes = System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(20, 4));
    var commandStart = 32L;
    if (commandStart + commandBytes > stream.Length)
        throw new InvalidDataException("Mach-O load-command area exceeds file size.");
    for (uint i = 0; i < commandCount; i++)
    {
        stream.Position = commandStart;
        var prefix = reader.ReadBytes(8);
        if (prefix.Length != 8)
            throw new InvalidDataException("Truncated Mach-O load command.");
        var command = System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(prefix.AsSpan(0, 4));
        var commandSize = System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(prefix.AsSpan(4, 4));
        if (commandSize < 8 || commandStart + commandSize > stream.Length)
            throw new InvalidDataException("Invalid Mach-O load-command size.");
        if (command == 0x19 && commandSize >= 72)
        {
            stream.Position = commandStart;
            var segment = reader.ReadBytes(72);
            var vmAddress = System.Buffers.Binary.BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(24, 8));
            var vmSize = System.Buffers.Binary.BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(32, 8));
            var fileOffset = System.Buffers.Binary.BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(40, 8));
            var fileSize = System.Buffers.Binary.BinaryPrimitives.ReadUInt64LittleEndian(segment.AsSpan(48, 8));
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

sealed record ArchiveSource(string Label, string FullPath);