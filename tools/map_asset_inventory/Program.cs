using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var playCoverPakRoot = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app", "cookeddata", "silverpalace", "content", "paks");
var globalUtoc = Path.Combine(playCoverPakRoot, "global.utoc");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var outputDir = args.Length > 1 ? Path.GetFullPath(args[1]) : "/tmp/SilverPalace_MapAssetInventory";

foreach (var path in new[] { documents, pakRoot, playCoverPakRoot, globalUtoc, aesFile })
{
    if (!File.Exists(path) && !Directory.Exists(path))
        throw new Exception("Required path not found: " + path);
}

var activePakDir = Path.Combine(pakRoot, "Normal-1.0.0.33-001");
if (!Directory.Exists(activePakDir))
    throw new Exception("Current content directory not found: " + activePakDir);

var keyMatches = Regex.Matches(
    File.ReadAllText(aesFile),
    @"(?m)^([0-9A-Fa-f]{32})\\s*=\\s*([0-9A-Fa-f]{64})\\s*$"
);
var keys = keyMatches.Cast<Match>()
    .Select(m => new
    {
        Guid = m.Groups[1].Value.ToUpperInvariant(),
        Key = m.Groups[2].Value
    })
    .ToArray();

if (keys.Length != 342 || keys.Select(x => x.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 342)
    throw new Exception($"AES validation failed: entries={keys.Length}, unique GUIDs={keys.Select(x => x.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count()}");

Directory.CreateDirectory(outputDir);

var utocSet = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
foreach (var root in new[] { documents, playCoverPakRoot })
{
    foreach (var path in Directory.GetFiles(root, "*.utoc", SearchOption.AllDirectories))
        utocSet.Add(Path.GetFullPath(path));
}

var activeUtocs = Directory.GetFiles(activePakDir, "*.utoc", SearchOption.TopDirectoryOnly)
    .Select(Path.GetFullPath)
    .ToHashSet(StringComparer.OrdinalIgnoreCase);

var provider = new DefaultFileProvider(
    activePakDir,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase
);

provider.Initialize();
provider.ReadScriptData = true;
provider.RegisterVfs(globalUtoc);

var extraRegistered = 0;
var registerErrors = new List<string>();
foreach (var path in utocSet.OrderBy(x => x, StringComparer.OrdinalIgnoreCase))
{
    if (activeUtocs.Contains(path) ||
        path.Equals(Path.GetFullPath(globalUtoc), StringComparison.OrdinalIgnoreCase))
        continue;

    try
    {
        provider.RegisterVfs(path);
        extraRegistered++;
    }
    catch (Exception ex)
    {
        registerErrors.Add(Path.GetFileName(path) + " | " + ex.GetType().Name + ": " + ex.Message);
    }
}

var initialMounts = provider.Mount();
var mountedByKeys = 0;
var keyErrors = new List<string>();
foreach (var entry in keys)
{
    try
    {
        mountedByKeys += provider.SubmitKey(new FGuid(entry.Guid), new FAesKey(entry.Key));
    }
    catch (Exception ex)
    {
        keyErrors.Add(entry.Guid + " | " + ex.GetType().Name + ": " + ex.Message);
    }
}
provider.Mount();

var allRecords = new List<(string Category, string Container, string ContainerPath, string MountPoint, long ReadOrder, string AssetPath, string Extension, long Size, bool Encrypted, string Compression)>();
var containerLines = new List<string>();
var extensionCounts = new Dictionary<string, long>(StringComparer.OrdinalIgnoreCase);

var mapTokens = new[]
{
    "minimap", "mini_map", "mini-map", "worldmap", "world_map", "world-map",
    "mapatlas", "map_atlas", "map-atlas", "mapbackground", "map_background",
    "map-bg", "mapbg", "maptile", "map_tile", "map-tile", "mapmarker",
    "map_marker", "mapicon", "map_icon", "mapmenu", "map_menu", "mapwidget",
    "map_widget", "mapui", "map_ui", "maptexture", "map_texture", "atlasmap"
};
var poiTokens = new[]
{
    "puzzle", "poitask", "poi_task", "poiflag", "poi_flag", "taskregion",
    "task_region", "clue", "treasure", "riddle", "lockpick", "collectible",
    "chest", "vault", "safezone", "safe_zone", "interactingobject"
};
var mapTokenRegex = new Regex(@"(?i)(?:^|[/_.-])map(?:$|[_./-])");
var poiTokenRegex = new Regex(@"(?i)(?:^|[/_.-])poi(?:$|[_./-])");

bool IsMapVisual(string path)
{
    var lower = path.ToLowerInvariant();
    return mapTokens.Any(lower.Contains) || mapTokenRegex.IsMatch(path);
}

bool IsPuzzlePoi(string path)
{
    var lower = path.ToLowerInvariant();
    return poiTokens.Any(lower.Contains) || poiTokenRegex.IsMatch(path);
}

string Csv(string value) => "\"" + value.Replace("\"", "\"\"") + "\"";

foreach (var reader in provider.MountedVfs.OrderBy(x => x.Name, StringComparer.OrdinalIgnoreCase))
{
    var readerGuid = reader.EncryptionKeyGuid.ToString();
    containerLines.Add(string.Join(",",
        Csv(reader.Name),
        Csv(reader.Path),
        Csv(reader.MountPoint),
        reader.ReadOrder.ToString(CultureInfo.InvariantCulture),
        Csv(readerGuid),
        reader.Files.Count.ToString(CultureInfo.InvariantCulture),
        reader.IsEncrypted ? "true" : "false",
        reader.EncryptedFileCount.ToString(CultureInfo.InvariantCulture)
    ));

    foreach (var file in reader.Files.Values)
    {
        var path = file.Path.Replace('\\', '/');
        var extension = file.Extension;
        if (!extensionCounts.TryAdd(extension, 1))
            extensionCounts[extension]++;

        var category = new List<string>();
        if (IsMapVisual(path)) category.Add("MapVisual");
        if (IsPuzzlePoi(path)) category.Add("PuzzlePOI");
        if (path.Contains("/Maps/", StringComparison.OrdinalIgnoreCase) &&
            extension.Equals("umap", StringComparison.OrdinalIgnoreCase) &&
            !path.Contains("/_Generated_/", StringComparison.OrdinalIgnoreCase))
            category.Add("WorldLevelPackage");

        if (category.Count == 0)
            continue;

        foreach (var value in category)
        {
            allRecords.Add((
                value,
                reader.Name,
                reader.Path,
                reader.MountPoint,
                reader.ReadOrder,
                path,
                extension,
                file.Size,
                file.IsEncrypted,
                file.CompressionMethod.ToString()
            ));
        }
    }
}

string Header = "Category,Container,ContainerPath,MountPoint,ReadOrder,AssetPath,Extension,SizeBytes,FileEncrypted,CompressionMethod";
string Row((string Category, string Container, string ContainerPath, string MountPoint, long ReadOrder, string AssetPath, string Extension, long Size, bool Encrypted, string Compression) x)
{
    return string.Join(",",
        Csv(x.Category), Csv(x.Container), Csv(x.ContainerPath), Csv(x.MountPoint),
        x.ReadOrder.ToString(CultureInfo.InvariantCulture), Csv(x.AssetPath),
        Csv(x.Extension), x.Size.ToString(CultureInfo.InvariantCulture),
        x.Encrypted ? "true" : "false", Csv(x.Compression)
    );
}

void WriteCategory(string name, string category)
{
    var path = Path.Combine(outputDir, name);
    var rows = allRecords
        .Where(x => x.Category == category)
        .OrderBy(x => x.AssetPath, StringComparer.OrdinalIgnoreCase)
        .ThenBy(x => x.ReadOrder)
        .Select(Row);
    File.WriteAllLines(path, new[] { Header }.Concat(rows), new UTF8Encoding(false));
}

WriteCategory("MapVisualCandidates.csv", "MapVisual");
WriteCategory("PuzzlePOICandidates.csv", "PuzzlePOI");
WriteCategory("WorldLevelPackages.csv", "WorldLevelPackage");

File.WriteAllLines(
    Path.Combine(outputDir, "MountedContainers.csv"),
    new[]
    {
        "Container,ContainerPath,MountPoint,ReadOrder,EncryptionKeyGuid,FileCount,IndexEncrypted,EncryptedFileCount"
    }.Concat(containerLines),
    new UTF8Encoding(false)
);

var mapCandidates = allRecords
    .Where(x => x.Category == "MapVisual")
    .OrderBy(x => x.AssetPath, StringComparer.OrdinalIgnoreCase)
    .ToArray();
var poiCandidates = allRecords
    .Where(x => x.Category == "PuzzlePOI")
    .OrderBy(x => x.AssetPath, StringComparer.OrdinalIgnoreCase)
    .ToArray();
var worldPackages = allRecords
    .Where(x => x.Category == "WorldLevelPackage")
    .OrderBy(x => x.AssetPath, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var summary = new StringBuilder();
summary.AppendLine("SILVER PALACE MAP ASSET INVENTORY");
summary.AppendLine("================================");
summary.AppendLine($"Active content root: {activePakDir}");
summary.AppendLine($"AES file: {aesFile}");
summary.AppendLine($"AES mappings loaded: {keys.Length} (values not printed)");
summary.AppendLine($"Discovered UTOCs: {utocSet.Count}");
summary.AppendLine($"Extra UTOCs registered: {extraRegistered}");
summary.AppendLine($"Registration errors: {registerErrors.Count}");
summary.AppendLine($"Initial VFS mounts: {initialMounts}");
summary.AppendLine($"VFS mounted by AES keys: {mountedByKeys}");
summary.AppendLine($"Mounted VFS: {provider.MountedVfs.Count}");
summary.AppendLine($"Unloaded VFS: {provider.UnloadedVfs.Count}");
summary.AppendLine($"Virtual files: {provider.Files.Count}");
summary.AppendLine();
summary.AppendLine("CANDIDATE COUNTS (per container; duplicate asset paths across patches are retained)");
summary.AppendLine($"Map visual/name candidates: {mapCandidates.Length}");
summary.AppendLine($"Puzzle / POI / task-region candidates: {poiCandidates.Length}");
summary.AppendLine($"Non-generated world map packages: {worldPackages.Length}");
summary.AppendLine();
summary.AppendLine("EXTENSION COUNTS");
foreach (var item in extensionCounts.OrderByDescending(x => x.Value).Take(30))
    summary.AppendLine($"{item.Key}: {item.Value}");
summary.AppendLine();
summary.AppendLine("UNLOADED CONTAINERS / REQUIRED KEYS (GUID only; no key bytes)");
foreach (var reader in provider.UnloadedVfs.OrderBy(x => x.Name, StringComparer.OrdinalIgnoreCase))
    summary.AppendLine($"{reader.Name} | GUID={reader.EncryptionKeyGuid} | {reader.Path}");
summary.AppendLine();
summary.AppendLine("MAP VISUAL CANDIDATES (first 120)");
foreach (var item in mapCandidates.Take(120))
    summary.AppendLine($"{item.Container} | {item.AssetPath} | {item.Extension} | {item.Size}");
summary.AppendLine();
summary.AppendLine("PUZZLE / POI CANDIDATES (first 160)");
foreach (var item in poiCandidates.Take(160))
    summary.AppendLine($"{item.Container} | {item.AssetPath} | {item.Extension} | {item.Size}");
summary.AppendLine();
summary.AppendLine("REGISTER ERRORS (first 40)");
foreach (var error in registerErrors.Take(40))
    summary.AppendLine(error);
summary.AppendLine();
summary.AppendLine("KEY SUBMISSION ERRORS (GUID only; first 40)");
foreach (var error in keyErrors.Take(40))
    summary.AppendLine(error);

var summaryPath = Path.Combine(outputDir, "Summary.txt");
File.WriteAllText(summaryPath, summary.ToString(), new UTF8Encoding(false));

Console.WriteLine(summary);
Console.WriteLine();
Console.WriteLine("OUTPUT DIRECTORY: " + outputDir);
Console.WriteLine("MAP CSV: " + Path.Combine(outputDir, "MapVisualCandidates.csv"));
Console.WriteLine("PUZZLE/POI CSV: " + Path.Combine(outputDir, "PuzzlePOICandidates.csv"));
Console.WriteLine("WORLD LEVEL CSV: " + Path.Combine(outputDir, "WorldLevelPackages.csv"));
Console.WriteLine("CONTAINER CSV: " + Path.Combine(outputDir, "MountedContainers.csv"));
Console.WriteLine("SUMMARY: " + summaryPath);
