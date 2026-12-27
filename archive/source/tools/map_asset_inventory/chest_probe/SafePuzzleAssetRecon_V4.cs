using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Versions;
using Newtonsoft.Json;

const string excludedVersionToken = "1.0.0.33-001";
const ulong targetPuzzleId = 11264504;
const string targetAssetName = "DA_Puzzle_11264504";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var reportPath = args.Length > 1 ? Path.GetFullPath(args[1]) : Path.Combine(home, "neznay", "automap-transfer", "SafePuzzleAssetRecon_11264504_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
var jsonPath = Path.ChangeExtension(reportPath, ".exports.json");

RequireDirectory(pakRoot, "PersistentDownloadDir Paks root");
RequireDirectory(playCoverPakRoot, "PlayCover Paks root");
RequireFile(aesFile, "AES key mapping file");
if (File.Exists(reportPath) || File.Exists(jsonPath))
    throw new IOException("Refusing to overwrite an existing output file.");

const string zeroGuidText = "00000000000000000000000000000000";
var keyRecordsList = new List<(string Guid, string Key)>();
var seenGuids = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
var aesLineNumber = 0;
foreach (var rawLine in File.ReadLines(aesFile))
{
    aesLineNumber++;
    var line = rawLine.Trim();
    if (line.Length == 0 || line.StartsWith("#", StringComparison.Ordinal))
        continue;

    var match = Regex.Match(line, @"^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})$");
    if (!match.Success)
        throw new InvalidDataException("Malformed AES mapping at line " + aesLineNumber + "; key bytes are not printed.");

    var guid = match.Groups[1].Value.ToUpperInvariant();
    var key = match.Groups[2].Value.ToUpperInvariant();
    if (!seenGuids.Add(guid))
        throw new InvalidDataException("Duplicate AES GUID at line " + aesLineNumber + ": " + guid);

    keyRecordsList.Add((guid, key));
}

var keyRecords = keyRecordsList.ToArray();
var namedKeys = keyRecords.Where(item => item.Guid != zeroGuidText).ToArray();
var defaultRecords = keyRecords.Where(item => item.Guid == zeroGuidText).ToArray();
if (namedKeys.Length == 0 || defaultRecords.Length != 1)
    throw new InvalidDataException("Expected at least one named AES mapping and exactly one zero-GUID Default mapping.");
var externPath = Path.GetFullPath(Path.Combine(playCoverPakRoot, "pakchunk0-extern-iosclient.utoc"));
RequireFile(externPath, "PlayCover Extern UTOC");
RequireFile(Path.ChangeExtension(externPath, ".ucas"), "PlayCover Extern UCAS");

var containerPaths = Directory.GetFiles(pakRoot, "*.utoc", SearchOption.AllDirectories)
    .Concat(Directory.GetFiles(pakRoot, "*.pak", SearchOption.AllDirectories))
    .Concat(Directory.GetFiles(playCoverPakRoot, "*.utoc", SearchOption.AllDirectories))
    .Concat(Directory.GetFiles(playCoverPakRoot, "*.pak", SearchOption.AllDirectories))
    .Select(Path.GetFullPath)
    .Distinct(StringComparer.OrdinalIgnoreCase)
    .Where(path => !path.Split(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
        .Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
    .OrderBy(path => path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;

var registeredContainers = 0;
var registerErrors = new List<string>();
foreach (var path in containerPaths)
{
    try
    {
        provider.RegisterVfs(path);
        registeredContainers++;
    }
    catch (Exception exception)
    {
        registerErrors.Add(Path.GetFileName(path) + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var initialMounts = provider.Mount();
var mountedByNamedKeys = 0;
var keyErrors = new List<string>();
foreach (var key in namedKeys)
{
    try
    {
        mountedByNamedKeys += provider.SubmitKey(new FGuid(key.Guid), new FAesKey(key.Key));
    }
    catch (Exception exception)
    {
        keyErrors.Add(key.Guid + " | " + exception.GetType().Name + ": " + exception.Message);
    }
}

var zeroGuid = new FGuid(0);
var defaultKey = new FAesKey(defaultRecords[0].Key);
var externReaders = provider.MountedVfs
    .Concat(provider.UnloadedVfs)
    .OfType<IoStoreReader>()
    .Where(reader => NormalizePath(reader.Path).Equals(externPath, StringComparison.OrdinalIgnoreCase))
    .ToArray();

if (externReaders.Length != 1)
    throw new InvalidOperationException("Expected exactly one registered Extern IoStore reader; found " + externReaders.Length + ".");
var externReader = externReaders[0];
if (!externReader.IsEncrypted ||
    externReader.EncryptionKeyGuid != zeroGuid ||
    !externReader.HasDirectoryIndex ||
    !externReader.TestAesKey(defaultKey))
    throw new InvalidOperationException("Extern zero-GUID Default-key validation failed.");

var mountedByDefaultKey = provider.SubmitKey(zeroGuid, defaultKey);
provider.Mount();

var mountedReaders = provider.MountedVfs.ToArray();
var unloadedReaders = provider.UnloadedVfs.ToArray();
var matches = provider.Files.Values
    .Where(file => file.IsUePackage)
    .Where(file => Path.GetFileNameWithoutExtension(file.Path).Equals(targetAssetName, StringComparison.OrdinalIgnoreCase))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var looseNameMatches = provider.Files.Values
    .Where(file => file.Path.Contains(targetAssetName, StringComparison.OrdinalIgnoreCase))
    .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var report = new StringBuilder();
var exportJson = new StringBuilder();
var exportIndex = 0;
Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);

void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE PUZZLE ASSET SERIALIZATION RECON V4");
Add("==============================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Purpose: inspect the real CUE4Parse serialization contract for DA_Puzzle_11264504 before writing the 38-asset consumer.");
Add("Target PuzzleID: " + targetPuzzleId);
Add("Expected in-game PuzzleObjects[1] world position: X=63651.574 Y=98103.805 Z=36336.355");
Add("AES mapping file: " + aesFile);
Add("AES records: " + keyRecords.Length + " | named=" + namedKeys.Length + " | zero-GUID Default=1");
Add("Persistent Paks root: " + pakRoot);
Add("PlayCover Paks root: " + playCoverPakRoot);
Add("Excluded container version token: " + excludedVersionToken);
Add("Containers discovered: " + containerPaths.Length);
Add("Containers registered: " + registeredContainers);
Add("Container registration errors: " + registerErrors.Count);
Add("Initial mounts: " + initialMounts);
Add("Mounted by named keys: " + mountedByNamedKeys);
Add("Named key submission errors: " + keyErrors.Count);
Add("Extern zero-GUID Default validation: PASS");
Add("Mounted by zero-GUID Default: " + mountedByDefaultKey);
Add("Mounted VFS: " + mountedReaders.Length);
Add("Unloaded VFS: " + unloadedReaders.Length);
Add("Indexed files: " + provider.Files.Count);
Add("UE package matches: " + matches.Length);
Add("Loose filename matches: " + looseNameMatches.Length);
Add("");

foreach (var error in registerErrors.Take(40))
    Add("REGISTER_ERROR: " + error);
foreach (var error in keyErrors.Take(40))
    Add("KEY_ERROR: " + error);

Add("MATCHING FILES");
Add("--------------");
foreach (var file in looseNameMatches)
    Add("FILE: " + file.Extension + " | size=" + file.Size + " | encrypted=" + file.IsEncrypted + " | path=" + file.Path);
Add("");

if (matches.Length == 0)
{
    Add("RESULT: TARGET_ASSET_NOT_FOUND");
}
else
{
    foreach (var file in matches)
    {
        var fileBytes = file.Read();
        var fileHash = Convert.ToHexString(SHA256.HashData(fileBytes));
        Add("PACKAGE_FILE: " + file.Path);
        Add("PACKAGE_SIZE: " + fileBytes.Length);
        Add("PACKAGE_SHA256: " + fileHash);

        try
        {
            var package = provider.LoadPackage(file);
            Add("PACKAGE: " + package.Name);
            Add("EXPORT_COUNT: " + package.ExportMapLength);
            Add("IMPORT_COUNT: " + package.ImportMapLength);

            foreach (var export in package.GetExports())
            {
                var className = export.Class?.Name.Text ?? export.ExportType;
                var settings = new JsonSerializerSettings
                {
                    ReferenceLoopHandling = ReferenceLoopHandling.Ignore,
                    MaxDepth = 32
                };
                var json = JsonConvert.SerializeObject(export, Formatting.Indented, settings);
                var jsonHash = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(json)));
                var exportName = export.Name.ToString();
                Add("EXPORT: " + exportName + " | class=" + className + " | runtimeType=" + export.GetType().FullName);
                Add("EXPORT_JSON_BYTES: " + Encoding.UTF8.GetByteCount(json));
                Add("EXPORT_JSON_SHA256: " + jsonHash);
                exportJson.AppendLine("===== PACKAGE " + package.Name + " | EXPORT " + exportName + " | CLASS " + className + " =====");
                exportJson.AppendLine(json);
                exportJson.AppendLine();
                exportIndex++;
            }
        }
        catch (Exception exception)
        {
            Add("PACKAGE_LOAD_ERROR: " + exception.GetType().Name + ": " + exception.Message);
        }
        Add("");
    }

    Add("SERIALIZATION NOTES");
    Add("-------------------");
    Add("The companion JSON file contains the complete serialized CUE4Parse exports without field-name assumptions.");
    Add("No coordinates have been calculated in this reconnaissance pass.");
    Add("The final extractor will only be written after the actual JSON property names, nesting, and value types are inspected.");
}

Add("COMPANION_JSON: " + jsonPath);
Add("REPORT: " + reportPath);
Add("END OF RECON");

File.WriteAllText(jsonPath, exportJson.ToString(), new UTF8Encoding(false));
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("PUZZLE_ASSET_RECON_COMPLETE=True");
Console.WriteLine("TARGET_ASSET=" + targetAssetName);
Console.WriteLine("PACKAGE_MATCHES=" + matches.Length);
Console.WriteLine("EXPORTS=" + exportIndex);
Console.WriteLine("REPORT=" + reportPath);
Console.WriteLine("JSON=" + jsonPath);

static string NormalizePath(string path) => Path.GetFullPath(path);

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
