using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var exportedRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v7",
    "ZeroDefault_00000000000000000000000000000000", "AppBundle_ScriptRelease");
var analysisRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_disassembly_20261225_v9");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");
const string luaRepo = "https://github.com/lua/lua.git";
const string luaCommit = "312b9efaa1061c2c4cad08554dbc1351c3270eef";
const string luaVersion = "5.4.9";

RequireFile(binaryPath, "SilverPalaceClient");
RequireDirectory(exportedRoot, "V7 app-bundle Lua exports");

var targets = new[]
{
    "DataEnumTypeConfig.luac",
    "s_BW_CO_WorldCollectionSystem.luac",
    "s_CSM_M_Map.luac"
};
foreach (var name in targets)
    RequireFile(Path.Combine(exportedRoot, name), name);

if (Directory.Exists(analysisRoot) && Directory.EnumerateFileSystemEntries(analysisRoot).Any())
    throw new IOException("Analysis output directory is not empty: " + analysisRoot);
Directory.CreateDirectory(analysisRoot);

var git = FindExecutable("git");
var make = FindExecutable("make");
var compiler = FindExecutable("clang") ?? FindExecutable("cc");

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE LUA 5.4 NATIVE BYTECODE DISASSEMBLY V9");
Add("===================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Official Lua source: " + luaRepo);
Add("Pinned Lua version: " + luaVersion);
Add("Pinned Lua commit: " + luaCommit);
Add("Method: compile official Lua core and luac.c, then run luac -p and luac -l -l");
Add("Git: " + (git ?? "NOT_FOUND"));
Add("Make: " + (make ?? "NOT_FOUND"));
Add("C compiler: " + (compiler ?? "NOT_FOUND"));
Add("");

var sourceRoot = Path.Combine(home, "SilverPalaceMapInventory", "tools", "lua-source-" + luaCommit[..8]);
var buildLogPath = Path.Combine(analysisRoot, "lua_build.log");
var luacPath = Path.Combine(sourceRoot, "luac");
var built = false;
var versionOutput = "";
var buildFailure = "";

if (git is null || make is null || compiler is null)
{
    buildFailure = "Required native build tool not found (git, make, or clang/cc).";
}
else
{
    try
    {
        Directory.CreateDirectory(Path.GetDirectoryName(sourceRoot)!);
        if (!Directory.Exists(sourceRoot))
        {
            var clone = await RunProcess(git,
                ["clone", "--filter=blob:none", "--no-checkout", luaRepo, sourceRoot],
                home);
            Add("Git clone exit code: " + clone.ExitCode);
            if (clone.ExitCode != 0)
                throw new InvalidOperationException("Git clone failed: " + OneLine(CombineOutput(clone)));
            var fetch = await RunProcess(git,
                ["-C", sourceRoot, "fetch", "--depth", "1", "origin", luaCommit],
                home);
            Add("Git fetch pinned commit exit code: " + fetch.ExitCode);
            if (fetch.ExitCode != 0)
                throw new InvalidOperationException("Git fetch failed: " + OneLine(CombineOutput(fetch)));
            var checkout = await RunProcess(git,
                ["-C", sourceRoot, "checkout", "--detach", luaCommit],
                home);
            Add("Git checkout pinned commit exit code: " + checkout.ExitCode);
            if (checkout.ExitCode != 0)
                throw new InvalidOperationException("Git checkout failed: " + OneLine(CombineOutput(checkout)));
        }

        var revision = await RunProcess(git, ["-C", sourceRoot, "rev-parse", "HEAD"], home);
        if (revision.ExitCode != 0 || !revision.Stdout.Trim().Equals(luaCommit, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Lua source tree is not at the required pinned commit.");

        var makeClean = await RunProcess(make, ["-f", "makefile", "clean"], sourceRoot);
        var makeBuild = await RunProcess(make,
            ["-f", "makefile", "-j2", "a", "CC=" + compiler, "MYCFLAGS=-std=c99 -DLUA_USE_MACOSX", "MYLIBS="],
            sourceRoot);
        var compileLuac = await RunProcess(compiler,
            ["-O2", "-std=c99", "-DLUA_USE_MACOSX", "-o", luacPath, "luac.c", "liblua.a", "-lm"],
            sourceRoot);

        var buildLog = new StringBuilder();
        buildLog.AppendLine("MAKE CLEAN");
        buildLog.AppendLine(CombineOutput(makeClean));
        buildLog.AppendLine("MAKE LIBLUA");
        buildLog.AppendLine(CombineOutput(makeBuild));
        buildLog.AppendLine("COMPILE LUAC");
        buildLog.AppendLine(CombineOutput(compileLuac));
        File.WriteAllText(buildLogPath, buildLog.ToString(), new UTF8Encoding(false));

        Add("Make clean exit code: " + makeClean.ExitCode);
        Add("Build liblua.a exit code: " + makeBuild.ExitCode);
        Add("Compile luac exit code: " + compileLuac.ExitCode);
        Add("Build log: " + buildLogPath);
        if (makeClean.ExitCode != 0 || makeBuild.ExitCode != 0 || compileLuac.ExitCode != 0)
            throw new InvalidOperationException("Official Lua native build failed; see build log.");

        var version = await RunProcess(luacPath, ["-v"], sourceRoot);
        versionOutput = OneLine(version.Stdout + " " + version.Stderr);
        Add("luac -v exit code: " + version.ExitCode);
        Add("luac version: " + versionOutput);
        if (version.ExitCode != 0 || !versionOutput.Contains(luaVersion, StringComparison.Ordinal))
            throw new InvalidOperationException("Built luac did not report expected Lua version " + luaVersion + ".");
        built = true;
    }
    catch (Exception exception)
    {
        buildFailure = exception.GetType().Name + ": " + exception.Message;
        Add("Native build status: ERROR " + buildFailure);
    }
}

if (built)
{
    Add("");
    Add("BINARY CHUNK TESTS AND DISASSEMBLY");
    Add("=================================");
    foreach (var name in targets)
    {
        var inputPath = Path.Combine(exportedRoot, name);
        var bytes = File.ReadAllBytes(inputPath);
        var safeName = SafeName(name);
        var listingPath = Path.Combine(analysisRoot, safeName + ".listing.txt");

        Add("CHUNK: " + name);
        Add("  Bytes: " + bytes.Length);
        Add("  SHA256: " + Convert.ToHexString(SHA256.HashData(bytes)));

        var parse = await RunProcess(luacPath, ["-p", inputPath], sourceRoot);
        Add("  luac -p exit code: " + parse.ExitCode);
        Add("  Parse stdout: " + OneLine(parse.Stdout));
        Add("  Parse stderr: " + OneLine(parse.Stderr));

        var listing = await RunProcess(luacPath, ["-l", "-l", inputPath], sourceRoot);
        Add("  luac -l -l exit code: " + listing.ExitCode);
        Add("  Disassembly stdout summary: " + OneLine(listing.Stdout.Length > 1200
            ? listing.Stdout[..1200]
            : listing.Stdout));
        Add("  Disassembly stderr: " + OneLine(listing.Stderr));
        if (listing.ExitCode == 0 && !string.IsNullOrWhiteSpace(listing.Stdout))
        {
            File.WriteAllText(listingPath, listing.Stdout, new UTF8Encoding(false));
            Add("  Listing file: " + listingPath);
            Add("  Listing bytes: " + Encoding.UTF8.GetByteCount(listing.Stdout));
            Add("  Listing lines: " + listing.Stdout.Count(ch => ch == '\n'));
            Add("  Listing SHA256: " + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(listing.Stdout))));
        }
        Add("");
    }
}
else
{
    Add("Native build skipped or failed: " + buildFailure);
}

Add("SUMMARY");
Add("-------");
Add("Lua files selected: " + targets.Length);
Add("Official Lua source compiled: " + built);
Add("luac version: " + (versionOutput.Length == 0 ? "UNKNOWN" : versionOutput));
Add("Analysis directory: " + analysisRoot);
Add("Build failure: " + (buildFailure.Length == 0 ? "NONE" : buildFailure));
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_Lua54NativeDisassemblyV9_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua 5.4 native bytecode disassembly V9 complete.");
Console.WriteLine("Official Lua source compiled: " + built);
Console.WriteLine("luac version: " + (versionOutput.Length == 0 ? "UNKNOWN" : versionOutput));
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + analysisRoot);

static async Task<(int ExitCode, string Stdout, string Stderr)> RunProcess(
    string fileName, IReadOnlyList<string> arguments, string workingDirectory)
{
    var info = new ProcessStartInfo(fileName)
    {
        WorkingDirectory = workingDirectory,
        RedirectStandardOutput = true,
        RedirectStandardError = true,
        UseShellExecute = false
    };
    var executableDirectory = Path.GetDirectoryName(Path.GetFullPath(fileName));
    if (!string.IsNullOrEmpty(executableDirectory))
    {
        var currentPath = info.Environment.TryGetValue("PATH", out var pathValue)
            ? pathValue ?? ""
            : "";
        info.Environment["PATH"] = executableDirectory + Path.PathSeparator + currentPath;
    }
    foreach (var argument in arguments)
        info.ArgumentList.Add(argument);

    using var process = Process.Start(info) ?? throw new InvalidOperationException("Could not start " + fileName);
    var stdoutTask = process.StandardOutput.ReadToEndAsync();
    var stderrTask = process.StandardError.ReadToEndAsync();
    await process.WaitForExitAsync();
    return (process.ExitCode, await stdoutTask, await stderrTask);
}

static string CombineOutput((int ExitCode, string Stdout, string Stderr) result) =>
    "ExitCode=" + result.ExitCode + Environment.NewLine +
    "STDOUT:" + Environment.NewLine + result.Stdout + Environment.NewLine +
    "STDERR:" + Environment.NewLine + result.Stderr;

static string OneLine(string value) =>
    string.Join(" | ", value.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries));

static string? FindExecutable(string name)
{
    var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
    var directories = new List<string>
    {
        "/usr/bin",
        "/usr/local/bin",
        "/opt/homebrew/bin",
        Path.Combine(home, ".cargo", "bin")
    };
    var path = Environment.GetEnvironmentVariable("PATH") ?? "";
    directories.AddRange(path.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries));
    foreach (var directory in directories.Distinct(StringComparer.OrdinalIgnoreCase))
    {
        var candidate = Path.Combine(directory, name);
        if (File.Exists(candidate))
            return candidate;
    }
    return null;
}

static string SafeName(string value) =>
    Regex.Replace(value, @"[^A-Za-z0-9._-]+", "_");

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
