using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports;
using CUE4Parse.UE4.Assets.Objects;
using CUE4Parse.UE4.Assets.Objects.Properties;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.IO.Objects;
using CUE4Parse.UE4.Objects.UObject;
using CUE4Parse.UE4.Versions;
using Newtonsoft.Json;

const string cellId = "C5LWPP9V9I7E9ZNNV0CQWBD0D";
const string actorToken = "1707409925";
const string excludedVersionToken = "1.0.0.33-001";

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var playCoverPakRoot = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app", "cookeddata", "silverpalace", "content", "paks");
var globalUtoc = Path.Combine(playCoverPakRoot, "global.utoc");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : "/tmp/SilverPalace_AES_Key_All342.txt";
var output = args.Length > 1 ? Path.GetFullPath(args[1]) : "/tmp/SilverPalace_TreasureChest_Probe.txt";

foreach (var path in new[] { documents, pakRoot, playCoverPakRoot, globalUtoc, aesFile })
{
    if (!File.Exists(path) && !Directory.Exists(path))
        throw new Exception("Required path not found: " + path);
}

var keyMatches = Regex.Matches(
    File.ReadAllText(aesFile),
    @"(?m)^([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$");
var keys = keyMatches.Cast<Match>()
    .Select(m => (Guid: m.Groups[1].Value.ToUpperInvariant(), Key: m.Groups[2].Value))
    .ToArray();

if (keys.Length != 342 || keys.Select(x => x.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count() != 342)
    throw new Exception($"AES validation failed: entries={keys.Length}, unique GUIDs={keys.Select(x => x.Guid).Distinct(StringComparer.OrdinalIgnoreCase).Count()}");

var utocs = Directory.GetFiles(pakRoot, "*.utoc", SearchOption.AllDirectories)
    .Concat(Directory.GetFiles(playCoverPakRoot, "*.utoc", SearchOption.AllDirectories))
    .Select(Path.GetFullPath)
    .Distinct(StringComparer.OrdinalIgnoreCase)
    .Where(p => !p.Split(Path.DirectorySeparatorChar).Any(part => part.Contains(excludedVersionToken, StringComparison.OrdinalIgnoreCase)))
    .Where(p => !p.Equals(Path.GetFullPath(globalUtoc), StringComparison.OrdinalIgnoreCase))
    .OrderBy(p => p, StringComparer.OrdinalIgnoreCase)
    .ToArray();

var provider = new DefaultFileProvider(
    pakRoot,
    SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_SilverPalace),
    StringComparer.OrdinalIgnoreCase);

provider.Initialize();
provider.ReadScriptData = true;
provider.RegisterVfs(globalUtoc);

var registerErrors = new List<string>();
var registered = 0;
foreach (var path in utocs)
{
    try
    {
        provider.RegisterVfs(path);
        registered++;
    }
    catch (Exception ex)
    {
        registerErrors.Add(Path.GetFileName(path) + " | " + ex.GetType().Name + ": " + ex.Message);
    }
}

var initialMounts = provider.Mount();
var mountedByKeys = 0;
var keyErrors = new List<string>();
foreach (var item in keys)
{
    try
    {
        mountedByKeys += provider.SubmitKey(new FGuid(item.Guid), new FAesKey(item.Key));
    }
    catch (Exception ex)
    {
        keyErrors.Add(item.Guid + " | " + ex.GetType().Name + ": " + ex.Message);
    }
}
provider.Mount();

var lines = new List<string>();
void Add(string value = "") => lines.Add(value);
string SafeJson(object? value, int max = 1800)
{
    if (value is null) return "(null)";
    try
    {
        var json = JsonConvert.SerializeObject(value, Formatting.None, new JsonSerializerSettings
        {
            ReferenceLoopHandling = ReferenceLoopHandling.Ignore,
            MaxDepth = 8
        });
        return json.Length > max ? json[..max] + "...[TRUNCATED]" : json;
    }
    catch (Exception ex)
    {
        return value.GetType().Name + " | JSON_ERROR=" + ex.GetType().Name + " | " + value;
    }
}

string DescribeResolved(ResolvedObject? resolved)
{
    if (resolved is null) return "(unresolved)";
    var name = resolved.GetFullName();
    try
    {
        if (resolved.TryLoad(out var obj))
            return name + " | loadedType=" + obj.ExportType + " | package=" + obj.Owner?.Name;
    }
    catch (Exception ex)
    {
        return name + " | loadError=" + ex.GetType().Name + ": " + ex.Message;
    }
    return name;
}


bool IsPlausibleDefaultAesKey(ReadOnlySpan<byte> candidateKey)
{
    if (candidateKey.Length != 32)
        return false;

    Span<int> counts = stackalloc int[256];
    counts.Clear();
    var distinct = 0;
    foreach (var value in candidateKey)
    {
        if (counts[value]++ == 0)
            distinct++;
    }

    if (distinct < 18)
        return false;

    double entropy = 0;
    foreach (var count in counts)
    {
        if (count == 0) continue;
        var probability = count / 32.0;
        entropy -= probability * Math.Log2(probability);
    }

    return entropy >= 3.75;
}

List<(long Offset, string Key)> ScanDefaultAesKeyCandidates(
    string corePath,
    out int zeroGuidPatternRuns,
    out long coreLength)
{
    zeroGuidPatternRuns = 0;
    coreLength = 0;
    var candidates = new List<(long Offset, string Key)>();
    if (!File.Exists(corePath))
        return candidates;

    coreLength = new FileInfo(corePath).Length;
    const int blockSize = 64 * 1024 * 1024;
    const int tailSize = 96;
    const int keySize = 32;
    var zeroGuidPattern = new byte[16];
    var candidateOffsets = new[] { 16, 32, 48, 64 };
    var seenKeys = new HashSet<string>(StringComparer.Ordinal);
    var buffer = new byte[blockSize + tailSize];

    using var stream = new FileStream(
        corePath,
        FileMode.Open,
        FileAccess.Read,
        FileShare.Read,
        blockSize,
        FileOptions.SequentialScan);

    var carry = 0;
    long bufferFileOffset = 0;
    while (true)
    {
        var bytesRead = stream.Read(buffer, carry, blockSize);
        var available = carry + bytesRead;
        var searchOffset = 0;

        while (searchOffset <= available - tailSize)
        {
            var relativeMatch = buffer.AsSpan(searchOffset, available - searchOffset)
                .IndexOf(zeroGuidPattern);
            if (relativeMatch < 0)
                break;

            var zeroStart = searchOffset + relativeMatch;
            zeroGuidPatternRuns++;

            foreach (var keyOffset in candidateOffsets)
            {
                var keyStart = zeroStart + keyOffset;
                if (keyStart + keySize > available)
                    continue;

                var keyBytes = buffer.AsSpan(keyStart, keySize);
                if (!IsPlausibleDefaultAesKey(keyBytes))
                    continue;

                var keyText = Convert.ToHexString(keyBytes);
                if (seenKeys.Add(keyText))
                    candidates.Add((bufferFileOffset + keyStart, keyText));
            }

            var zeroRunLength = 0;
            while (zeroStart + zeroRunLength < available &&
                   buffer[zeroStart + zeroRunLength] == 0)
                zeroRunLength++;

            searchOffset = zeroStart + Math.Max(zeroRunLength, zeroGuidPattern.Length);
        }

        if (bytesRead == 0)
            break;

        carry = Math.Min(tailSize, available);
        Buffer.BlockCopy(buffer, available - carry, buffer, 0, carry);
        bufferFileOffset += available - carry;
    }

    return candidates;
}

List<(long Offset, string Key)>? defaultAesCoreCandidatesCache = null;
int defaultAesCoreZeroGuidRunsCache = 0;
long defaultAesCoreLengthCache = 0;
bool defaultAesCoreScanAttempted = false;
var defaultAesReaderTestCache = new Dictionary<IoStoreReader,
    (int Tested, int Errors, List<(long Offset, string Key)> Matches)>();

void DumpImport(IoPackage package, GameFile sourceFile, int rawIndex, string propertyName)
{
    if (rawIndex >= 0)
    {
        Add("  IMPORT_DETAIL " + propertyName + ": not an import index (" + rawIndex + ")");
        return;
    }

    var importTableIndex = -rawIndex - 1;
    if (importTableIndex < 0 || importTableIndex >= package.ImportMap.Length)
    {
        Add("  IMPORT_DETAIL " + propertyName + ": out of range; raw=" + rawIndex + " tableIndex=" + importTableIndex);
        return;
    }

    var item = package.ImportMap[importTableIndex];
    Add("  IMPORT_DETAIL " + propertyName);
    Add("    RawIndex=" + rawIndex + " | ImportMap[" + importTableIndex + "]");
    Add("    Type=" + item.Type);
    Add("    TypeAndId=0x" + item.TypeAndId.ToString("X16"));
    Add("    Value=0x" + item.Value.ToString("X16") + " (" + item.Value + ")");

    if (item.IsPackageImport)
    {
        var importRef = item.AsPackageImportRef;
        Add("    ImportedPackageIndex=" + importRef.ImportedPackageIndex);
        Add("    ImportedPublicExportHashIndex=" + importRef.ImportedPublicExportHashIndex);

        ulong? expectedPublicExportHash = null;
        var exportHashes = package.ImportedPublicExportHashes;
        if (exportHashes != null && importRef.ImportedPublicExportHashIndex < exportHashes.Length)
        {
            expectedPublicExportHash = exportHashes[importRef.ImportedPublicExportHashIndex];
            Add("    ImportedPublicExportHash=0x" + expectedPublicExportHash.Value.ToString("X16"));
        }
        else
        {
            Add("    ImportedPublicExportHash=(unavailable)");
        }

        try
        {
            if (sourceFile is not FIoStoreEntry sourceIoEntry)
            {
                Add("    SourceContainer=(source file is not an FIoStoreEntry: " + sourceFile.GetType().Name + ")");
            }
            else
            {
                var sourceReader = sourceIoEntry.IoStoreReader;
                var sourceHeader = sourceReader.ContainerHeader;
                Add("    SourceContainer=" + sourceReader.Name);
                Add("    SourceContainerReadOrder=" + sourceReader.ReadOrder);

                if (sourceHeader is null)
                {
                    Add("    SourceContainerHeader=(unavailable)");
                }
                else
                {
                    var sourcePackageId = FPackageId.FromName(package.Name);
                    var sourcePackageIds = sourceIoEntry.IsOptionalPackage
                        ? sourceHeader.OptionalSegmentPackageIds ?? []
                        : sourceHeader.PackageIds;
                    var sourceStoreEntries = sourceIoEntry.IsOptionalPackage
                        ? sourceHeader.OptionalSegmentStoreEntries ?? []
                        : sourceHeader.StoreEntries;
                    var sourceStoreIndex = Array.IndexOf(sourcePackageIds, sourcePackageId);

                    Add("    SourcePackageId=0x" + sourcePackageId.id.ToString("X16"));
                    Add("    SourceStoreEntryIndex=" + sourceStoreIndex);

                    if (sourceStoreIndex < 0 || sourceStoreIndex >= sourceStoreEntries.Length)
                    {
                        Add("    SourceStoreEntry=(not present in the source file's own container header)");
                    }
                    else
                    {
                        var importedIds = sourceStoreEntries[sourceStoreIndex].ImportedPackages ?? [];
                        Add("    SourceImportedPackageCount=" + importedIds.Length);
                        if (importRef.ImportedPackageIndex >= importedIds.Length)
                        {
                            Add("    ImportedPackageId=(index out of range)");
                        }
                        else
                        {
                            var importedPackageId = importedIds[importRef.ImportedPackageIndex];
                            Add("    ImportedPackageId=0x" + importedPackageId.id.ToString("X16"));
                            Add("    ImportedPackageIdDecimal=" + importedPackageId.id);

                            var targetCandidates = provider.MountedVfs
                                .OfType<IoStoreReader>()
                                .Where(reader => reader.PackageIdIndex.ContainsKey(importedPackageId))
                                .Select(reader => (
                                    Reader: reader,
                                    File: reader.PackageIdIndex[importedPackageId],
                                    Discovery: "PackageIdIndex",
                                    TocEntryIndex: -1))
                                .ToList();

                            Add("    PackageIdIndexCandidates=" + targetCandidates.Count);

                            var mountedTocReaders = provider.MountedVfs.OfType<IoStoreReader>().ToArray();
                            var unloadedTocReaders = provider.UnloadedVfs.OfType<IoStoreReader>().ToArray();
                            var allTocReaders = mountedTocReaders.Concat(unloadedTocReaders).Distinct().ToArray();
                            var mountedTocReaderSet = new HashSet<IoStoreReader>(mountedTocReaders);
                            var indexedCandidateReaders = new HashSet<IoStoreReader>(
                                targetCandidates.Select(candidate => candidate.Reader));

                            var rawTocMountedChunkMatches = 0;
                            var rawTocUnloadedChunkMatches = 0;
                            var rawTocCandidates = 0;
                            var ignoredOptionalSegmentChunks = 0;
                            var rawTocReaderErrors = new List<string>();
                            var rawTocEntryErrors = new List<string>();

                            foreach (var reader in allTocReaders)
                            {
                                if (indexedCandidateReaders.Contains(reader))
                                    continue;

                                try
                                {
                                    var chunkIds = reader.TocResource.ChunkIds;
                                    for (var tocIndex = 0; tocIndex < chunkIds.Length; tocIndex++)
                                    {
                                        var chunkId = chunkIds[tocIndex];
                                        if (chunkId.ChunkId != importedPackageId.id ||
                                            chunkId.ChunkType != (byte) EIoChunkType5.ExportBundleData)
                                            continue;

                                        if (mountedTocReaderSet.Contains(reader))
                                            rawTocMountedChunkMatches++;
                                        else
                                            rawTocUnloadedChunkMatches++;

                                        try
                                        {
                                            var syntheticFile = new FIoStoreEntry(reader, (uint) tocIndex);
                                            if (syntheticFile.IsOptionalSegmentPackage)
                                            {
                                                ignoredOptionalSegmentChunks++;
                                                continue;
                                            }

                                            rawTocCandidates++;
                                            targetCandidates.Add((
                                                Reader: reader,
                                                File: (GameFile) syntheticFile,
                                                Discovery: mountedTocReaderSet.Contains(reader)
                                                    ? "RawTOC-Mounted"
                                                    : "RawTOC-Unloaded",
                                                TocEntryIndex: tocIndex));
                                        }
                                        catch (Exception ex)
                                        {
                                            rawTocEntryErrors.Add(reader.Name + " | TOC[" + tocIndex + "] | " +
                                                ex.GetType().Name + ": " + ex.Message);
                                        }
                                    }
                                }
                                catch (Exception ex)
                                {
                                    rawTocReaderErrors.Add(reader.Name + " | " +
                                        ex.GetType().Name + ": " + ex.Message);
                                }
                            }

                            Add("    TOCReadersScanned=" + allTocReaders.Length +
                                " | Mounted=" + mountedTocReaders.Length +
                                " | Unloaded=" + unloadedTocReaders.Length);
                            Add("    RawTOCMountedChunkMatches=" + rawTocMountedChunkMatches);
                            Add("    RawTOCUnloadedChunkMatches=" + rawTocUnloadedChunkMatches);
                            Add("    RawTOCChunkCandidates=" + rawTocCandidates);
                            Add("    IgnoredOptionalSegmentChunks=" + ignoredOptionalSegmentChunks);
                            Add("    RawTOCReaderErrors=" + rawTocReaderErrors.Count);
                            foreach (var error in rawTocReaderErrors.Take(20))
                                Add("      RAW_TOC_READER_ERROR " + error);
                            Add("    RawTOCEntryErrors=" + rawTocEntryErrors.Count);
                            foreach (var error in rawTocEntryErrors.Take(20))
                                Add("      RAW_TOC_ENTRY_ERROR " + error);

                            targetCandidates = targetCandidates
                                .OrderByDescending(candidate => candidate.Reader.ReadOrder)
                                .ThenBy(candidate => candidate.File.Path, StringComparer.OrdinalIgnoreCase)
                                .ToList();

                            Add("    ImportedPackageCandidates=" + targetCandidates.Count);
                            if (targetCandidates.Count == 0)
                            {
                                Add("    ImportedPackageFile=(no candidate found in mounted PackageIdIndex or scanned registered TOC ExportBundleData chunks; check scan-error counts)");
                            }

                            var matchedCandidateCount = 0;
                            foreach (var candidate in targetCandidates.Take(20))
                            {
                                Add("    TARGET_PACKAGE_CANDIDATE Discovery=" + candidate.Discovery +
                                    " | Container=" + candidate.Reader.Name +
                                    " | ReadOrder=" + candidate.Reader.ReadOrder +
                                    " | TocEntryIndex=" + candidate.TocEntryIndex +
                                    " | File=" + candidate.File.Path);

                                try
                                {
                                    if (candidate.Reader.IsEncrypted)
                                    {
                                        var containerGuid = candidate.Reader.EncryptionKeyGuid;
                                        var containerGuidMappings = keys
                                            .Where(item => new FGuid(item.Guid).Equals(containerGuid))
                                            .ToArray();
                                        Add("      AESContainerEncrypted=true");
                                        Add("      AESContainerEncryptionKeyGuid=" + containerGuid);
                                        Add("      AESContainerHasDirectoryIndex=" + candidate.Reader.HasDirectoryIndex);
                                        Add("      AESContainerEncryptionMethod=" + candidate.Reader.TocResource.EncryptionMethod);
                                        Add("      AESMappingsForContainerGuid=" + containerGuidMappings.Length);
                                        Add("      AESContainerProviderKeyPresent=" + provider.Keys.ContainsKey(containerGuid));
                                        Add("      AESContainerReaderKeyAssigned=" + (candidate.Reader.AesKey is not null));

                                        if (candidate.Reader.HasDirectoryIndex)
                                        {
                                            var uniqueAesCandidates = keys
                                                .GroupBy(item => item.Key, StringComparer.OrdinalIgnoreCase)
                                                .Select(group => new
                                                {
                                                    Key = group.Key,
                                                    Guids = group.Select(item => item.Guid).Distinct(StringComparer.OrdinalIgnoreCase).ToArray()
                                                })
                                                .ToArray();
                                            var verifiedAesCandidates = new List<(string Key, string[] Guids)>();
                                            var aesKeyTestErrors = new List<string>();
                                            foreach (var aesCandidate in uniqueAesCandidates)
                                            {
                                                try
                                                {
                                                    if (candidate.Reader.TestAesKey(new FAesKey(aesCandidate.Key)))
                                                        verifiedAesCandidates.Add((aesCandidate.Key, aesCandidate.Guids));
                                                }
                                                catch (Exception ex)
                                                {
                                                    aesKeyTestErrors.Add(ex.GetType().Name + ": " + ex.Message);
                                                    break;
                                                }
                                            }

                                            Add("      AESUniqueKeysTested=" + uniqueAesCandidates.Length);
                                            Add("      AESVerifiedUniqueKeyMatches=" + verifiedAesCandidates.Count);
                                            foreach (var verified in verifiedAesCandidates)
                                                Add("      AESVerifiedKeyGUIDs=" + string.Join(",", verified.Guids));
                                            Add("      AESKeyTestErrors=" + aesKeyTestErrors.Count);
                                            foreach (var error in aesKeyTestErrors.Take(5))
                                                Add("      AES_KEY_TEST_ERROR " + error);

                                            if (verifiedAesCandidates.Count == 1)
                                            {
                                                candidate.Reader.AesKey = new FAesKey(verifiedAesCandidates[0].Key);
                                                Add("      AESKeyRecovery=one verified existing key assigned to this reader for this probe");
                                            }
                                            else if (verifiedAesCandidates.Count > 1)
                                            {
                                                Add("      AESKeyRecovery=ambiguous; no key assigned");
                                            }
                                            else
                                            {
                                                Add("      AESKeyRecovery=no existing GUID-mapped key passed the container directory-index test");
                                            }

                                            if (containerGuid == new FGuid(0) && verifiedAesCandidates.Count == 0)
                                            {
                                                var coreDumpPath = Path.Combine(home, "sp.multikey.core");
                                                if (!defaultAesReaderTestCache.TryGetValue(candidate.Reader, out var defaultAesTest))
                                                {
                                                    if (!defaultAesCoreScanAttempted)
                                                    {
                                                        defaultAesCoreCandidatesCache = ScanDefaultAesKeyCandidates(
                                                            coreDumpPath,
                                                            out defaultAesCoreZeroGuidRunsCache,
                                                            out defaultAesCoreLengthCache);
                                                        defaultAesCoreScanAttempted = true;
                                                    }

                                                    var defaultKeyMatches = new List<(long Offset, string Key)>();
                                                    var defaultKeyTestErrors = 0;
                                                    var defaultKeysTested = 0;
                                                    foreach (var defaultKeyCandidate in defaultAesCoreCandidatesCache ?? [])
                                                    {
                                                        defaultKeysTested++;
                                                        try
                                                        {
                                                            if (candidate.Reader.TestAesKey(new FAesKey(defaultKeyCandidate.Key)))
                                                                defaultKeyMatches.Add(defaultKeyCandidate);
                                                        }
                                                        catch
                                                        {
                                                            defaultKeyTestErrors++;
                                                        }
                                                    }

                                                    defaultAesTest = (
                                                        Tested: defaultKeysTested,
                                                        Errors: defaultKeyTestErrors,
                                                        Matches: defaultKeyMatches);
                                                    defaultAesReaderTestCache[candidate.Reader] = defaultAesTest;
                                                }

                                                Add("      AESDefaultKeyProbe=existing-core zero-GUID FNamedAESKey layout candidates; all matches require TestAesKey");
                                                Add("      AESDefaultKeyCorePath=" + coreDumpPath);
                                                Add("      AESDefaultKeyCoreExists=" + File.Exists(coreDumpPath));
                                                Add("      AESDefaultKeyCoreBytes=" + defaultAesCoreLengthCache);
                                                Add("      AESDefaultKeyZeroGuidPatternRuns=" + defaultAesCoreZeroGuidRunsCache);
                                                Add("      AESDefaultKeyCandidatesFound=" + (defaultAesCoreCandidatesCache?.Count ?? 0));
                                                Add("      AESDefaultKeyUniqueCandidatesTested=" + defaultAesTest.Tested);
                                                Add("      AESDefaultKeyTestErrors=" + defaultAesTest.Errors);
                                                foreach (var match in defaultAesTest.Matches.Take(8))
                                                    Add("      AESDefaultKeyVerifiedCandidateOffset=0x" + match.Offset.ToString("X"));

                                                if (defaultAesTest.Matches.Count == 1)
                                                {
                                                    candidate.Reader.AesKey = new FAesKey(defaultAesTest.Matches[0].Key);
                                                    Add("      AESDefaultKeyRecovery=one candidate from the existing core passed the directory-index test and was assigned to this reader");
                                                }
                                                else if (defaultAesTest.Matches.Count > 1)
                                                {
                                                    Add("      AESDefaultKeyRecovery=ambiguous; no key assigned");
                                                }
                                                else
                                                {
                                                    Add("      AESDefaultKeyRecovery=no candidate from the existing core passed the directory-index test; trace the default-key callback next");
                                                }
                                            }
                                            else if (containerGuid == new FGuid(0))
                                            {
                                                Add("      AESDefaultKeyProbe=skipped because a GUID-mapped key already passed the directory-index test");
                                            }
                                        }
                                        else
                                        {
                                            Add("      AESKeyRecovery=not tested; container has no directory index for key validation");
                                        }
                                    }
                                    else
                                    {
                                        Add("      AESContainerEncrypted=false");
                                    }

                                    var loadedPackage = provider.LoadPackage(candidate.File);
                                    if (loadedPackage is not IoPackage importedPackage)
                                    {
                                        Add("      CandidateLoadResult=unexpected package type " + loadedPackage.GetType().Name);
                                        continue;
                                    }

                                    Add("      ImportedPackage=" + importedPackage.Name);
                                    Add("      ImportedPackageExports=" + importedPackage.ExportMap.Length);

                                    if (expectedPublicExportHash is not ulong publicExportHash)
                                    {
                                        Add("      PublicExportHash=(unavailable; cannot match export)");
                                        continue;
                                    }

                                    var matchingExports = Enumerable.Range(0, importedPackage.ExportMap.Length)
                                        .Where(i => importedPackage.ExportMap[i].PublicExportHash == publicExportHash)
                                        .ToArray();

                                    Add("      PublicExportHashMatches=" + matchingExports.Length);
                                    foreach (var exportIndex in matchingExports.Take(8))
                                    {
                                        matchedCandidateCount++;
                                        var exportEntry = importedPackage.ExportMap[exportIndex];
                                        var exportName = importedPackage.CreateFNameFromMappedName(exportEntry.ObjectName).Text;
                                        Add("      MATCHED_EXPORT Index=" + exportIndex + " | Name=" + exportName +
                                            " | Hash=0x" + exportEntry.PublicExportHash.ToString("X16"));

                                        try
                                        {
                                            var exportObject = ((IPackage) importedPackage).GetExport(exportIndex);
                                            if (exportObject is not null)
                                                DumpObject(exportObject, importedPackage, candidate.File, 1, new HashSet<string>(StringComparer.Ordinal));
                                        }
                                        catch (Exception ex)
                                        {
                                            Add("      MATCHED_EXPORT_LOAD_ERROR=" + ex.GetType().Name + ": " + ex.Message);
                                        }
                                    }

                                    if (matchingExports.Length == 0)
                                        Add("      PublicExportHash did not match this package version.");
                                }
                                catch (Exception ex)
                                {
                                    Add("      CANDIDATE_LOAD_ERROR=" + ex.GetType().Name + ": " + ex.Message);
                                }
                            }

                            if (targetCandidates.Count > 20)
                                Add("    TARGET_PACKAGE_CANDIDATES_TRUNCATED at 20");
                            if (matchedCandidateCount == 0)
                                Add("    No candidate package version contained the requested public export hash.");
                        }
                    }
                }
            }
        }
        catch (Exception ex)
        {
            Add("    ImportedPackageResolutionError=" + ex.GetType().Name + ": " + ex.Message);
        }
    }

    try
    {
        Add("    ResolvedObject=" + DescribeResolved(package.ResolveObjectIndex(item)));
    }
    catch (Exception ex)
    {
        Add("    ResolveError=" + ex.GetType().Name + ": " + ex.Message);
    }
}

void DumpObject(UObject obj, IoPackage ownerPackage, GameFile sourceFile, int depth, HashSet<string> visited)
{
    var objectId = obj.GetFullName();
    if (!visited.Add(objectId))
    {
        Add(new string(' ', depth * 2) + "REFERENCE_ALREADY_DUMPED " + objectId);
        return;
    }

    var pad = new string(' ', depth * 2);
    Add(pad + "OBJECT " + obj.GetFullName(null, true));
    Add(pad + "  Name=" + obj.Name);
    Add(pad + "  ExportType=" + obj.ExportType);
    Add(pad + "  Class=" + DescribeResolved(obj.Class));
    Add(pad + "  Super=" + DescribeResolved(obj.Super));
    Add(pad + "  Outer=" + DescribeResolved(obj.Outer));
    Add(pad + "  Template=" + DescribeResolved(obj.Template));
    Add(pad + "  Flags=" + obj.Flags);
    Add(pad + "  PropertyCount=" + obj.Properties.Count);

    foreach (var prop in obj.Properties)
    {
        var tag = prop.Tag;
        var line = pad + "  PROP " + prop.Name.Text + " | " + prop.PropertyType.Text + " | ";
        if (tag is ObjectProperty objectProperty)
        {
            var index = objectProperty.Value;
            var resolved = index.ResolvedObject;
            Add(line + "Index=" + index.Index + " | " + DescribeResolved(resolved));
            if (index.Index < 0)
                DumpImport(ownerPackage, sourceFile, index.Index, prop.Name.Text);
            if (depth < 2 && resolved?.TryLoad(out var child) == true)
                DumpObject(child, ownerPackage, sourceFile, depth + 1, visited);
        }
        else if (tag is ArrayProperty arrayProperty)
        {
            var items = arrayProperty.Value?.Properties ?? [];
            Add(line + "Count=" + items.Count);
            var childCount = 0;
            foreach (var item in items)
            {
                if (item is ObjectProperty arrayObject)
                {
                    var index = arrayObject.Value;
                    var resolved = index.ResolvedObject;
                    Add(pad + "    ARRAY_REF[" + childCount + "] Index=" + index.Index + " | " + DescribeResolved(resolved));
                    if (depth < 1 && childCount < 24 && resolved?.TryLoad(out var child) == true)
                        DumpObject(child, ownerPackage, sourceFile, depth + 1, visited);
                }
                else
                {
                    Add(pad + "    ARRAY_ITEM[" + childCount + "] " + arrayProperty.Value.InnerType + " | " + SafeJson(item, 900));
                }
                childCount++;
                if (childCount >= 80)
                {
                    Add(pad + "    ARRAY_ITEMS_TRUNCATED at 80");
                    break;
                }
            }
        }
        else
        {
            Add(line + SafeJson(tag, 1800));
        }
    }
}

Add("SILVER PALACE TREASURE CHEST CELL PROBE");
Add("======================================");
Add("Excluded content version token: " + excludedVersionToken + " (all matching directories)");
Add("AES mappings loaded: " + keys.Length + " (values not printed)");
Add("UTOCs discovered/registered: " + utocs.Length + "/" + registered);
Add("UTOC registration errors: " + registerErrors.Count);
Add("Initial VFS mounts: " + initialMounts);
Add("VFS mounted by keys: " + mountedByKeys);
Add("Mounted VFS: " + provider.MountedVfs.Count);
Add("Unloaded VFS: " + provider.UnloadedVfs.Count);
Add("Virtual files: " + provider.Files.Count);
Add("");

var mountedSources = provider.MountedVfs
    .SelectMany(reader => reader.Files.Values
        .Where(file => file.Path.Contains(cellId, StringComparison.OrdinalIgnoreCase))
        .Select(file => new
        {
            Reader = reader,
            File = file
        }))
    .ToArray();

Add("CELL FILES BY CONTAINER");
Add("-----------------------");
foreach (var entry in mountedSources)
    Add(entry.Reader.Name + " | ReadOrder=" + entry.Reader.ReadOrder + " | " + entry.File.Path + " | " + entry.File.Extension + " | " + entry.File.Size);
Add("");

var files = provider.Files.Values
    .Where(file => file.Path.Contains(cellId, StringComparison.OrdinalIgnoreCase))
    .OrderBy(file => file.Extension.Equals("umap", StringComparison.OrdinalIgnoreCase) ? 0 : 1)
    .ThenBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
    .ToArray();

if (files.Length == 0)
{
    Add("ERROR: target cell package not present in the mounted provider.");
    Add("Files with cell token in mounted readers: " + mountedSources.Length);
}
else
{
    var chosen = files.FirstOrDefault(file => file.Extension.Equals("umap", StringComparison.OrdinalIgnoreCase)) ?? files[0];
    Add("CHOSEN PACKAGE");
    Add(chosen.Path + " | " + chosen.Extension + " | " + chosen.Size);
    Add("");

    try
    {
        var package = provider.LoadPackage(chosen);
        if (package is not IoPackage importPackage)
            throw new InvalidOperationException("Expected an IoStore IoPackage with Zen ImportMap, got " + package.GetType().FullName);
        var exports = package.GetExports().ToArray();
        Add("PACKAGE SUMMARY");
        Add("Name=" + package.Name);
        Add("Imports=" + package.ImportMapLength);
        Add("Exports=" + package.ExportMapLength);
        Add("Materialized exports=" + exports.Length);
        Add("");

        var actors = exports
            .Where(obj => obj.Properties.Any(prop => prop.Name.Text.Equals("RootComponent", StringComparison.OrdinalIgnoreCase)) ||
                          obj.Properties.Any(prop => prop.Name.Text.Equals("SkeletalMeshComponent", StringComparison.OrdinalIgnoreCase)) ||
                          obj.Properties.Any(prop => prop.Name.Text.Equals("StaticMeshComponent", StringComparison.OrdinalIgnoreCase)))
            .ToArray();

        Add("ACTOR-LIKE EXPORTS (" + actors.Length + ")");
        Add("---------------------");
        foreach (var actor in actors)
        {
            var className = actor.Class?.Name.Text ?? actor.ExportType;
            var hasRoot = actor.Properties.Any(prop => prop.Name.Text.Equals("RootComponent", StringComparison.OrdinalIgnoreCase));
            var isCandidate = Regex.IsMatch(actor.Name + " " + className, "(?i)treasure|chest|puzzle|poi|interact|safe|lock|door|key|clue|task|loot|container");
            Add((isCandidate ? "[MATCH] " : "") + className + " | " + actor.Name + " | RootComponent=" + hasRoot + " | Props=" + actor.Properties.Count);
        }
        Add("");

        var target = exports.FirstOrDefault(obj => obj.Name.Contains(actorToken, StringComparison.OrdinalIgnoreCase))
                     ?? exports.FirstOrDefault(obj => obj.Name.Contains("TreasureChest", StringComparison.OrdinalIgnoreCase));
        if (target is null)
        {
            Add("TARGET ACTOR NOT FOUND BY NAME TOKEN: " + actorToken);
            Add("TREASURE/CHEST NAME MATCHES:");
            foreach (var obj in exports.Where(obj => Regex.IsMatch(obj.Name + " " + (obj.Class?.Name.Text ?? ""), "(?i)treasure|chest")))
                Add((obj.Class?.Name.Text ?? obj.ExportType) + " | " + obj.Name);
        }
        else
        {
            Add("TARGET ACTOR DETAIL");
            Add("-------------------");
            DumpObject(target, importPackage, chosen, 0, new HashSet<string>(StringComparer.Ordinal));
        }

        Add("");
        Add("OTHER GAMEPLAY-NAMED ACTOR DETAILS");
        Add("----------------------------------");
        var otherCandidates = actors
            .Where(obj => obj != target && Regex.IsMatch(obj.Name + " " + (obj.Class?.Name.Text ?? ""), "(?i)treasure|chest|puzzle|poi|interact|safe|lock|door|key|clue|task|loot|container"))
            .Take(20)
            .ToArray();
        if (otherCandidates.Length == 0) Add("(none found in the actor-like export set)");
        foreach (var candidate in otherCandidates)
        {
            Add("");
            DumpObject(candidate, importPackage, chosen, 0, new HashSet<string>(StringComparer.Ordinal));
        }

        Add("");
        Add("ALL EXPORTS WITH TREASURE/CHEST TOKENS");
        Add("--------------------------------------");
        foreach (var obj in exports.Where(obj => Regex.IsMatch(obj.Name + " " + (obj.Class?.Name.Text ?? ""), "(?i)treasure|chest")))
            Add((obj.Class?.Name.Text ?? obj.ExportType) + " | " + obj.GetFullName(null, true) + " | Properties=" + obj.Properties.Count);
    }
    catch (Exception ex)
    {
        Add("PACKAGE LOAD ERROR: " + ex.GetType().Name + ": " + ex.Message);
        Add(ex.StackTrace ?? "");
    }
}

Add("");
Add("UNLOADED CONTAINERS");
foreach (var reader in provider.UnloadedVfs.OrderBy(reader => reader.Name, StringComparer.OrdinalIgnoreCase))
    Add(reader.Name + " | GUID=" + reader.EncryptionKeyGuid + " | " + reader.Path);
Add("");
Add("REGISTER ERRORS (first 30)");
foreach (var error in registerErrors.Take(30)) Add(error);
Add("");
Add("KEY SUBMISSION ERRORS (first 30; GUID only)");
foreach (var error in keyErrors.Take(30)) Add(error);

Directory.CreateDirectory(Path.GetDirectoryName(output)!);
File.WriteAllText(output, string.Join(Environment.NewLine, lines) + Environment.NewLine, new UTF8Encoding(false));
Console.WriteLine(string.Join(Environment.NewLine, lines));
Console.WriteLine();
Console.WriteLine("REPORT: " + output);

try
{
    using var process = new System.Diagnostics.Process();
    process.StartInfo = new System.Diagnostics.ProcessStartInfo("/usr/bin/pbcopy")
    {
        RedirectStandardInput = true,
        UseShellExecute = false
    };
    process.Start();
    process.StandardInput.Write(File.ReadAllText(output));
    process.StandardInput.Close();
    process.WaitForExit();
    Console.WriteLine("REPORT COPIED TO CLIPBOARD");
}
catch
{
    Console.WriteLine("Clipboard copy unavailable");
}
