using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports.SkeletalMesh;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Versions;
using CUE4Parse_Conversion;
using CUE4Parse_Conversion.Options;

const ulong keyVirtualAddress = 0x10A8249F8;
const int keyLength = 32;
const ulong targetPackageId = 0xB8370B8A4A333DA8;
const ulong expectedPublicExportHash = 0xB442F028C4D9B907;
const string targetUtocName = "pakchunk0-extern-iosclient.utoc";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");
var utocPath = Path.Combine(playCoverPakRoot, targetUtocName);
var outputRoot = Path.Combine(home, "SilverPalaceMapInventory", "chest_probe", "mesh_export");

static void RequireFile(string path, string label)
{
    if (!File.Exists(path))
        throw new FileNotFoundException(label + " not found", path);
}

static long ResolveMachOFileOffset(string path, ulong virtualAddress, int length)
{
    using var stream = File.OpenRead(path);
    using var reader = new BinaryReader(stream);
    if (stream.Length < 32)
        throw new InvalidDataException("Mach-O header is truncated.");

    var header = reader.ReadBytes(32);
    var magic = BinaryPrimitives.ReadUInt32LittleEndian(header.AsSpan(0, 4));
    if (magic != 0xFEEDFACF)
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
            var segmentFileBackedEnd = checked(vmAddress + fileSize);
            var segmentVirtualEnd = checked(vmAddress + vmSize);
            if (virtualAddress >= vmAddress &&
                requestedEnd <= segmentFileBackedEnd &&
                requestedEnd <= segmentVirtualEnd &&
                fileOffset + (virtualAddress - vmAddress) + (ulong)length <= (ulong)stream.Length)
            {
                return checked((long)(fileOffset + virtualAddress - vmAddress));
            }
        }

        commandStart += commandSize;
    }

    throw new InvalidDataException(
        "No file-backed Mach-O segment contains VA 0x" + virtualAddress.ToString("X") +
        " (length " + length + ").");
}

static byte[] ReadStaticKey(string path, ulong virtualAddress, int length)
{
    var offset = ResolveMachOFileOffset(path, virtualAddress, length);
    using var stream = File.OpenRead(path);
    stream.Position = offset;
    var bytes = new byte[length];
    stream.ReadExactly(bytes);
    return bytes;
}

static bool IsSameFullPath(string candidate, string expected)
{
    try
    {
        return Path.GetFullPath(candidate).Equals(expected, StringComparison.OrdinalIgnoreCase);
    }
    catch
    {
        return false;
    }
}

try
{
    RequireFile(binaryPath, "SilverPalaceClient executable");
    RequireFile(utocPath, "Target IoStore UTOC");

    var keyBytes = ReadStaticKey(binaryPath, keyVirtualAddress, keyLength);
    if (keyBytes.Length != keyLength || keyBytes.All(value => value == 0))
        throw new InvalidDataException("The selected static key material is empty or invalid.");

    var keyHex = Convert.ToHexString(keyBytes);
    var keyFingerprint = Convert.ToHexString(SHA256.HashData(keyBytes));
    CryptographicOperations.ZeroMemory(keyBytes);

    Console.WriteLine("SILVER PALACE TREASURE CHEST SKELETAL MESH EXPORT");
    Console.WriteLine("Target container: " + utocPath);
    Console.WriteLine("Key SHA-256 fingerprint: " + keyFingerprint);

    var provider = new DefaultFileProvider(
        playCoverPakRoot,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);

    provider.Initialize();
    provider.ReadScriptData = false;

    var initialMounts = provider.Mount();
    Console.WriteLine("Initial mount count: " + initialMounts);

    var expectedGuid = new FGuid(0);
    var keyMountCount = provider.SubmitKey(expectedGuid, new FAesKey(keyHex));
    Console.WriteLine("Mount count after zero-GUID SubmitKey: " + keyMountCount);

    var targetReaders = provider.MountedVfs
        .OfType<IoStoreReader>()
        .Where(reader => IsSameFullPath(reader.Path, utocPath))
        .ToArray();

    Console.WriteLine("Exact target readers mounted: " + targetReaders.Length);
    if (targetReaders.Length != 1)
        throw new InvalidOperationException("Expected exactly one mounted reader for the target UTOC.");

    var targetReader = targetReaders[0];
    if (!targetReader.TestAesKey(new FAesKey(keyHex)))
        throw new InvalidOperationException("The embedded key did not validate against the target reader directory index.");

    var packageFiles = targetReader.PackageIdIndex
        .Where(pair => pair.Key.id == targetPackageId)
        .Select(pair => pair.Value)
        .ToArray();

    Console.WriteLine("Target PackageIdIndex matches: " + packageFiles.Length);
    if (packageFiles.Length != 1)
        throw new InvalidOperationException("Expected exactly one PackageIdIndex entry for the target imported package.");

    var packageFile = packageFiles[0];
    Console.WriteLine("Target package file: " + packageFile.Path);
    Console.WriteLine("Package chunk compression: " + packageFile.CompressionMethod);

    var package = provider.LoadPackage(packageFile);
    Console.WriteLine("Target package load type: " + package.GetType().Name);
    if (package is not IoPackage ioPackage)
        throw new InvalidOperationException("The imported package did not load as an IoPackage.");

    var matchingExports = Enumerable.Range(0, ioPackage.ExportMap.Length)
        .Where(index => ioPackage.ExportMap[index].PublicExportHash == expectedPublicExportHash)
        .ToArray();

    Console.WriteLine("Imported package: " + ioPackage.Name);
    Console.WriteLine("Imported package exports: " + ioPackage.ExportMap.Length);
    Console.WriteLine("Expected public export hash matches: " + matchingExports.Length);
    if (matchingExports.Length != 1)
        throw new InvalidOperationException("Expected exactly one export matching the actor's imported public-export hash.");

    var exportIndex = matchingExports[0];
    var exportName = ioPackage.CreateFNameFromMappedName(ioPackage.ExportMap[exportIndex].ObjectName).Text;
    Console.WriteLine("Matched export: " + exportName + " | index=" + exportIndex);

    var exportObject = ioPackage.GetExport(exportIndex);
    Console.WriteLine("Matched export object type: " + (exportObject?.GetType().FullName ?? "<null>"));
    if (exportObject is not USkeletalMesh skeletalMesh)
        throw new InvalidOperationException("The matched export did not deserialize as USkeletalMesh.");

    Console.WriteLine("SkeletalMesh object: " + skeletalMesh.Name);
    Console.WriteLine("Export destination: " + outputRoot);

    var options = new ExportOptions(
        meshFormat: EMeshFormat.Gltf2,
        exportMaterials: false,
        socketFormat: ESocketFormat.None);

    var exportSession = new ExportSession();
    exportSession.Add(skeletalMesh);
    var results = await exportSession.RunAsync(outputRoot, options);

    var successfulResults = results.Where(result => result.Success).ToArray();
    foreach (var result in results)
    {
        Console.WriteLine("Mesh export success: " + result.Success);
        Console.WriteLine("Mesh export object: " + result.ObjectPath);
        if (result.DiskFilePaths is not null)
        {
            foreach (var filePath in result.DiskFilePaths)
                Console.WriteLine("EXPORTED_FILE: " + filePath);
        }
        if (result.Error is not null)
            Console.WriteLine("MESH_EXPORT_ERROR: " + result.Error);
    }

    Console.WriteLine("Successful mesh export results: " + successfulResults.Length);
    Console.WriteLine(successfulResults.Length > 0
        ? "Result: the actor's referenced SkeletalMesh was exported to GLB."
        : "Result: the package and SkeletalMesh object loaded, but GLB export did not complete.");

    return successfulResults.Length > 0 ? 0 : 8;
}
catch (Exception ex)
{
    Console.WriteLine("MESH EXPORT ERROR: " + ex.GetType().Name + ": " + ex);
    return 10;
}
