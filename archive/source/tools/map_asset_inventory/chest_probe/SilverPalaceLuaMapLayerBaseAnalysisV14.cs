using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var input = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe",
    "lua_map_layer_base_extract_20261225_v13", "ZeroDefault_00000000000000000000000000000000",
    "AppBundle_ScriptRelease", "lt_Common_Map_MapLayerBase.luac");
var decompilerRoot = Path.Combine(home, "SilverPalaceMapInventory", "tools",
    "lua-decompiler-feef0240");
var cliPath = Path.Combine(decompilerRoot, "target", "release", "cli");
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_layer_base_analysis_20261225_v14");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");
const string expectedSha256 = "70C4C1B9E00B54EF025B957995A314E00553D283E47DB29BC053B8BC91A85588";

if (!File.Exists(input))
    throw new FileNotFoundException("V13 MapLayerBase Lua chunk not found", input);
if (!File.Exists(cliPath))
    throw new FileNotFoundException("Pinned Lua decompiler CLI not found", cliPath);
if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("V14 output directory is not empty: " + outputRoot);

Directory.CreateDirectory(outputRoot);
var chunk = File.ReadAllBytes(input);
var actualSha256 = Convert.ToHexString(SHA256.HashData(chunk));
if (!actualSha256.Equals(expectedSha256, StringComparison.OrdinalIgnoreCase))
    throw new InvalidDataException("V13 chunk SHA256 mismatch. Expected " + expectedSha256 + ", got " + actualSha256);

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE Lua MapLayerBase ANALYSIS V14");
Add("===========================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Input: " + input);
Add("InputBytes: " + chunk.Length);
Add("InputSHA256: " + actualSha256);
Add("First32: " + Convert.ToHexString(chunk.AsSpan(0, Math.Min(32, chunk.Length))));
Add("Decompiler: jte/lua-decompiler, pinned build from V8");
Add("CLI: " + cliPath);
Add("Purpose: inspect QueryLayerTagsData, zoom filtering, grid and viewport selection.");
Add("Note: static decompiler output, not original Lua source.");
Add("");

var disassemblyPath = Path.Combine(outputRoot, "lt_Common_Map_MapLayerBase.disassembly.txt");
var decompiledPath = Path.Combine(outputRoot, "lt_Common_Map_MapLayerBase.decompiled.lua");

var disassembly = await RunProcess(cliPath, [input, disassemblyPath, "--disassemble"], decompilerRoot);
Add("DISASSEMBLY");
Add("-----------");
Add("ExitCode: " + disassembly.ExitCode);
Add("Stdout: " + OneLine(disassembly.Stdout));
Add("Stderr: " + OneLine(disassembly.Stderr));
if (File.Exists(disassemblyPath))
{
    var text = await File.ReadAllTextAsync(disassemblyPath, Encoding.UTF8);
    Add("OutputBytes: " + new FileInfo(disassemblyPath).Length);
    Add("OutputLines: " + text.Count(ch => ch == '\n'));
    Add("OutputSHA256: " + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text))));
    Add("");
    Add("===== BEGIN MAP LAYER BASE DISASSEMBLY =====");
    report.Append(text);
    if (!text.EndsWith('\n'))
        report.AppendLine();
    Add("===== END MAP LAYER BASE DISASSEMBLY =====");
}
else
{
    Add("Output: NOT_CREATED");
}
Add("");

var decompiled = await RunProcess(cliPath, [input, decompiledPath, "--decompile"], decompilerRoot);
Add("DECOMPILATION");
Add("-------------");
Add("ExitCode: " + decompiled.ExitCode);
Add("Stdout: " + OneLine(decompiled.Stdout));
Add("Stderr: " + OneLine(decompiled.Stderr));
if (File.Exists(decompiledPath))
{
    var text = await File.ReadAllTextAsync(decompiledPath, Encoding.UTF8);
    Add("OutputBytes: " + new FileInfo(decompiledPath).Length);
    Add("OutputLines: " + text.Count(ch => ch == '\n'));
    Add("OutputSHA256: " + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text))));
    Add("");
    Add("===== BEGIN lt_Common_Map_MapLayerBase LUA =====");
    report.Append(text);
    if (!text.EndsWith('\n'))
        report.AppendLine();
    Add("===== END lt_Common_Map_MapLayerBase LUA =====");
}
else
{
    Add("Output: NOT_CREATED");
}

Add("");
Add("SUMMARY");
Add("-------");
Add("InputHashVerified: True");
Add("DisassemblySuccess: " + (disassembly.ExitCode == 0 && File.Exists(disassemblyPath)));
Add("DecompilationSuccess: " + (decompiled.ExitCode == 0 && File.Exists(decompiledPath)));
Add("OutputDirectory: " + outputRoot);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_LuaMapLayerBaseAnalysisV14_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
await File.WriteAllTextAsync(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua MapLayerBase analysis V14 complete.");
Console.WriteLine("Input SHA256 verified: True");
Console.WriteLine("Disassembly success: " + (disassembly.ExitCode == 0 && File.Exists(disassemblyPath)));
Console.WriteLine("Decompilation success: " + (decompiled.ExitCode == 0 && File.Exists(decompiledPath)));
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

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

static string OneLine(string value) =>
    string.Join(" | ", value.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries));
