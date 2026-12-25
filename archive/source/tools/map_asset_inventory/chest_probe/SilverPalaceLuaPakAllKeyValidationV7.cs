using System.Buffers.Binary;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.UE4.Pak;
using CUE4Parse.UE4.Versions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var appPaks = Path.Combine(app, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var downloadPaks = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v7");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");
RequireFile(binaryPath, "SilverPalaceClient");
RequireFile(aesFile, "neznay AES key map");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

const int footerStartDistance = 221;
const uint pakMagic = 0x5A6F12E1;
const ulong observedInfoXorMask = 0x8B3C9F2A5E1D7046UL;

var aesMatches = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value.ToUpperInvariant()))
    .ToArray();

const string zeroGuid = "00000000000000000000000000000000";
var zeroEntries = aesMatches.Where(entry => entry.Guid == zeroGuid).ToArray();
var namedEntries = aesMatches.Where(entry => entry.Guid != zeroGuid).ToArray();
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

var candidates = new List<(string Label, string Guid, string Kind, FAesKey Key)>();
foreach (var entry in namedEntries)
    candidates.Add(("Named_AES_Key", entry.Guid, "Named", new FAesKey(entry.Key)));
candidates.Add(("AES_Key_txt_Zero_GUID", zeroGuid, "ZeroDefault", new FAesKey(zeroEntries[0].Key)));

var embeddedKeyStatus = "NOT_READ";
try
{
    var keyBytes = ReadStaticKey(binaryPath, 0x10A8249F8, 32);
    try
    {
        candidates.Add(("SilverPalaceClient_Embedded_Default_Candidate", "NO_GUID", "Embedded", new FAesKey(Convert.ToHexString(keyBytes))));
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

Add("SILVER PALACE LUA PAK ALL-KEY INDEX VALIDATION V7");
Add("================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Game enum: " + EGame.GAME_SilverPalace);
Add("CUE4Parse assembly: " + typeof(PakFileReader).Assembly.FullName);
Add("AES mapping validation: PASS (342 named GUIDs + 1 zero-GUID row; values never printed)");
Add("Sources: " + sources.Count);
Add("Named AES candidates: " + namedEntries.Length);
Add("Total AES candidates tested per PAK: " + candidates.Count);
Add("Embedded candidate extraction: " + embeddedKeyStatus);
Add("CUE4Parse metadata normalization: raw footer Offset/Size assigned in memory");
Add("Observed parser relation: parsed Info fields = raw footer fields XOR 0x" + observedInfoXorMask.ToString("X16"));
Add("");

var allMatches = new Dictionary<string, int>(StringComparer.Ordinal);
var totalExports = 0;
var validFooterCount = 0;
var successfulMounts = 0;

foreach (var source in sources)
{
    Add("PAK: " + source.Name);
    using var reader = new PakFileReader(source.Path, new VersionContainer(EGame.GAME_SilverPalace));

    var footer = ReadFooter(source.Path);
    var fileLength = reader.Length;
    var offsetValid = footer.IndexOffset <= (ulong)fileLength;
    var sizeValid = offsetValid && footer.IndexSize <= (ulong)fileLength - footer.IndexOffset;
    var aligned = footer.IndexSize > 0 && footer.IndexSize % 16 == 0;
    var hashMatches = reader.Info.IndexHash.ToString().Equals(footer.IndexHash, StringComparison.OrdinalIgnoreCase);
    var parsedRelationMatches =
        unchecked((ulong)reader.Info.IndexOffset) == (footer.IndexOffset ^ observedInfoXorMask) &&
        unchecked((ulong)reader.Info.IndexSize) == (footer.IndexSize ^ observedInfoXorMask);

    Add("  FooterGuidIsZero: " + footer.GuidIsZero);
    Add("  EncryptedIndex: " + footer.EncryptedIndex);
    Add("  Magic: 0x" + footer.Magic.ToString("X8"));
    Add("  Version: " + footer.Version);
    Add("  RawIndexOffset: " + footer.IndexOffset);
    Add("  RawIndexSize: " + footer.IndexSize);
    Add("  RangeValid: " + sizeValid);
    Add("  AesAligned: " + aligned);
    Add("  IndexHashMatches: " + hashMatches);
    Add("  CUE4ParseXorRelationMatches: " + parsedRelationMatches);

    if (!footer.GuidIsZero || !footer.EncryptedIndex || footer.Magic != pakMagic ||
        footer.Version != 11 || !sizeValid || !aligned || !hashMatches || !parsedRelationMatches)
    {
        Add("  FooterValidation: FAIL");
        Add("");
        continue;
    }

    PatchIndexFields(reader, checked((long)footer.IndexOffset), checked((long)footer.IndexSize));
    validFooterCount++;

    var matchingCandidates = new List<(string Label, string Guid, string Kind, FAesKey Key)>();
    foreach (var candidate in candidates)
    {
        try
        {
            if (reader.TestAesKey(candidate.Key))
                matchingCandidates.Add(candidate);
        }
        catch (Exception exception)
        {
            Add("  KEY_TEST_ERROR: candidate=" + candidate.Label +
                " guid=" + candidate.Guid + " | " +
                exception.GetType().Name + ": " + exception.Message);
        }
    }

    if (matchingCandidates.Count == 0)
    {
        Add("  AES_KEY_MATCHES: NONE (tested " + candidates.Count + " candidates)");
        Add("");
        continue;
    }

    Add("  AES_KEY_MATCH_COUNT: " + matchingCandidates.Count);
    var mountedForThisPak = false;

    foreach (var candidate in matchingCandidates)
    {
        Add("  AES_KEY_MATCH: kind=" + candidate.Kind + " guid=" + candidate.Guid);
        allMatches[candidate.Kind + ":" + candidate.Guid] =
            allMatches.GetValueOrDefault(candidate.Kind + ":" + candidate.Guid) + 1;

        reader.AesKey = candidate.Key;
        try
        {
            reader.Mount(StringComparer.OrdinalIgnoreCase);
            successfulMounts++;
            mountedForThisPak = true;
            Add("  MOUNT_SUCCESS: keyGuid=" + candidate.Guid + " files=" + reader.Files.Count);

            var hits = reader.Files.Values
                .Where(file => targetNames.Contains(Path.GetFileName(file.Path)))
                .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
                .ToArray();

            foreach (var file in hits)
            {
                try
                {
                    var bytes = file.Read();
                    var folder = Path.Combine(outputRoot, SafeName(candidate.Kind + "_" + candidate.Guid), SafeName(source.Name));
                    Directory.CreateDirectory(folder);
                    var outputPath = Path.Combine(folder, SafeName(Path.GetFileName(file.Path)));
                    File.WriteAllBytes(outputPath, bytes);
                    totalExports++;
                    Add("  EXPORTED: asset=" + file.Path +
                        " | uncompressedBytes=" + bytes.Length +
                        " | sha256=" + Convert.ToHexString(SHA256.HashData(bytes)) +
                        " | first32=" + Convert.ToHexString(bytes.AsSpan(0, Math.Min(32, bytes.Length))) +
                        " | output=" + outputPath);
                }
                catch (Exception exception)
                {
                    Add("  EXPORT_ERROR: " + file.Path + " | " +
                        exception.GetType().Name + ": " + exception.Message);
                }
            }
            break;
        }
        catch (Exception exception)
        {
            Add("  MOUNT_ERROR: keyGuid=" + candidate.Guid + " | " +
                exception.GetType().Name + ": " + exception.Message);
        }
    }

    if (!mountedForThisPak)
        Add("  MOUNT_SUCCESS: NONE");
    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Registered source candidates: " + sources.Count);
Add("Valid custom footers: " + validFooterCount + "/" + sources.Count);
Add("Named AES keys tested: " + namedEntries.Length);
Add("Total AES candidates tested per PAK: " + candidates.Count);
Add("Successful PAK mounts: " + successfulMounts);
Add("Lua target files exported: " + totalExports);
Add("MATCHING KEY COUNTS (GUIDs only; no key values)");
foreach (var match in allMatches.OrderBy(pair => pair.Key, StringComparer.Ordinal))
    Add("  " + match.Key + " | matchingPaks=" + match.Value);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_LuaPakAllKeyValidationV7_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua PAK all-key validation V7 complete.");
Console.WriteLine("Sources: " + sources.Count);
Console.WriteLine("Valid custom footers: " + validFooterCount + "/" + sources.Count);
Console.WriteLine("Named AES keys tested: " + namedEntries.Length);
Console.WriteLine("Total candidates per PAK: " + candidates.Count);
Console.WriteLine("Successful PAK mounts: " + successfulMounts);
Console.WriteLine("Lua target files exported: " + totalExports);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

static (bool GuidIsZero, bool EncryptedIndex, uint Magic, int Version,
    ulong IndexOffset, ulong IndexSize, string IndexHash) ReadFooter(string path)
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
    var indexOffset = reader.ReadUInt64();
    var indexSize = reader.ReadUInt64();
    var hash = reader.ReadBytes(20);
    if (hash.Length != 20)
        throw new EndOfStreamException("Truncated footer index hash.");

    return (guidIsZero, encryptedIndex, magic, version, indexOffset, indexSize, Convert.ToHexString(hash));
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
