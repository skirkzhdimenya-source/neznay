using System.Buffers.Binary;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Pak;
using CUE4Parse.UE4.Versions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var appPaks = Path.Combine(app, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var downloadPaks = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v6");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");
RequireFile(binaryPath, "SilverPalaceClient");
RequireFile(aesFile, "neznay AES key map");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

const ulong indexFieldsXorMask = 0x8B3C9F2A5E1D7046UL;
const uint pakMagic = 0x5A6F12E1;
const int expectedVersion = 11;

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

var sources = new List<(string Name, string Path)>();
var appPak = Path.GetFullPath(Path.Combine(appPaks, "pakchunk0_scriptrelease-iosclient.pak"));
RequireFile(appPak, "App ScriptRelease PAK");
sources.Add(("AppBundle_ScriptRelease", appPak));

foreach (var path in Directory.EnumerateFiles(downloadPaks, "*scriptrelease*.pak", SearchOption.AllDirectories)
             .OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
{
    var fullPath = Path.GetFullPath(path);
    sources.Add(("Download_" + Path.GetRelativePath(downloadPaks, fullPath), fullPath));
}

var candidates = new List<(string Name, FAesKey Key)>
{
    ("AES_Key_txt_Zero_GUID", new FAesKey(zeroEntries[0].Key))
};

var embeddedKeyStatus = "NOT_READ";
try
{
    var keyBytes = ReadStaticKey(binaryPath, 0x10A8249F8, 32);
    try
    {
        candidates.Add(("SilverPalaceClient_Embedded_Default_Candidate", new FAesKey(Convert.ToHexString(keyBytes))));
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

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE LUA PAK FOOTER XOR AND DEFAULT-KEY DIAGNOSTICS V6");
Add("===============================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Game enum: " + EGame.GAME_SilverPalace);
Add("CUE4Parse assembly: " + typeof(PakFileReader).Assembly.FullName);
Add("AES mapping validation: PASS (342 named GUIDs + 1 zero-GUID row; values never printed)");
Add("Sources: " + sources.Count);
Add("Embedded candidate extraction: " + embeddedKeyStatus);
Add("Footer layout: zero GUID + encrypted flag + PAK magic + version + encoded offset + encoded size + hash");
Add("Observed CUE4Parse field relation: reader.Info.IndexOffset/IndexSize = raw footer fields XOR 0x" + indexFieldsXorMask.ToString("X16"));
Add("Normalization rule: use raw footer IndexOffset/IndexSize directly (do not XOR them again).");
Add("");

var footerValidCount = 0;
foreach (var source in sources)
{
    Add("FOOTER: " + source.Name);
    try
    {
        var footer = ReadFooter(source.Path);
        var fileInfo = new FileInfo(source.Path);
        using var reader = CreateReader(source.Path);

        var encodedOffsetAsParsed = unchecked((ulong)reader.Info.IndexOffset);
        var encodedSizeAsParsed = unchecked((ulong)reader.Info.IndexSize);
        var cue4ParseXorRelationMatches =
            encodedOffsetAsParsed == (footer.EncodedIndexOffset ^ indexFieldsXorMask) &&
            encodedSizeAsParsed == (footer.EncodedIndexSize ^ indexFieldsXorMask);

        var normalizedOffset = footer.EncodedIndexOffset;
        var normalizedSize = footer.EncodedIndexSize;
        var rangeValid = normalizedOffset <= (ulong)fileInfo.Length &&
                         normalizedSize <= (ulong)fileInfo.Length - normalizedOffset;
        var aligned = normalizedSize > 0 && normalizedSize % (ulong)CUE4Parse.Encryption.Aes.Aes.ALIGN == 0;
        var hashMatches = reader.Info.IndexHash.ToString().Equals(footer.IndexHash, StringComparison.OrdinalIgnoreCase);

        Add("  FileBytes: " + fileInfo.Length);
        Add("  FooterGuidIsZero: " + footer.GuidIsZero);
        Add("  EncryptedIndex: " + footer.EncryptedIndex);
        Add("  Magic: 0x" + footer.Magic.ToString("X8"));
        Add("  Version: " + footer.Version);
        Add("  CUE4ParseFieldsFollowObservedXorRelation: " + cue4ParseXorRelationMatches);
        Add("  CUE4ParseRawFieldsEqualFooter: " +
            (encodedOffsetAsParsed == normalizedOffset && encodedSizeAsParsed == normalizedSize));
        Add("  RawFooterIndexOffset: " + normalizedOffset);
        Add("  RawFooterIndexSize: " + normalizedSize);
        Add("  IndexRangeInsideFile: " + rangeValid);
        Add("  IndexSizeAesAligned: " + aligned);
        Add("  IndexHashMatches: " + hashMatches);

        if (!footer.GuidIsZero || !footer.EncryptedIndex || footer.Magic != pakMagic ||
            footer.Version != expectedVersion || !cue4ParseXorRelationMatches || !rangeValid || !aligned || !hashMatches)
        {
            Add("  FooterValidation: FAIL");
            Add("");
            continue;
        }

        PatchIndexFields(reader, checked((long)normalizedOffset), checked((long)normalizedSize));
        Add("  InMemoryCUE4ParseIndexFieldsPatchedToRawFooterValues: " +
            (reader.Info.IndexOffset == (long)normalizedOffset && reader.Info.IndexSize == (long)normalizedSize));
        footerValidCount++;
    }
    catch (Exception exception)
    {
        Add("  FooterValidation: ERROR " + exception.GetType().Name + ": " + exception.Message);
    }
    Add("");
}

Add("FOOTER VALIDATION SUMMARY");
Add("-------------------------");
Add("Valid custom footers: " + footerValidCount + "/" + sources.Count);
Add("");

var candidateResults = new List<(string Name, int PerPakPass, int Mounted, int Exported)>();
var totalExported = 0;

foreach (var candidate in candidates)
{
    Add("KEY CANDIDATE: " + candidate.Name);
    var provider = new DefaultFileProvider(
        downloadPaks,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);
    provider.Initialize();
    provider.ReadScriptData = true;

    foreach (var source in sources)
    {
        try
        {
            provider.RegisterVfs(source.Path);
        }
        catch (Exception exception)
        {
            Add("  REGISTER_EXCEPTION: " + source.Name + " | " +
                exception.GetType().Name + ": " + exception.Message);
        }
    }

    var readers = provider.MountedVfs.Concat(provider.UnloadedVfs)
        .OfType<PakFileReader>()
        .Distinct()
        .ToArray();

    var passCount = 0;
    foreach (var reader in readers)
    {
        var source = sources.FirstOrDefault(item =>
            Path.GetFullPath(item.Path).Equals(Path.GetFullPath(reader.Path), StringComparison.OrdinalIgnoreCase));

        if (string.IsNullOrEmpty(source.Path))
            continue;

        try
        {
            var footer = ReadFooter(source.Path);
            var normalizedOffset = footer.EncodedIndexOffset;
            var normalizedSize = footer.EncodedIndexSize;
            if (normalizedOffset > (ulong)reader.Length ||
                normalizedSize > (ulong)reader.Length - normalizedOffset ||
                normalizedOffset > long.MaxValue ||
                normalizedSize > long.MaxValue)
            {
                Add("  INVALID_RANGE: " + source.Name);
                continue;
            }

            PatchIndexFields(reader, (long)normalizedOffset, (long)normalizedSize);
            if (reader.TestAesKey(candidate.Key))
            {
                passCount++;
                Add("  AES_INDEX_VALID: " + source.Name);
            }
            else
            {
                Add("  AES_INDEX_INVALID: " + source.Name);
            }
        }
        catch (Exception exception)
        {
            Add("  TEST_ERROR: " + source.Name + " | " +
                exception.GetType().Name + ": " + exception.Message);
        }
    }

    var mountedCount = 0;
    try
    {
        mountedCount = provider.SubmitKey(new FGuid(0), candidate.Key);
    }
    catch (Exception exception)
    {
        Add("  SUBMIT_KEY_EXCEPTION: " + exception.GetType().Name + ": " + exception.Message);
    }

    var mountedReaders = provider.MountedVfs.OfType<PakFileReader>().ToArray();
    var candidateExports = 0;
    foreach (var reader in mountedReaders)
    {
        var source = sources.FirstOrDefault(item =>
            Path.GetFullPath(item.Path).Equals(Path.GetFullPath(reader.Path), StringComparison.OrdinalIgnoreCase));
        if (string.IsNullOrEmpty(source.Path))
            continue;

        var hits = reader.Files.Values
            .Where(file => targetNames.Contains(Path.GetFileName(file.Path)))
            .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
            .ToArray();

        foreach (var file in hits)
        {
            try
            {
                var bytes = file.Read();
                var folder = Path.Combine(outputRoot, SafeName(candidate.Name), SafeName(source.Name));
                Directory.CreateDirectory(folder);
                var outputPath = Path.Combine(folder, SafeName(Path.GetFileName(file.Path)));
                File.WriteAllBytes(outputPath, bytes);
                candidateExports++;
                totalExported++;
                Add("  EXPORTED: source=" + source.Name +
                    " | asset=" + file.Path +
                    " | uncompressedBytes=" + bytes.Length +
                    " | sha256=" + Convert.ToHexString(SHA256.HashData(bytes)) +
                    " | first32=" + Convert.ToHexString(bytes.AsSpan(0, Math.Min(32, bytes.Length))) +
                    " | output=" + outputPath);
            }
            catch (Exception exception)
            {
                Add("  EXPORT_ERROR: " + source.Name + " | " + file.Path + " | " +
                    exception.GetType().Name + ": " + exception.Message);
            }
        }
    }

    candidateResults.Add((candidate.Name, passCount, mountedReaders.Length, candidateExports));
    Add("  Candidate summary: perPakPass=" + passCount +
        " | SubmitKeyMounted=" + mountedCount +
        " | mountedReaders=" + mountedReaders.Length +
        " | targetFilesExported=" + candidateExports);
    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Valid custom footers: " + footerValidCount + "/" + sources.Count);
foreach (var result in candidateResults)
{
    Add("Candidate result: " + result.Name +
        " | perPakPass=" + result.PerPakPass +
        " | mounted=" + result.Mounted +
        " | exported=" + result.Exported);
}
Add("Lua target files exported: " + totalExported);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_LuaPakFooterXorKeyDiagnosticsV6_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua PAK footer XOR/key diagnostics V6 complete.");
Console.WriteLine("Sources: " + sources.Count);
Console.WriteLine("Valid custom footers: " + footerValidCount + "/" + sources.Count);
Console.WriteLine("Embedded key extraction: " + embeddedKeyStatus);
foreach (var result in candidateResults)
{
    Console.WriteLine(result.Name + ": perPakPass=" + result.PerPakPass +
        ", mounted=" + result.Mounted + ", exported=" + result.Exported);
}
Console.WriteLine("Files exported: " + totalExported);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

static (bool GuidIsZero, bool EncryptedIndex, uint Magic, int Version,
    ulong EncodedIndexOffset, ulong EncodedIndexSize, string IndexHash) ReadFooter(string path)
{
    const int footerStartDistance = 221;
    using var stream = File.OpenRead(path);
    if (stream.Length < footerStartDistance)
        throw new InvalidDataException("File is shorter than the expected footer.");
    stream.Position = stream.Length - footerStartDistance;
    using var reader = new BinaryReader(stream, Encoding.UTF8, leaveOpen: true);

    var guid = reader.ReadBytes(16);
    if (guid.Length != 16)
        throw new EndOfStreamException("Truncated footer GUID.");
    var guidIsZero = guid.All(value => value == 0);
    var encryptedIndex = reader.ReadByte() != 0;
    var magic = reader.ReadUInt32();
    var version = reader.ReadInt32();
    var encodedOffset = reader.ReadUInt64();
    var encodedSize = reader.ReadUInt64();
    var hash = reader.ReadBytes(20);
    if (hash.Length != 20)
        throw new EndOfStreamException("Truncated footer index hash.");

    return (guidIsZero, encryptedIndex, magic, version, encodedOffset, encodedSize, Convert.ToHexString(hash));
}

static PakFileReader CreateReader(string path)
{
    var versions = new VersionContainer(EGame.GAME_SilverPalace);
    return new PakFileReader(path, versions);
}

static void PatchIndexFields(PakFileReader reader, long indexOffset, long indexSize)
{
    var info = reader.Info;
    var type = info.GetType();
    var offsetField = type.GetField("IndexOffset", BindingFlags.Instance | BindingFlags.Public)
        ?? throw new MissingFieldException(type.FullName, "IndexOffset");
    var sizeField = type.GetField("IndexSize", BindingFlags.Instance | BindingFlags.Public)
        ?? throw new MissingFieldException(type.FullName, "IndexSize");

    offsetField.SetValue(info, indexOffset);
    sizeField.SetValue(info, indexSize);

    if (info.IndexOffset != indexOffset || info.IndexSize != indexSize)
        throw new InvalidOperationException("CUE4Parse index fields could not be updated in memory.");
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
