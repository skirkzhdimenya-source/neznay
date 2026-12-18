from pathlib import Path
from Crypto.Cipher import AES
import numpy as np
import struct
import subprocess
import hashlib
import getpass
import re
import base64

ROOT = Path.home() / "Library/Containers/com.elementagames.silverpalace.apple/Data/Documents/SilverPalace/PersistentDownloadDir/Paks"
CORE = Path.home() / "sp.multikey.core"
SOURCE_REPORT = Path("/tmp/SilverPalace_MultiKeyScan.txt")
MANIFEST = Path("/tmp/SilverPalace_Current33_MapKeyCandidates.tsv")
REPORT = Path("/tmp/SilverPalace_Current33_MapKeyProbe.txt")
CHUNK = 64 * 1024 * 1024
USER = getpass.getuser()

TARGETS = [
    ("A-M", "Normal-1.0.0.33-001", "pakchunk10-mapswpsp_ow_main_a_to_m-iosclient_20_p.utoc"),
    ("N-Z", "Normal-1.0.0.33-001", "pakchunk11-mapswpsp_ow_main_n_to_z-iosclient_20_p.utoc"),
    ("0-1", "Normal-1.0.0.33-001", "pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient_20_p.utoc"),
    ("6-7", "Normal-1.0.0.33-001", "pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient_20_p.utoc"),
    ("8-9", "Normal-1.0.0.33-001", "pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient_20_p.utoc"),
]

HEX = re.compile(rb"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")
B64 = re.compile(rb"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{43}=(?![A-Za-z0-9+/=])")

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

def stage_candidate(target, key, absolute_offset, source, adjacent):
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
        "key": key,
        "fingerprint": fingerprint,
        "service": service,
        "offset": absolute_offset,
        "source": source,
        "adjacent": adjacent,
    }

if not CORE.is_file():
    raise SystemExit("Existing dump not found: " + str(CORE))
if not SOURCE_REPORT.is_file():
    raise SystemExit("Previous scan report not found: " + str(SOURCE_REPORT))
if CORE.stat().st_size != 11733532672:
    raise SystemExit("Existing dump size differs from the previously validated 11,733,532,672 bytes.")

targets = [load_target(*item) for item in TARGETS]
raw_guid_targets = {t["raw_guid"]: t for t in targets}

source_text = SOURCE_REPORT.read_text(errors="replace")
offsets = [
    int(x) for x in re.findall(
        r"\|\s*aligned-memory\s*\|\s*(\d+)\s*\|",
        source_text
    )
]
if not offsets:
    raise SystemExit("No previous aligned-memory offsets found in the prior scan report.")

blocks = sorted({x // CHUNK * CHUNK for x in offsets})
dump_size = CORE.stat().st_size
if any(x >= dump_size for x in blocks):
    raise SystemExit("Prior scan offsets do not match the retained dump.")

candidates = {t["guid"]: {} for t in targets}
scanned_candidates = 0

def consider_for_target(key, absolute_offset, source, adjacent):
    global scanned_candidates
    if len(key) != 32:
        return
    scanned_candidates += 1
    for target in targets:
        if not valid_key(key, target):
            continue
        fp = hashlib.sha256(key).hexdigest()[:16]
        if fp not in candidates[target["guid"]]:
            candidates[target["guid"]][fp] = stage_candidate(
                target, key, absolute_offset, source, adjacent
            )

for block_start in blocks:
    length = min(CHUNK, dump_size - block_start)
    print("Scanning prior block:", block_start, "length:", length, flush=True)

    with open(CORE, "rb") as f:
        f.seek(block_start)
        buf = f.read(length + 96)

    rows = len(buf) // 8
    if rows < 4:
        continue
    a = np.frombuffer(buf, dtype=np.uint8, count=rows * 8).reshape(rows, 8)
    good = (a != 0).sum(axis=1) >= 7
    m = rows - 3
    ok = good[:m] & good[1:m+1] & good[2:m+2] & good[3:m+3]

    adjacent_hits = 0
    for i in np.flatnonzero(ok):
        pos = int(i) * 8
        if pos < 16 or pos >= length or pos + 32 > len(buf):
            continue
        target = raw_guid_targets.get(buf[pos-16:pos])
        if target is None:
            continue
        key = buf[pos:pos+32]
        if valid_key(key, target):
            adjacent_hits += 1
            fp = hashlib.sha256(key).hexdigest()[:16]
            if fp not in candidates[target["guid"]]:
                candidates[target["guid"]][fp] = stage_candidate(
                    target, key, block_start + pos, "aligned-memory", "YES"
                )

    for pattern, source in ((HEX, "hex"), (B64, "base64")):
        for match in pattern.finditer(buf):
            if match.start() >= length:
                break
            try:
                key = bytes.fromhex(match.group().decode()) if source == "hex" else base64.b64decode(match.group())
            except Exception:
                continue
            if len(key) == 32:
                consider_for_target(key, block_start + match.start(), source, "NO")

    print("Exact adjacent GUID hits passing first-block check:", adjacent_hits, flush=True)

manifest_lines = [
    "GUID\tLabel\tContainerPath\tFingerprint\tOffset\tSource\tGuidAdjacent\tKeychainService"
]
report_lines = [
    "SILVER PALACE CURRENT 1.0.0.33 MAP KEY CANDIDATE PROBE",
    "====================================================",
    f"Existing dump: {CORE}",
    f"Dump bytes: {dump_size}",
    f"Dump modified: {__import__('datetime').datetime.fromtimestamp(CORE.stat().st_mtime).isoformat(sep=' ', timespec='seconds')}",
    f"Previous successful scan blocks checked: {len(blocks)}",
    "Search range is limited to those previously scanned 64-MiB block(s).",
    "No AES key bytes are printed or written to files.",
    "All hits below are candidates until isolated CUE4Parse mount validation.",
    "",
]

for target in targets:
    items = sorted(
        candidates[target["guid"]].values(),
        key=lambda x: (x["adjacent"] != "YES", x["source"] != "aligned-memory", x["offset"])
    )
    report_lines.append(
        f"{target['label']} | {target['guid']} | candidates={len(items)} | {target['name']}"
    )
    for item in items:
        manifest_lines.append(
            "\t".join([
                item["target"]["guid"],
                item["target"]["label"],
                item["target"]["path"],
                item["fingerprint"],
                str(item["offset"]),
                item["source"],
                item["adjacent"],
                item["service"],
            ])
        )
        report_lines.append(
            f"  {item['fingerprint']} | offset={item['offset']} | "
            f"source={item['source']} | adjacent-GUID={item['adjacent']} | "
            f"staged-in-Keychain=YES"
        )
    if not items:
        report_lines.append("  NOT FOUND in the tested prior memory block(s).")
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
