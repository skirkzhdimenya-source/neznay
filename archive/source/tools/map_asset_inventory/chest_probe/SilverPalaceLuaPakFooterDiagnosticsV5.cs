using System.Buffers.Binary;
using System.Reflection;
using System.Text;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Pak;
using CUE4Parse.UE4.Versions;

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var app = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var appPaks = Path.Combine(app, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var downloadPaks = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var reportsRoot = Path.Combine(home, "neznay", "archive", "reports");

RequireDirectory(appPaks, "PlayCover Paks");
RequireDirectory(downloadPaks, "PersistentDownloadDir Paks");

var sources = new List<(string Name, string Path)>();
var appPak = Path.GetFullPath(Path.Combine(appPaks, "pakchunk0_scriptrelease-iosclient.pak"));
RequireFile(appPak, "App ScriptRelease PAK");
sources.Add(("AppBundle_ScriptRelease", appPak));

foreach (var path in Directory.EnumerateFiles(downloadPaks, "*scriptrelease*.pak", SearchOption.AllDirectories)
             .OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
    sources.Add(("Download_" + Path.GetRelativePath(downloadPaks, path), Path.GetFullPath(path)));

var provider = new DefaultFileProvider(
    downloadPaks,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);
provider.Initialize();
provider.ReadScriptData = true;

var report = new StringBuilder();
void Add(string value = "") => report.AppendLine(value);

Add("SILVER PALACE LUA PAK FOOTER DIAGNOSTICS V5");
Add("===========================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Game enum: " + EGame.GAME_SilverPalace);
Add("Game numeric value: " + (int)EGame.GAME_SilverPalace);
Add("CUE4Parse assembly: " + typeof(PakFileReader).Assembly.FullName);
Add("Requested sources: " + sources.Count);
Add("");

var registered = 0;
foreach (var source in sources)
{
    Add("SOURCE: " + source.Name);
    Add("Path: " + source.Path);
    var file = new FileInfo(source.Path);
    Add("FileBytes: " + file.Length);
    Add("FileSHA256: " + Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(source.Path))));
    Add("Head64: " + ReadRangeHex(source.Path, 0, 64));
    Add("Tail320: " + ReadTailHex(source.Path, 320));
    var magicHits = FindMagicOffsets(source.Path, 0x5A6F12E1, 1024);
    Add("StandardPakMagicOffsetsInTail1024: " + (magicHits.Count == 0 ? "NONE" : string.Join(",", magicHits.Select(x => "0x" + x.ToString("X")))));

    try
    {
        provider.RegisterVfs(source.Path);
        registered++;
    }
    catch (Exception exception)
    {
        Add("RegisterVfsException: " + exception.GetType().Name + ": " + exception.Message);
    }

    var reader = provider.MountedVfs.Concat(provider.UnloadedVfs)
        .OfType<PakFileReader>()
        .FirstOrDefault(candidate => Path.GetFullPath(candidate.Path).Equals(source.Path, StringComparison.OrdinalIgnoreCase));

    if (reader is null)
    {
        Add("Reader: NOT_REGISTERED");
        Add("");
        continue;
    }

    var info = reader.Info;
    Add("Reader: PakFileReader");
    Add("ReaderLength: " + reader.Length);
    Add("ReaderGame: " + reader.Game + " (" + (int)reader.Game + ")");
    Add("Info.Magic: 0x" + info.Magic.ToString("X8"));
    Add("Info.Version: " + info.Version + " (" + (int)info.Version + ")");
    Add("Info.IsSubVersion: " + info.IsSubVersion);
    Add("Info.IndexOffset: " + info.IndexOffset);
    Add("Info.IndexSize: " + info.IndexSize);
    Add("Info.IndexHash: " + info.IndexHash);
    Add("Info.EncryptedIndex: " + info.EncryptedIndex);
    Add("Info.IndexIsFrozen: " + info.IndexIsFrozen);
    Add("Info.EncryptionKeyGuid: " + info.EncryptionKeyGuid);
    Add("Info.PakchunkIndex: " + info.PakchunkIndex);
    Add("Info.EncryptionMethod: " + info.EncryptionMethod);
    Add("Info.IndexIvPresent: " + (info.IndexIv is not null));
    Add("Info.PathHashIndexIvPresent: " + (info.PathHasIndexIv is not null));
    Add("Info.FullDirectoryIndexIvPresent: " + (info.FullDirectoryIndexIv is not null));
    Add("Info.CompressionMethods: " + string.Join(",", info.CompressionMethods));
    Add("Reader.IsEncrypted: " + reader.IsEncrypted);
    Add("Reader.EncryptionKeyGuid: " + reader.EncryptionKeyGuid);
    Add("Reader.HasDirectoryIndex: " + reader.HasDirectoryIndex);
    Add("Reader.Files: " + reader.Files.Count);
    var offsetValid = info.IndexOffset >= 0 && info.IndexOffset <= file.Length;
    var sizeValid = info.IndexSize >= 0 && info.IndexSize <= file.Length;
    var rangeValid = offsetValid && sizeValid && info.IndexOffset <= file.Length - info.IndexSize;
    Add("IndexOffsetNonNegativeAndInFile: " + offsetValid);
    Add("IndexSizeNonNegativeAndInFile: " + sizeValid);
    Add("IndexRangeInsideFile: " + rangeValid);

    if (rangeValid && info.IndexSize > 0)
    {
        try
        {
            var checkBytes = reader.MountPointCheckBytes();
            Add("MountPointCheckBytes: OK length=" + checkBytes.Length + " data=" + Convert.ToHexString(checkBytes.AsSpan(0, Math.Min(checkBytes.Length, 64))));
        }
        catch (Exception exception)
        {
            Add("MountPointCheckBytes: ERROR " + exception.GetType().Name + ": " + exception.Message);
        }
    }
    else
    {
        Add("MountPointCheckBytes: SKIPPED_INVALID_INDEX_RANGE");
    }

    Add("");
}

Add("SUMMARY");
Add("-------");
Add("Requested source count: " + sources.Count);
Add("Registered reader count: " + registered);
Add("Mounted readers after registration: " + provider.MountedVfs.Count);
Add("Unloaded readers after registration: " + provider.UnloadedVfs.Count);
Add("END OF REPORT");

Directory.CreateDirectory(reportsRoot);
var reportPath = Path.Combine(reportsRoot, "SilverPalace_LuaPakFooterDiagnosticsV5_" +
    DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("Lua PAK footer diagnostics V5 complete.");
Console.WriteLine("Sources: " + sources.Count);
Console.WriteLine("Registered readers: " + registered);
Console.WriteLine("Mounted: " + provider.MountedVfs.Count + ", unloaded: " + provider.UnloadedVfs.Count);
Console.WriteLine("Report: " + reportPath);

static string ReadRangeHex(string path, long offset, int length)
{
    using var stream = File.OpenRead(path);
    stream.Position = offset;
    var bytes = new byte[(int)Math.Min(length, stream.Length - offset)];
    stream.ReadExactly(bytes);
    return Convert.ToHexString(bytes);
}

static string ReadTailHex(string path, int length)
{
    using var stream = File.OpenRead(path);
    var count = (int)Math.Min(length, stream.Length);
    stream.Position = stream.Length - count;
    var bytes = new byte[count];
    stream.ReadExactly(bytes);
    return Convert.ToHexString(bytes);
}

static List<long> FindMagicOffsets(string path, uint magic, int tailLength)
{
    using var stream = File.OpenRead(path);
    var count = (int)Math.Min(tailLength, stream.Length);
    var start = stream.Length - count;
    stream.Position = start;
    var data = new byte[count];
    stream.ReadExactly(data);
    var hits = new List<long>();
    for (var i = 0; i <= data.Length - sizeof(uint); i++)
    {
        if (BinaryPrimitives.ReadUInt32LittleEndian(data.AsSpan(i, sizeof(uint))) == magic)
            hits.Add(start + i);
    }
    return hits;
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
