using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using Serilog;
using Serilog.Core;
using Serilog.Events;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var appPaks = Path.Combine(app, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var downloadPaks = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = args.Length > 1
    ? Path.GetFullPath(args[1])
    : Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v3");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");
RequireFile(aesFile, "neznay AES key map");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

var cueLogs = new List<string>();
CUE4ParseLog.UseLogger(
    new LoggerConfiguration()
        .MinimumLevel.Verbose()
        .WriteTo.Sink(new CollectingSink(message => cueLogs.Add(message)))
        .CreateLogger());

var aesMatches = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value.ToUpperInvariant()))
    .ToArray();

const string zeroGuidText = "00000000000000000000000000000000";
var zeroEntries = aesMatches.Where(entry => entry.Guid == zeroGuidText).ToArray();
var namedEntries = aesMatches.Where(entry => entry.Guid != zeroGuidText).ToArray();
var keyByGuid = namedEntries.ToDictionary(entry => entry.Guid, entry => new FAesKey(entry.Key), StringComparer.OrdinalIgnoreCase);
if (aesMatches.Length != 343 ||
    aesMatches.Select(entry => entry.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 343 ||
    zeroEntries.Length != 1 || namedEntries.Length != 342)
{
    throw new InvalidDataException("AES mapping validation failed; expected 342 unique non-zero GUIDs and one zero-GUID row.");
}

var scriptSources = new List<(string Name, string Path)>();
var appScriptPak = Path.GetFullPath(Path.Combine(appPaks, "pakchunk0_scriptrelease-iosclient.pak"));
RequireFile(appScriptPak, "App ScriptRelease PAK");
scriptSources.Add(("AppBundle_ScriptRelease", appScriptPak));

foreach (var path in Directory.EnumerateFiles(downloadPaks, "*scriptrelease*.pak", SearchOption.AllDirectories)
             .OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
{
    var fullPath = Path.GetFullPath(path);
    scriptSources.Add(("Download_" + Path.GetRelativePath(downloadPaks, fullPath), fullPath));
}

var externPath = Path.GetFullPath(Path.Combine(appPaks, "pakchunk0-extern-iosclient.utoc"));
RequireFile(externPath, "Extern UTOC");
RequireFile(Path.ChangeExtension(externPath, ".ucas"), "Extern UCAS");

var sourceFiles = new List<(string Name, string Path)> { ("Extern_Validation", externPath) };
sourceFiles.AddRange(scriptSources.Select(source => (source.Name, source.Path)));

var provider = new DefaultFileProvider(
    downloadPaks,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;

var registeredEvents = new List<int>();
var mountedEvents = new List<int>();
provider.VfsRegistered += (_, count) => registeredEvents.Add(count);
provider.VfsMounted += (_, count) => mountedEvents.Add(count);

foreach (var source in sourceFiles)
{
    try
    {
        provider.RegisterVfs(source.Path);
    }
    catch (Exception exception)
    {
        Add("REGISTER_CALL_EXCEPTION: " + source.Name + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var afterRegister = provider.MountedVfs.Concat(provider.UnloadedVfs).Distinct().ToArray();
var initialMounts = provider.Mount();

var guidToKey = keyByGuid;
var requiredGuidStrings = provider.RequiredKeys
    .Select(NormalizeGuid)
    .Distinct(StringComparer.OrdinalIgnoreCase)
    .ToArray();
var matchingRequiredKeys = requiredGuidStrings
    .Where(guid => guid != zeroGuidText && guidToKey.ContainsKey(guid))
    .Select(guid => new KeyValuePair<FGuid, FAesKey>(new FGuid(guid), guidToKey[guid]))
    .ToArray();

var namedKeyMounts = matchingRequiredKeys.Length > 0
    ? provider.SubmitKeys(matchingRequiredKeys)
    : 0;

var externReader = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => Path.GetFullPath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));

var defaultKeyValidation = "NOT_ATTEMPTED";
var defaultKeyFingerprint = "UNAVAILABLE";
var defaultKeyMounts = 0;
if (File.Exists(binaryPath) && externReader is not null &&
    externReader.IsEncrypted && externReader.EncryptionKeyGuid == new FGuid(0) && externReader.HasDirectoryIndex)
{
    try
    {
        var keyBytes = ReadStaticKey(binaryPath, 0x10A8249F8, 32);
        try
        {
            defaultKeyFingerprint = Convert.ToHexString(SHA256.HashData(keyBytes));
            var candidate = new FAesKey(Convert.ToHexString(keyBytes));
            if (externReader.TestAesKey(candidate))
            {
                defaultKeyValidation = "PASS";
                defaultKeyMounts = provider.SubmitKey(new FGuid(0), candidate);
            }
            else
            {
                defaultKeyValidation = "FAIL";
            }
        }
        finally
        {
            CryptographicOperations.ZeroMemory(keyBytes);
        }
    }
    catch (Exception exception)
    {
        defaultKeyValidation = "ERROR_" + exception.GetType().Name + ": " + exception.Message;
    }
}
else
{
    defaultKeyValidation = externReader is null ? "EXTERN_READER_NOT_REGISTERED" : "EXTERN_METADATA_MISMATCH";
}

var finalMounted = provider.MountedVfs.ToArray();
var finalUnloaded = provider.UnloadedVfs.ToArray();
var allReaders = finalMounted.Concat(finalUnloaded).Distinct().ToArray();
var mountedPaths = new HashSet<string>(finalMounted.Select(reader => Path.GetFullPath(reader.Path)), StringComparer.OrdinalIgnoreCase);
var readersByPath = allReaders.GroupBy(reader => Path.GetFullPath(reader.Path), StringComparer.OrdinalIgnoreCase)
    .ToDictionary(group => group.Key, group => group.ToArray(), StringComparer.OrdinalIgnoreCase);

Add("SILVER PALACE LUA SCRIPT CONTAINER DIAGNOSTICS V3");
Add("==================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("AES file: " + aesFile);
Add("AES validation: PASS (342 named GUIDs + 1 zero-GUID row; values never printed)");
Add("Explicit source files requested: " + sourceFiles.Length);
Add("VfsRegistered event count: " + registeredEvents.Count);
Add("VfsMounted event count: " + mountedEvents.Count);
Add("Initial VFS mounts: " + initialMounts);
Add("Required key GUIDs in registered readers: " + requiredGuidStrings.Length);
Add("Required non-zero GUIDs matched by AES file: " + matchingRequiredKeys.Length);
Add("VFS mounts unlocked by matching named keys: " + namedKeyMounts);
Add("Embedded Default key validation against exact Extern UTOC: " + defaultKeyValidation);
Add("Embedded Default key SHA-256 fingerprint: " + defaultKeyFingerprint);
Add("VFS mounts unlocked by embedded Default key: " + defaultKeyMounts);
Add("Final mounted VFS: " + finalMounted.Length);
Add("Final unloaded VFS: " + finalUnloaded.Length);
Add("Provider indexed files: " + provider.Files.Count);
Add("");

Add("REQUESTED SOURCE STATUS");
Add("-----------------------");
foreach (var source in sourceFiles)
{
    var fullPath = Path.GetFullPath(source.Path);
    var fileInfo = new FileInfo(fullPath);
    var exists = fileInfo.Exists;
    var containerSha = exists ? Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(fullPath))) : "MISSING";
    var firstBytes = exists ? ReadHeader(fullPath, 32) : "MISSING";
    var isRegistered = readersByPath.TryGetValue(fullPath, out var matchingReaders);

    Add("SOURCE: " + source.Name);
    Add("  Path: " + fullPath);
    Add("  Exists: " + exists);
    if (exists)
    {
        Add("  FileBytes: " + fileInfo.Length);
        Add("  FileSHA256: " + containerSha);
        Add("  First32Bytes: " + firstBytes);
    }
    Add("  ReaderRegistered: " + isRegistered);
    if (isRegistered && matchingReaders is not null)
    {
        foreach (var reader in matchingReaders)
        {
            var guid = NormalizeGuid(reader.EncryptionKeyGuid);
            Add("  Reader: " + reader.GetType().Name);
            Add("    Mounted: " + mountedPaths.Contains(fullPath));
            Add("    Encrypted: " + reader.IsEncrypted);
            Add("    HasDirectoryIndex: " + reader.HasDirectoryIndex);
            Add("    EncryptionGUID: " + guid);
            Add("    GUIDExistsInAESMap: " + (guid == zeroGuidText || keyByGuid.ContainsKey(guid)));
            Add("    ReaderFiles: " + reader.Files.Count);
        }
    }
    Add("");
}

Add("REGISTERED READER INVENTORY");
Add("---------------------------");
foreach (var reader in allReaders.OrderBy(reader => reader.Path, StringComparer.OrdinalIgnoreCase))
{
    var guid = NormalizeGuid(reader.EncryptionKeyGuid);
    Add(reader.GetType().Name + " | mounted=" + mountedPaths.Contains(Path.GetFullPath(reader.Path)) +
        " | encrypted=" + reader.IsEncrypted +
        " | directoryIndex=" + reader.HasDirectoryIndex +
        " | guid=" + guid +
        " | keyInMap=" + (guid == zeroGuidText || keyByGuid.ContainsKey(guid)) +
        " | files=" + reader.Files.Count +
        " | " + reader.Path);
}
Add("");

Add("REQUIRED KEY GUID MATCH");
Add("-----------------------");
foreach (var guid in requiredGuidStrings.OrderBy(value => value, StringComparer.OrdinalIgnoreCase))
    Add(guid + " | in_AES_Key.txt=" + keyByGuid.ContainsKey(guid) + " | zeroGUID=" + (guid == zeroGuidText));
Add("");

var targets = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
{
    "s_CSM_M_Map.luac",
    "DataEnumTypeConfig.luac",
    "s_BW_CO_WorldCollectionSystem.luac"
};
Directory.CreateDirectory(outputRoot);
var exported = 0;
foreach (var source in scriptSources)
{
    var fullPath = Path.GetFullPath(source.Path);
    if (!readersByPath.TryGetValue(fullPath, out var readers))
        continue;

    foreach (var reader in readers.Where(reader => mountedPaths.Contains(fullPath)))
    {
        var hits = reader.Files.Values
            .Where(file => targets.Contains(Path.GetFileName(file.Path)))
            .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
            .ToArray();

        foreach (var file in hits)
        {
            var bytes = file.Read();
            var folder = Path.Combine(outputRoot, SafeName(source.Name));
            Directory.CreateDirectory(folder);
            var outputPath = Path.Combine(folder, SafeName(Path.GetFileName(file.Path)));
            File.WriteAllBytes(outputPath, bytes);
            exported++;
            Add("EXPORTED: " + source.Name + " | " + file.Path +
                " | uncompressedBytes=" + bytes.Length +
                " | sha256=" + Convert.ToHexString(SHA256.HashData(bytes)) +
                " | first32=" + Convert.ToHexString(bytes.AsSpan(0, Math.Min(32, bytes.Length))) +
                " | output=" + outputPath);
        }
    }
}

Add("SUMMARY");
Add("-------");
Add("Script Release PAK candidates: " + scriptSources.Count);
Add("Source readers registered: " + scriptSources.Count(source => readersByPath.ContainsKey(Path.GetFullPath(source.Path))) + "/" + scriptSources.Count);
Add("Lua target files exported: " + exported);
Add("CUE4Parse log entries: " + cueLogs.Count);
Add("");
Add("CUE4PARSE LOG (up to 250 entries)");
Add("--------------------------------");
foreach (var line in cueLogs.Take(250))
    Add(line);
if (cueLogs.Count > 250)
    Add("LOG_TRUNCATED=" + (cueLogs.Count - 250));
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot, "SilverPalace_LuaContainerDiagnosticsV3_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua container diagnostics V3 complete.");
Console.WriteLine("AES map validation: PASS");
Console.WriteLine("Registered readers: " + allReaders.Length + " (mounted=" + finalMounted.Length + ", unloaded=" + finalUnloaded.Length + ")");
Console.WriteLine("Required GUIDs matched by AES map: " + matchingRequiredKeys.Length + "/" + requiredGuidStrings.Length);
Console.WriteLine("Named-key mount count: " + namedKeyMounts);
Console.WriteLine("Embedded Default key validation: " + defaultKeyValidation);
Console.WriteLine("Files exported: " + exported);
Console.WriteLine("CUE4Parse logs: " + cueLogs.Count);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

static string NormalizeGuid(FGuid guid) =>
    guid.ToString().Replace("-", "").Replace("{", "").Replace("}", "").ToUpperInvariant();

static string ReadHeader(string path, int length)
{
    using var stream = File.OpenRead(path);
    var bytes = new byte[Math.Min(length, (int)Math.Min(stream.Length, int.MaxValue))];
    stream.ReadExactly(bytes);
    return Convert.ToHexString(bytes);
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

sealed class CollectingSink(Action<string> write) : ILogEventSink
{
    public void Emit(LogEvent logEvent)
    {
        var message = logEvent.RenderMessage();
        if (logEvent.Exception is not null)
            message += " | " + logEvent.Exception.GetType().Name + ": " + logEvent.Exception.Message;
        write(message);
    }
}
