using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets.Exports.Texture;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse_Conversion;
using CUE4Parse_Conversion.Options;

const string contentVersion = "Normal-1.0.0.31-001";
const string mapFileName = "SP_OW_Main.umap";
const string tilePrefix = "SP_OW_Main_HLOD1_256m_599m_L0_";
const string tileSuffix = "_Mobile_Texture_BaseColor";
const string keyPattern = @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$";
var coordinatePattern = new Regex(@"_X(?<x>-?\d+)_Y(?<y>-?\d+)_", RegexOptions.Compiled);

static void RequireFile(string path, string label)
{
    if (!File.Exists(path))
        throw new FileNotFoundException(label + " not found", path);
}

static string Csv(string value) => "\"" + value.Replace("\"", "\"\"") + "\"";

try
{
    var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
    var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
    var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
    var activePakDir = Path.Combine(pakRoot, contentVersion);
    var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
    var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
    var globalUtoc = Path.Combine(playCoverPakRoot, "global.utoc");
    var aesFile = "/tmp/SilverPalace_AES_Key_All342.txt";
    var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "map_image_probe", "hlod_textures");

    Console.WriteLine("SILVER PALACE MAIN MAP TEXTURE EXPORT");
    Console.WriteLine("Content root: " + activePakDir);
    Console.WriteLine("Global container: " + globalUtoc);

    if (!Directory.Exists(activePakDir))
    {
        var safeDirectories = Directory.Exists(pakRoot)
            ? Directory.GetDirectories(pakRoot, "Normal-*", SearchOption.TopDirectoryOnly)
                .Select(path => Path.GetFileName(path))
                .Where(name => name is not null && !name.Contains("1.0.0.33-001", StringComparison.OrdinalIgnoreCase))
                .OrderBy(name => name, StringComparer.OrdinalIgnoreCase)
                .ToArray()
            : Array.Empty<string>();
        Console.WriteLine("Available non-.33 content directories: " + string.Join(", ", safeDirectories));
        throw new DirectoryNotFoundException("The previously researched 1.0.0.31 content directory was not found. No other version directory was scanned.");
    }

    RequireFile(globalUtoc, "Global IoStore UTOC");
    RequireFile(aesFile, "Existing 342-entry AES mapping file");

    var keyMatches = Regex.Matches(File.ReadAllText(aesFile), keyPattern);
    var keys = keyMatches.Cast<Match>()
        .Select(match => new
        {
            Guid = match.Groups[1].Value.ToUpperInvariant(),
            Key = match.Groups[2].Value
        })
        .ToArray();

    var uniqueKeyCount = keys.Select(entry => entry.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count();
    if (keys.Length != 342 || uniqueKeyCount != 342)
        throw new InvalidDataException("AES mapping validation failed. Expected 342 unique entries, found " + keys.Length + " entries and " + uniqueKeyCount + " unique GUIDs.");

    var utocCount = Directory.GetFiles(activePakDir, "*.utoc", SearchOption.TopDirectoryOnly).Length;
    if (utocCount == 0)
        throw new InvalidDataException("No UTOC files were found in the pinned 1.0.0.31 directory.");

    var provider = new DefaultFileProvider(
        activePakDir,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);

    provider.Initialize();
    provider.ReadScriptData = true;
    provider.RegisterVfs(globalUtoc);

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
            keyErrors.Add(entry.Guid + " | " + ex.GetType().Name);
        }
    }

    provider.Mount();

    Console.WriteLine("Content UTOCs: " + utocCount);
    Console.WriteLine("AES mappings loaded: " + keys.Length);
    Console.WriteLine("Initial mounts: " + initialMounts);
    Console.WriteLine("Mounts unlocked by AES mappings: " + mountedByKeys);
    Console.WriteLine("Key submission errors: " + keyErrors.Count);
    Console.WriteLine("Mounted VFS: " + provider.MountedVfs.Count);
    Console.WriteLine("Unloaded VFS: " + provider.UnloadedVfs.Count);
    Console.WriteLine("Indexed files: " + provider.Files.Count);

    var mapFiles = provider.Files.Values
        .Where(file => Path.GetFileName(file.Path).Equals(mapFileName, StringComparison.OrdinalIgnoreCase))
        .GroupBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .Select(group => group.First())
        .ToArray();

    if (mapFiles.Length != 1)
    {
        Console.WriteLine("Main map file matches: " + mapFiles.Length);
        foreach (var file in mapFiles)
            Console.WriteLine("MAP_FILE_CANDIDATE: " + file.Path);

        var relatedPaths = provider.Files.Keys
            .Where(path => path.Contains("SP_OW_Main", StringComparison.OrdinalIgnoreCase))
            .Take(30)
            .ToArray();

        foreach (var path in relatedPaths)
            Console.WriteLine("RELATED_FILE: " + path);

        throw new InvalidOperationException("Expected exactly one indexed SP_OW_Main.umap file.");
    }

    Console.WriteLine("Main map file: " + mapFiles[0].Path);
    var package = provider.LoadPackage(mapFiles[0]);
    Console.WriteLine("Main map package type: " + package.GetType().Name);

    if (package is not IoPackage ioPackage)
        throw new InvalidOperationException("The main map did not load as an IoPackage.");

    Console.WriteLine("Main map exports: " + ioPackage.ExportMap.Length);

    var textureCandidates = new List<(int Index, string Name, int X, int Y, UTexture2D Texture)>();
    var nonTextureCandidates = new List<(int Index, string Name, string Type)>();

    for (var index = 0; index < ioPackage.ExportMap.Length; index++)
    {
        var name = ioPackage.CreateFNameFromMappedName(ioPackage.ExportMap[index].ObjectName).Text;
        if (!name.StartsWith(tilePrefix, StringComparison.OrdinalIgnoreCase) ||
            !name.EndsWith(tileSuffix, StringComparison.OrdinalIgnoreCase))
            continue;

        var coordinateMatch = coordinatePattern.Match(name);
        if (!coordinateMatch.Success)
            continue;

        var x = int.Parse(coordinateMatch.Groups["x"].Value, CultureInfo.InvariantCulture);
        var y = int.Parse(coordinateMatch.Groups["y"].Value, CultureInfo.InvariantCulture);
        var exportObject = package.GetExport(index);

        if (exportObject is UTexture2D texture)
            textureCandidates.Add((index, name, x, y, texture));
        else
            nonTextureCandidates.Add((index, name, exportObject?.GetType().FullName ?? "<null>"));
    }

    var uniqueCoordinates = textureCandidates
        .Select(item => (item.X, item.Y))
        .Distinct()
        .Count();

    Console.WriteLine("HLOD BaseColor export candidates: " + textureCandidates.Count);
    Console.WriteLine("Unique X/Y coordinate pairs: " + uniqueCoordinates);
    Console.WriteLine("Matching exports with unexpected object type: " + nonTextureCandidates.Count);

    foreach (var item in textureCandidates)
        Console.WriteLine("TEXTURE: " + item.Name + " | X=" + item.X + " Y=" + item.Y + " | export=" + item.Index);

    if (textureCandidates.Count == 0)
        throw new InvalidOperationException("No HLOD BaseColor Texture2D exports matched the known names.");

    Directory.CreateDirectory(outputRoot);

    var manifest = new StringBuilder();
    manifest.AppendLine("ExportIndex,TextureName,GridX,GridY,PackagePath");
    foreach (var item in textureCandidates)
    {
        manifest.AppendLine(string.Join(",",
            item.Index.ToString(CultureInfo.InvariantCulture),
            Csv(item.Name),
            item.X.ToString(CultureInfo.InvariantCulture),
            item.Y.ToString(CultureInfo.InvariantCulture),
            Csv(mapFiles[0].Path)));
    }

    var manifestPath = Path.Combine(outputRoot, "HLOD_Texture_Manifest.csv");
    File.WriteAllText(manifestPath, manifest.ToString(), new UTF8Encoding(false));

    var exportSession = new ExportSession();
    foreach (var item in textureCandidates)
        exportSession.Add(item.Texture);

    var results = await exportSession.RunAsync(
        outputRoot,
        new ExportOptions(exportMaterials: false));

    var successful = results.Count(result => result.Success);
    Console.WriteLine("Texture export results: " + results.Count);
    Console.WriteLine("Successful PNG exports: " + successful);
    Console.WriteLine("Failed texture exports: " + (results.Count - successful));
    Console.WriteLine("Manifest: " + manifestPath);
    Console.WriteLine("Export directory: " + outputRoot);

    foreach (var result in results)
    {
        Console.WriteLine("EXPORT_RESULT: " + result.Success + " | " + result.ObjectPath);
        if (result.DiskFilePaths is not null)
        {
            foreach (var path in result.DiskFilePaths)
                Console.WriteLine("EXPORTED_FILE: " + path);
        }
        if (result.Error is not null)
            Console.WriteLine("EXPORT_ERROR: " + result.Error);
    }

    Console.WriteLine("Result: HLOD BaseColor texture extraction finished. These textures are candidates, not a confirmed full-map background.");
}
catch (Exception ex)
{
    Console.WriteLine("MAP TEXTURE EXPORT ERROR:");
    Console.WriteLine(ex);
    Environment.ExitCode = 1;
}
