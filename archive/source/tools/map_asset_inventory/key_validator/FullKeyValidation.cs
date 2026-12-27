using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Versions;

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
        throw new InvalidDataException("Candidate manifest row does not have 6 fields.");

    var guid = fields[0].Trim().ToUpperInvariant();
    var keyHex = fields[1].Trim().ToUpperInvariant();
    if (!Regex.IsMatch(guid, "^[0-9A-F]{32}$") ||
        !Regex.IsMatch(keyHex, "^[0-9A-F]{64}$"))
        throw new InvalidDataException("Candidate manifest contains malformed GUID/key data.");

    candidates.Add(new Candidate(
        guid,
        keyHex,
        fields[2],
        fields[3],
        fields[4],
        Path.GetFullPath(fields[5])));
}

Directory.CreateDirectory(Path.GetDirectoryName(verifiedPath)!);
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);

var verifiedLines = new List<string>
{
    "GUID\tKEY_HEX\tSOURCE\tOFFSET\tFINGERPRINT\tUTOC_PATH"
};
var reportLines = new List<string>
{
    "SILVER PALACE 1.0.0.41 — CUE4PARSE FULL KEY VALIDATION",
    "=====================================================",
    $"Candidate rows: {candidates.Count}",
    "Confirmation requires TestAesKey PASS and exact target UTOC in MountedVfs.",
    "AES key bytes are not printed in this report.",
    ""
};

var exactMounted = 0;
var failed = 0;
var index = 0;

foreach (var candidate in candidates)
{
    index++;
    var status = "VALIDATION_ERROR";
    var detail = "";
    try
    {
        if (!File.Exists(candidate.UtocPath))
        {
            status = "UTOC_MISSING";
            detail = "Exact target UTOC file does not exist.";
        }
        else
        {
            var isolatedRoot = Path.Combine(
                Path.GetTempPath(),
                "SilverPalace_Current41_FullKeyValidation",
                candidate.Guid,
                candidate.Fingerprint);
            Directory.CreateDirectory(isolatedRoot);

            var provider = new DefaultFileProvider(
                isolatedRoot,
                SearchOption.TopDirectoryOnly,
                new VersionContainer(EGame.GAME_SilverPalace),
                StringComparer.OrdinalIgnoreCase);

            provider.Initialize();
            provider.ReadScriptData = false;
            provider.RegisterVfs(candidate.UtocPath);
            provider.Mount();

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

            var targetReader = provider.UnloadedVfs
                .OfType<IoStoreReader>()
                .FirstOrDefault(reader => SamePath(reader.Path, candidate.UtocPath));

            if (targetReader is null)
            {
                status = "EXACT_UTOC_READER_NOT_UNLOADED";
                detail = "CUE4Parse did not expose the exact target UTOC as an unloaded reader.";
            }
            else
            {
                var key = new FAesKey(candidate.KeyHex);
                var testPassed = targetReader.TestAesKey(key);
                if (!testPassed)
                {
                    status = "TEST_AES_KEY_FAILED";
                    detail = "Directory-index AES validation failed.";
                }
                else
                {
                    var guid = new CUE4Parse.UE4.Objects.Core.Misc.FGuid(candidate.Guid);
                    provider.SubmitKey(guid, key);
                    provider.Mount();

                    var isMounted = provider.MountedVfs
                        .OfType<IoStoreReader>()
                        .Any(reader => SamePath(reader.Path, candidate.UtocPath));

                    if (isMounted)
                    {
                        status = "EXACT_UTOC_MOUNTED";
                        detail = "TestAesKey=PASS; exact path found in MountedVfs.";
                        verifiedLines.Add(string.Join("\t", new[]
                        {
                            candidate.Guid,
                            candidate.KeyHex,
                            candidate.Source,
                            candidate.Offset,
                            candidate.Fingerprint,
                            candidate.UtocPath
                        }));
                        exactMounted++;
                    }
                    else
                    {
                        status = "TEST_PASSED_BUT_EXACT_MOUNT_FAILED";
                        detail = "TestAesKey passed, but exact target path was not found in MountedVfs after SubmitKey.";
                    }
                }
            }
        }
    }
    catch (Exception ex)
    {
        status = "VALIDATION_ERROR";
        detail = ex.GetType().Name + ": " + ex.Message;
    }

    if (status != "EXACT_UTOC_MOUNTED")
        failed++;

    reportLines.Add(
        $"{index}/{candidates.Count} | {candidate.Guid} | {candidate.Fingerprint} | " +
        $"{status} | {candidate.Source} | offset={candidate.Offset} | " +
        $"{Path.GetFileName(candidate.UtocPath)} | {detail}");

    if (index % 25 == 0 || index == candidates.Count)
        Console.WriteLine($"VALIDATION_PROGRESS={index}/{candidates.Count} | EXACT_UTOC_MOUNTED={exactMounted}");
}

reportLines.Add("");
reportLines.Add($"CANDIDATE_ROWS={candidates.Count}");
reportLines.Add($"EXACT_UTOC_MOUNTED={exactMounted}");
reportLines.Add($"NOT_CONFIRMED={failed}");
reportLines.Add("VERIFIED_KEY_BYTES_WRITTEN_ONLY_TO_LOCAL_TEMP_FILE=YES");
reportLines.Add("VERIFIED_FILE_IS_NOT_A_REPORT_AND_MUST_NOT_BE_COMMITTED=YES");

File.WriteAllText(verifiedPath, string.Join(Environment.NewLine, verifiedLines) + Environment.NewLine, new UTF8Encoding(false));
File.WriteAllText(reportPath, string.Join(Environment.NewLine, reportLines) + Environment.NewLine, new UTF8Encoding(false));

try
{
    File.SetUnixFileMode(verifiedPath, UnixFileMode.UserRead | UnixFileMode.UserWrite);
}
catch
{
}

Console.WriteLine(string.Join(Environment.NewLine, reportLines));
Console.WriteLine("VERIFIED_MANIFEST=" + verifiedPath);
Console.WriteLine("VALIDATION_REPORT=" + reportPath);
return failed == 0 ? 0 : 1;

record Candidate(
    string Guid,
    string KeyHex,
    string Source,
    string Offset,
    string Fingerprint,
    string UtocPath);
