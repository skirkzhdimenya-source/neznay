using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var outputRoot = args.Length > 1 ? Path.GetFullPath(args[1]) : Path.Combine(home, "neznay", "automap-transfer", "safe_coordinate_table_probe");

var tableDataPath = Path.GetFullPath(Path.Combine(playCoverPakRoot, "pakchunk0-tabledata-iosclient.pak"));
var externPath = Path.GetFullPath(Path.Combine(playCoverPakRoot, "pakchunk0-extern-iosclient.utoc"));

RequireDirectory(pakRoot, "PersistentDownloadDir Paks root");
RequireFile(aesFile, "AES key mapping file");
RequireFile(tableDataPath, "TableData PAK");
RequireFile(externPath, "Extern UTOC");
RequireFile(Path.ChangeExtension(externPath, ".ucas"), "Extern UCAS");

if (Directory.Exists(outputRoot) && Directory.EnumerateFileSystemEntries(outputRoot).Any())
    throw new IOException("Output directory is not empty: " + outputRoot);

var records = Regex.Matches(
        File.ReadAllText(aesFile),
        @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$")
    .Cast<Match>()
    .Select(match => (Guid: match.Groups[1].Value.ToUpperInvariant(), Key: match.Groups[2].Value))
    .ToArray();

const string zeroGuidText = "00000000000000000000000000000000";
var namedKeys = records.Where(record => record.Guid != zeroGuidText).ToArray();
var defaultRecords = records.Where(record => record.Guid == zeroGuidText).ToArray();

if (records.Length != 343 ||
    records.Select(record => record.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 343 ||
    namedKeys.Length != 342 ||
    defaultRecords.Length != 1)
    throw new InvalidDataException("Expected 342 named AES keys and exactly one zero-GUID Default key; found " + records.Length + " total records.");

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;
provider.RegisterVfs(tableDataPath);
provider.RegisterVfs(externPath);

var initialMounts = provider.Mount();
var mountedByNamedKeys = 0;
foreach (var key in namedKeys)
    mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));

var zeroGuid = new FGuid(0);
var defaultKey = new FAesKey(defaultRecords[0].Key);
var externReader = provider.MountedVfs.Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .SingleOrDefault(reader => Path.GetFullPath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase));

if (externReader is null ||
    !externReader.IsEncrypted ||
    externReader.EncryptionKeyGuid != zeroGuid ||
    !externReader.HasDirectoryIndex ||
    !externReader.TestAesKey(defaultKey))
    throw new InvalidOperationException("Extern UTOC zero-GUID Default-key validation failed.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, defaultKey);
provider.Mount();

var mountedReaders = provider.MountedVfs.ToArray();
var tableDataReader = mountedReaders.SingleOrDefault(reader =>
    Path.GetFullPath(reader.Path).Equals(tableDataPath, StringComparison.OrdinalIgnoreCase));

if (tableDataReader is null)
    throw new InvalidOperationException("TableData PAK is not mounted after AES keys were submitted.");

var targetTableNames = new[]
{
    "c_safetable.data",
    "c_evidenceinstancetable.data",
    "c_passiveobject.data",
    "c_interactingobjectentrytable.data",
    "c_interactingobjectentrytableqd.data",
    "c_interactingobjecttypetable.data",
    "c_interactingobjecttypetableqd.data",
    "c_taskpersistenttable_poiquest.data",
    "c_taskpersistenttable_questmain.data",
    "c_taskpersistenttable_dailytask.data",
    "c_taskpersistenttable_wanted.data",
    "p_taskpersistenttable_poiquest.data",
    "p_taskpersistenttable_questmain.data",
    "p_functionalnpctable.data",
    "p_functionalnpctable_main.data",
    "p_functionalnpctable_qd.data",
    "p_functionalnpc_com.data",
    "p_functionalnpc_com_qd.data",
    "c_functionalnpc_qd.data",
    "p_ductinstanceobject.data",
    "c_poiflag.data",
    "p_worldcollectobjtable.data",
    "c_worldcollectclientdata.data"
};

var wanted = new HashSet<string>(targetTableNames, StringComparer.OrdinalIgnoreCase);
var files = tableDataReader.Files.Values
    .Where(file => wanted.Contains(Path.GetFileName(file.Path.Replace('\\', '/'))))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var outputFiles = new List<string>();
var found = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
var report = new StringBuilder();

Add("SILVER PALACE SAFE / INTERACTIVE TABLE DATA EXPORT");
Add("==================================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Target world position: X=63577 Y=98120 Z=36434");
Add("TableData source: " + tableDataPath);
Add("Extern source: " + externPath);
Add("AES records: " + records.Length + " | named=" + namedKeys.Length + " | zero-GUID Default=1");
Add("Initial mounts: " + initialMounts);
Add("Mounted by named keys: " + mountedByNamedKeys);
Add("Extern zero-GUID Default-key validation: PASS");
Add("Mounted by zero-GUID Default: " + mountedByDefaultKey);
Add("Mounted VFS readers: " + mountedReaders.Length);
Add("TableData indexed files: " + tableDataReader.Files.Count);
Add("Target table names: " + targetTableNames.Length);
Add("Target table files found: " + files.Length);
Add("");

Directory.CreateDirectory(Path.Combine(outputRoot, "Tables"));

foreach (var file in files)
{
    var name = Path.GetFileName(file.Path.Replace('\\', '/'));
    var bytes = file.Read();
    var sha256 = Convert.ToHexString(SHA256.HashData(bytes));
    var destination = Path.Combine(outputRoot, "Tables", name);
    File.WriteAllBytes(destination, bytes);
    outputFiles.Add(destination);
    found.Add(name);

    Add("TABLE: " + name);
    Add("  VFS_PATH: " + file.Path);
    Add("  BYTES: " + bytes.Length);
    Add("  SHA256: " + sha256);
    Add("  SAVED: " + destination);
    Add("");
}

foreach (var name in targetTableNames.Where(name => !found.Contains(name)))
    Add("MISSING_TABLE: " + name);

Add("SUMMARY");
Add("-------");
Add("Requested table names: " + targetTableNames.Length);
Add("Tables found and saved: " + outputFiles.Count);
Add("Tables missing: " + (targetTableNames.Length - outputFiles.Count));
Add("Output directory: " + outputRoot);
Add("END OF EXPORT");

Directory.CreateDirectory(outputRoot);
var reportPath = Path.Combine(outputRoot, "SafeCoordinateTableProbe_Report.txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Safe coordinate table export completed.");
Console.WriteLine("Tables found: " + outputFiles.Count + " / " + targetTableNames.Length);
Console.WriteLine("Report: " + reportPath);
Console.WriteLine("Output: " + outputRoot);

void Add(string value = "") => report.AppendLine(value);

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
