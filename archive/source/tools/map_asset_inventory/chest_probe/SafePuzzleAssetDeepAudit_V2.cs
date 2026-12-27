using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using CUE4Parse.Encryption.Aes;
using CUE4Parse.FileProvider;
using CUE4Parse.FileProvider.Objects;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports;
using CUE4Parse.UE4.IO;
using CUE4Parse.UE4.Objects.Core.Misc;
using CUE4Parse.UE4.Objects.UObject;
using CUE4Parse.UE4.Versions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

const string excludedVersionToken = "1.0.0.33-001";
const ulong controlSafeId = 11264504;
const double controlX = 63651.574;
const double controlY = 98103.805;
const double controlZ = 36336.355;
const string safeTableSha256 = "18101747EC7D24CF3F9575BABE061117386F39961D22D7932571AAD354664B94";

ulong[] safeIds =
[
    10004501, 10004502, 11144501, 11214501, 11214502, 11224501,
    11234501, 11244501, 11244502, 11254501, 11264501, 11264502,
    11424502, 11414501, 11414502, 11124501, 11144502, 11144503,
    11114501, 11134501, 11134502, 11144504, 11424503, 11224502,
    11414503, 11414504, 11424501, 11144505, 11264503, 11264504,
    61234501, 61134501, 61134502, 61134503, 11424504, 11140455,
    11234508, 40112598
];

if (safeIds.Length != 38 || safeIds.Distinct().Count() != 38)
    throw new InvalidDataException("SafeID source list must contain exactly 38 unique IDs.");

var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
var playCoverApp = Path.Combine(home, "Library", "Containers", "io.playcover.PlayCover", "Applications", "com.elementagames.silverpalace.apple.app");
var playCoverPakRoot = Path.Combine(playCoverApp, "cookeddata", "silverpalace", "content", "paks");
var documents = Path.Combine(home, "Library", "Containers", "com.elementagames.silverpalace.apple", "Data", "Documents", "SilverPalace");
var pakRoot = Path.Combine(documents, "PersistentDownloadDir", "Paks");
var aesFile = args.Length > 0 ? Path.GetFullPath(args[0]) : Path.Combine(home, "neznay", "archive", "data", "AES_Key.txt");
var reportPath = args.Length > 1 ? Path.GetFullPath(args[1]) : Path.Combine(home, "neznay", "archive", "reports", "probes", "SafePuzzleAssetDeepAuditV2_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".txt");
var csvPath = Path.ChangeExtension(reportPath, ".csv");
var jsonPath = Path.ChangeExtension(reportPath, ".exports.json");

RequireDirectory(pakRoot, "PersistentDownloadDir Paks root");
RequireDirectory(playCoverPakRoot, "PlayCover Paks root");
RequireFile(aesFile, "AES key mapping file");
if (File.Exists(reportPath) || File.Exists(csvPath) || File.Exists(jsonPath))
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
var aesKeyByGuid = keyRecords.ToDictionary(
    item => item.Guid,
    item => new FAesKey(item.Key),
    StringComparer.OrdinalIgnoreCase);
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

var unloadedReadersBeforeDeepAudit = provider.UnloadedVfs.ToArray();
var unloadedAuditRecords = new List<string>();
var manualReaderMounts = 0;
var testedAesKeyPairs = 0;
var unloadedNoDirectoryIndex = 0;
var unloadedNoAesMapping = 0;
var unloadedKeyTestFailures = 0;
var unloadedGuidsWithMapping = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
var unloadedGuidsMissingMapping = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

foreach (var reader in unloadedReadersBeforeDeepAudit.OrderBy(item => item.Path, StringComparer.OrdinalIgnoreCase))
{
    var status = "NOT_PROBED";
    var readerGuid = Regex.Replace(reader.EncryptionKeyGuid.ToString(), "[^0-9A-Fa-f]", "").ToUpperInvariant();

    try
    {
        if (!reader.HasDirectoryIndex)
        {
            unloadedNoDirectoryIndex++;
            status = "NO_DIRECTORY_INDEX";
        }
        else if (!reader.IsEncrypted)
        {
            reader.MountTo(provider.Files, provider.PathComparer, null);
            manualReaderMounts++;
            status = "MANUAL_MOUNT_UNENCRYPTED";
        }
        else if (!aesKeyByGuid.TryGetValue(readerGuid, out var matchingKey))
        {
            unloadedNoAesMapping++;
            unloadedGuidsMissingMapping.Add(readerGuid);
            status = "NO_AES_MAPPING_FOR_CONTAINER_KEY_GUID";
        }
        else
        {
            unloadedGuidsWithMapping.Add(readerGuid);
            testedAesKeyPairs++;
            var valid = false;
            try
            {
                valid = reader.TestAesKey(matchingKey);
            }
            catch
            {
                valid = false;
            }

            if (!valid)
            {
                unloadedKeyTestFailures++;
                status = "AES_MAPPING_PRESENT_BUT_TEST_FAILED";
            }
            else
            {
                try
                {
                    reader.MountTo(provider.Files, provider.PathComparer, matchingKey);
                    manualReaderMounts++;
                    status = "MANUAL_MOUNT_ENCRYPTED_KEY_GUID=" + readerGuid;
                }
                catch (Exception exception)
                {
                    status = "VALID_KEY_BUT_MOUNT_ERROR=" + exception.GetType().Name + ":" + exception.Message;
                }
            }
        }
    }
    catch (Exception exception)
    {
        status = "MOUNT_PROBE_ERROR=" + exception.GetType().Name + ":" + exception.Message;
    }

    var targetFiles = reader.Files.Values
        .Where(file => Path.GetFileNameWithoutExtension(file.Path)
            .Equals("DA_Puzzle_11144502", StringComparison.OrdinalIgnoreCase))
        .Select(file => file.Path)
        .Distinct(StringComparer.OrdinalIgnoreCase)
        .ToArray();

    unloadedAuditRecords.Add(
        reader.Path +
        " | Type=" + reader.GetType().Name +
        " | Encrypted=" + reader.IsEncrypted +
        " | HasDirectoryIndex=" + reader.HasDirectoryIndex +
        " | FileCount=" + reader.FileCount +
        " | KeyGuid=" + readerGuid +
        " | Status=" + status +
        (targetFiles.Length > 0 ? " | TARGET_MATCH=" + string.Join(";", targetFiles) : ""));
}

var mountedReaders = provider.MountedVfs.ToArray();
var unloadedReaders = provider.UnloadedVfs.ToArray();
var indexedPackageFiles = provider.Files.Values
    .Where(file => file.IsUePackage)
    .ToArray();

var report = new StringBuilder();
var csv = new StringBuilder();
var allExports = new JArray();
var packageMatchCount = 0;
var exportCount = 0;
var foundIds = new HashSet<ulong>();
var missingIds = new List<ulong>();
var controlCoordinateMatches = false;
var idsWithMapId = new HashSet<ulong>();
var rootRotationsFromAsset = 0;
var rootRotationsFromClassCdo = 0;
var rootRotationsUnresolved = 0;

void Add(string value = "") => report.AppendLine(value);
void CsvRow(params string[] values) =>
    csv.AppendLine(string.Join(",", values.Select(CsvEscape)));

CsvRow(
    "SafeID", "AssetName", "FileStatus", "PackageMatchCount", "PackagePath",
    "ExportName", "ExportClass", "InstanceID", "Location", "Rotation",
    "PuzzleObject1ID", "InteractingObjectID", "ObjectRelativeLocation",
    "ObjectRelativeRotation", "FinishStateConfigValid", "FinishState",
    "ObjectFinishRelativeLocation", "ObjectFinishRelativeRotation",
    "MapIDStatus", "MapIDValues",
    "RootRotationSource", "ClassRuntimeType", "ClassDefaultObjectStatus");

Add("SILVER PALACE BATCH PUZZLE ASSET DEEP AUDIT V2");
Add("==============================================");
Add("Generated: " + DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz"));
Add("Purpose: extract DA_Puzzle_<SafeID> exports for all 38 IDs in the validated C_SafeTable.");
Add("C_SafeTable rows: 38");
Add("C_SafeTable file SHA256: " + safeTableSha256);
Add("C_SafeTable source: archive/evidence/probe_bundles/safe_marker_table_export_20261226_223101/Tables/c_safetable.data");
Add("Control SafeID: " + controlSafeId);
Add("Control expected Location: X=" + controlX.ToString("R", CultureInfo.InvariantCulture) + " Y=" + controlY.ToString("R", CultureInfo.InvariantCulture) + " Z=" + controlZ.ToString("R", CultureInfo.InvariantCulture));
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
Add("Unloaded VFS still tracked by provider after deep audit: " + unloadedReaders.Length);
Add("Note: manual reader indexes are merged into provider.Files directly and remain listed in provider.UnloadedVfs because this audit uses the public reader MountTo API.");
Add("Unloaded VFS before deep audit: " + unloadedReadersBeforeDeepAudit.Length);
Add("Deep audit manual reader mounts: " + manualReaderMounts);
Add("Deep audit exact-GUID AES key tests: " + testedAesKeyPairs);
Add("Deep audit readers without directory index: " + unloadedNoDirectoryIndex);
Add("Deep audit encrypted readers with no matching AES mapping: " + unloadedNoAesMapping);
Add("Deep audit encrypted readers whose mapped AES key failed validation: " + unloadedKeyTestFailures);
Add("Deep audit unique unloaded GUIDs present in AES mapping: " + unloadedGuidsWithMapping.Count);
Add("Deep audit unique unloaded GUIDs absent from AES mapping: " + unloadedGuidsMissingMapping.Count);
if (unloadedGuidsMissingMapping.Count > 0)
    Add("UNLOADED_AES_GUIDS_ABSENT_FROM_MAPPING: " + string.Join(", ", unloadedGuidsMissingMapping.OrderBy(x => x, StringComparer.OrdinalIgnoreCase)));
Add("Indexed files after deep audit: " + provider.Files.Count);
Add("Indexed UE package files after deep audit: " + indexedPackageFiles.Length);
Add("Unloaded VFS audit entries: " + unloadedAuditRecords.Count);
Add("");

foreach (var error in registerErrors.Take(40))
    Add("REGISTER_ERROR: " + error);
foreach (var error in keyErrors.Take(40))
    Add("KEY_ERROR: " + error);
foreach (var auditRecord in unloadedAuditRecords)
    Add("UNLOADED_VFS_AUDIT: " + auditRecord);

foreach (var safeId in safeIds)
{
    var assetName = "DA_Puzzle_" + safeId.ToString(CultureInfo.InvariantCulture);
    var matches = indexedPackageFiles
        .Where(file => Path.GetFileNameWithoutExtension(file.Path).Equals(assetName, StringComparison.OrdinalIgnoreCase))
        .OrderBy(file => file.Path, StringComparer.OrdinalIgnoreCase)
        .ToArray();

    Add("SAFE_ID: " + safeId);
    Add("ASSET_NAME: " + assetName);
    Add("FILE_STATUS: " + (matches.Length > 0 ? "FOUND_IN_PROVIDER_INDEX" : "NOT_FOUND_IN_PROVIDER_INDEX"));
    Add("PACKAGE_MATCHES: " + matches.Length);

    if (matches.Length == 0)
    {
        missingIds.Add(safeId);
        CsvRow(
            safeId.ToString(CultureInfo.InvariantCulture), assetName, "NOT_FOUND_IN_PROVIDER_INDEX",
            "0", "", "", "", "", "", "", "", "", "", "", "", "", "", "",
            "NOT_AVAILABLE_NO_ASSET", "", "", "", "");
        Add("MAP_ID: NOT_AVAILABLE_NO_ASSET");
        Add("");
        continue;
    }

    foundIds.Add(safeId);
    packageMatchCount += matches.Length;

    foreach (var file in matches)
    {
        Add("PACKAGE_FILE: " + file.Path);
        Add("PACKAGE_SIZE_INDEXED: " + file.Size);
        Add("PACKAGE_ENCRYPTED: " + file.IsEncrypted);

        try
        {
            var fileBytes = file.Read();
            var fileHash = Convert.ToHexString(SHA256.HashData(fileBytes));
            Add("PACKAGE_SIZE_READ: " + fileBytes.Length);
            Add("PACKAGE_SHA256: " + fileHash);

            var package = provider.LoadPackage(file);
            Add("PACKAGE: " + package.Name);
            Add("EXPORT_COUNT: " + package.ExportMapLength);
            Add("IMPORT_COUNT: " + package.ImportMapLength);

            var thisFileExportCount = 0;
            foreach (var export in package.GetExports())
            {
                thisFileExportCount++;
                exportCount++;

                var className = export.Class?.Name.Text ?? export.ExportType;
                var settings = new JsonSerializerSettings
                {
                    ReferenceLoopHandling = ReferenceLoopHandling.Ignore,
                    MaxDepth = 32
                };
                var exportText = JsonConvert.SerializeObject(export, Formatting.Indented, settings);
                var exportObject = JObject.Parse(exportText);
                var properties = FindPropertyValue(exportObject, "Properties") as JObject;
                var exportName = FindPropertyValue(exportObject, "Name")?.ToString(Formatting.None) ?? "";
                var instanceId = Scalar(FindPropertyValue(properties, "InstanceID"));
                var locationToken = FindPropertyValue(properties, "Location");

                UObject? resolvedClass = null;
                var classReference = export.Class;
                var classLoadSucceeded = classReference is not null && classReference.TryLoad(out resolvedClass);
                var classRuntimeType = resolvedClass?.GetType().Name ?? "UNRESOLVED";
                var classCdoStatus = classReference is null
                    ? "NO_CLASS_REFERENCE"
                    : classLoadSucceeded ? "CLASS_LOADED" : "CLASS_LOAD_FAILED";
                JToken? cdoRotationToken = null;

                if (resolvedClass is UClass classObject)
                {
                    var cdoIndex = classObject.ClassDefaultObject;
                    if (cdoIndex is null)
                    {
                        classCdoStatus = "SYNTHETIC_CLASS_HAS_NO_CDO_INDEX";
                    }
                    else if (cdoIndex.IsNull)
                    {
                        classCdoStatus = "CLASS_HAS_NULL_CDO_INDEX";
                    }
                    else
                    {
                        try
                        {
                            if (cdoIndex.TryLoad(out var cdo) && cdo is not null)
                            {
                                classCdoStatus = "CDO_LOADED";
                                var cdoText = JsonConvert.SerializeObject(cdo, Formatting.None, settings);
                                var cdoObject = JObject.Parse(cdoText);
                                var cdoProperties = FindPropertyValue(cdoObject, "Properties") as JObject;
                                cdoRotationToken = FindPropertyValue(cdoProperties, "Rotation");
                                if (cdoRotationToken is null)
                                    classCdoStatus = "CDO_LOADED_ROTATION_ABSENT";
                            }
                            else
                            {
                                classCdoStatus = "CDO_REFERENCE_LOAD_NULL";
                            }
                        }
                        catch (Exception exception)
                        {
                            classCdoStatus = "CDO_LOAD_ERROR=" + exception.GetType().Name + ":" + exception.Message;
                        }
                    }
                }

                var rotationToken = FindPropertyValue(properties, "Rotation");
                var rotationSource = rotationToken is not null ? "ASSET_PROPERTY" : "NOT_SERIALIZED";
                if (rotationToken is null && cdoRotationToken is not null)
                {
                    rotationToken = cdoRotationToken;
                    rotationSource = "CLASS_CDO";
                }

                if (rotationSource == "ASSET_PROPERTY")
                    rootRotationsFromAsset++;
                else if (rotationSource == "CLASS_CDO")
                    rootRotationsFromClassCdo++;
                else
                    rootRotationsUnresolved++;

                var locationText = VectorText(locationToken);
                var rotationText = RotatorText(rotationToken);

                var puzzleObjects = FindPropertyValue(properties, "PuzzleObjects") as JArray;
                var firstObject = puzzleObjects?.FirstOrDefault() as JObject;
                var puzzleObjectId = Scalar(FindPropertyValue(firstObject, "PuzzleObjectID"));
                var interactingObjectId = Scalar(FindPropertyValue(firstObject, "InteractingObjectID"));
                var relativeLocation = VectorText(FindPropertyValue(firstObject, "ObjectRelativeLocation"));
                var relativeRotation = RotatorText(FindPropertyValue(firstObject, "ObjectRelativeRotation"));
                var finishConfigValid = Scalar(FindPropertyValue(firstObject, "FinishStateConfigValid"));
                var finishState = Scalar(FindPropertyValue(firstObject, "FinishState"));
                var finishRelativeLocation = VectorText(FindPropertyValue(firstObject, "ObjectFinishRelativeLocation"));
                var finishRelativeRotation = RotatorText(FindPropertyValue(firstObject, "ObjectFinishRelativeRotation"));

                var mapIdValues = EnumerateProperties(exportObject)
                    .Where(property => property.Name.Equals("MapID", StringComparison.OrdinalIgnoreCase))
                    .Select(property => Scalar(property.Value))
                    .Where(value => value.Length > 0)
                    .Distinct(StringComparer.Ordinal)
                    .ToArray();
                var mapIdStatus = mapIdValues.Length == 0 ? "ABSENT_IN_DA_PUZZLE_ASSET" : "PRESENT_IN_DA_PUZZLE_ASSET";
                if (mapIdValues.Length > 0)
                    idsWithMapId.Add(safeId);

                Add("EXPORT: " + exportName + " | class=" + className);
                Add("INSTANCE_ID: " + (instanceId.Length > 0 ? instanceId : "MISSING"));
                Add("LOCATION: " + locationText);
                Add("ROTATION: " + rotationText);
                Add("ROOT_ROTATION_SOURCE: " + rotationSource);
                Add("CLASS_RUNTIME_TYPE: " + classRuntimeType);
                Add("CLASS_DEFAULT_OBJECT_STATUS: " + classCdoStatus);
                Add("PUZZLE_OBJECTS_COUNT: " + (puzzleObjects?.Count.ToString(CultureInfo.InvariantCulture) ?? "MISSING"));
                Add("PUZZLE_OBJECT_1_ID: " + (puzzleObjectId.Length > 0 ? puzzleObjectId : "MISSING"));
                Add("INTERACTING_OBJECT_ID: " + (interactingObjectId.Length > 0 ? interactingObjectId : "MISSING"));
                Add("OBJECT_RELATIVE_LOCATION: " + relativeLocation);
                Add("OBJECT_RELATIVE_ROTATION: " + relativeRotation);
                Add("FINISH_STATE_CONFIG_VALID: " + (finishConfigValid.Length > 0 ? finishConfigValid : "MISSING"));
                Add("FINISH_STATE: " + (finishState.Length > 0 ? finishState : "MISSING"));
                Add("OBJECT_FINISH_RELATIVE_LOCATION: " + finishRelativeLocation);
                Add("OBJECT_FINISH_RELATIVE_ROTATION: " + finishRelativeRotation);
                Add("MAP_ID: " + (mapIdValues.Length == 0 ? "ABSENT_IN_DA_PUZZLE_ASSET" : string.Join(";", mapIdValues)));

                if (safeId == controlSafeId)
                {
                    var vector = ReadVector(locationToken);
                    controlCoordinateMatches = vector is not null &&
                        Math.Abs(vector.Value.X - controlX) <= 0.001 &&
                        Math.Abs(vector.Value.Y - controlY) <= 0.001 &&
                        Math.Abs(vector.Value.Z - controlZ) <= 0.001;
                    Add("CONTROL_COORDINATE_CHECK: " + (controlCoordinateMatches ? "PASS" : "FAIL"));
                }

                CsvRow(
                    safeId.ToString(CultureInfo.InvariantCulture),
                    assetName,
                    "FOUND",
                    matches.Length.ToString(CultureInfo.InvariantCulture),
                    file.Path,
                    exportName,
                    className,
                    instanceId,
                    locationText,
                    rotationText,
                    puzzleObjectId,
                    interactingObjectId,
                    relativeLocation,
                    relativeRotation,
                    finishConfigValid,
                    finishState,
                    finishRelativeLocation,
                    finishRelativeRotation,
                    mapIdStatus,
                    string.Join(";", mapIdValues),
                    rotationSource,
                    classRuntimeType,
                    classCdoStatus);

                allExports.Add(new JObject
                {
                    ["SafeID"] = safeId,
                    ["PackageFile"] = file.Path,
                    ["PackageSha256"] = fileHash,
                    ["RootRotationSource"] = rotationSource,
                    ["ClassRuntimeType"] = classRuntimeType,
                    ["ClassDefaultObjectStatus"] = classCdoStatus,
                    ["Export"] = exportObject
                });
            }

            if (thisFileExportCount == 0)
            {
                CsvRow(
                    safeId.ToString(CultureInfo.InvariantCulture), assetName, "FOUND_NO_EXPORT",
                    matches.Length.ToString(CultureInfo.InvariantCulture), file.Path, "", "", "", "", "",
                    "", "", "", "", "", "", "", "", "NOT_AVAILABLE_NO_EXPORT", "", "", "", "");
                Add("PACKAGE_RESULT: FOUND_BUT_NO_EXPORTS");
            }
        }
        catch (Exception exception)
        {
            Add("PACKAGE_LOAD_ERROR: " + exception.GetType().Name + ": " + exception.Message);
            Add("PACKAGE_LOAD_STACKTRACE: " + (exception.StackTrace ?? "MISSING").Replace(Environment.NewLine, " | "));
            CsvRow(
                safeId.ToString(CultureInfo.InvariantCulture), assetName, "FOUND_LOAD_ERROR",
                matches.Length.ToString(CultureInfo.InvariantCulture), file.Path, "", "", "", "", "",
                "", "", "", "", "", "", "", "", "NOT_AVAILABLE_LOAD_ERROR", "", "", "", "");
        }
    }

    Add("");
}

Add("SUMMARY");
Add("-------");
Add("SAFE_IDS_TOTAL: " + safeIds.Length);
Add("SAFE_IDS_FOUND_IN_PROVIDER_INDEX: " + foundIds.Count);
Add("SAFE_IDS_NOT_FOUND_IN_PROVIDER_INDEX: " + missingIds.Count);
Add("PACKAGE_MATCHES_TOTAL: " + packageMatchCount);
Add("EXPORTS_SERIALIZED: " + exportCount);
Add("ASSETS_WITH_MAPID_FIELD: " + idsWithMapId.Count);
Add("ASSETS_WITHOUT_MAPID_FIELD: " + (foundIds.Count - idsWithMapId.Count));
Add("ROOT_ROTATIONS_FROM_ASSET: " + rootRotationsFromAsset);
Add("ROOT_ROTATIONS_FROM_CLASS_CDO: " + rootRotationsFromClassCdo);
Add("ROOT_ROTATIONS_UNRESOLVED: " + rootRotationsUnresolved);
Add("CONTROL_COORDINATE_CHECK: " + (controlCoordinateMatches ? "PASS" : "FAIL"));
if (missingIds.Count > 0)
    Add("NOT_FOUND_IDS: " + string.Join(", ", missingIds));
Add("NOT_FOUND_SCOPE: provider.Files after normal mounting plus manual probe of Unloaded VFS readers with directory indexes only when the exact container EncryptionKeyGuid exists in AES_Key.txt and passes TestAesKey; readers with missing mappings or without directory indexes cannot be searched by package path.");
Add("ROTATION_SCOPE: asset property was used when serialized; otherwise the class default object was inspected when CUE4Parse exposed a CDO reference. Missing rotation remains unresolved when no CDO reference is available.");
Add("MAPID_SCOPE: recursively searched every serialized export property for a MapID field; absence is reported per asset.");
Add("COMPANION_CSV: " + csvPath);
Add("COMPANION_JSON: " + jsonPath);
Add("REPORT: " + reportPath);
Add("END OF BATCH RECON");

Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
File.WriteAllText(csvPath, csv.ToString(), new UTF8Encoding(false));
File.WriteAllText(jsonPath, allExports.ToString(Formatting.Indented), new UTF8Encoding(false));
File.WriteAllText(reportPath, report.ToString(), new UTF8Encoding(false));

Console.WriteLine("SAFE_PUZZLE_BATCH_RECON_COMPLETE=True");
Console.WriteLine("SAFE_IDS_TOTAL=" + safeIds.Length);
Console.WriteLine("SAFE_IDS_FOUND=" + foundIds.Count);
Console.WriteLine("SAFE_IDS_NOT_FOUND=" + missingIds.Count);
Console.WriteLine("PACKAGE_MATCHES=" + packageMatchCount);
Console.WriteLine("EXPORTS=" + exportCount);
Console.WriteLine("CONTROL_COORDINATE_CHECK=" + (controlCoordinateMatches ? "PASS" : "FAIL"));
Console.WriteLine("UNLOADED_VFS_BEFORE_DEEP_AUDIT=" + unloadedReadersBeforeDeepAudit.Length);
Console.WriteLine("DEEP_AUDIT_MANUAL_MOUNTS=" + manualReaderMounts);
Console.WriteLine("DEEP_AUDIT_EXACT_GUID_AES_KEY_TESTS=" + testedAesKeyPairs);
Console.WriteLine("DEEP_AUDIT_READERS_WITHOUT_AES_MAPPING=" + unloadedNoAesMapping);
Console.WriteLine("DEEP_AUDIT_UNIQUE_MISSING_AES_GUIDS=" + unloadedGuidsMissingMapping.Count);
Console.WriteLine("REPORT=" + reportPath);
Console.WriteLine("CSV=" + csvPath);
Console.WriteLine("JSON=" + jsonPath);

return controlCoordinateMatches ? 0 : 2;

static JToken? FindPropertyValue(JToken? token, string name)
{
    if (token is not JObject obj)
        return null;
    return obj.Properties().FirstOrDefault(property => property.Name.Equals(name, StringComparison.OrdinalIgnoreCase))?.Value;
}

static IEnumerable<JProperty> EnumerateProperties(JToken token)
{
    if (token is JObject obj)
    {
        foreach (var property in obj.Properties())
        {
            yield return property;
            foreach (var child in EnumerateProperties(property.Value))
                yield return child;
        }
    }
    else if (token is JArray array)
    {
        foreach (var item in array)
        {
            foreach (var child in EnumerateProperties(item))
                yield return child;
        }
    }
}

static string Scalar(JToken? token)
{
    if (token is null || token.Type is JTokenType.Null or JTokenType.Undefined)
        return "";
    return token.ToString(Formatting.None);
}

static string VectorText(JToken? token)
{
    if (token is not JObject obj)
        return "MISSING";
    return "(" + Scalar(FindPropertyValue(obj, "X")) + ", " +
           Scalar(FindPropertyValue(obj, "Y")) + ", " +
           Scalar(FindPropertyValue(obj, "Z")) + ")";
}

static string RotatorText(JToken? token)
{
    if (token is not JObject obj)
        return "MISSING";
    return "(Pitch " + Scalar(FindPropertyValue(obj, "Pitch")) +
           ", Yaw " + Scalar(FindPropertyValue(obj, "Yaw")) +
           ", Roll " + Scalar(FindPropertyValue(obj, "Roll")) + ")";
}

static (double X, double Y, double Z)? ReadVector(JToken? token)
{
    if (token is not JObject obj)
        return null;
    if (!TryNumber(FindPropertyValue(obj, "X"), out var x) ||
        !TryNumber(FindPropertyValue(obj, "Y"), out var y) ||
        !TryNumber(FindPropertyValue(obj, "Z"), out var z))
        return null;
    return (x, y, z);
}

static bool TryNumber(JToken? token, out double value) =>
    double.TryParse(Scalar(token), NumberStyles.Float, CultureInfo.InvariantCulture, out value);

static string CsvEscape(string value)
{
    if (value.Contains(',') || value.Contains('"') || value.Contains('\n') || value.Contains('\r'))
        return "\"" + value.Replace("\"", "\"\"") + "\"";
    return value;
}

static string NormalizePath(string path) => Path.GetFullPath(path);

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
