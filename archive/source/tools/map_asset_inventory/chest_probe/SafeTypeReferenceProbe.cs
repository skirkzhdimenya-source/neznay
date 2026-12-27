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
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = args.Length > 1 ? Path.GetFullPath(args[1]) : Path.Combine(home, "neznay", "archive", "evidence", "probe_bundles", "safe_type_reference_probe");
const string excludedVersionToken = "1.0.0.33-001";
const long maxDataFileSize = 2L * 1024 * 1024;

var tableDataPath = Path.GetFullPath(Path.Combine(playCoverPakRoot, "pakchunk0-tabledata-iosclient.pak"));
var externPath = Path.GetFullPath(Path.Combine(playCoverPakRoot, "pakchunk0-extern-iosclient.utoc"));

RequireDirectory(pakRoot, "PersistentDownloadDir Paks root");
RequireFile(aesFile, "AES key mapping file");
RequireFile(tableDataPath, "TableData PAK");
RequireFile(externPath, "Extern UTOC");
RequireFile(Path.ChangeExtension(externPath, ".ucas"), "Extern UCAS");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

var records = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value))
    .ToArray();

const string zeroGuidText = "00000000000000000000000000000000";
var namedKeys = records.Where(record => record.Guid != zeroGuidText).ToArray();
var defaultRecords = records.Where(record => record.Guid == zeroGuidText).ToArray();

if (records.Length != 343 ||
    records.Select(record => record.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 343 ||
    namedKeys.Length != 342 ||
    defaultRecords.Length != 1)
    throw new InvalidDataException("Expected 342 named AES keys and exactly one zero-GUID Default key; found " + records.Length + " total records.");

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;
provider.RegisterVfs(tableDataPath);
provider.RegisterVfs(externPath);

var initialMounts = provider.Mount();
var mountedByNamedKeys = 0;
foreach (var key in namedKeys)
    mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));

var zeroGuid = new FGuid(0);
var defaultKey = new FAesKey(defaultRecords[0].Key);
var externReader = provider.MountedVfs.Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => Path.GetFullPath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));

if (externReader is null ||
    !externReader.IsEncrypted ||
    externReader.EncryptionKeyGuid != zeroGuid ||
    !externReader.HasDirectoryIndex ||
    !externReader.TestAesKey(defaultKey))
    throw new InvalidOperationException("Extern UTOC zero-GUID Default-key validation failed.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, defaultKey);
provider.Mount();

var mountedReaders = provider.MountedVfs.ToArray();
var tableDataReader = mountedReaders.SingleOrDefault(reader =>
    Path.GetFullPath(reader.Path).Equals(tableDataPath, StringComparison.OrdinalIgnoreCase));

if (tableDataReader is null)
    throw new InvalidOperationException("TableData PAK is not mounted after AES keys were submitted.");

var referenceIds = new ulong[]
{
    1205010,
    1205021,
    1205022,
    1234,
    1235,
    1236,
    1237,
    11424501,
    11424502,
    11424503,
    11424504,
    11264504
};

var patterns = referenceIds.ToDictionary(value => value, EncodeVarint);
var asciiPatterns = referenceIds.ToDictionary(value => value, value => Encoding.ASCII.GetBytes(value.ToString()));
var namePattern = new Regex(@"(?i)(safe|interactingobject|interact|puzzle|instanceobject|passiveobject|evidence|ductinstance|worldcollect|taskpersistent)", RegexOptions.Compiled);

var allDataFiles = tableDataReader.Files.Values
    .Where(file => file.Extension.Equals("data", StringComparison.OrdinalIgnoreCase))
    .Where(file => !file.Path.Split('/').Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var report = new StringBuilder();
var candidatePaths = new List<string>();
var matchedFiles = new List<MatchedFile>();
var readErrors = 0;
var oversizeSkipped = 0;
long scannedBytes = 0;

Add("SILVER PALACE STEEL SAFE TYPE REFERENCE SCAN");
Add("============================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Target world position: X=63577 Y=98120 Z=36434");
Add("Known SteelSafe type ID: 1205010");
Add("Known SteelSafe variants: 1205021, 1205022");
Add("Known lock-picking logic type ID: 1234");
Add("AES records: " + records.Length + " | named=" + namedKeys.Length + " | zero-GUID Default=1");
Add("Initial mounts: " + initialMounts);
Add("Mounted by named keys: " + mountedByNamedKeys);
Add("Extern zero-GUID Default-key validation: PASS");
Add("Mounted by zero-GUID Default: " + mountedByDefaultKey);
Add("Mounted VFS readers: " + mountedReaders.Length);
Add("TableData indexed files: " + tableDataReader.Files.Count);
Add("All .data files: " + allDataFiles.Length);
Add("Max file size scanned: " + maxDataFileSize);
Add("");

Add("TABLE PATH CANDIDATES");
Add("---------------------");
foreach (var file in allDataFiles.Where(file => namePattern.IsMatch(Path.GetFileName(file.Path))))
{
    candidatePaths.Add(file.Path);
    Add("PATH_CANDIDATE: " + file.Path + " | bytes=" + file.Size);
}
Add("Path candidates: " + candidatePaths.Count);
Add("");

Add("REFERENCE VALUE SCAN");
Add("---------------------");
foreach (var file in allDataFiles)
{
    if (file.Size > maxDataFileSize)
    {
        oversizeSkipped++;
        continue;
    }

    try
    {
        var bytes = file.Read();
        scannedBytes += bytes.Length;
        var hits = new List<ReferenceHit>();

        foreach (var value in referenceIds)
        {
            var varintOffsets = FindAll(bytes, patterns[value]);
            var asciiOffsets = FindAll(bytes, asciiPatterns[value]);
            if (varintOffsets.Count > 0 || asciiOffsets.Count > 0)
                hits.Add(new ReferenceHit(value, varintOffsets, asciiOffsets));
        }

        if (hits.Count == 0)
            continue;

        var destination = Path.Combine(outputRoot, "Matches", SafeName(file.Path) + ".data");
        Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
        File.WriteAllBytes(destination, bytes);

        matchedFiles.Add(new MatchedFile(file.Path, bytes.Length, destination, hits));
        Add("REFERENCE_FILE: " + file.Path + " | bytes=" + bytes.Length);
        foreach (var hit in hits)
        {
            Add("  ID=" + hit.Value +
                " | VARINT_COUNT=" + hit.VarintOffsets.Count +
                " | VARINT_OFFSETS=" + JoinOffsets(hit.VarintOffsets) +
                " | ASCII_COUNT=" + hit.AsciiOffsets.Count +
                " | ASCII_OFFSETS=" + JoinOffsets(hit.AsciiOffsets));
        }

        var schemaPreview = Encoding.UTF8.GetString(bytes, 0, Math.Min(bytes.Length, 1200))
            .Replace("\0", " ")
            .Replace("\r", " ")
            .Replace("\n", " ");
        Add("  PREFIX=" + schemaPreview);
        Add("  SAVED=" + destination);
        Add("");
    }
    catch (Exception exception)
    {
        readErrors++;
        Add("READ_ERROR: " + file.Path + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

Add("SUMMARY");
Add("-------");
Add("All .data files: " + allDataFiles.Length);
Add("Table path candidates: " + candidatePaths.Count);
Add("Files scanned: " + (allDataFiles.Length - oversizeSkipped));
Add("Bytes scanned: " + scannedBytes);
Add("Oversize files skipped: " + oversizeSkipped);
Add("Read errors: " + readErrors);
Add("Files with reference hits: " + matchedFiles.Count);
Add("Output directory: " + outputRoot);
Add("END OF SCAN");

Directory.CreateDirectory(outputRoot);
var reportPath = Path.Combine(outputRoot, "SafeTypeReferenceProbe_Report.txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("SteelSafe type reference scan completed.");
Console.WriteLine("TableData files scanned: " + (allDataFiles.Length - oversizeSkipped) + " / " + allDataFiles.Length);
Console.WriteLine("Files with reference hits: " + matchedFiles.Count);
Console.WriteLine("Path candidates: " + candidatePaths.Count);
Console.WriteLine("Read errors: " + readErrors);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

void Add(string value = "") => report.AppendLine(value);

static byte[] EncodeVarint(ulong value)
{
    var bytes = new List<byte>();
    while (value >= 0x80)
    {
        bytes.Add((byte)(value | 0x80));
        value >>= 7;
    }
    bytes.Add((byte)value);
    return bytes.ToArray();
}

static List<int> FindAll(byte[] source, byte[] pattern)
{
    var offsets = new List<int>();
    if (pattern.Length == 0 || source.Length < pattern.Length)
        return offsets;
    for (var i = 0; i <= source.Length - pattern.Length; i++)
    {
        var matched = true;
        for (var j = 0; j < pattern.Length; j++)
        {
            if (source[i + j] == pattern[j])
                continue;
            matched = false;
            break;
        }
        if (matched)
            offsets.Add(i);
    }
    return offsets;
}

static string JoinOffsets(IReadOnlyList<int> offsets) =>
    offsets.Count == 0 ? "-" : string.Join(",", offsets.Take(40)) + (offsets.Count > 40 ? ",..." : "");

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

sealed record ReferenceHit(ulong Value, List<int> VarintOffsets, List<int> AsciiOffsets);
sealed record MatchedFile(string Path, int Size, string SavedPath, List<ReferenceHit> Hits);
