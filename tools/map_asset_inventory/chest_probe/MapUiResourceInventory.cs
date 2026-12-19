using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.VirtualFileSystem;

const ulong defaultKeyVirtualAddress = 0x10A8249F8;
const int defaultKeyLength = 32;
const string defaultKeyValidationContainer = "pakchunk0-extern-iosclient.utoc";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var outputFile = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_ui_inventory", "MapUiResourceInventory.txt");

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

AddSource("PlayCover global", playCoverPakRoot, "global.utoc", false, false, false);
AddSource("Main World split 8ab", pakRoot, Path.Combine("Normal-1.0.0.1-001", "pakchunk8ab-mapswpsp_ow_main_two_and_three-iosclient.utoc"), false, false, false);
AddSource("Main World split 10", pakRoot, Path.Combine("Normal-1.0.0.1-005", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc"), false, false, false);
AddSource("Main World map package", pakRoot, Path.Combine("Normal-1.0.0.1-005", "pakchunk13-mapswp-iosclient.utoc"), false, false, false);
AddSource("Main World split 11", pakRoot, Path.Combine("Normal-1.0.0.1-006", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.utoc"), false, false, false);
AddSource("Main World split 8aa", pakRoot, Path.Combine("Normal-1.0.0.1-008", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient.utoc"), false, false, false);
AddSource("Main World split 8ad", pakRoot, Path.Combine("Normal-1.0.0.1-009", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.utoc"), false, false, false);
AddSource("Main World split 8ae", pakRoot, Path.Combine("Normal-1.0.0.1-010", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.utoc"), false, false, false);
AddSource("Main World split 8ac", pakRoot, Path.Combine("Normal-1.0.0.1-011", "pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.utoc"), false, false, false);

AddSource("UI icon resources", pakRoot, Path.Combine("Normal-1.0.0.1-002", "pakchunk1-loaduiicon-iosclient.utoc"), true, false, true);
AddSource("UI sprite resources", pakRoot, Path.Combine("Normal-1.0.0.1-003", "pakchunk1-loaduisprites-iosclient.utoc"), true, false, true);

AddSource("UIJSON PlayCover", playCoverPakRoot, "pakchunk0-uijson-iosclient.pak", true, true, false);
AddSource("UIJSON BaseSpecial 1.0.0.10", pakRoot, Path.Combine("BaseSpecial-1.0.0.10-001", "pakchunk0-uijson-iosclient_1_p.pak"), true, true, false);
AddSource("UIJSON BaseSpecial 1.0.0.20", pakRoot, Path.Combine("BaseSpecial-1.0.0.20-001", "pakchunk0-uijson-iosclient_8_p.pak"), true, true, false);

AddSource("TableData PlayCover", playCoverPakRoot, "pakchunk0-tabledata-iosclient.pak", true, true, true);
AddSource("Project PAK PlayCover", playCoverPakRoot, "pakchunk0-project-iosclient.pak", false, false, true);
AddSource("LogicRes PlayCover", playCoverPakRoot, "pakchunk0-logicres-iosclient.utoc", false, false, true);
AddSource("Extern PlayCover", playCoverPakRoot, "pakchunk0-extern-iosclient.utoc", false, false, true);

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;

foreach (var source in sources)
{
    provider.RegisterVfs(source.FullPath);
}

var initialMounts = provider.Mount();
var mountedByKeys = 0;
var keyErrors = new List<string>();

foreach (var key in keys)
{
    try
    {
        mountedByKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));
    }
    catch (Exception exception)
    {
        keyErrors.Add(key.Guid + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var zeroGuid = new FGuid(0);
var zeroGuidReadersBefore = provider.UnloadedVfs.Count(reader =>
    reader.IsEncrypted &&
    reader.EncryptionKeyGuid == zeroGuid &&
    reader.HasDirectoryIndex);

var defaultKeyBytes = ReadStaticKey(binaryPath, defaultKeyVirtualAddress, defaultKeyLength);
if (defaultKeyBytes.Length != defaultKeyLength || defaultKeyBytes.All(value => value == 0))
    throw new InvalidDataException("The embedded zero-GUID Default key material is empty or invalid.");

var defaultKeyHex = Convert.ToHexString(defaultKeyBytes);
CryptographicOperations.ZeroMemory(defaultKeyBytes);

var defaultKeyTargetPath = NormalizePath(Path.Combine(playCoverPakRoot, defaultKeyValidationContainer));
var defaultKeyTargetReaders = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .Where(reader => NormalizePath(reader.Path).Equals(defaultKeyTargetPath, StringComparison.OrdinalIgnoreCase))
    .ToArray();

if (defaultKeyTargetReaders.Length != 1)
{
    throw new InvalidOperationException(
        "Expected exactly one registered reader for the known Default-key validation container; found " +
        defaultKeyTargetReaders.Length + ".");
}

var defaultKeyTargetReader = defaultKeyTargetReaders[0];
if (!defaultKeyTargetReader.IsEncrypted ||
    defaultKeyTargetReader.EncryptionKeyGuid != zeroGuid ||
    !defaultKeyTargetReader.HasDirectoryIndex)
{
    throw new InvalidOperationException(
        "The known Default-key validation container no longer has the expected encrypted zero-GUID directory index.");
}

var defaultKeyValidated = defaultKeyTargetReader.TestAesKey(new FAesKey(defaultKeyHex));
if (!defaultKeyValidated)
    throw new InvalidOperationException("The embedded Default key did not validate against the exact Extern UTOC directory index.");

var zeroGuidMountCount = provider.SubmitKey(zeroGuid, new FAesKey(defaultKeyHex));
var zeroGuidMountedReaders = provider.MountedVfs
    .Where(reader => reader.IsEncrypted && reader.EncryptionKeyGuid == zeroGuid)
    .Select(reader => reader.Name + " | indexed files=" + reader.FileCount)
    .ToList();

var zeroGuidReadersRemaining = provider.UnloadedVfs.Count(reader =>
    reader.IsEncrypted &&
    reader.EncryptionKeyGuid == zeroGuid &&
    reader.HasDirectoryIndex);

var defaultKeyTargetMounted = provider.MountedVfs
    .OfType<IoStoreReader>()
    .Any(reader => NormalizePath(reader.Path).Equals(defaultKeyTargetPath, StringComparison.OrdinalIgnoreCase));

if (!defaultKeyTargetMounted)
    throw new InvalidOperationException("The Default key passed directory-index validation but SubmitKey did not mount the exact Extern UTOC.");

provider.Mount();

var allReaders = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .Distinct()
    .ToArray();

var mountedPaths = new HashSet<string>(
    provider.MountedVfs.Select(reader => NormalizePath(reader.Path)),
    StringComparer.OrdinalIgnoreCase);

var report = new StringBuilder();
var candidatePathPattern = new Regex(
    @"(?i)(world.?map|mini.?map|map|atlas|navigation|navmesh|region|poi|compass|radar|marker|waypoint|floor|mapbg|maptexture|maplayer|mapicon|地图|世界地图)",
    RegexOptions.Compiled);
var textSearchPattern = new Regex(
    @"(?i)(world.?map|mini.?map|map[_/\-. ]?(?:bg|background|atlas|layer|widget|page|icon|texture)|navigation|region.?map|地图背景|世界地图)",
    RegexOptions.Compiled);

Add(report, "SILVER PALACE MAP UI RESOURCE INVENTORY");
Add(report, "=======================================");
Add(report, "Read-only container registration and asset-index inspection.");
Add(report, "No game process attachment, core read, memory access, injection, or writes.");
Add(report, "Excluded content token: 1.0.0.33-001");
Add(report, "Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add(report, "AES mappings loaded: " + keys.Length + " (key bytes are never printed)");
Add(report, "Selected source containers: " + sources.Count);
Add(report, "Initial VFS mounts: " + initialMounts);
Add(report, "VFS mounted by AES mappings: " + mountedByKeys);
Add(report, "Mounted VFS: " + provider.MountedVfs.Count);
Add(report, "Unloaded VFS: " + provider.UnloadedVfs.Count);
Add(report, "Provider indexed files: " + provider.Files.Count);
Add(report, "AES submission errors: " + keyErrors.Count);
Add(report, "Embedded Default key source VA: 0x" + defaultKeyVirtualAddress.ToString("X"));
Add(report, "Embedded Default key exact Extern UTOC validation: " + (defaultKeyValidated ? "PASS" : "FAIL"));
Add(report, "Unloaded zero-GUID encrypted readers before Default key: " + zeroGuidReadersBefore);
Add(report, "VFS mounted by zero-GUID Default key: " + zeroGuidMountCount);
Add(report, "Zero-GUID readers currently mounted: " + zeroGuidMountedReaders.Count);
Add(report, "Zero-GUID readers still unloaded: " + zeroGuidReadersRemaining);
Add(report, "");

Add(report, "SOURCE CONTAINER STATUS");
Add(report, "-----------------------");

foreach (var source in sources)
{
    var reader = allReaders.FirstOrDefault(candidate =>
        NormalizePath(candidate.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase));

    if (reader is null)
    {
        Add(report, "SOURCE_NOT_REGISTERED: " + source.Label + " | " + source.FullPath);
        continue;
    }

    var isMounted = mountedPaths.Contains(source.FullPath);
    Add(report,
        "SOURCE: " + source.Label +
        " | reader=" + reader.Name +
        " | mounted=" + isMounted +
        " | encryptedIndex/container=" + reader.IsEncrypted +
        " | hasDirectoryIndex=" + reader.HasDirectoryIndex +
        " | encryptionGuid=" + reader.EncryptionKeyGuid +
        " | files=" + reader.FileCount +
        " | mountPoint=" + reader.MountPoint +
        " | path=" + reader.Path);
}
Add(report, "");

Add(report, "UNRESOLVED AES GUIDS");
Add(report, "--------------------");
if (provider.RequiredKeys.Count == 0)
{
    Add(report, "(none)");
}
else
{
    foreach (var guid in provider.RequiredKeys.OrderBy(value => value.ToString(), StringComparer.Ordinal))
        Add(report, guid.ToString());
}
Add(report, "");

var totalPrintedEntries = 0;
var totalTextBytes = 0L;
var totalTextMatches = 0;
var totalLoadedPackages = 0;
var totalPackageErrors = 0;

foreach (var source in sources)
{
    var reader = allReaders.FirstOrDefault(candidate =>
        NormalizePath(candidate.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase));

    Add(report, "CONTAINER INVENTORY: " + source.Label);
    Add(report, new string('-', Math.Min(72, source.Label.Length + 21)));

    if (reader is null)
    {
        Add(report, "No reader object was registered for this source.");
        Add(report, "");
        continue;
    }

    if (!mountedPaths.Contains(source.FullPath))
    {
        if (!reader.HasDirectoryIndex && !reader.IsEncrypted)
        {
            Add(report, "Metadata-only reader has no encrypted directory index; no path listing is expected.");
            Add(report, "");
            continue;
        }

        Add(report, "Reader is not mounted; indexed file paths are unavailable.");
        Add(report, "Check SOURCE status and UNRESOLVED AES GUIDS above.");
        Add(report, "");
        continue;
    }

    var files = reader.Files.Values
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    Add(report, "Reader file count: " + files.Length);
    Add(report, "Reader type: " + reader.GetType().Name);
    Add(report, "Reader path: " + reader.Path);

    var displayedFiles = source.DumpAllPaths
        ? files
        : files.Where(file => candidatePathPattern.IsMatch(file.Path)).ToArray();

    var maxPaths = source.DumpAllPaths ? 3000 : 1500;
    var displayedCount = Math.Min(displayedFiles.Length, maxPaths);

    Add(report, "Candidate path entries: " + displayedFiles.Length);
    Add(report, "Paths printed: " + displayedCount);

    foreach (var file in displayedFiles.Take(displayedCount))
    {
        Add(report,
            "FILE: " + file.Extension +
            " | size=" + file.Size +
            " | encrypted=" + file.IsEncrypted +
            " | " + file.Path);
        totalPrintedEntries++;
    }

    if (displayedFiles.Length > displayedCount)
        Add(report, "PATH_OUTPUT_TRUNCATED: " + (displayedFiles.Length - displayedCount) + " additional matching entries omitted.");

    if (source.ScanTextFiles)
    {
        Add(report, "");
        Add(report, "TEXT RESOURCE SEARCH");
        Add(report, "--------------------");

        var textFiles = files
            .Where(file => file.Extension.Equals("json", StringComparison.OrdinalIgnoreCase) ||
                           file.Extension.Equals("txt", StringComparison.OrdinalIgnoreCase) ||
                           file.Extension.Equals("csv", StringComparison.OrdinalIgnoreCase) ||
                           file.Extension.Equals("xml", StringComparison.OrdinalIgnoreCase) ||
                           file.Extension.Equals("ini", StringComparison.OrdinalIgnoreCase) ||
                           file.Extension.Equals("lua", StringComparison.OrdinalIgnoreCase))
            .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
            .Take(2000)
            .ToArray();

        var scannedFiles = 0;
        var matchesForSource = 0;

        foreach (var file in textFiles)
        {
            if (file.Size <= 0 || file.Size > 2 * 1024 * 1024 || totalTextBytes >= 64 * 1024 * 1024)
                continue;

            try
            {
                var bytes = file.Read();
                totalTextBytes += bytes.Length;
                scannedFiles++;

                var content = Encoding.UTF8.GetString(bytes);
                var matches = textSearchPattern.Matches(content);
                var perFile = 0;

                foreach (Match match in matches)
                {
                    if (perFile >= 8 || totalTextMatches >= 120)
                        break;

                    var start = Math.Max(0, match.Index - 100);
                    var length = Math.Min(content.Length - start, match.Length + 200);
                    var snippet = Regex.Replace(content.Substring(start, length), @"\s+", " ").Trim();

                    Add(report, "TEXT_MATCH: " + file.Path + " | " + snippet);
                    perFile++;
                    matchesForSource++;
                    totalTextMatches++;
                }
            }
            catch (Exception exception)
            {
                Add(report, "TEXT_READ_ERROR: " + file.Path + " | " + exception.GetType().Name + ": " + exception.Message);
            }
        }

        Add(report, "Text files scanned: " + scannedFiles + " | matching snippets: " + matchesForSource);
    }

    if (source.LoadMatchingPackages)
    {
        Add(report, "");
        Add(report, "MATCHING UE PACKAGE EXPORTS");
        Add(report, "---------------------------");

        var packageFiles = files
            .Where(file => file.IsUePackage && candidatePathPattern.IsMatch(file.Path))
            .Take(80)
            .ToArray();

        foreach (var file in packageFiles)
        {
            try
            {
                var package = provider.LoadPackage(file);
                Add(report,
                    "PACKAGE: " + package.Name +
                    " | exports=" + package.ExportMapLength +
                    " | imports=" + package.ImportMapLength +
                    " | source=" + reader.Name);

                var exportIndex = 0;
                foreach (var export in package.GetExports())
                {
                    if (exportIndex >= 100)
                        break;

                    var className = export.Class?.Name.Text ?? export.ExportType;
                    Add(report, "  EXPORT: " + className + " | " + export.Name);
                    exportIndex++;
                }

                totalLoadedPackages++;
            }
            catch (Exception exception)
            {
                Add(report, "PACKAGE_LOAD_ERROR: " + file.Path + " | " + exception.GetType().Name + ": " + exception.Message);
                totalPackageErrors++;
            }
        }

        Add(report, "Matching UE packages attempted: " + packageFiles.Length);
    }

    Add(report, "");
}

if (zeroGuidMountedReaders.Count > 0)
{
    Add(report, "ZERO-GUID DEFAULT KEY MOUNTS");
    Add(report, "----------------------------");
    foreach (var match in zeroGuidMountedReaders)
        Add(report, "ZERO_GUID_DEFAULT_KEY_MOUNT: " + match);
    Add(report, "");
}

if (keyErrors.Count > 0)
{
    Add(report, "AES SUBMISSION ERRORS");
    Add(report, "---------------------");
    foreach (var error in keyErrors)
        Add(report, error);
    Add(report, "");
}

Add(report, "SUMMARY");
Add(report, "-------");
Add(report, "Selected source containers: " + sources.Count);
Add(report, "Registered source containers: " + sources.Count(source =>
    allReaders.Any(reader => NormalizePath(reader.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase))));
Add(report, "Files/path entries printed: " + totalPrintedEntries);
Add(report, "Text bytes scanned: " + totalTextBytes);
Add(report, "Text match snippets: " + totalTextMatches);
Add(report, "UE packages loaded successfully: " + totalLoadedPackages);
Add(report, "UE package load errors: " + totalPackageErrors);
Add(report, "Embedded Default key source VA: 0x" + defaultKeyVirtualAddress.ToString("X"));
Add(report, "Embedded Default key exact Extern UTOC validation: " + (defaultKeyValidated ? "PASS" : "FAIL"));
Add(report, "Unloaded zero-GUID encrypted readers before Default key: " + zeroGuidReadersBefore);
Add(report, "VFS mounted by zero-GUID Default key: " + zeroGuidMountCount);
Add(report, "Zero-GUID readers currently mounted: " + zeroGuidMountedReaders.Count);
Add(report, "Zero-GUID readers still unloaded: " + zeroGuidReadersRemaining);
Add(report, "");
Add(report, "END OF MAP UI RESOURCE INVENTORY");

Directory.CreateDirectory(Path.GetDirectoryName(outputFile)!);
File.WriteAllText(outputFile, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Map UI resource inventory complete.");
Console.WriteLine("Registered source containers: " + sources.Count(source =>
    allReaders.Any(reader => NormalizePath(reader.Path).Equals(source.FullPath, StringComparison.OrdinalIgnoreCase))) + "/" + sources.Count);
Console.WriteLine("Mounted VFS: " + provider.MountedVfs.Count);
Console.WriteLine("Unloaded VFS: " + provider.UnloadedVfs.Count);
Console.WriteLine("Indexed files: " + provider.Files.Count);
Console.WriteLine("Map/UI text matches: " + totalTextMatches);
Console.WriteLine("UE packages loaded: " + totalLoadedPackages);
Console.WriteLine("UE package load errors: " + totalPackageErrors);
Console.WriteLine("Report: " + outputFile);

void AddSource(
    string label,
    string root,
    string relativePath,
    bool dumpAllPaths,
    bool scanTextFiles,
    bool loadMatchingPackages)
{
    var fullPath = NormalizePath(Path.Combine(root, relativePath));
    RequireFile(fullPath, label);

    if (fullPath.Contains("1.0.0.33-001", StringComparison.OrdinalIgnoreCase))
        throw new InvalidOperationException("The selected source set must not include the excluded content token.");

    if (fullPath.EndsWith(".utoc", StringComparison.OrdinalIgnoreCase))
        RequireFile(Path.ChangeExtension(fullPath, ".ucas"), label + " sibling UCAS");

    sources.Add(new ArchiveSource(
        label,
        fullPath,
        dumpAllPaths,
        scanTextFiles,
        loadMatchingPackages));
}

static long ResolveMachOFileOffset(string path, ulong virtualAddress, int length)
{
    using var stream = File.OpenRead(path);
    using var reader = new BinaryReader(stream);

    if (stream.Length < 32)
        throw new InvalidDataException("Mach-O header is truncated.");

    var header = reader.ReadBytes(32);
    var magic = BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(0, 4));
    if (magic != 0xFEEDFACF)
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
            var segmentFileBackedEnd = checked(vmAddress + fileSize);
            var segmentVirtualEnd = checked(vmAddress + vmSize);

            if (virtualAddress >= vmAddress &&
                requestedEnd <= segmentFileBackedEnd &&
                requestedEnd <= segmentVirtualEnd &&
                fileOffset + (virtualAddress - vmAddress) + (ulong)length <= (ulong)stream.Length)
            {
                return checked((long)(fileOffset + virtualAddress - vmAddress));
            }
        }

        commandStart += commandSize;
    }

    throw new InvalidDataException(
        "No file-backed Mach-O segment contains VA 0x" + virtualAddress.ToString("X") +
        " (length " + length + ").");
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

sealed record ArchiveSource(
    string Label,
    string FullPath,
    bool DumpAllPaths,
    bool ScanTextFiles,
    bool LoadMatchingPackages);
