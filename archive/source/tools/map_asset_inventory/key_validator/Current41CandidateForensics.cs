using System.Buffers.Binary;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Versions;

if (args.Length < 4 || args.Length > 5)
{
    Console.Error.WriteLine("Usage: Current41CandidateForensics <core> <cue-validation-report> <output-report> <verified-manifest> [max-rows]");
    return 2;
}

var corePath = Path.GetFullPath(args[0]);
var validationPath = Path.GetFullPath(args[1]);
var outputPath = Path.GetFullPath(args[2]);
var verifiedPath = Path.GetFullPath(args[3]);
var maxRows = args.Length == 5 ? int.Parse(args[4], CultureInfo.InvariantCulture) : 117;

if (!File.Exists(corePath)) throw new FileNotFoundException("Core not found.", corePath);
if (!File.Exists(validationPath)) throw new FileNotFoundException("CUE4Parse validation report not found.", validationPath);
if (maxRows < 1 || maxRows > 117) throw new ArgumentOutOfRangeException(nameof(maxRows));

var coreInfo = new FileInfo(corePath);
if (coreInfo.Length != 11599642624L)
    throw new InvalidDataException($"Unexpected core size: {coreInfo.Length}");

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var pakRoots = new[]
{
    Path.Combine(home, "Library/Containers/com.elementagames.silverpalace.apple/Data/Documents/SilverPalace/PersistentDownloadDir/Paks"),
    Path.Combine(home, "Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/cookeddata/silverpalace/content/paks")
};

var lines = new List<string>
{
    "SILVER PALACE 1.0.0.41 — DIRECT CUE4PARSE FULL KEY VALIDATION",
    "=============================================================",
    $"Core: {corePath}",
    $"Core bytes: {coreInfo.Length}",
    "Core access: read-only; only candidate key and adjacent GUID ranges are read",
    "Full core rescan: NO",
    $"Source validation report: {validationPath}",
    $"Rows requested: {maxRows}",
    "Confirmation requires GUID adjacency, TestAesKey PASS, and successful exact IoStoreReader.Mount().",
    "AES key bytes are never included in this report.",
    ""
};

var matches = new List<Candidate>();
foreach (var line in File.ReadLines(validationPath))
{
    var fields = line.Split('|').Select(value => value.Trim()).ToArray();
    if (fields.Length < 7 ||
        !fields[0].Contains('/') ||
        !Regex.IsMatch(fields[1], "^[0-9A-Fa-f]{32}$") ||
        !fields[3].Equals("TEST_AES_KEY_FAILED", StringComparison.Ordinal))
        continue;

    if (!fields[5].StartsWith("offset=", StringComparison.Ordinal))
        continue;
    if (!long.TryParse(fields[5][7..], NumberStyles.None, CultureInfo.InvariantCulture, out var keyOffset))
        continue;

    matches.Add(new Candidate(
        fields[1].ToUpperInvariant(),
        fields[2].ToLowerInvariant(),
        fields[4],
        keyOffset,
        fields[6]));
    if (matches.Count == maxRows) break;
}

if (matches.Count == 0) throw new InvalidDataException("No failed candidate rows could be parsed from the validation report.");

var utocByGuid = new Dictionary<string, List<string>>(StringComparer.OrdinalIgnoreCase);
foreach (var root in pakRoots)
{
    if (!Directory.Exists(root)) continue;
    foreach (var path in Directory.EnumerateFiles(root, "*.utoc", SearchOption.AllDirectories))
    {
        try
        {
            using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
            if (stream.Length < 80) continue;
            Span<byte> header = stackalloc byte[80];
            var read = stream.Read(header);
            if (read != header.Length) continue;
            if (!header[..16].SequenceEqual(FIoStoreTocHeader.TOC_MAGIC)) continue;

            var guid = string.Concat(
                BinaryPrimitives.ReadUInt32LittleEndian(header.Slice(64, 4)).ToString("X8", CultureInfo.InvariantCulture),
                BinaryPrimitives.ReadUInt32LittleEndian(header.Slice(68, 4)).ToString("X8", CultureInfo.InvariantCulture),
                BinaryPrimitives.ReadUInt32LittleEndian(header.Slice(72, 4)).ToString("X8", CultureInfo.InvariantCulture),
                BinaryPrimitives.ReadUInt32LittleEndian(header.Slice(76, 4)).ToString("X8", CultureInfo.InvariantCulture));
            if (!utocByGuid.TryGetValue(guid, out var list))
                utocByGuid[guid] = list = new List<string>();
            list.Add(path);
        }
        catch
        {
        }
    }
}

using var core = new FileStream(corePath, FileMode.Open, FileAccess.Read, FileShare.Read, 4096, FileOptions.RandomAccess);
var verifiedLines = new List<string> { "GUID\tKEY_HEX\tSOURCE\tOFFSET\tFINGERPRINT\tUTOC_PATH" };
var passed = 0;
var failed = 0;
var rowIndex = 0;

foreach (var candidate in matches)
{
    rowIndex++;
    lines.Add($"CANDIDATE {rowIndex}/{matches.Count} {candidate.Guid}");
    lines.Add($"  Fingerprint_in_original_report={candidate.Fingerprint}");
    lines.Add($"  Core_key_offset={candidate.KeyOffset}");
    lines.Add($"  UTOC_basename={candidate.UtocBasename}");

    if (candidate.KeyOffset < 16 || candidate.KeyOffset + 32 > core.Length)
    {
        lines.Add("  RESULT=INVALID_CORE_OFFSET");
        failed++;
        lines.Add("");
        continue;
    }

    var keyBytes = new byte[32];
    var adjacentGuidBytes = new byte[16];
    core.Position = candidate.KeyOffset;
    core.ReadExactly(keyBytes);
    core.Position = candidate.KeyOffset - 16;
    core.ReadExactly(adjacentGuidBytes);

    var fingerprint = Convert.ToHexString(SHA256.HashData(keyBytes).AsSpan(0, 8)).ToLowerInvariant();
    var fingerprintMatches = fingerprint.Equals(candidate.Fingerprint, StringComparison.OrdinalIgnoreCase);
    var adjacentGuid = Convert.ToHexString(adjacentGuidBytes);
    var guidMatchesMemory = adjacentGuid.Equals(UtocGuidToRawHex(candidate.Guid), StringComparison.OrdinalIgnoreCase);

    lines.Add($"  Fingerprint_matches_report={fingerprintMatches}");
    lines.Add($"  GUID_immediately_before_key_matches_UTOC={guidMatchesMemory}");

    if (!fingerprintMatches || !guidMatchesMemory)
    {
        lines.Add("  RESULT=MEMORY_IDENTITY_CHECK_FAILED");
        failed++;
        CryptographicOperations.ZeroMemory(keyBytes);
        CryptographicOperations.ZeroMemory(adjacentGuidBytes);
        lines.Add("");
        continue;
    }

    if (!utocByGuid.TryGetValue(candidate.Guid, out var allPaths))
    {
        lines.Add("  RESULT=UTOC_GUID_NOT_FOUND_IN_LOCAL_PAKS");
        failed++;
        CryptographicOperations.ZeroMemory(keyBytes);
        CryptographicOperations.ZeroMemory(adjacentGuidBytes);
        lines.Add("");
        continue;
    }

    var matchingPaths = allPaths
        .Where(path => Path.GetFileName(path).Equals(candidate.UtocBasename, StringComparison.OrdinalIgnoreCase))
        .OrderBy(path => path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    lines.Add($"  UTOC_PATH_MATCH_COUNT={matchingPaths.Length}");
    if (matchingPaths.Length == 0)
    {
        lines.Add("  RESULT=UTOC_PATH_MISSING");
        failed++;
        CryptographicOperations.ZeroMemory(keyBytes);
        CryptographicOperations.ZeroMemory(adjacentGuidBytes);
        lines.Add("");
        continue;
    }

    var exactMountSucceeded = false;
    var key = new FAesKey(keyBytes);
    foreach (var utocPath in matchingPaths)
    {
        try
        {
            using var reader = new IoStoreReader(
                utocPath,
                EIoStoreTocReadOptions.ReadDirectoryIndex,
                new VersionContainer(EGame.GAME_SilverPalace));

            var readerGuid = reader.EncryptionKeyGuid.ToString().Replace("-", "").ToUpperInvariant();
            if (!readerGuid.Equals(candidate.Guid, StringComparison.OrdinalIgnoreCase))
            {
                lines.Add($"  PATH_GUID_MISMATCH={Path.GetDirectoryName(utocPath)}");
                continue;
            }

            var testPassed = reader.TestAesKey(key);
            if (!testPassed)
            {
                lines.Add($"  TEST_AES_KEY_FAILED_PATH={Path.GetDirectoryName(utocPath)}");
                continue;
            }

            reader.AesKey = key;
            reader.Mount(StringComparer.OrdinalIgnoreCase);
            if (string.IsNullOrEmpty(reader.MountPoint))
            {
                lines.Add($"  MOUNT_RETURNED_EMPTY_MOUNTPOINT={Path.GetDirectoryName(utocPath)}");
                continue;
            }

            lines.Add($"  EXACT_UTOC_MOUNTED={utocPath}");
            lines.Add($"  MOUNT_POINT={reader.MountPoint}");
            lines.Add($"  FILE_COUNT={reader.Files.Count}");
            verifiedLines.Add(string.Join("\t", new[]
            {
                candidate.Guid,
                Convert.ToHexString(keyBytes),
                candidate.Source,
                candidate.KeyOffset.ToString(CultureInfo.InvariantCulture),
                fingerprint,
                utocPath
            }));
            exactMountSucceeded = true;
            passed++;
            break;
        }
        catch (Exception ex)
        {
            lines.Add($"  MOUNT_ERROR={ex.GetType().Name} | PATH={Path.GetDirectoryName(utocPath)}");
        }
    }

    if (exactMountSucceeded)
        lines.Add("  RESULT=EXACT_UTOC_MOUNTED");
    else
    {
        lines.Add("  RESULT=NO_EXACT_UTOC_MOUNT");
        failed++;
    }

    CryptographicOperations.ZeroMemory(keyBytes);
    CryptographicOperations.ZeroMemory(adjacentGuidBytes);
    lines.Add("");
    if (rowIndex % 10 == 0 || rowIndex == matches.Count)
        Console.WriteLine($"DIRECT_VALIDATION_PROGRESS={rowIndex}/{matches.Count} | EXACT_UTOC_MOUNTED={passed}");
}

lines.Add("SUMMARY");
lines.Add("-------");
lines.Add($"CANDIDATE_ROWS={matches.Count}");
lines.Add($"EXACT_UTOC_MOUNTED={passed}");
lines.Add($"NOT_CONFIRMED={failed}");
lines.Add("VERIFIED_MANIFEST_CONTAINS_FULL_KEYS=YES");
lines.Add("VERIFIED_MANIFEST_MUST_REMAIN_LOCAL_UNTIL_MERGED_INTO_AES_Key.txt=YES");
lines.Add("REPORT_CONTAINS_NO_AES_KEY_BYTES=YES");
lines.Add("Full core rescan: NO");
lines.Add("END");

Directory.CreateDirectory(Path.GetDirectoryName(outputPath)!);
Directory.CreateDirectory(Path.GetDirectoryName(verifiedPath)!);
File.WriteAllText(outputPath, string.Join(Environment.NewLine, lines) + Environment.NewLine, new UTF8Encoding(false));
File.WriteAllText(verifiedPath, string.Join(Environment.NewLine, verifiedLines) + Environment.NewLine, new UTF8Encoding(false));

try
{
    File.SetUnixFileMode(verifiedPath, UnixFileMode.UserRead | UnixFileMode.UserWrite);
}
catch
{
}

Console.WriteLine(string.Join(Environment.NewLine, lines));
Console.WriteLine("VERIFIED_MANIFEST=" + verifiedPath);
Console.WriteLine("VALIDATION_REPORT=" + outputPath);
return failed == 0 ? 0 : 1;

static string UtocGuidToRawHex(string guid)
{
    var words = Enumerable.Range(0, 4)
        .Select(index => uint.Parse(guid.Substring(index * 8, 8), NumberStyles.HexNumber, CultureInfo.InvariantCulture))
        .ToArray();
    var bytes = new byte[16];
    for (var index = 0; index < 4; index++)
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(index * 4, 4), words[index]);
    return Convert.ToHexString(bytes);
}

record Candidate(string Guid, string Fingerprint, string Source, long KeyOffset, string UtocBasename);
