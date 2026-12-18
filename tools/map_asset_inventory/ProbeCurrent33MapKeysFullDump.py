from pathlib import Path
from Crypto.Cipher import AES
import mmap
import struct
import subprocess
import hashlib
import getpass
import re

ROOT = Path.home() / "Library/Containers/com.elementagames.silverpalace.apple/Data/Documents/SilverPalace/PersistentDownloadDir/Paks"
CORE = Path.home() / "sp.multikey.core"
MANIFEST = Path("/tmp/SilverPalace_Current33_MapKeyCandidates.tsv")
REPORT = Path("/tmp/SilverPalace_Current33_MapKeyProbe.txt")
CHUNK = 64 * 1024 * 1024
USER = getpass.getuser()
META = Path("/tmp/SilverPalace_Current33_CoreCapture.txt")
EXPECTED_CONTENT_ROOT = "Normal-1.0.0.33-001"

TARGETS = [
    ("A-M", "Normal-1.0.0.33-001", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient_20_p.utoc"),
    ("N-Z", "Normal-1.0.0.33-001", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient_20_p.utoc"),
    ("0-1", "Normal-1.0.0.33-001", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient_20_p.utoc"),
    ("6-7", "Normal-1.0.0.33-001", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient_20_p.utoc"),
    ("8-9", "Normal-1.0.0.33-001", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient_20_p.utoc"),
]

def guid_memory_bytes(guid):
    words = [int(guid[i:i+8], 16) for i in range(0, 32, 8)]
    return struct.pack("<4I", *words)

def load_target(label, folder, filename):
    path = ROOT / folder / filename
    if not path.is_file():
        raise FileNotFoundError(path)

    d = path.read_bytes()
    if len(d) < 144 or d[16] != 7:
        raise ValueError(f"Unexpected TOC header: {path.name}")

    hsize, entries, blocks, block_entry_size, mcount, mlen, block_size, dirsize, partitions = struct.unpack_from("<9I", d, 20)
    flags = d[80]
    if hsize != 144 or (flags & 0x0A) != 0x0A or (flags & 0x04):
        raise ValueError(f"Unexpected TOC flags/header: {path.name}")
    if block_entry_size != 12 or dirsize < 16 or dirsize % 16:
        raise ValueError(f"Unexpected Directory Index layout: {path.name}")

    seeds = struct.unpack_from("<I", d, 84)[0]
    nohash = struct.unpack_from("<I", d, 96)[0]
    off = hsize + entries * 12 + entries * 10
    off += seeds * 4 + nohash * 4
    off += blocks * block_entry_size + mcount * mlen
    if off + dirsize > len(d):
        raise ValueError(f"Directory Index outside TOC: {path.name}")

    guid = "".join(f"{x:08X}" for x in struct.unpack_from("<4I", d, 0x40))
    return {
        "label": label,
        "guid": guid,
        "raw_guid": guid_memory_bytes(guid),
        "name": filename,
        "path": str(path),
        "first": d[off:off+16],
    }

def valid_key(key, target):
    try:
        p = AES.new(key, AES.MODE_ECB).decrypt(target["first"])
        n = struct.unpack_from("<i", p)[0]
        if not 3 <= n <= 2048:
            return False
        if p[4:7] not in (b"../", b"..\\", b"/"):
            return False
        sample = p[4:16].split(b"\0", 1)[0]
        return len(sample) >= 3 and all(32 <= x < 127 for x in sample)
    except Exception:
        return False

def stage_candidate(target, key, absolute_offset):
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
        raise RuntimeError(
            f"Keychain staging failed for {target['label']} "
            f"{fingerprint}: {(result.stderr or result.stdout).strip()}"
        )
    return {
        "target": target,
        "fingerprint": fingerprint,
        "service": service,
        "offset": absolute_offset,
    }

if not CORE.is_file():
    raise SystemExit("Existing dump not found: " + str(CORE))
dump_size = CORE.stat().st_size
if not META.is_file():
    raise SystemExit(
        "Fresh current-build capture metadata is missing. "
        "Run CaptureCurrent33Core.sh first. No scan performed."
    )

metadata = META.read_text(encoding="utf-8", errors="replace")
expected_bytes_match = re.search(r"(?m)^CoreBytes=(\\d+)$", metadata)
core_path_match = re.search(r"(?m)^CorePath=(.+)$", metadata)
content_root_match = re.search(r"(?m)^CaptureVersion=(.+)$", metadata)

if not expected_bytes_match or int(expected_bytes_match.group(1)) != dump_size:
    raise SystemExit("Core size does not match the fresh capture metadata. No scan performed.")
if not core_path_match or Path(core_path_match.group(1)).resolve() != CORE.resolve():
    raise SystemExit("Core path does not match the fresh capture metadata. No scan performed.")
if not content_root_match or content_root_match.group(1).strip() != EXPECTED_CONTENT_ROOT:
    raise SystemExit("Capture metadata is not for content version 1.0.0.33. No scan performed.")
if EXPECTED_CONTENT_ROOT + "/" not in metadata:
    raise SystemExit("Capture metadata does not list open files from the .33 content root. No scan performed.")

targets = [load_target(*item) for item in TARGETS]
by_raw_guid = {t["raw_guid"]: t for t in targets}
alternation = b"|".join(re.escape(t["raw_guid"]) for t in targets)
pattern = re.compile(b"(?=(" + alternation + b")(.{32}))", re.DOTALL)

candidates = {t["guid"]: {} for t in targets}
occurrences = {t["guid"]: 0 for t in targets}
valid_hits = 0
blocks = (dump_size + CHUNK - 1) // CHUNK

print("SILVER PALACE CURRENT 1.0.0.33 FULL-DUMP TARGETED GUID SCAN")
print("==========================================================")
print("Existing dump:", CORE)
print("Bytes:", dump_size)
print("Targets:", len(targets))
print("Scan blocks:", blocks)
print("Search method: exact adjacent GUID followed by 32 bytes")
print("No key bytes are printed or written to files.")
print("The dump is opened read-only.")
print("", flush=True)

with open(CORE, "rb") as f:
    block_index = 0
    start = 0
    while start < dump_size:
        read_length = min(CHUNK + 47, dump_size - start)
        f.seek(start)
        data = f.read(read_length)
        primary_length = min(CHUNK, dump_size - start)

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
            if fingerprint not in candidates[target["guid"]]:
                item = stage_candidate(target, key, start + match.start() + 16)
                candidates[target["guid"]][fingerprint] = item
                print(
                    "CANDIDATE:",
                    target["label"],
                    "| offset:", item["offset"],
                    "| fingerprint:", fingerprint,
                    "| exact adjacent GUID: YES",
                    "| staged in candidate Keychain: YES",
                    flush=True
                )

        block_index += 1
        if block_index % 8 == 0 or start + primary_length >= dump_size:
            print(
                f"Progress: {min(start + primary_length, dump_size):,}/{dump_size:,} bytes "
                f"({100 * min(start + primary_length, dump_size) / dump_size:.1f}%)",
                flush=True
            )
        start += primary_length

manifest_lines = [
    "GUID\tLabel\tContainerPath\tFingerprint\tOffset\tSource\tGuidAdjacent\tKeychainService"
]
report_lines = [
    "SILVER PALACE CURRENT 1.0.0.33 FULL-DUMP GUID-ADJACENT PROBE",
    "============================================================",
    f"Existing dump: {CORE}",
    f"Dump bytes: {dump_size}",
    f"Read-only full-dump scan blocks: {blocks}",
    "Search: exact target FGuid bytes immediately followed by 32 key bytes.",
    "Only candidates passing the encrypted Directory Index first-block check are staged.",
    "No AES key bytes are printed or written to files.",
    "All hits still require isolated CUE4Parse exact-UTOC mount validation.",
    "",
]

for target in targets:
    items = sorted(
        candidates[target["guid"]].values(),
        key=lambda x: x["offset"]
    )
    report_lines.append(
        f"{target['label']} | {target['guid']} | "
        f"GUID occurrences={occurrences[target['guid']]} | "
        f"valid candidates={len(items)} | {target['name']}"
    )
    for item in items:
        manifest_lines.append(
            "\t".join([
                item["target"]["guid"],
                item["target"]["label"],
                item["target"]["path"],
                item["fingerprint"],
                str(item["offset"]),
                "full-dump-guid-adjacent",
                "YES",
                item["service"],
            ])
        )
        report_lines.append(
            f"  {item['fingerprint']} | offset={item['offset']} | "
            "source=full-dump-guid-adjacent | staged-in-Keychain=YES"
        )
    if not items:
        report_lines.append("  NOT FOUND in the complete existing dump.")
    report_lines.append("")

MANIFEST.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
REPORT.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
print("\n".join(report_lines))
print("Manifest:", MANIFEST)
print("Report:", REPORT)

try:
    subprocess.run(["pbcopy"], input=REPORT.read_text(), text=True, check=True)
    print("REPORT COPIED TO CLIPBOARD")
except Exception:
    print("Clipboard copy unavailable")
