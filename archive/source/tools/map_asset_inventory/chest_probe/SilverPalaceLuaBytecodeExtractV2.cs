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

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var appPaks = Path.Combine(app, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var downloadPaks = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v2");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover app Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");
RequireFile(aesFile, "neznay AES key map");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

var aesMatches = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value.ToUpperInvariant()))
    .ToArray();

const string zeroGuidText = "00000000000000000000000000000000";
var zeroEntries = aesMatches.Where(entry => entry.Guid == zeroGuidText).ToArray();
var namedEntries = aesMatches.Where(entry => entry.Guid != zeroGuidText).ToArray();
var allGuidsUnique = aesMatches.Select(entry => entry.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count();

if (aesMatches.Length != 343 || allGuidsUnique != 343 || zeroEntries.Length != 1 ||
    namedEntries.Length != 342 || namedEntries.Select(entry => entry.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 342)
{
    throw new InvalidDataException(
        "AES map validation failed: total=" + aesMatches.Length +
        ", uniqueGUIDs=" + allGuidsUnique +
        ", zeroGUID=" + zeroEntries.Length +
        ", named=" + namedEntries.Length);
}

const ulong defaultKeyVirtualAddress = 0x10A8249F8;
const int defaultKeyLength = 32;
var zeroGuid = new FGuid(0);
FAesKey? defaultKey = null;
var defaultKeyReadStatus = "NOT_ATTEMPTED";
var defaultKeyFingerprint = "UNAVAILABLE";
try
{
    RequireFile(binaryPath, "SilverPalaceClient executable");
    var defaultKeyBytes = ReadStaticKey(binaryPath, defaultKeyVirtualAddress, defaultKeyLength);
    try
    {
        if (defaultKeyBytes.Length != defaultKeyLength || defaultKeyBytes.All(value => value == 0))
            throw new InvalidDataException("Embedded Default key material is empty or invalid.");

        var defaultKeyHex = Convert.ToHexString(defaultKeyBytes);
        defaultKeyFingerprint = Convert.ToHexString(SHA256.HashData(defaultKeyBytes));
        defaultKey = new FAesKey(defaultKeyHex);
        defaultKeyReadStatus = "PASS";
    }
    finally
    {
        CryptographicOperations.ZeroMemory(defaultKeyBytes);
    }
}
catch (Exception exception)
{
    defaultKeyReadStatus = "FAIL_" + exception.GetType().Name + ": " + exception.Message;
}

var externPath = Path.GetFullPath(Path.Combine(appPaks, "pakchunk0-extern-iosclient.utoc"));
RequireFile(externPath, "Extern UTOC");
RequireFile(Path.ChangeExtension(externPath, ".ucas"), "Extern UCAS");

var scriptSources = new List<(string Name, string Path)>();
var appScriptPak = Path.GetFullPath(Path.Combine(appPaks, "pakchunk0_scriptrelease-iosclient.pak"));
RequireFile(appScriptPak, "App-bundle ScriptRelease PAK");
scriptSources.Add(("AppBundle_ScriptRelease", appScriptPak));

foreach (var path in Directory.EnumerateFiles(downloadPaks, "*scriptrelease*.pak", SearchOption.AllDirectories)
             .OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
{
    var fullPath = Path.GetFullPath(path);
    var relative = Path.GetRelativePath(downloadPaks, fullPath);
    scriptSources.Add(("Download_" + relative, fullPath));
}

if (scriptSources.Count == 0)
    throw new InvalidOperationException("No Script Release PAK candidates were found.");

var provider = new DefaultFileProvider(
    downloadPaks,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;
provider.RegisterVfs(externPath);
foreach (var source in scriptSources)
    provider.RegisterVfs(source.Path);

var initialMounts = provider.Mount();
var mountedByNamedKeys = 0;
foreach (var entry in namedEntries)
    mountedByNamedKeys += provider.SubmitKey(new FGuid(entry.Guid), new FAesKey(entry.Key));

provider.Mount();

var externReader = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => Path.GetFullPath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));

var defaultKeyValidation = "EMBEDDED_KEY_UNAVAILABLE";
var mountedByDefaultKey = 0;
if (defaultKey is FAesKey validDefaultKey)
{
    if (externReader is null)
    {
        defaultKeyValidation = "EXTERN_READER_NOT_FOUND";
    }
    else if (!externReader.IsEncrypted || externReader.EncryptionKeyGuid != zeroGuid || !externReader.HasDirectoryIndex)
    {
        defaultKeyValidation = "EXTERN_METADATA_MISMATCH";
    }
    else if (externReader.TestAesKey(validDefaultKey))
    {
        defaultKeyValidation = "PASS";
        mountedByDefaultKey = provider.SubmitKey(zeroGuid, validDefaultKey);
        provider.Mount();
    }
    else
    {
        defaultKeyValidation = "FAIL_EMBEDDED_KEY_DID_NOT_VALIDATE";
    }
}

var mountedReaders = provider.MountedVfs.ToArray();
var targets = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
{
    "s_CSM_M_Map.luac",
    "DataEnumTypeConfig.luac",
    "s_BW_CO_WorldCollectionSystem.luac"
};

var report = new StringBuilder();
Add("SILVER PALACE LUA BYTECODE EXPORT");
Add("=================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("AES file: " + aesFile);
Add("AES mappings: total=343, named_nonzero=342, zero_GUID_row_present_but_not_used=1; validation=PASS");
Add("Named-key source: neznay/archive/data/AES_Key.txt");
Add("Default-key source: current installed SilverPalaceClient at VA 0x" + defaultKeyVirtualAddress.ToString("X"));
Add("Default-key extraction: " + defaultKeyReadStatus);
Add("Default-key SHA-256 fingerprint: " + defaultKeyFingerprint);
Add("Extern zero-GUID Default-key validation: " + defaultKeyValidation);
Add("Initial VFS mounts: " + initialMounts);
Add("Mounted by named GUID keys: " + mountedByNamedKeys);
Add("Mounted by zero-GUID Default key: " + mountedByDefaultKey);
Add("Candidate Script Release PAKs: " + scriptSources.Count);
Add("Targets: " + string.Join(", ", targets.OrderBy(value => value, StringComparer.OrdinalIgnoreCase)));
Add("Note: each extracted file is the uncompressed byte sequence returned by CUE4Parse.");
Add("");

Directory.CreateDirectory(outputRoot);
var exported = 0;
var missingReaders = 0;
var readErrors = 0;

for (var index = 0; index < scriptSources.Count; index++)
{
    var source = scriptSources[index];
    var sourcePath = Path.GetFullPath(source.Path);
    var reader = mountedReaders.SingleOrDefault(candidate =>
        Path.GetFullPath(candidate.Path).Equals(sourcePath, StringComparison.OrdinalIgnoreCase));

    Add("SOURCE: " + source.Name);
    Add("  Container: " + sourcePath);
    Add("  Container size: " + new FileInfo(sourcePath).Length);

    if (reader is null)
    {
        missingReaders++;
        Add("  MOUNT_STATUS: NOT_MOUNTED");
        Add("");
        continue;
    }

    Add("  Reader: " + reader.GetType().Name);
    Add("  Virtual files: " + reader.Files.Count);

    var hits = reader.Files.Values
        .Where(file => targets.Contains(Path.GetFileName(file.Path)))
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    if (hits.Length == 0)
        Add("  TARGETS: NONE");

    foreach (var file in hits)
    {
        try
        {
            var bytes = file.Read();
            var sha256 = Convert.ToHexString(SHA256.HashData(bytes));
            var header = Convert.ToHexString(bytes.AsSpan(0, Math.Min(32, bytes.Length)));
            var sourceFolder = SafeName(index.ToString("D2") + "_" + source.Name);
            var outputDirectory = Path.Combine(outputRoot, sourceFolder);
            Directory.CreateDirectory(outputDirectory);
            var outputPath = Path.Combine(outputDirectory, SafeName(Path.GetFileName(file.Path)));
            File.WriteAllBytes(outputPath, bytes);

            exported++;
            Add("  EXPORTED: " + file.Path);
            Add("    UncompressedBytes: " + bytes.Length);
            Add("    SHA256: " + sha256);
            Add("    First32Bytes: " + header);
            Add("    Output: " + outputPath);
        }
        catch (Exception exception)
        {
            readErrors++;
            Add("  READ_ERROR: " + file.Path + " | " + exception.GetType().Name + ": " + exception.Message);
        }
    }

    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Exported files: " + exported);
Add("Source readers not mounted: " + missingReaders);
Add("Read errors: " + readErrors);
Add("Output directory: " + outputRoot);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(
    reportsRoot,
    "SilverPalace_LuaBytecodeExportV2_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua bytecode export complete.");
Console.WriteLine("AES named mappings: PASS (342 unique non-zero GUIDs)");
Console.WriteLine("Embedded Default key extraction: " + defaultKeyReadStatus);
Console.WriteLine("Embedded Default key validation: " + defaultKeyValidation);
Console.WriteLine("Script Release PAK candidates: " + scriptSources.Count);
Console.WriteLine("Files exported: " + exported);
Console.WriteLine("Readers not mounted: " + missingReaders);
Console.WriteLine("Read errors: " + readErrors);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

void Add(string value = "") => report.AppendLine(value);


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
