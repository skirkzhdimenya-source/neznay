using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var input = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "lua_bytecode_analysis_20261225_v8",
    "s_CSM_M_Map.luac.decompiled.lua");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

if (!File.Exists(input))
    throw new FileNotFoundException("V8 decompiled map module not found. Run V8 successfully first.", input);

var code = File.ReadAllText(input, Encoding.UTF8);
if (string.IsNullOrWhiteSpace(code))
    throw new InvalidDataException("V8 decompiled map module is empty.");

var report = new StringBuilder();
report.AppendLine("SILVER PALACE s_CSM_M_Map DECOMPILED SOURCE V10");
report.AppendLine("===============================================");
report.AppendLine("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
report.AppendLine("Source module: s_CSM_M_Map.luac");
report.AppendLine("Decompiler: jte/lua-decompiler");
report.AppendLine("Decompiler pinned commit: feef0240126d8b0e34db0dff4c63608ccb2aa265");
report.AppendLine("Input bytecode SHA256: 4BC50A04488C027221887B98CC726DE7A6842061EE6D31ECC85992DB4208F3AC");
report.AppendLine("Decompiled bytes: " + Encoding.UTF8.GetByteCount(code));
report.AppendLine("Decompiled lines: " + code.Count(ch => ch == '\n'));
report.AppendLine("Decompiled SHA256: " + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(code))));
report.AppendLine("Purpose: inspect BigMap tag filtering and refresh flow. This is static decompiler output, not original Lua source.");
report.AppendLine();
report.AppendLine("===== BEGIN s_CSM_M_Map.decompiled.lua =====");
report.Append(code);
if (!code.EndsWith('\n'))
    report.AppendLine();
report.AppendLine("===== END s_CSM_M_Map.decompiled.lua =====");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot,
    "SilverPalace_sCSM_M_MapDecompiledV10_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Map module source export V10 complete.");
Console.WriteLine("Source bytes: " + Encoding.UTF8.GetByteCount(code));
Console.WriteLine("Source lines: " + code.Count(ch => ch == '\n'));
Console.WriteLine("Source SHA256: " + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(code))));
Console.WriteLine("Report: " + reportPath);
