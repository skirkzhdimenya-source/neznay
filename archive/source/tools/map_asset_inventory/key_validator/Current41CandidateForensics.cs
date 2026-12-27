using System.Buffers.Binary;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.VirtualFileSystem;

if (args.Length < 3 || args.Length > 4)
{
    Console.Error.WriteLine("Usage: Current41CandidateForensics <core> <cue-validation-report> <output-report> [max-rows]");
    return 2;
}

var corePath = Path.GetFullPath(args[0]);
var validationPath = Path.GetFullPath(args[1]);
var outputPath = Path.GetFullPath(args[2]);
var maxRows = args.Length == 4 ? int.Parse(args[3], CultureInfo.InvariantCulture) : 3;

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
    "SILVER PALACE 1.0.0.41 — CANDIDATE FORENSICS",
    "===========================================",
    $"Core: {corePath}",
    $"Core bytes: {coreInfo.Length}",
    "Core access: read-only; random 32-byte reads only",
    "Full core rescan: NO",
    $"Source validation report: {validationPath}",
    $"Rows requested: {maxRows}",
    ""
};

var matches = new List<Candidate>();
foreach (var line in File.ReadLines(validationPath))
{
    var fields = line.Split('|').Select(value => value.Trim()).ToArray();
    if (fields.Length < 8 || !fields[0].Contains('/') ||
        !Regex.IsMatch(fields[1], "^[0-9A-Fa-f]{32}$") ||
        !fields[3].Equals("TEST_AES_KEY_FAILED", StringComparison.Ordinal))
        continue;

    var offsetField = fields[5];
    if (!offsetField.StartsWith("offset=", StringComparison.Ordinal))
        continue;
    if (!long.TryParse(offsetField[7..], NumberStyles.None, CultureInfo.InvariantCulture, out var keyOffset))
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
foreach (var candidate in matches)
{
    lines.Add($"CANDIDATE {candidate.Guid}");
    lines.Add($"  Fingerprint in old report: {candidate.Fingerprint}");
    lines.Add($"  Core key offset: {candidate.KeyOffset}");
    lines.Add($"  Report UTOC basename: {candidate.UtocBasename}");

    if (candidate.KeyOffset < 16 || candidate.KeyOffset + 32 > core.Length)
    {
        lines.Add("  RESULT=INVALID_CORE_OFFSET");
        lines.Add("");
        continue;
    }

    var keyBytes = new byte[32];
    core.Position = candidate.KeyOffset;
    core.ReadExactly(keyBytes);
    var fingerprint = Convert.ToHexString(SHA256.HashData(keyBytes).AsSpan(0, 8)).ToLowerInvariant();
    lines.Add($"  Recovered_key_fingerprint: {fingerprint}");
    lines.Add($"  Fingerprint_matches_report: {fingerprint.Equals(candidate.Fingerprint, StringComparison.OrdinalIgnoreCase)}");

    var adjacentGuidBytes = new byte[16];
    core.Position = candidate.KeyOffset - 16;
    core.ReadExactly(adjacentGuidBytes);
    var adjacentGuid = Convert.ToHexString(adjacentGuidBytes);
    var guidMatchesMemory = adjacentGuid.Equals(UtocGuidToRawHex(candidate.Guid), StringComparison.OrdinalIgnoreCase);
    lines.Add($"  GUID_immediately_before_key_matches_UTOC: {guidMatchesMemory}");

    if (!utocByGuid.TryGetValue(candidate.Guid, out var paths))
    {
        lines.Add("  RESULT=UTOC_GUID_NOT_FOUND_IN_LOCAL_PAKS");
        lines.Add("");
        CryptographicOperations.ZeroMemory(keyBytes);
        continue;
    }

    var matchingNames = paths
        .Where(path => Path.GetFileName(path).Equals(candidate.UtocBasename, StringComparison.OrdinalIgnoreCase))
        .ToArray();
    if (matchingNames.Length != 1)
    {
        lines.Add($"  UTOC_PATH_MATCH_COUNT={matchingNames.Length}");
        lines.Add("  RESULT=UTOC_PATH_AMBIGUOUS_OR_MISSING");
        lines.Add("");
        CryptographicOperations.ZeroMemory(keyBytes);
        continue;
    }

    var utocPath = matchingNames[0];
    lines.Add($"  Exact_UTOC_path: {utocPath}");

    try
    {
        using var reader = new IoStoreReader(
            utocPath,
            EIoStoreTocReadOptions.ReadDirectoryIndex,
            new VersionContainer(EGame.GAME_SilverPalace));

        var h = reader.TocResource.Header;
        var manualOffset = (long)h.TocHeaderSize;
        manualOffset = checked(manualOffset + (long)h.TocEntryCount * 12);
        manualOffset = checked(manualOffset + (long)h.TocEntryCount * 10);
        if ((int)h.Version >= (int)EIoStoreTocVersion.PerfectHash)
            manualOffset = checked(manualOffset + (long)h.TocChunkPerfectHashSeedsCount * 4);
        if ((int)h.Version >= (int)EIoStoreTocVersion.PerfectHashWithOverflow)
            manualOffset = checked(manualOffset + (long)h.TocChunksWithoutPerfectHashCount * 4);
        manualOffset = checked(manualOffset + (long)h.TocCompressedBlockEntryCount * h.TocCompressedBlockEntrySize);
        manualOffset = checked(manualOffset + (long)h.CompressionMethodNameCount * h.CompressionMethodNameLength);

        lines.Add($"  CUE_Version={(int)h.Version}");
        lines.Add($"  CUE_TocHeaderSize={h.TocHeaderSize}");
        lines.Add($"  CUE_TocEntryCount={h.TocEntryCount}");
        lines.Add($"  CUE_CompressedBlockCount={h.TocCompressedBlockEntryCount}");
        lines.Add($"  CUE_CompressedBlockEntrySize={h.TocCompressedBlockEntrySize}");
        lines.Add($"  CUE_PerfectHashSeeds={h.TocChunkPerfectHashSeedsCount}");
        lines.Add($"  CUE_ChunksWithoutPerfectHash={h.TocChunksWithoutPerfectHashCount}");
        lines.Add($"  CUE_CompressionMethodNameCount={h.CompressionMethodNameCount}");
        lines.Add($"  CUE_CompressionMethodNameLength={h.CompressionMethodNameLength}");
        lines.Add($"  CUE_ContainerFlags={h.ContainerFlags}");
        lines.Add($"  CUE_EncryptionMethod={reader.TocResource.EncryptionMethod}");
        lines.Add($"  CUE_DirectoryIndexSize={h.DirectoryIndexSize}");
        lines.Add($"  MANUAL_DirectoryIndexOffset={manualOffset}");
        lines.Add($"  CUE_DirectoryIndexOffset={reader.TocResource.DirectoryIndexBufferOffset}");
        lines.Add($"  MANUAL_OFFSET_MATCHES_CUE={(manualOffset == reader.TocResource.DirectoryIndexBufferOffset)}");

        var indexBytes = reader.TocResource.GetDirectoryIndexBuffer();
        if (indexBytes is null || indexBytes.Length < 16 || indexBytes.Length % 16 != 0)
        {
            lines.Add("  RESULT=CUE_DIRECTORY_INDEX_BUFFER_INVALID");
        }
        else
        {
            var probeLength = Math.Min(indexBytes.Length, 272);
            probeLength -= probeLength % 16;
            var validWindowCount = 0;
            var confirmedWindowCount = 0;
            var firstWindowPrefixLogged = false;

            for (var delta = 0; delta <= 112; delta += 8)
            {
                var windowOffset = checked(candidate.KeyOffset + delta);
                if (windowOffset + 32 > core.Length)
                    continue;

                var windowKeyBytes = new byte[32];
                core.Position = windowOffset;
                core.ReadExactly(windowKeyBytes);
                var windowFingerprint = Convert.ToHexString(SHA256.HashData(windowKeyBytes).AsSpan(0, 8)).ToLowerInvariant();

                using var aes = System.Security.Cryptography.Aes.Create();
                aes.Mode = CipherMode.ECB;
                aes.Padding = PaddingMode.None;
                aes.Key = windowKeyBytes;
                using var decryptor = aes.CreateDecryptor();
                var decryptedPrefix = decryptor.TransformFinalBlock(indexBytes, 0, probeLength);
                var fstringLength = BinaryPrimitives.ReadInt32LittleEndian(decryptedPrefix.AsSpan(0, 4));
                var isValidIndexPrefix = false;
                try
                {
                    isValidIndexPrefix = AbstractVfsReader.IsValidIndex(decryptedPrefix);
                }
                catch
                {
                }

                var fullCueTest = false;
                if (isValidIndexPrefix)
                {
                    validWindowCount++;
                    fullCueTest = reader.TestAesKey(new FAesKey(windowKeyBytes));
                    if (fullCueTest) confirmedWindowCount++;
                }

                lines.Add(
                    $"  KEY_WINDOW=+{16 + delta} | core_offset={windowOffset} | fingerprint={windowFingerprint} | " +
                    $"FStringLength={fstringLength} | CUE_IsValidIndex={isValidIndexPrefix} | TestAesKey={fullCueTest}");

                if (delta == 0)
                {
                    lines.Add($"  FIRST_WINDOW_FINGERPRINT_MATCHES_OLD_REPORT={windowFingerprint.Equals(candidate.Fingerprint, StringComparison.OrdinalIgnoreCase)}");
                    lines.Add($"  FIRST_WINDOW_DECRYPTED_PREFIX={Convert.ToHexString(decryptedPrefix.AsSpan(0, 32))}");
                    firstWindowPrefixLogged = true;
                }

                CryptographicOperations.ZeroMemory(decryptedPrefix);
                CryptographicOperations.ZeroMemory(windowKeyBytes);
            }

            lines.Add($"  STRICT_VALID_WINDOWS={validWindowCount}");
            lines.Add($"  CUE_CONFIRMED_WINDOWS={confirmedWindowCount}");
            lines.Add($"  FIRST_WINDOW_PREFIX_LOGGED={firstWindowPrefixLogged}");
            lines.Add($"  RESULT={(confirmedWindowCount > 0 ? "A_CANDIDATE_WINDOW_PASSED_CUE" : "NO_NEIGHBORING_WINDOW_PASSED_CUE")}");
        }
    }
    catch (Exception ex)
    {
        lines.Add($"  RESULT=DIAGNOSTIC_EXCEPTION_{ex.GetType().Name}");
        lines.Add($"  Exception_message={ex.Message}");
    }

    lines.Add("");
    CryptographicOperations.ZeroMemory(keyBytes);
}

lines.Add("END");
Directory.CreateDirectory(Path.GetDirectoryName(outputPath)!);
File.WriteAllText(outputPath, string.Join(Environment.NewLine, lines) + Environment.NewLine, new UTF8Encoding(false));
Console.WriteLine(string.Join(Environment.NewLine, lines));
Console.WriteLine("FORENSICS_REPORT=" + outputPath);
return 0;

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
