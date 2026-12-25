using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Pak;
using CUE4Parse.UE4.Versions;

const ulong indexMask = 0x8B3C9F2A5E1D7046UL;
const uint pakMagic = 0x5A6F12E1;
const int expectedPakVersion = 11;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var appPaks = Path.Combine(app, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var downloadPaks = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v6");
var normalizedRoot = Path.Combine(outputRoot, "NormalizedPaks");
var exportRoot = Path.Combine(outputRoot, "Exports");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");
RequireFile(binaryPath, "SilverPalaceClient");
RequireFile(aesFile, "neznay AES key map");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

Directory.CreateDirectory(normalizedRoot);
Directory.CreateDirectory(exportRoot);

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
    zeroEntries.Length != 1 ||
    namedEntries.Length != 342)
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
    scriptSources.Add(("Download_" + Path.GetRelativePath(downloadPaks, path), Path.GetFullPath(path)));
}

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE LUA PAK NORMALIZED FOOTER AND KEY DIAGNOSTICS V6");
Add("==============================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Game enum: " + EGame.GAME_SilverPalace + " (" + (int)EGame.GAME_SilverPalace + ")");
Add("CUE4Parse assembly: " + typeof(PakFileReader).Assembly.FullName);
Add("AES mapping validation: PASS (342 named GUIDs + 1 zero-GUID row; values never printed)");
Add("Sources: " + scriptSources.Count);
Add("Footer XOR mask: 0x" + indexMask.ToString("X16"));
Add("Original PAK files are read-only; normalized copies are stored under the V6 output directory.");
Add("");

var prepared = new List<PreparedSource>();
foreach (var source in scriptSources)
{
    Add("SOURCE: " + source.Name);
    Add("OriginalPath: " + source.Path);

    try
    {
        var footer = ReadFooter(source.Path);
        var normalizedPath = Path.Combine(normalizedRoot, SafeName(source.Name) + ".pak");

        File.Copy(source.Path, normalizedPath, false);
        using (var stream = new FileStream(normalizedPath, FileMode.Open, FileAccess.Write, FileShare.None))
        {
            stream.Position = footer.MagicOffset + 8;
            Span<byte> value = stackalloc byte[8];
            BinaryPrimitives.WriteUInt64LittleEndian(value, footer.IndexOffset);
            stream.Write(value);
            BinaryPrimitives.WriteUInt64LittleEndian(value, footer.IndexSize);
            stream.Write(value);
            stream.Flush(true);
        }

        var originalHash = HashFile(source.Path);
        var normalizedHash = HashFile(normalizedPath);
        Add("  FileBytes: " + footer.FileLength);
        Add("  OriginalSHA256: " + originalHash);
        Add("  FooterMagicOffset: 0x" + footer.MagicOffset.ToString("X"));
        Add("  FooterVersion: " + footer.Version);
        Add("  EncodedIndexOffset: 0x" + footer.EncodedIndexOffset.ToString("X16"));
        Add("  EncodedIndexSize: 0x" + footer.EncodedIndexSize.ToString("X16"));
        Add("  DecodedIndexOffset: " + footer.IndexOffset);
        Add("  DecodedIndexSize: " + footer.IndexSize);
        Add("  DecodedIndexRangeInsideFile: " + (footer.IndexOffset <= (ulong)footer.FileLength && footer.IndexSize <= (ulong)footer.FileLength - footer.IndexOffset));
        Add("  FooterIndexHash: " + footer.IndexHash);
        Add("  NormalizedCopySHA256: " + normalizedHash);
        Add("  NormalizedCopyPath: " + normalizedPath);

        prepared.Add(new PreparedSource(
            source.Name,
            source.Path,
            normalizedPath,
            footer.MagicOffset,
            footer.IndexOffset,
            footer.IndexSize,
            footer.IndexHash,
            footer.FileLength));
    }
    catch (Exception exception)
    {
        Add("  NORMALIZATION_ERROR: " + exception.GetType().Name + ": " + exception.Message);
    }

    Add("");
}

var provider = new DefaultFileProvider(
    downloadPaks,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);
provider.Initialize();
provider.ReadScriptData = true;

var cueLogs = new List<string>();
foreach (var source in prepared)
{
    try
    {
        provider.RegisterVfs(source.NormalizedPath);
    }
    catch (Exception exception)
    {
        cueLogs.Add("REGISTER " + source.Name + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var readers = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<PakFileReader>()
    .Distinct()
    .ToArray();

var readersByPath = readers.ToDictionary(
    reader => Path.GetFullPath(reader.Path),
    reader => reader,
    StringComparer.OrdinalIgnoreCase);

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

Add("NORMALIZED READER INVENTORY");
Add("----------------------------");
Add("Prepared normalized copies: " + prepared.Count);
Add("Registered readers: " + readers.Length);
Add("Mounted readers before key submission: " + provider.MountedVfs.Count);
Add("Unloaded readers before key submission: " + provider.UnloadedVfs.Count);
Add("Embedded key extraction: " + embeddedKeyStatus);
Add("");

var passPathsByCandidate = new Dictionary<string, List<string>>(StringComparer.Ordinal);
foreach (var source in prepared)
{
    Add("READER: " + source.Name);
    if (!readersByPath.TryGetValue(Path.GetFullPath(source.NormalizedPath), out var reader))
    {
        Add("  ReaderRegistered: False");
        Add("");
        continue;
    }

    var info = reader.Info;
    var footerHashMatches = Convert.ToHexString(info.IndexHash.Hash) == source.IndexHash;
    var infoMatches = info.IndexOffset >= 0 &&
                      info.IndexSize >= 0 &&
                      (ulong)info.IndexOffset == source.IndexOffset &&
                      (ulong)info.IndexSize == source.IndexSize;

    Add("  ReaderRegistered: True");
    Add("  ReaderInfo.IndexOffset: " + info.IndexOffset);
    Add("  ReaderInfo.IndexSize: " + info.IndexSize);
    Add("  ReaderInfo.IndexHash: " + info.IndexHash);
    Add("  ReaderInfoMatchesDecodedFooter: " + infoMatches);
    Add("  ReaderHashMatchesFooter: " + footerHashMatches);
    Add("  Reader.IsEncrypted: " + reader.IsEncrypted);
    Add("  Reader.EncryptionKeyGuid: " + NormalizeGuid(reader.EncryptionKeyGuid));
    Add("  Reader.FilesBeforeMount: " + reader.Files.Count);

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
                paths.Add(source.NormalizedPath);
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
foreach (var candidate in candidates)
{
    if (!passPathsByCandidate.TryGetValue(candidate.Name, out var matchingPaths) || matchingPaths.Count == 0)
    {
        Add("CANDIDATE SUMMARY: " + candidate.Name + " | perPakPass=0 | mounted=0 | exported=0");
        Add("");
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
            cueLogs.Add("MOUNT REGISTER " + matchingPath + " | " + exception.GetType().Name + ": " + exception.Message);
        }
    }

    var mountedCount = 0;
    try
    {
        mountedCount = mountProvider.SubmitKey(new FGuid(0), candidate.Key);
    }
    catch (Exception exception)
    {
        cueLogs.Add("SUBMIT " + candidate.Name + " | " + exception.GetType().Name + ": " + exception.Message);
    }

    var mountedReaders = mountProvider.MountedVfs.OfType<PakFileReader>().ToArray();
    var candidateExports = 0;

    foreach (var reader in mountedReaders)
    {
        var source = prepared.FirstOrDefault(item =>
            Path.GetFullPath(item.NormalizedPath).Equals(Path.GetFullPath(reader.Path), StringComparison.OrdinalIgnoreCase));

        if (source is null)
            continue;

        var hits = reader.Files.Values
            .Where(file => targetNames.Contains(Path.GetFileName(file.Path)))
            .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
            .ToArray();

        foreach (var file in hits)
        {
            var bytes = file.Read();
            var folder = Path.Combine(exportRoot, SafeName(candidate.Name), SafeName(source.Name));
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

    Add("CANDIDATE SUMMARY: " + candidate.Name +
        " | individuallyValidated=" + matchingPaths.Count +
        " | SubmitKeyMounted=" + mountedCount +
        " | mountedReaders=" + mountedReaders.Length +
        " | targetFilesExported=" + candidateExports);
    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Requested sources: " + scriptSources.Count);
Add("Successfully normalized copies: " + prepared.Count);
Add("Registered normalized readers: " + readers.Length);
Add("AES candidate count: " + candidates.Count);
Add("Lua target files exported: " + totalExported);
Add("CUE4Parse operation errors: " + cueLogs.Count);
foreach (var candidate in candidates)
{
    var count = passPathsByCandidate.TryGetValue(candidate.Name, out var matches) ? matches.Count : 0;
    Add("Candidate pass count: " + candidate.Name + " = " + count);
}

if (cueLogs.Count > 0)
{
    Add("");
    Add("CUE4PARSE OPERATION ERRORS");
    Add("-------------------------");
    foreach (var line in cueLogs.Take(250))
        Add(line);
    if (cueLogs.Count > 250)
        Add("LOG_TRUNCATED=" + (cueLogs.Count - 250));
}

Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_LuaPakNormalizedFooterDiagnosticsV6_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua PAK normalized-footer diagnostics V6 complete.");
Console.WriteLine("AES map validation: PASS");
Console.WriteLine("Script Release PAK candidates: " + scriptSources.Count);
Console.WriteLine("Normalized copies: " + prepared.Count);
Console.WriteLine("Registered readers: " + readers.Length);
Console.WriteLine("Embedded key extraction: " + embeddedKeyStatus);
foreach (var candidate in candidates)
{
    var count = passPathsByCandidate.TryGetValue(candidate.Name, out var matches) ? matches.Count : 0;
    Console.WriteLine(candidate.Name + ": perPakPass=" + count);
}
Console.WriteLine("Files exported: " + totalExported);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

static FooterInfo ReadFooter(string path)
{
    using var stream = File.OpenRead(path);
    var fileLength = stream.Length;
    var count = (int)Math.Min(1024, fileLength);
    stream.Position = fileLength - count;
    var tail = new byte[count];
    stream.ReadExactly(tail);

    var matches = new List<FooterInfo>();
    for (var i = 0; i <= tail.Length - 44; i++)
    {
        if (BinaryPrimitives.ReadUInt32LittleEndian(tail.AsSpan(i, 4)) != 0x5A6F12E1)
            continue;

        var version = BinaryPrimitives.ReadInt32LittleEndian(tail.AsSpan(i + 4, 4));
        if (version != 11)
            continue;

        var encodedOffset = BinaryPrimitives.ReadUInt64LittleEndian(tail.AsSpan(i + 8, 8));
        var encodedSize = BinaryPrimitives.ReadUInt64LittleEndian(tail.AsSpan(i + 16, 8));
        var indexOffset = encodedOffset ^ 0x8B3C9F2A5E1D7046UL;
        var indexSize = encodedSize ^ 0x8B3C9F2A5E1D7046UL;

        if (indexOffset > (ulong)fileLength ||
            indexSize == 0 ||
            indexSize > (ulong)fileLength - indexOffset)
            continue;

        var indexHash = Convert.ToHexString(tail.AsSpan(i + 24, 20));
        matches.Add(new FooterInfo(
            fileLength - count + i,
            version,
            encodedOffset,
            encodedSize,
            indexOffset,
            indexSize,
            indexHash,
            fileLength));
    }

    if (matches.Count != 1)
        throw new InvalidDataException("Expected exactly one valid Silver Palace PAK footer; found " + matches.Count + ".");

    return matches[0];
}

static string HashFile(string path)
{
    using var stream = File.OpenRead(path);
    return Convert.ToHexString(SHA256.HashData(stream));
}

static string NormalizeGuid(FGuid guid) =>
    guid.ToString().Replace("-", "").Replace("{", "").Replace("}", "").ToUpperInvariant();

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

sealed record PreparedSource(
    string Name,
    string OriginalPath,
    string NormalizedPath,
    long FooterMagicOffset,
    ulong IndexOffset,
    ulong IndexSize,
    string IndexHash,
    long FileLength);

sealed record FooterInfo(
    long MagicOffset,
    int Version,
    ulong EncodedIndexOffset,
    ulong EncodedIndexSize,
    ulong IndexOffset,
    ulong IndexSize,
    string IndexHash,
    long FileLength);
