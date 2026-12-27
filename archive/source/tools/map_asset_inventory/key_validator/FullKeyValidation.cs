using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.VirtualFileSystem;

if (args.Length != 3)
{
    Console.Error.WriteLine("Usage: FullKeyValidation <candidates.tsv> <verified.tsv> <report.txt>");
    return 2;
}

var candidatePath = Path.GetFullPath(args[0]);
var verifiedPath = Path.GetFullPath(args[1]);
var reportPath = Path.GetFullPath(args[2]);

if (!File.Exists(candidatePath))
    throw new FileNotFoundException("Candidate manifest not found.", candidatePath);

var candidates = new List<Candidate>();
foreach (var line in File.ReadLines(candidatePath).Skip(1))
{
    if (string.IsNullOrWhiteSpace(line))
        continue;

    var fields = line.Split('\t');
    if (fields.Length != 6)
        throw new InvalidDataException("Candidate row does not have six fields.");

    var guid = fields[0].Trim().ToUpperInvariant();
    var keyHex = fields[1].Trim().ToUpperInvariant();

    if (!Regex.IsMatch(guid, "^[0-9A-F]{32}$") ||
        !Regex.IsMatch(keyHex, "^[0-9A-F]{64}$"))
        throw new InvalidDataException("Malformed candidate GUID or key.");

    candidates.Add(new Candidate(
        guid,
        keyHex,
        fields[2],
        fields[3],
        fields[4],
        Path.GetFullPath(fields[5])));
}

var outputDirectory = Path.GetDirectoryName(candidatePath)!;
if (!Directory.Exists(outputDirectory) ||
    !Directory.Exists(Path.GetDirectoryName(verifiedPath)!) ||
    !Directory.Exists(Path.GetDirectoryName(reportPath)!))
    throw new DirectoryNotFoundException("All output directories must already exist.");

var verifiedLines = new List<string>
{
    "GUID\tKEY_HEX\tSOURCE\tOFFSET\tFINGERPRINT\tCONTAINER_PATH"
};

var reportLines = new List<string>
{
    "SILVER PALACE 1.0.0.41 — PAK + IOSTORE EXACT CONTAINER VALIDATION",
    "=================================================================",
    $"Candidate rows: {candidates.Count}",
    $"Target GUID groups: {candidates.Select(c => c.Guid).Distinct().Count()}",
    "A key is accepted only after TestAesKey PASS and exact target container in MountedVfs.",
    "AES key bytes are not included in this report.",
    ""
};

static bool SamePath(string value, string expected)
{
    try
    {
        return Path.GetFullPath(value).Equals(
            Path.GetFullPath(expected),
            StringComparison.OrdinalIgnoreCase);
    }
    catch
    {
        return false;
    }
}

var exactMounted = 0;
var groupsCompleted = 0;

foreach (var group in candidates.GroupBy(c => c.Guid).OrderBy(g => g.Key))
{
    groupsCompleted++;
    var guid = group.Key;
    var rows = group
        .OrderBy(c => c.Source.Contains("aligned-memory", StringComparison.Ordinal) ? 0 :
                      c.Source.Contains("ascii-guid", StringComparison.Ordinal) ? 1 : 2)
        .ThenBy(c => long.TryParse(c.Offset, out var value) ? value : long.MaxValue)
        .ToList();

    var targetPaths = rows.Select(c => c.ContainerPath).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
    if (targetPaths.Count != 1)
    {
        reportLines.Add($"{guid} | TARGET_PATH_CONFLICT | paths={targetPaths.Count}");
        continue;
    }

    var targetPath = targetPaths[0];
    if (!File.Exists(targetPath))
    {
        reportLines.Add($"{guid} | TARGET_CONTAINER_MISSING | {Path.GetFileName(targetPath)}");
        continue;
    }

    try
    {
        var provider = new DefaultFileProvider(
            outputDirectory,
            SearchOption.TopDirectoryOnly,
            new VersionContainer(EGame.GAME_SilverPalace),
            StringComparer.OrdinalIgnoreCase);

        provider.Initialize();
        provider.ReadScriptData = false;
        provider.RegisterVfs(targetPath);
        provider.Mount();

        var targetReader = provider.UnloadedVfs
            .OfType<AbstractAesVfsReader>()
            .FirstOrDefault(reader => SamePath(reader.Path, targetPath))
            ?? provider.MountedVfs
                .OfType<AbstractAesVfsReader>()
                .FirstOrDefault(reader => SamePath(reader.Path, targetPath));

        if (targetReader is null)
        {
            reportLines.Add($"{guid} | EXACT_CONTAINER_READER_NOT_FOUND | {Path.GetFileName(targetPath)}");
            continue;
        }

        var testPassed = 0;
        var mounted = false;

        foreach (var candidate in rows)
        {
            var key = new FAesKey(candidate.KeyHex);
            if (!targetReader.TestAesKey(key))
                continue;

            testPassed++;
            provider.SubmitKey(new FGuid(guid), key);
            provider.Mount();

            mounted = provider.MountedVfs
                .OfType<AbstractAesVfsReader>()
                .Any(reader => SamePath(reader.Path, targetPath));

            if (!mounted)
                continue;

            verifiedLines.Add(string.Join("\t", new[]
            {
                candidate.Guid,
                candidate.KeyHex,
                candidate.Source,
                candidate.Offset,
                candidate.Fingerprint,
                candidate.ContainerPath
            }));

            exactMounted++;
            reportLines.Add(
                $"{guid} | EXACT_CONTAINER_MOUNTED | candidates={rows.Count} | " +
                $"TestAesKeyPasses={testPassed} | {Path.GetFileName(targetPath)} | " +
                $"fingerprint={candidate.Fingerprint}");
            break;
        }

        if (!mounted)
        {
            reportLines.Add(
                $"{guid} | NOT_CONFIRMED | candidates={rows.Count} | " +
                $"TestAesKeyPasses={testPassed} | {Path.GetFileName(targetPath)}");
        }
    }
    catch (Exception ex)
    {
        reportLines.Add(
            $"{guid} | VALIDATION_ERROR | {Path.GetFileName(targetPath)} | {ex.GetType().Name}");
    }

    Console.WriteLine(
        $"VALIDATION_PROGRESS={groupsCompleted}/{candidates.Select(c => c.Guid).Distinct().Count()} " +
        $"| EXACT_CONTAINER_MOUNTED={exactMounted}");
}

reportLines.Add("");
reportLines.Add($"CANDIDATE_ROWS={candidates.Count}");
reportLines.Add($"GUID_GROUPS={groupsCompleted}");
reportLines.Add($"EXACT_CONTAINER_MOUNTED={exactMounted}");
reportLines.Add($"NOT_CONFIRMED={groupsCompleted - exactMounted}");
reportLines.Add("Verified key bytes are stored only in the local mode-0600 manifest.");

File.WriteAllText(
    verifiedPath,
    string.Join(Environment.NewLine, verifiedLines) + Environment.NewLine,
    new UTF8Encoding(false));

File.WriteAllText(
    reportPath,
    string.Join(Environment.NewLine, reportLines) + Environment.NewLine,
    new UTF8Encoding(false));

try
{
    File.SetUnixFileMode(
        verifiedPath,
        UnixFileMode.UserRead | UnixFileMode.UserWrite);
}
catch
{
}

Console.WriteLine($"CANDIDATE_GUIDS={groupsCompleted}");
Console.WriteLine($"EXACT_CONTAINER_MOUNTED={exactMounted}");
Console.WriteLine($"VERIFIED_MANIFEST={verifiedPath}");
Console.WriteLine($"VALIDATION_REPORT={reportPath}");
return 0;

record Candidate(
    string Guid,
    string KeyHex,
    string Source,
    string Offset,
    string Fingerprint,
    string ContainerPath);
