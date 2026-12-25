using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var input = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe",
    "lua_tag_info_extract_20261225_v15", "ZeroDefault_00000000000000000000000000000000",
    "AppBundle_ScriptRelease", "lt_Common_Map_TagInfo.luac");
var decompilerRoot = Path.Combine(home, "SilverPalaceMapInventory", "tools",
    "lua-decompiler-feef0240");
var cliPath = Path.Combine(decompilerRoot, "target", "release", "cli");
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "lua_tag_info_analysis_20261225_v16");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");
const string expectedSha256 = "94D82C0478D7CC58374A7012FF6A62E7994AA3C0F58E721A9C8862491877D677";

if (!File.Exists(input))
    throw new FileNotFoundException("V15 AppBundle TagInfo Lua chunk not found", input);
if (!File.Exists(cliPath))
    throw new FileNotFoundException("Pinned Lua decompiler CLI not found", cliPath);
if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("V16 output directory is not empty: " + outputRoot);

Directory.CreateDirectory(outputRoot);
var chunk = await File.ReadAllBytesAsync(input);
var actualSha256 = Convert.ToHexString(SHA256.HashData(chunk));
if (!actualSha256.Equals(expectedSha256, StringComparison.OrdinalIgnoreCase))
    throw new InvalidDataException("V15 TagInfo chunk SHA256 mismatch. Expected " + expectedSha256 + ", got " + actualSha256);
if (chunk.Length != 2056 || chunk.Length < 32 ||
    !chunk.AsSpan(0, 4).SequenceEqual(new byte[] { 0x1B, 0x4C, 0x75, 0x61 }) ||
    chunk[4] != 0x54 || chunk[5] != 0 ||
    !chunk.AsSpan(6, 6).SequenceEqual(new byte[] { 0x19, 0x93, 0x0D, 0x0A, 0x1A, 0x0A }))
    throw new InvalidDataException("TagInfo chunk header or expected size validation failed.");

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE Lua TagInfo ANALYSIS V16");
Add("======================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Input: " + input);
Add("InputBytes: " + chunk.Length);
Add("InputSHA256: " + actualSha256);
Add("LuaHeader: standard Lua 5.4");
Add("Decompiler: jte/lua-decompiler, pinned build feef0240126d8b0e34db0dff4c63608ccb2aa265");
Add("CLI: " + cliPath);
Add("Purpose: inspect TagInfo.UpdateParam, IsLocationValid, IsInCurZoomLevel and related field handling.");
Add("Note: static decompiler output, not original Lua source. No game files or process memory are modified.");
Add("");

var disassemblyPath = Path.Combine(outputRoot, "lt_Common_Map_TagInfo.disassembly.txt");
var decompiledPath = Path.Combine(outputRoot, "lt_Common_Map_TagInfo.decompiled.lua");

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
    Add("===== BEGIN TAGINFO DISASSEMBLY =====");
    report.Append(text);
    if (!text.EndsWith('\n'))
        report.AppendLine();
    Add("===== END TAGINFO DISASSEMBLY =====");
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
    Add("===== BEGIN lt_Common_Map_TagInfo LUA =====");
    report.Append(text);
    if (!text.EndsWith('\n'))
        report.AppendLine();
    Add("===== END lt_Common_Map_TagInfo LUA =====");
}
else
{
    Add("Output: NOT_CREATED");
}

Add("");
Add("SUMMARY");
Add("-------");
Add("InputHashVerified: True");
Add("Lua54HeaderVerified: True");
Add("DisassemblySuccess: " + (disassembly.ExitCode == 0 && File.Exists(disassemblyPath)));
Add("DecompilationSuccess: " + (decompiled.ExitCode == 0 && File.Exists(decompiledPath)));
Add("OutputDirectory: " + outputRoot);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_LuaTagInfoAnalysisV16_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
await File.WriteAllTextAsync(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua TagInfo analysis V16 complete.");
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
