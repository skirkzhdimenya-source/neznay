using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Pak;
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
var aesFile = Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v4");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");
RequireFile(binaryPath, "SilverPalaceClient");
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

var initialProvider = new DefaultFileProvider(
    downloadPaks,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);
initialProvider.Initialize();
initialProvider.ReadScriptData = true;

foreach (var source in scriptSources)
{
    try
    {
        initialProvider.RegisterVfs(source.Path);
    }
    catch (Exception exception)
    {
        Add("REGISTER_CALL_EXCEPTION: " + source.Name + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var readers = initialProvider.MountedVfs
    .Concat(initialProvider.UnloadedVfs)
    .OfType<PakFileReader>()
    .Distinct()
    .ToArray();

var readersByPath = readers.ToDictionary(reader => Path.GetFullPath(reader.Path), reader => reader, StringComparer.OrdinalIgnoreCase);
var candidates = new List<(string Name, FAesKey Key)>();
candidates.Add(("AES_Key.txt zero-GUID row", new FAesKey(zeroEntries[0].Key)));

var embeddedKeyStatus = "NOT_READ";
try
{
    var keyBytes = ReadStaticKey(binaryPath, 0x10A8249F8, 32);
    try
    {
        candidates.Add(("SilverPalaceClient embedded candidate VA_0x10A8249F8", new FAesKey(Convert.ToHexString(keyBytes))));
        embeddedKeyStatus = "READ";
    }
    finally
    {
        CryptographicOperations.ZeroMemory(keyBytes);
    }
}
catch (Exception exception)
{
    embeddedKeyStatus = "ERROR_" + exception.GetType().Name + ": " + exception.Message;
}

var targetNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
{
    "s_CSM_M_Map.luac",
    "DataEnumTypeConfig.luac",
    "s_BW_CO_WorldCollectionSystem.luac"
};

Add("SILVER PALACE LUA PAK DEFAULT-KEY DIAGNOSTICS V4");
Add("================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("AES mapping validation: PASS (342 named GUIDs + 1 zero-GUID row; values never printed)");
Add("Script Release PAK candidates: " + scriptSources.Count);
Add("PAK readers registered: " + readers.Length);
Add("Embedded candidate extraction: " + embeddedKeyStatus);
Add("Initial provider RequiredKeys: " + initialProvider.RequiredKeys.Count);
Add("Initial provider MountedVfs: " + initialProvider.MountedVfs.Count);
Add("Initial provider UnloadedVfs: " + initialProvider.UnloadedVfs.Count);
Add("");
Add("PER-PAK KEY VALIDATION");
Add("----------------------");

var passPathsByCandidate = new Dictionary<string, List<string>>(StringComparer.Ordinal);
foreach (var source in scriptSources)
{
    var path = Path.GetFullPath(source.Path);
    var fileInfo = new FileInfo(path);
    var exists = fileInfo.Exists;
    Add("SOURCE: " + source.Name);
    Add("  Path: " + path);
    Add("  Exists: " + exists);
    if (exists)
    {
        Add("  FileBytes: " + fileInfo.Length);
        Add("  FileSHA256: " + Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))));
        Add("  First32Bytes: " + ReadHeader(path, 32));
    }

    if (!readersByPath.TryGetValue(path, out var reader))
    {
        Add("  ReaderRegistered: False");
        Add("");
        continue;
    }

    Add("  ReaderRegistered: True");
    Add("  ReaderType: " + reader.GetType().Name);
    Add("  Encrypted: " + reader.IsEncrypted);
    Add("  EncryptionGUID: " + NormalizeGuid(reader.EncryptionKeyGuid));
    Add("  HasDirectoryIndex: " + reader.HasDirectoryIndex);
    Add("  FilesBeforeMount: " + reader.Files.Count);

    foreach (var candidate in candidates)
    {
        var result = "FAIL";
        var detail = "";
        try
        {
            if (reader.TestAesKey(candidate.Key))
            {
                result = "PASS";
                if (!passPathsByCandidate.TryGetValue(candidate.Name, out var paths))
                {
                    paths = new List<string>();
                    passPathsByCandidate[candidate.Name] = paths;
                }
                paths.Add(path);
            }
        }
        catch (Exception exception)
        {
            result = "ERROR";
            detail = exception.GetType().Name + ": " + exception.Message;
        }

        Add("  Candidate [" + candidate.Name + "]: " + result +
            (detail.Length > 0 ? " | " + detail : ""));
    }
    Add("");
}

var totalExported = 0;
var candidateMountResults = new List<(string Name, int Matched, int Mounted, int Exported)>();
foreach (var candidate in candidates)
{
    if (!passPathsByCandidate.TryGetValue(candidate.Name, out var matchingPaths) || matchingPaths.Count == 0)
    {
        candidateMountResults.Add((candidate.Name, 0, 0, 0));
        continue;
    }

    var mountProvider = new DefaultFileProvider(
        downloadPaks,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);
    mountProvider.Initialize();
    mountProvider.ReadScriptData = true;

    foreach (var matchingPath in matchingPaths)
    {
        try
        {
            mountProvider.RegisterVfs(matchingPath);
        }
        catch (Exception exception)
        {
            Add("CANDIDATE_REGISTER_EXCEPTION: " + candidate.Name + " | " + matchingPath +
                " | " + exception.GetType().Name + ": " + exception.Message);
        }
    }

    var mountedCount = 0;
    try
    {
        mountedCount = mountProvider.SubmitKey(new FGuid(0), candidate.Key);
    }
    catch (Exception exception)
    {
        Add("CANDIDATE_SUBMIT_EXCEPTION: " + candidate.Name + " | " +
            exception.GetType().Name + ": " + exception.Message);
    }

    var mountedReaders = mountProvider.MountedVfs.OfType<PakFileReader>().ToArray();
    var candidateExports = 0;
    foreach (var reader in mountedReaders)
    {
        var source = scriptSources.FirstOrDefault(item =>
            Path.GetFullPath(item.Path).Equals(Path.GetFullPath(reader.Path), StringComparison.OrdinalIgnoreCase));
        if (string.IsNullOrEmpty(source.Path))
            continue;

        var hits = reader.Files.Values
            .Where(file => targetNames.Contains(Path.GetFileName(file.Path)))
            .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
            .ToArray();

        foreach (var file in hits)
        {
            var bytes = file.Read();
            var folder = Path.Combine(outputRoot, SafeName(candidate.Name), SafeName(source.Name));
            Directory.CreateDirectory(folder);
            var outputPath = Path.Combine(folder, SafeName(Path.GetFileName(file.Path)));
            File.WriteAllBytes(outputPath, bytes);
            candidateExports++;
            totalExported++;
            Add("EXPORTED: candidate=" + candidate.Name +
                " | source=" + source.Name +
                " | asset=" + file.Path +
                " | uncompressedBytes=" + bytes.Length +
                " | sha256=" + Convert.ToHexString(SHA256.HashData(bytes)) +
                " | first32=" + Convert.ToHexString(bytes.AsSpan(0, Math.Min(32, bytes.Length))) +
                " | output=" + outputPath);
        }
    }

    candidateMountResults.Add((candidate.Name, matchingPaths.Count, mountedCount, candidateExports));
    Add("CANDIDATE MOUNT SUMMARY: " + candidate.Name +
        " | individuallyValidated=" + matchingPaths.Count +
        " | SubmitKeyMounted=" + mountedCount +
        " | mountedReaders=" + mountedReaders.Length +
        " | targetFilesExported=" + candidateExports);
    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Registered PAK readers: " + readers.Length + "/" + scriptSources.Count);
foreach (var candidate in candidateMountResults)
    Add("Candidate result: " + candidate.Name +
        " | perPakPass=" + candidate.Matched +
        " | mounted=" + candidate.Mounted +
        " | exported=" + candidate.Exported);
Add("Lua target files exported: " + totalExported);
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
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_LuaPakDefaultKeyDiagnosticsV4_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua PAK default-key diagnostics V4 complete.");
Console.WriteLine("AES map validation: PASS");
Console.WriteLine("Script Release PAK candidates: " + scriptSources.Count);
Console.WriteLine("PAK readers registered: " + readers.Length);
Console.WriteLine("Embedded key extraction: " + embeddedKeyStatus);
foreach (var candidate in candidateMountResults)
    Console.WriteLine(candidate.Name + ": perPakPass=" + candidate.Matched +
        ", mounted=" + candidate.Mounted + ", exported=" + candidate.Exported);
Console.WriteLine("Files exported: " + totalExported);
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
