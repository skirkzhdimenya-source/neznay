using System.Buffers.Binary;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var binaryPath = Path.Combine(app, "SilverPalaceClient");
var aesFile = Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var exportedRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_extract_20261225_v7",
    "ZeroDefault_00000000000000000000000000000000", "AppBundle_ScriptRelease");
var analysisRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_analysis_20261225_v8");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");
const string decompilerCommit = "feef0240126d8b0e34db0dff4c63608ccb2aa265";
const string decompilerUrl = "https://github.com/jte/lua-decompiler.git";

RequireFile(binaryPath, "SilverPalaceClient");
RequireFile(aesFile, "AES key map");
RequireDirectory(exportedRoot, "V7 app-bundle Lua exports");

if (Directory.Exists(analysisRoot) && Directory.EnumerateFileSystemEntries(analysisRoot).Any())
    throw new IOException("Analysis output directory is not empty: " + analysisRoot);
Directory.CreateDirectory(analysisRoot);

var targets = new[]
{
    "DataEnumTypeConfig.luac",
    "s_BW_CO_WorldCollectionSystem.luac",
    "s_CSM_M_Map.luac"
};

var keyEntries = Regex.Matches(File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value.ToUpperInvariant()))
    .ToArray();

const string zeroGuid = "00000000000000000000000000000000";
var zeroEntries = keyEntries.Where(entry => entry.Guid == zeroGuid).ToArray();
if (keyEntries.Length != 343 || zeroEntries.Length != 1)
    throw new InvalidDataException("AES key map validation failed.");

var zeroKeyBytes = Convert.FromHexString(zeroEntries[0].Key);
byte[]? embeddedKeyBytes = null;
var embeddedStatus = "NOT_READ";
var embeddedEqualsZero = false;
var zeroKeyFingerprint = Convert.ToHexString(SHA256.HashData(zeroKeyBytes));
string? embeddedFingerprint = null;

try
{
    embeddedKeyBytes = ReadStaticKey(binaryPath, 0x10A8249F8, 32);
    embeddedStatus = "READ";
    embeddedFingerprint = Convert.ToHexString(SHA256.HashData(embeddedKeyBytes));
    embeddedEqualsZero = CryptographicOperations.FixedTimeEquals(zeroKeyBytes, embeddedKeyBytes);
}
catch (Exception exception)
{
    embeddedStatus = "ERROR_" + exception.GetType().Name + ": " + exception.Message;
}
finally
{
    CryptographicOperations.ZeroMemory(zeroKeyBytes);
    if (embeddedKeyBytes is not null)
        CryptographicOperations.ZeroMemory(embeddedKeyBytes);
}

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE LUA 5.4 BYTECODE ANALYSIS V8");
Add("=========================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Expected Lua bytecode version: 5.4 (header version byte 0x54)");
Add("Decompiler repository: " + decompilerUrl);
Add("Decompiler pinned commit: " + decompilerCommit);
Add("Zero-GUID key SHA256 fingerprint: " + zeroKeyFingerprint);
Add("Embedded key extraction: " + embeddedStatus);
if (embeddedFingerprint is not null)
    Add("Embedded key SHA256 fingerprint: " + embeddedFingerprint);
if (embeddedStatus == "READ")
    Add("Embedded key bytewise equals zero-GUID row: " + embeddedEqualsZero);
Add("");

var headersValid = 0;
var inputPaths = new List<(string Name, string Path)>();
foreach (var name in targets)
{
    var path = Path.Combine(exportedRoot, name);
    Add("CHUNK: " + name);
    if (!File.Exists(path))
    {
        Add("  Status: MISSING");
        Add("");
        continue;
    }

    var bytes = File.ReadAllBytes(path);
    var header = ParseHeader(bytes);
    Add("  Path: " + path);
    Add("  FileBytes: " + bytes.Length);
    Add("  SHA256: " + Convert.ToHexString(SHA256.HashData(bytes)));
    Add("  First32: " + Convert.ToHexString(bytes.AsSpan(0, Math.Min(32, bytes.Length))));
    Add("  SignatureLua: " + header.SignatureValid);
    Add("  VersionByte: 0x" + header.Version.ToString("X2"));
    Add("  Format: " + header.Format);
    Add("  LuacDataValid: " + header.LuacDataValid);
    Add("  InstructionBytes: " + header.InstructionBytes);
    Add("  LuaIntegerBytes: " + header.IntegerBytes);
    Add("  LuaNumberBytes: " + header.NumberBytes);
    Add("  LuacInteger: " + header.LuacInteger);
    Add("  LuacNumber: " + header.LuacNumber.ToString("R", System.Globalization.CultureInfo.InvariantCulture));
    Add("  MainClosureUpvalues: " + header.MainUpvalues);
    Add("  Lua54StandardHeaderValid: " + header.IsLua54);
    if (header.IsLua54)
        headersValid++;
    inputPaths.Add((name, path));
    Add("");
}

var gitPath = FindExecutable("git");
var cargoPath = FindExecutable("cargo");
Add("TOOLCHAIN");
Add("---------");
Add("Git: " + (gitPath ?? "NOT_FOUND"));
Add("Cargo: " + (cargoPath ?? "NOT_FOUND"));
Add("");

var decompilerBuilt = false;
var decompilerPath = Path.Combine(home, "SilverPalaceMapInventory", "tools", "lua-decompiler-" + decompilerCommit[..8]);
var buildLogPath = Path.Combine(analysisRoot, "decompiler_build.log");

if (gitPath is null || cargoPath is null)
{
    Add("Decompiler build: SKIPPED (git or cargo is unavailable on PATH)");
}
else
{
    try
    {
        Directory.CreateDirectory(Path.GetDirectoryName(decompilerPath)!);
        if (!Directory.Exists(decompilerPath))
        {
            var clone = await RunProcess(gitPath,
                ["clone", "--filter=blob:none", "--no-checkout", decompilerUrl, decompilerPath],
                home);
            Add("Git clone exit code: " + clone.ExitCode);
            if (clone.ExitCode != 0)
                throw new InvalidOperationException("Git clone failed: " + CombineOutput(clone));
            var fetch = await RunProcess(gitPath,
                ["-C", decompilerPath, "fetch", "--depth", "1", "origin", decompilerCommit],
                home);
            Add("Git fetch pinned commit exit code: " + fetch.ExitCode);
            if (fetch.ExitCode != 0)
                throw new InvalidOperationException("Git fetch failed: " + CombineOutput(fetch));
            var checkout = await RunProcess(gitPath,
                ["-C", decompilerPath, "checkout", "--detach", decompilerCommit],
                home);
            Add("Git checkout pinned commit exit code: " + checkout.ExitCode);
            if (checkout.ExitCode != 0)
                throw new InvalidOperationException("Git checkout failed: " + CombineOutput(checkout));
        }

        var revision = await RunProcess(gitPath, ["-C", decompilerPath, "rev-parse", "HEAD"], home);
        if (revision.ExitCode != 0 || !revision.Stdout.Trim().Equals(decompilerCommit, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Existing decompiler directory is not at the required pinned commit.");

        var build = await RunProcess(cargoPath, ["build", "--release", "--locked", "-p", "cli"], decompilerPath);
        File.WriteAllText(buildLogPath, CombineOutput(build), new UTF8Encoding(false));
        Add("Cargo build exit code: " + build.ExitCode);
        Add("Cargo build log: " + buildLogPath);
        if (build.ExitCode != 0)
            throw new InvalidOperationException("Cargo build failed; see build log.");
        decompilerBuilt = true;
    }
    catch (Exception exception)
    {
        Add("Decompiler build status: ERROR " + exception.GetType().Name + ": " + exception.Message);
    }
}

if (decompilerBuilt)
{
    var cliPath = Path.Combine(decompilerPath, "target", "release", "cli");
    if (!File.Exists(cliPath))
    {
        Add("Decompiler CLI: NOT_FOUND at " + cliPath);
        decompilerBuilt = false;
    }
    else
    {
        Add("Decompiler CLI: " + cliPath);
        foreach (var input in inputPaths)
        {
            var safe = SafeName(input.Name);
            var disassemblyPath = Path.Combine(analysisRoot, safe + ".disassembly.txt");
            var decompiledPath = Path.Combine(analysisRoot, safe + ".decompiled.lua");

            var disassembly = await RunProcess(cliPath, [input.Path, disassemblyPath, "--disassemble"], home);
            Add("DISASSEMBLY: " + input.Name);
            Add("  ExitCode: " + disassembly.ExitCode);
            Add("  Stdout: " + OneLine(disassembly.Stdout));
            Add("  Stderr: " + OneLine(disassembly.Stderr));
            if (disassembly.ExitCode == 0 && File.Exists(disassemblyPath))
            {
                Add("  Output: " + disassemblyPath);
                Add("  OutputBytes: " + new FileInfo(disassemblyPath).Length);
                Add("  OutputLines: " + File.ReadLines(disassemblyPath).Count());
                Add("  OutputSHA256: " + Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(disassemblyPath))));
            }

            var decompiled = await RunProcess(cliPath, [input.Path, decompiledPath, "--decompile"], home);
            Add("DECOMPILE: " + input.Name);
            Add("  ExitCode: " + decompiled.ExitCode);
            Add("  Stdout: " + OneLine(decompiled.Stdout));
            Add("  Stderr: " + OneLine(decompiled.Stderr));
            if (decompiled.ExitCode == 0 && File.Exists(decompiledPath))
            {
                Add("  Output: " + decompiledPath);
                Add("  OutputBytes: " + new FileInfo(decompiledPath).Length);
                Add("  OutputLines: " + File.ReadLines(decompiledPath).Count());
                Add("  OutputSHA256: " + Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(decompiledPath))));
            }
            Add("");
        }
    }
}

Add("SUMMARY");
Add("-------");
Add("Lua files found: " + inputPaths.Count + "/" + targets.Length);
Add("Standard Lua 5.4 headers valid: " + headersValid + "/" + inputPaths.Count);
Add("Embedded candidate equals zero-GUID AES row: " +
    (embeddedStatus == "READ" ? embeddedEqualsZero.ToString() : "UNKNOWN"));
Add("Decompiler built: " + decompilerBuilt);
Add("Analysis output: " + analysisRoot);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_Lua54BytecodeAnalysisV8_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua 5.4 bytecode analysis V8 complete.");
Console.WriteLine("Lua files found: " + inputPaths.Count + "/" + targets.Length);
Console.WriteLine("Standard Lua 5.4 headers valid: " + headersValid + "/" + inputPaths.Count);
Console.WriteLine("Embedded key equals zero-GUID key: " +
    (embeddedStatus == "READ" ? embeddedEqualsZero.ToString() : "UNKNOWN"));
Console.WriteLine("Decompiler built: " + decompilerBuilt);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + analysisRoot);

static (bool SignatureValid, byte Version, byte Format, bool LuacDataValid,
    byte InstructionBytes, byte IntegerBytes, byte NumberBytes,
    long LuacInteger, double LuacNumber, byte MainUpvalues, bool IsLua54) ParseHeader(byte[] bytes)
{
    if (bytes.Length < 32)
        throw new InvalidDataException("Lua chunk is shorter than its 32-byte header.");

    ReadOnlySpan<byte> luacSignature = [0x1B, 0x4C, 0x75, 0x61];
    ReadOnlySpan<byte> luacData = [0x19, 0x93, 0x0D, 0x0A, 0x1A, 0x0A];
    var signatureValid = bytes.AsSpan(0, 4).SequenceEqual(luacSignature);
    var dataValid = bytes.AsSpan(6, 6).SequenceEqual(luacData);
    var version = bytes[4];
    var format = bytes[5];
    var instructionBytes = bytes[12];
    var integerBytes = bytes[13];
    var numberBytes = bytes[14];
    var integer = BinaryPrimitives.ReadInt64LittleEndian(bytes.AsSpan(15, 8));
    var number = BitConverter.Int64BitsToDouble(BinaryPrimitives.ReadInt64LittleEndian(bytes.AsSpan(23, 8)));
    var upvalues = bytes[31];
    var valid = signatureValid && version == 0x54 && format == 0 && dataValid &&
                instructionBytes == 4 && integerBytes == 8 && numberBytes == 8 &&
                integer == 0x5678 && Math.Abs(number - 370.5) < 0.0000001;
    return (signatureValid, version, format, dataValid, instructionBytes, integerBytes, numberBytes, integer, number, upvalues, valid);
}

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
        Path.Combine(home, ".cargo", "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin"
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
                return checked((long)(fileOffset + virtualAddress - vmAddress));
        }
        commandStart += commandSize;
    }
    throw new InvalidDataException("No file-backed Mach-O segment contains VA 0x" + virtualAddress.ToString("X") + ".");
}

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
