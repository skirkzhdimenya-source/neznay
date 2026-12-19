using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Versions;

const ulong keyVirtualAddress = 0x10A8249F8;
const int keyLength = 32;
const string targetUtocName = "pakchunk0-extern-iosclient.utoc";
const string excludedVersionToken = "1.0.0.33-001";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var binaryPath = Path.Combine(playCoverApp, "SilverPalaceClient");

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
            var segmentName = Encoding.ASCII.GetString(segment, 8, 16).TrimEnd('\0');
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

static byte[] ReadStaticKey(string binaryPath, ulong virtualAddress, int length)
{
    var offset = ResolveMachOFileOffset(binaryPath, virtualAddress, length);
    using var stream = File.OpenRead(binaryPath);
    stream.Position = offset;
    var bytes = new byte[length];
    stream.ReadExactly(bytes);
    return bytes;
}

static IEnumerable<string> FindTargetUtocs(IEnumerable<string> roots)
{
    foreach (var root in roots.Where(Directory.Exists))
    {
        foreach (var path in Directory.EnumerateFiles(root, targetUtocName, SearchOption.AllDirectories))
        {
            var segments = path.Split(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            if (segments.Any(segment => segment.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
                continue;
            yield return Path.GetFullPath(path);
        }
    }
}

try
{
    RequireFile(binaryPath, "SilverPalaceClient executable");

    var keyBytes = ReadStaticKey(binaryPath, keyVirtualAddress, keyLength);
    if (keyBytes.Length != keyLength || keyBytes.All(value => value == 0))
        throw new InvalidDataException("The selected static key material is empty or invalid.");

    var keyHex = Convert.ToHexString(keyBytes);
    var keyFingerprint = Convert.ToHexString(SHA256.HashData(keyBytes));
    CryptographicOperations.ZeroMemory(keyBytes);

    var targets = FindTargetUtocs(new[] { pakRoot, playCoverPakRoot })
        .Distinct(StringComparer.OrdinalIgnoreCase)
        .ToArray();

    Console.WriteLine("SILVER PALACE ZERO-GUID DEFAULT KEY VALIDATION");
    Console.WriteLine("Static key source VA: 0x" + keyVirtualAddress.ToString("X"));
    Console.WriteLine("Key length: 32 bytes");
    Console.WriteLine("Key SHA-256 fingerprint: " + keyFingerprint);
    Console.WriteLine("Target UTOC matches: " + targets.Length);
    if (targets.Length == 0)
        throw new FileNotFoundException("Target UTOC was not found in the installed non-.33 Paks roots.");
    if (targets.Length > 1)
    {
        Console.WriteLine("More than one target UTOC was found; refusing to choose implicitly.");
        foreach (var target in targets)
            Console.WriteLine("Candidate container: " + target);
        return 2;
    }

    var utocPath = targets[0];
    Console.WriteLine("Target container: " + Path.GetFileName(utocPath));
    Console.WriteLine("Container path: " + utocPath);

    var providerRoot = Path.GetDirectoryName(utocPath)!;
    var provider = new DefaultFileProvider(
        providerRoot,
        SearchOption.TopDirectoryOnly,
        new VersionContainer(EGame.GAME_SilverPalace),
        StringComparer.OrdinalIgnoreCase);

    provider.Initialize();
    provider.ReadScriptData = false;

    // Initialize() already scans/registers archives in providerRoot.
    // RegisterVfs(utocPath) here would register the same UTOC a second time.
    var initialMounts = provider.Mount();
    Console.WriteLine("Initial mount count: " + initialMounts);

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

    var mountedReaders = provider.MountedVfs
        .OfType<IoStoreReader>()
        .Where(reader => IsSameFullPath(reader.Path, utocPath))
        .ToArray();
    var unloadedReaders = provider.UnloadedVfs
        .OfType<IoStoreReader>()
        .Where(reader => IsSameFullPath(reader.Path, utocPath))
        .ToArray();
    var readers = mountedReaders.Concat(unloadedReaders).ToArray();

    Console.WriteLine("Exact-path matching IoStore readers: " + readers.Length);
    Console.WriteLine("Exact-path readers already mounted: " + mountedReaders.Length);
    Console.WriteLine("Exact-path readers still unloaded: " + unloadedReaders.Length);
    if (readers.Length == 0)
        throw new InvalidOperationException("No registered IoStore reader has the exact target UTOC path.");

    var expectedGuid = new CUE4Parse.UE4.Objects.Core.Misc.FGuid(0);
    for (var i = 0; i < readers.Length; i++)
    {
        var reader = readers[i];
        Console.WriteLine("Reader[" + i + "] path: " + reader.Path);
        Console.WriteLine("Reader[" + i + "] GUID: " + reader.EncryptionKeyGuid);
        Console.WriteLine("Reader[" + i + "] encrypted: " + reader.IsEncrypted);
        Console.WriteLine("Reader[" + i + "] directory index: " + reader.HasDirectoryIndex);
        Console.WriteLine("Reader[" + i + "] encryption method: " + reader.TocResource.EncryptionMethod);

        if (!reader.IsEncrypted || reader.EncryptionKeyGuid != expectedGuid || !reader.HasDirectoryIndex)
            throw new InvalidOperationException("An exact-path target reader does not have the expected encrypted zero-GUID directory index.");
    }

    var validReaders = new List<IoStoreReader>();
    for (var i = 0; i < readers.Length; i++)
    {
        var valid = readers[i].TestAesKey(new FAesKey(keyHex));
        Console.WriteLine("Reader[" + i + "] directory-index validation: " + (valid ? "PASS" : "FAIL"));
        if (valid)
            validReaders.Add(readers[i]);
    }

    Console.WriteLine("Directory-index validation matches: " + validReaders.Count);
    if (validReaders.Count == 0)
    {
        Console.WriteLine("Directory-index validation: FAIL");
        Console.WriteLine("Result: this embedded constant did not validate as the target container AES key.");
        return 1;
    }

    Console.WriteLine("Directory-index validation: PASS");

    var zeroGuidReaders = provider.UnloadedVfs
        .Where(reader => reader.EncryptionKeyGuid == expectedGuid)
        .ToArray();
    Console.WriteLine("Unloaded readers with zero GUID before key submission: " + zeroGuidReaders.Length);
    foreach (var reader in zeroGuidReaders)
        Console.WriteLine("  ZERO_GUID_UNLOADED: " + reader.Name + " | " + reader.Path);

    // SubmitKey is required for encrypted VFS readers. Mount() alone skips encrypted
    // readers when CustomEncryption is null, even after assigning reader.AesKey.
    var mountedByKeySubmission = provider.SubmitKey(expectedGuid, new FAesKey(keyHex));
    var targetMountedReaders = provider.MountedVfs.OfType<IoStoreReader>()
        .Where(reader => IsSameFullPath(reader.Path, utocPath))
        .ToArray();
    var targetMounted = targetMountedReaders.Length != 0;
    var remainingZeroGuidReaders = provider.UnloadedVfs
        .Count(reader => reader.EncryptionKeyGuid == expectedGuid);

    Console.WriteLine("Mount count after SubmitKey: " + mountedByKeySubmission);
    Console.WriteLine("Target reader mounted: " + targetMounted);
    Console.WriteLine("Remaining unloaded readers with zero GUID: " + remainingZeroGuidReaders);

    if (!targetMounted)
    {
        Console.WriteLine("Result: key passed the exact target directory-index test, but SubmitKey did not mount the target reader.");
        return 3;
    }

    const ulong targetPackageId = 0xB8370B8A4A333DA8;
    const ulong expectedPublicExportHash = 0xB442F028C4D9B907;

    var indexedPackageFiles = targetMountedReaders
        .SelectMany(reader => reader.PackageIdIndex
            .Where(pair => pair.Key.id == targetPackageId)
            .Select(pair => pair.Value))
        .ToArray();

    Console.WriteLine("Target PackageIdIndex matches: " + indexedPackageFiles.Length);

    CUE4Parse.FileProvider.Objects.GameFile? targetPackageFile =
        indexedPackageFiles.FirstOrDefault();

    if (targetPackageFile is null)
    {
        var nonIndexedMatches = new List<(IoStoreReader Reader, uint TocIndex)>();

        foreach (var reader in targetMountedReaders)
        {
            var packageChunkType = reader.Game >= EGame.GAME_UE5_0
                ? (byte) EIoChunkType5.ExportBundleData
                : (byte) EIoChunkType.ExportBundleData;

            for (var index = 0; index < reader.TocResource.ChunkIds.Length; index++)
            {
                var chunkId = reader.TocResource.ChunkIds[index];
                if (chunkId.ChunkId == targetPackageId &&
                    chunkId.ChunkType == packageChunkType &&
                    chunkId._chunkIndex == 0)
                {
                    nonIndexedMatches.Add((reader, (uint) index));
                }
            }
        }

        Console.WriteLine("Target non-indexed TOC chunk matches: " + nonIndexedMatches.Count);

        foreach (var match in nonIndexedMatches)
        {
            var chunk = match.Reader.TocResource.ChunkIds[match.TocIndex];
            Console.WriteLine(
                "  NON_INDEXED_PACKAGE_CHUNK: tocIndex=" + match.TocIndex +
                " | id=0x" + chunk.ChunkId.ToString("X16") +
                " | type=" + chunk.ChunkType +
                " | path=NonIndexed/0x" + chunk.ChunkId.ToString("X8") + ".uasset");
        }

        if (nonIndexedMatches.Count == 0)
        {
            Console.WriteLine("Result: target reader mounted, but its package ID was not found in PackageIdIndex or the TOC chunk IDs.");
            return 4;
        }

        if (nonIndexedMatches.Count > 1)
        {
            Console.WriteLine("Result: more than one base-realm TOC chunk matched the target package ID; refusing to choose implicitly.");
            return 7;
        }

        var selectedChunkMatch = nonIndexedMatches[0];
        targetPackageFile = new CUE4Parse.UE4.IO.Objects.FIoStoreEntry(selectedChunkMatch.Reader, selectedChunkMatch.TocIndex);
    }

    Console.WriteLine("Target package file: " + targetPackageFile.Path + " | " + targetPackageFile.Extension + " | " + targetPackageFile.Size);

    var loadedPackage = provider.LoadPackage(targetPackageFile);
    Console.WriteLine("Target package load type: " + loadedPackage.GetType().Name);
    if (loadedPackage is not IoPackage importedPackage)
    {
        Console.WriteLine("Result: target file loaded, but did not produce an IoPackage.");
        return 5;
    }

    var matchingExports = Enumerable.Range(0, importedPackage.ExportMap.Length)
        .Where(index => importedPackage.ExportMap[index].PublicExportHash == expectedPublicExportHash)
        .ToArray();
    Console.WriteLine("Imported package: " + importedPackage.Name);
    Console.WriteLine("Imported package exports: " + importedPackage.ExportMap.Length);
    Console.WriteLine("Expected public export hash matches: " + matchingExports.Length);
    foreach (var index in matchingExports)
    {
        var exportName = importedPackage.CreateFNameFromMappedName(importedPackage.ExportMap[index].ObjectName).Text;
        Console.WriteLine("  MATCHED_EXPORT: index=" + index + " | name=" + exportName + " | hash=0x" + expectedPublicExportHash.ToString("X16"));
    }

    Console.WriteLine("Result: embedded 32-byte material passed the exact target IoStore directory-index test and the target reader mounted.");
    return matchingExports.Length != 0 ? 0 : 6;
}
catch (Exception ex)
{
    Console.WriteLine("VALIDATION ERROR: " + ex.GetType().Name + ": " + ex.Message);
    return 10;
}
