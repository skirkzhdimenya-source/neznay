from pathlib import Path
from Crypto.Cipher import AES
import hashlib
import getpass
import re
import struct
import subprocess
from datetime import datetime

ROOT = Path.home() / "Library/Containers/com.elementagames.silverpalace.apple/Data/Documents/SilverPalace/PersistentDownloadDir/Paks"
CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
EXPECTED_CORE_BYTES = 11599642624
EXPECTED_CORE_MTIME_NS = 1798125447057859436
REPORT = Path("/tmp/SilverPalace_Current41_MapKeyProbe.txt")
MANIFEST = Path("/tmp/SilverPalace_Current41_MapKeyProbe.tsv")
CHUNK = 64 * 1024 * 1024
USER = getpass.getuser()

TARGETS = [
    ("41_A-M", "Normal-1.0.0.41-001", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient_28_p.utoc", "72B3BBDD40ED34134CAB1DA084CD4D95", "TARGET"),
    ("41_N-Z", "Normal-1.0.0.41-001", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient_28_p.utoc", "A6CDE2284C9B60199E04B5A13D9CBAFB", "TARGET"),
    ("41_CharBoss", "Normal-1.0.0.41-001", "pakchunk19d-artrescharresboss-iosclient_28_p.utoc", "43EB47C64860D9EC987F15914DBBF30F", "TARGET"),
    ("41_Effect", "Normal-1.0.0.41-001", "pakchunk21-artreseffectres-iosclient_28_p.utoc", "AD675994464D990581BC3F81C0BB25E8", "TARGET"),
    ("41_OpenWorldArt", "Normal-1.0.0.41-001", "pakchunk27ab-artresenvopenworldstaticmeshpoiitoq-iosclient_28_p.utoc", "A1A82A4348D6E0B27826B9B5A8F2A244", "TARGET"),
    ("41_Anim", "Normal-1.0.0.41-001", "pakchunk30-artresanimresftohsplit04-iosclient_28_p.utoc", "648FD06D41CDBCE92E81A39B21BA3AD6", "TARGET"),
    ("41_EnvRes", "Normal-1.0.0.41-001", "pakchunk31-artresenvres-iosclient_28_p.utoc", "9A7B989949B63C18EED7739D2B8D0624", "TARGET"),
    ("41_ArtSplit", "Normal-1.0.0.41-001", "pakchunk39-artressplit01-iosclient_28_p.utoc", "55BC05EA4582D2D982AD6AB9762C8482", "TARGET"),
    ("41_Audio", "Normal-1.0.0.41-001", "pakchunk41-audio-iosclient_28_p.utoc", "DDFE58F34B128E22EC46EAA4A8B2E272", "TARGET"),
    ("41_Map_0-1", "Normal-1.0.0.41-001", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient_28_p.utoc", "5AFB2875476D4FB51BFCF08044D59E0F", "TARGET"),
    ("41_Map_6-7", "Normal-1.0.0.41-001", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient_28_p.utoc", "80423EF74A81F1A659F112A89FAB84D1", "TARGET"),
    ("41_Map_8-9", "Normal-1.0.0.41-001", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient_28_p.utoc", "A8D55E1B44AF637DE446BABD1DDC22B0", "TARGET"),
    ("31_Anim", "Normal-1.0.0.31-001", "pakchunk30-artresanimresftohsplit04-iosclient_19_p.utoc", "603467904A34A9FAFD80DAB7D9731852", "CONTROL"),
    ("31_OpenWorldArt", "Normal-1.0.0.31-001", "pakchunk27ab-artresenvopenworldstaticmeshpoiitoq-iosclient_19_p.utoc", "77AEE6304AEDC73CA88290A016E6E296", "CONTROL"),
    ("31_Effect", "Normal-1.0.0.31-001", "pakchunk21-artreseffectres-iosclient_19_p.utoc", "FAD56DFB47FD30DF45F28E81824A06AF", "CONTROL"),
    ("31_Audio", "Normal-1.0.0.31-001", "pakchunk41-audio-iosclient_19_p.utoc", "FE83DC8D45947AD95D7606A8192B5CB4", "CONTROL"),
]

def guid_memory_bytes(guid):
    words = [int(guid[i:i + 8], 16) for i in range(0, 32, 8)]
    return struct.pack("<4I", *words)

def load_target(label, folder, filename, expected_guid, role):
    path = ROOT / folder / filename
    pak_path = path.with_suffix(".pak")
    if not path.is_file():
        raise FileNotFoundError(path)
    if not pak_path.is_file():
        raise FileNotFoundError(pak_path)
    data = path.read_bytes()
    if len(data) < 144 or data[16] != 7:
        raise ValueError(f"Unexpected UTOC header: {path}")
    hsize, entries, blocks, block_entry_size, mcount, mlen, block_size, dirsize, partitions = struct.unpack_from("<9I", data, 20)
    flags = data[80]
    if hsize != 144 or (flags & 0x0A) != 0x0A or (flags & 0x04):
        raise ValueError(f"Unexpected UTOC flags/header: {path}")
    if block_entry_size != 12 or dirsize < 16 or dirsize % 16:
        raise ValueError(f"Unexpected Directory Index layout: {path}")
    seeds = struct.unpack_from("<I", data, 84)[0]
    nohash = struct.unpack_from("<I", data, 96)[0]
    offset = hsize + entries * 12 + entries * 10
    offset += seeds * 4 + nohash * 4
    offset += blocks * block_entry_size + mcount * mlen
    if offset + dirsize > len(data):
        raise ValueError(f"Directory Index outside UTOC: {path}")
    actual_guid = "".join(f"{x:08X}" for x in struct.unpack_from("<4I", data, 0x40))
    if actual_guid != expected_guid:
        raise ValueError(f"GUID mismatch for {path.name}: expected={expected_guid} actual={actual_guid}")
    return {
        "label": label,
        "role": role,
        "guid": actual_guid,
        "raw_guid": guid_memory_bytes(actual_guid),
        "path": str(path),
        "first": data[offset:offset + 16],
    }

def valid_key(key, target):
    try:
        plain = AES.new(key, AES.MODE_ECB).decrypt(target["first"])
        length = struct.unpack_from("<i", plain)[0]
        if not 3 <= length <= 2048:
            return False
        if plain[4:7] not in (b"../", b"..\\") and plain[4:5] != b"/":
            return False
        sample = plain[4:16].split(b"\0", 1)[0]
        return len(sample) >= 3 and all(32 <= value < 127 for value in sample)
    except Exception:
        return False

def stage_candidate(target, key, key_offset):
    fingerprint = hashlib.sha256(key).hexdigest()[:16]
    service = f"SilverPalace-Candidate-IoStore-{target['guid']}-{fingerprint}"
    result = subprocess.run(
        [
            "/usr/bin/security", "add-generic-password", "-U",
            "-a", USER, "-s", service, "-w", key.hex()
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout or "unknown Keychain error").strip()
        raise RuntimeError(f"Keychain staging failed for {target['label']}: {message}")
    return {
        "target": target,
        "fingerprint": fingerprint,
        "service": service,
        "offset": key_offset,
    }

if not CORE.is_file():
    raise SystemExit("Existing core not found: " + str(CORE))
core_size = CORE.stat().st_size
if core_size != EXPECTED_CORE_BYTES:
    raise SystemExit(
        f"1.0.0.41 core size mismatch: expected={EXPECTED_CORE_BYTES} actual={core_size}. No scan performed."
    )
core_mtime_ns = CORE.stat().st_mtime_ns
if core_mtime_ns != EXPECTED_CORE_MTIME_NS:
    raise SystemExit(
        f"1.0.0.41 core mtime mismatch: expected={EXPECTED_CORE_MTIME_NS} actual={core_mtime_ns}. No scan performed."
    )

targets = []
unavailable_controls = []
for item in TARGETS:
    label, folder, filename, expected_guid, role = item
    utoc_path = ROOT / folder / filename
    pak_path = utoc_path.with_suffix(".pak")
    if role == "CONTROL" and (not utoc_path.is_file() or not pak_path.is_file()):
        unavailable_controls.append(label)
        continue
    targets.append(load_target(*item))
if len([target for target in targets if target["role"] == "TARGET"]) != 12:
    raise SystemExit("One or more 1.0.0.41 target UTOC/PAK pairs are missing. No scan performed.")
by_raw_guid = {target["raw_guid"]: target for target in targets}
alternation = b"|".join(re.escape(target["raw_guid"]) for target in targets)
pattern = re.compile(b"(?=(" + alternation + b")(.{32}))", re.DOTALL)
candidates = {target["guid"]: {} for target in targets}
occurrences = {target["guid"]: 0 for target in targets}
read_bytes = 0
valid_hits = 0
keychain_failures = []

print("SILVER PALACE 1.0.0.41 AES KEY SEARCH")
print("====================================")
print("CORE=" + str(CORE))
print("CORE_BYTES=" + str(core_size))
print("CORE_MTIME_NS=" + str(core_mtime_ns))
print("CORE_VERSION=1.0.0.41")
print("CORE_MTIME=" + datetime.fromtimestamp(CORE.stat().st_mtime).astimezone().isoformat())
print("NEW_CORE_CAPTURE=NO")
print("CORE_ACCESS=READ_ONLY")
print("TARGET_UTOCS=12")
print("KNOWN_1.0.0.31_POSITIVE_CONTROLS=4")
print("METHOD=exact FGuid bytes immediately followed by 32 candidate key bytes")
print("VALIDATION=AES-256-ECB decryption of the target UTOC first Directory Index block")
print("KEY_BYTES_PRINTED=NO")
print("", flush=True)

with open(CORE, "rb") as source:
    block_index = 0
    start = 0
    while start < core_size:
        read_length = min(CHUNK + 47, core_size - start)
        source.seek(start)
        data = source.read(read_length)
        primary_length = min(CHUNK, core_size - start)
        for match in pattern.finditer(data):
            if match.start() >= primary_length:
                break
            raw_guid = match.group(1)
            target = by_raw_guid.get(raw_guid)
            if target is None:
                continue
            occurrences[target["guid"]] += 1
            key = match.group(2)
            if not valid_key(key, target):
                continue
            valid_hits += 1
            fingerprint = hashlib.sha256(key).hexdigest()[:16]
            if fingerprint in candidates[target["guid"]]:
                continue
            try:
                item = stage_candidate(target, key, start + match.start() + 16)
                candidates[target["guid"]][fingerprint] = item
                print(
                    "VALID_CANDIDATE=" + target["label"]
                    + " | ROLE=" + target["role"]
                    + " | KEY_OFFSET=" + str(item["offset"])
                    + " | FINGERPRINT=" + fingerprint
                    + " | KEYCHAIN=STAGED",
                    flush=True,
                )
            except Exception as exc:
                keychain_failures.append(f"{target['label']}: {exc}")
                print("KEYCHAIN_STAGE_ERROR=" + target["label"] + " | " + str(exc), flush=True)
        block_index += 1
        read_bytes = min(start + primary_length, core_size)
        if block_index % 8 == 0 or read_bytes >= core_size:
            print(
                f"PROGRESS={read_bytes}/{core_size} ({100 * read_bytes / core_size:.1f}%)",
                flush=True,
            )
        start += primary_length

manifest = [
    "GUID\tROLE\tLABEL\tUTOC_PATH\tFINGERPRINT\tKEY_OFFSET\tSOURCE\tKEYCHAIN_SERVICE"
]
report = [
    "SILVER PALACE 1.0.0.41 AES KEY SEARCH",
    "====================================",
    f"Generated: {datetime.now().astimezone().isoformat()}",
    f"Core: {CORE}",
    f"Core bytes: {core_size}",
    f"Core mtime ns: {core_mtime_ns}",
    "Core build identity: 1.0.0.41 from archived U4 runtime report",
    f"Core mtime: {datetime.fromtimestamp(CORE.stat().st_mtime).astimezone().isoformat()}",
    "Core access: read-only",
    "New core capture: NO",
    "Key bytes printed or written to files: NO",
    "Search: exact target FGuid bytes immediately followed by 32 candidate key bytes.",
    "Validation: AES-256-ECB decryption of each target's first Directory Index block.",
    "",
]
for target in targets:
    items = sorted(candidates[target["guid"]].values(), key=lambda item: item["offset"])
    report.append(
        f"{target['role']} | {target['label']} | GUID={target['guid']} | "
        f"GUID occurrences={occurrences[target['guid']]} | valid candidates={len(items)} | "
        f"UTOC={target['path']}"
    )
    for item in items:
        manifest.append("\t".join([
            item["target"]["guid"],
            item["target"]["role"],
            item["target"]["label"],
            item["target"]["path"],
            item["fingerprint"],
            str(item["offset"]),
            "existing-core-guid-adjacent",
            item["service"],
        ]))
        report.append(
            f"  FINGERPRINT={item['fingerprint']} | KEY_OFFSET={item['offset']} | "
            f"KEYCHAIN_SERVICE={item['service']}"
        )
    if not items:
        report.append("  NO_VALID_KEY_CANDIDATE_IN_EXISTING_CORE")
    report.append("")

control_targets = [target for target in targets if target["role"] == "CONTROL"]
missing_controls = [target["label"] for target in control_targets if not candidates[target["guid"]]]
target_results = [
    (target, len(candidates[target["guid"]]))
    for target in targets if target["role"] == "TARGET"
]
target_hits = [(target["label"], count) for target, count in target_results if count]
stage_status = "PASS" if not keychain_failures else "FAIL"
control_status = "NOT_REQUIRED"
report.extend([
    f"CORE_BYTES_EXPECTED={EXPECTED_CORE_BYTES}",
    f"CORE_BYTES_ACTUAL={core_size}",
    f"TOTAL_GUID_OCCURRENCES={sum(occurrences.values())}",
    f"TOTAL_VALID_KEY_HITS={valid_hits}",
    f"31_POSITIVE_CONTROL_FILES_AVAILABLE={len(control_targets)}/{4}",
    f"31_POSITIVE_CONTROLS_FOUND={len(control_targets) - len(missing_controls)}/{len(control_targets)}",
    "31_POSITIVE_CONTROL_FILES_UNAVAILABLE=" + (",".join(unavailable_controls) if unavailable_controls else "NONE"),
    "31_POSITIVE_CONTROL_KEYS_NOT_FOUND=" + (",".join(missing_controls) if missing_controls else "NONE"),
    f"KEYCHAIN_STAGING={stage_status}",
    f"41_TARGET_GUIDS_WITH_VALID_KEYS={len(target_hits)}/12",
    "41_TARGETS_WITH_VALID_KEYS=" + (",".join(label for label, count in target_hits) if target_hits else "NONE"),
    "41_TARGET_GUIDS_WITHOUT_VALID_KEYS=" + (",".join(target["label"] for target, count in target_results if not count)),
    "SEARCH_ACCEPTANCE=" + ("PASS" if stage_status == "PASS" else "FAIL"),
    "INTERPRETATION=No .41 key is concluded absent from the game; a negative result only means no matching valid GUID-adjacent key was found in this exact existing core.",
])
REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
MANIFEST.write_text("\n".join(manifest) + "\n", encoding="utf-8")
print("\n".join(report))
print("REPORT=" + str(REPORT))
print("MANIFEST=" + str(MANIFEST))
if stage_status != "PASS":
    raise SystemExit(3)
