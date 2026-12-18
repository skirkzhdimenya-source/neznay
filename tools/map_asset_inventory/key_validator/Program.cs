using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Readers;
using CUE4Parse.UE4.Versions;

var manifest = args.Length > 0
    ? Path.GetFullPath(args[0])
    : "/tmp/SilverPalace_Current33_MapKeyCandidates.tsv";
var user = Environment.UserName;
var output = "/tmp/SilverPalace_Current33_MapKeyValidation.txt";

if (!File.Exists(manifest))
    throw new FileNotFoundException("Candidate manifest not found.", manifest);

var rows = File.ReadAllLines(manifest)
    .Skip(1)
    .Where(x => !string.IsNullOrWhiteSpace(x))
    .Select(x => x.Split('\t'))
    .Where(x => x.Length == 8)
    .Select(x => new Candidate(
        x[0], x[1], x[2], x[3], x[4], x[5], x[6], x[7]))
    .ToArray();

if (rows.Length == 0)
{
    Console.WriteLine("No staged candidates. Nothing to validate.");
    return;
}

var results = new List<Result>();
foreach (var candidate in rows)
{
    if (!File.Exists(candidate.ContainerPath))
    {
        results.Add(new Result(candidate, "CONTAINER_MISSING", 0, false, 0, "Container file not found."));
        continue;
    }

    var read = RunSecurity(
        "find-generic-password", "-a", user, "-s", candidate.Service, "-w");
    if (read.ExitCode != 0)
    {
        results.Add(new Result(candidate, "CANDIDATE_KEYCHAIN_MISSING", 0, false, 0, "Staged Keychain item not found."));
        continue;
    }

    var keyHex = read.Stdout.Trim();
    if (!Regex.IsMatch(keyHex, "^[0-9A-Fa-f]{64}$"))
    {
        results.Add(new Result(candidate, "CANDIDATE_FORMAT_INVALID", 0, false, 0, "Staged value is not 32-byte hex."));
        continue;
    }

    try
    {
        var isolatedRoot = Path.Combine(
            Path.GetTempPath(),
            "SilverPalace_Current33_KeyValidation",
            candidate.Guid + "_" + candidate.Fingerprint);
        Directory.CreateDirectory(isolatedRoot);

        var provider = new DefaultFileProvider(
            isolatedRoot,
            SearchOption.TopDirectoryOnly,
            new VersionContainer(EGame.GAME_SilverPalace),
            StringComparer.OrdinalIgnoreCase
        );

        provider.Initialize();
        provider.ReadScriptData = true;
        provider.RegisterVfs(candidate.ContainerPath);
        var before = provider.Mount();
        var expectedPath = Path.GetFullPath(candidate.ContainerPath);
        var targetWasUnloaded = provider.UnloadedVfs.Any(reader =>
        {
            try
            {
                return Path.GetFullPath(reader.Path).Equals(
                    expectedPath,
                    StringComparison.OrdinalIgnoreCase);
            }
            catch
            {
                return false;
            }
        });

        var newlyMounted = provider.SubmitKey(
            new FGuid(candidate.Guid),
            new FAesKey(keyHex));
        provider.Mount();

        var exactMounted = newlyMounted > 0 &&
            targetWasUnloaded &&
            provider.MountedVfs.Any(reader =>
            {
                try
                {
                    return Path.GetFullPath(reader.Path).Equals(
                        expectedPath,
                        StringComparison.OrdinalIgnoreCase);
                }
                catch
                {
                    return false;
                }
            });

        results.Add(new Result(
            candidate,
            exactMounted ? "EXACT_UTOC_MOUNTED" : "NO_EXACT_UTOC_MOUNT",
            newlyMounted,
            exactMounted,
            provider.Files.Count,
            $"InitialMount={before}; TargetWasUnloaded={targetWasUnloaded}; MountedVfs={provider.MountedVfs.Count}; UnloadedVfs={provider.UnloadedVfs.Count}"
        ));
    }
    catch (Exception ex)
    {
        results.Add(new Result(
            candidate,
            "VALIDATION_ERROR",
            0,
            false,
            0,
            ex.GetType().Name + ": " + ex.Message
        ));
    }
}

var lines = new List<string>
{
    "SILVER PALACE CURRENT 1.0.0.33 MAP KEY VALIDATION",
    "================================================",
    "Only exact target UTOC mounts count as confirmation.",
    "AES key bytes are never printed or written to files.",
    ""
};

foreach (var result in results)
{
    lines.Add(
        $"{result.Candidate.Label} | {result.Candidate.Guid} | " +
        $"{result.Candidate.Fingerprint} | {result.Status} | " +
        $"newlyMounted={result.NewlyMounted} | exactUtoc={result.ExactMounted} | " +
        $"files={result.Files} | adjacentGuid={result.Candidate.GuidAdjacent} | " +
        $"source={result.Candidate.Source} | offset={result.Candidate.Offset} | " +
        result.Detail
    );
}

lines.Add("");
foreach (var group in results.GroupBy(x => x.Candidate.Guid))
{
    var successes = group
        .Where(x => x.ExactMounted)
        .Select(x => x.Candidate.Fingerprint)
        .Distinct(StringComparer.OrdinalIgnoreCase)
        .ToArray();

    var guid = group.Key;
    var activeService = "SilverPalace-IoStore-" + guid;

    if (successes.Length == 1)
    {
        var winner = group.First(x =>
            x.ExactMounted &&
            x.Candidate.Fingerprint.Equals(successes[0], StringComparison.OrdinalIgnoreCase));
        var keyRead = RunSecurity(
            "find-generic-password", "-a", user, "-s", winner.Candidate.Service, "-w");

        if (keyRead.ExitCode == 0 && Regex.IsMatch(keyRead.Stdout.Trim(), "^[0-9A-Fa-f]{64}$"))
        {
            var write = RunSecurity(
                "add-generic-password", "-U", "-a", user,
                "-s", activeService, "-w", keyRead.Stdout.Trim());

            if (write.ExitCode == 0)
            {
                lines.Add($"{guid} | CONFIRMED_AND_PROMOTED | fingerprint={successes[0]}");
                foreach (var item in group.Where(x => x.Status != "VALIDATION_ERROR"))
                    RunSecurity("delete-generic-password", "-a", user, "-s", item.Candidate.Service);
            }
            else
            {
                lines.Add($"{guid} | EXACT_MOUNT_CONFIRMED_BUT_KEYCHAIN_PROMOTION_FAILED");
            }
        }
        else
        {
            lines.Add($"{guid} | EXACT_MOUNT_CONFIRMED_BUT_STAGED_KEY_UNAVAILABLE");
        }
    }
    else if (successes.Length > 1)
    {
        lines.Add($"{guid} | AMBIGUOUS_MULTIPLE_KEYS_MOUNTED | fingerprints={string.Join(",", successes)}");
    }
    else
    {
        lines.Add($"{guid} | NO_KEY_CONFIRMED");
        foreach (var item in group.Where(x => x.Status == "NO_EXACT_UTOC_MOUNT"))
            RunSecurity("delete-generic-password", "-a", user, "-s", item.Candidate.Service);
    }
}

File.WriteAllText(output, string.Join(Environment.NewLine, lines) + Environment.NewLine, new UTF8Encoding(false));
Console.WriteLine(string.Join(Environment.NewLine, lines));
Console.WriteLine();
Console.WriteLine("Report: " + output);

try
{
    var pbcopy = new ProcessStartInfo("/usr/bin/pbcopy")
    {
        RedirectStandardInput = true,
        UseShellExecute = false
    };
    using var process = Process.Start(pbcopy);
    if (process is not null)
    {
        process.StandardInput.Write(File.ReadAllText(output));
        process.StandardInput.Close();
        process.WaitForExit();
        Console.WriteLine("REPORT COPIED TO CLIPBOARD");
    }
}
catch
{
    Console.WriteLine("Clipboard copy unavailable");
}

static (int ExitCode, string Stdout, string Stderr) RunSecurity(params string[] arguments)
{
    var start = new ProcessStartInfo("/usr/bin/security")
    {
        RedirectStandardOutput = true,
        RedirectStandardError = true,
        UseShellExecute = false
    };
    foreach (var argument in arguments)
        start.ArgumentList.Add(argument);

    using var process = Process.Start(start)
        ?? throw new InvalidOperationException("Could not start macOS security command.");
    var stdout = process.StandardOutput.ReadToEnd();
    var stderr = process.StandardError.ReadToEnd();
    process.WaitForExit();
    return (process.ExitCode, stdout, stderr);
}

record Candidate(
    string Guid,
    string Label,
    string ContainerPath,
    string Fingerprint,
    string Offset,
    string Source,
    string GuidAdjacent,
    string Service);

record Result(
    Candidate Candidate,
    string Status,
    int NewlyMounted,
    bool ExactMounted,
    int Files,
    string Detail);
