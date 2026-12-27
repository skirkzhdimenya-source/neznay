#!/usr/bin/env python3
from pathlib import Path
from Crypto.Cipher import AES
import argparse
import base64
import csv
import hashlib
import multiprocessing
import os
import re
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
EXPECTED_CORE_BYTES = 11599642624
EXPECTED_CORE_MTIME_NS = 1798125447057859436
CANONICAL = ROOT / "archive/data/AES_Key.txt"
OUT_DIR = Path("/tmp/SilverPalace_Current41_AllKeyDiscovery")
CANDIDATES = OUT_DIR / "candidates.tsv"
SCAN_REPORT = OUT_DIR / "scan_report.txt"
VERIFIED = OUT_DIR / "verified.tsv"
MERGE_REPORT = OUT_DIR / "merge_report.txt"
CHUNK = 64 * 1024 * 1024
CONTEXT = 512
RAW_KEY_OFFSETS = tuple(range(16, 129, 8))
ASCII_KEY_OFFSETS = tuple(range(32, 145, 8))
BASE64_RE = re.compile(rb"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{43}=(?![A-Za-z0-9+/=])")
BASE64_UTF16_RE = re.compile(rb"(?:[A-Za-z0-9+/]\x00){43}=\x00")

PAK_ROOTS = [
    Path.home() / "Library/Containers/com.elementagames.silverpalace.apple/Data/Documents/SilverPalace/PersistentDownloadDir/Paks",
    Path.home() / "Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/cookeddata/silverpalace/content/paks",
]

def parse_key_file(path):
    if not path.is_file():
        raise RuntimeError("Canonical AES key file not found: " + str(path))
    mapping = {}
    malformed = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="strict").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.fullmatch(r"([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})", stripped)
        if not match:
            malformed.append(line_no)
            continue
        guid = match.group(1).upper()
        key_hex = match.group(2).upper()
        if guid in mapping:
            raise RuntimeError(f"Duplicate GUID in canonical key file at line {line_no}: {guid}")
        mapping[guid] = key_hex
    if malformed:
        raise RuntimeError("Malformed AES_Key.txt mapping lines: " + ",".join(map(str, malformed[:20])))
    if mapping.get("0" * 32) is None:
        raise RuntimeError("Canonical AES_Key.txt must retain exactly one zero-GUID Default mapping.")
    return mapping

def parse_utoc(path):
    data = path.read_bytes()
    if len(data) < 144 or data[16] != 7:
        return None
    hsize, entries, blocks, block_entry_size, mcount, mlen, block_size, dirsize, partitions = struct.unpack_from("<9I", data, 20)
    flags = data[80]
    if hsize != 144 or (flags & 0x0A) != 0x0A or (flags & 0x04):
        return None
    if block_entry_size != 12 or dirsize < 16 or dirsize % 16:
        return None
    seeds = struct.unpack_from("<I", data, 84)[0]
    nohash = struct.unpack_from("<I", data, 96)[0]
    offset = hsize + entries * 12 + entries * 10
    offset += seeds * 4 + nohash * 4
    offset += blocks * block_entry_size + mcount * mlen
    if offset + dirsize > len(data):
        return None
    guid = "".join(f"{word:08X}" for word in struct.unpack_from("<4I", data, 0x40))
    if guid == "0" * 32:
        return None
    return {
        "guid": guid,
        "raw_guid": struct.pack("<4I", *[int(guid[i:i + 8], 16) for i in range(0, 32, 8)]),
        "first": data[offset:offset + 16],
        "path": str(path.resolve()),
    }

def valid_directory_plaintext(plain):
    try:
        length = struct.unpack_from("<i", plain)[0]
        if not 3 <= length <= 2048:
            return False
        if plain[4:7] not in (b"../", b"..\\") and plain[4:5] != b"/":
            return False
        sample = plain[4:16].split(b"\0", 1)[0]
        return len(sample) >= 3 and all(32 <= value < 127 for value in sample)
    except Exception:
        return False

def valid_directory_key(key, target):
    try:
        cipher = AES.new(key, AES.MODE_ECB)
        return valid_directory_plaintext(cipher.decrypt(target["first"]))
    except Exception:
        return False

def decode_base64_token(token):
    try:
        value = base64.b64decode(token, validate=True)
        return value if len(value) == 32 else None
    except Exception:
        return None

def decode_base64_utf16_token(token):
    try:
        compact = token[::2]
        value = base64.b64decode(compact, validate=True)
        return value if len(value) == 32 else None
    except Exception:
        return None

_WORKER_FILE = None
_WORKER_RAW_PATTERN = None
_WORKER_ASCII_PATTERN = None
_WORKER_RAW_TO_GUID = None
_WORKER_TARGETS_BY_GUID = None
_WORKER_SEEN_BASE64_KEYS = None

def _initialize_scan_worker(core_path, raw_pattern_bytes, ascii_pattern_bytes, raw_to_guid, targets_by_guid):
    global _WORKER_FILE, _WORKER_RAW_PATTERN, _WORKER_ASCII_PATTERN
    global _WORKER_RAW_TO_GUID, _WORKER_TARGETS_BY_GUID, _WORKER_SEEN_BASE64_KEYS
    _WORKER_FILE = open(core_path, "rb", buffering=0)
    _WORKER_RAW_PATTERN = re.compile(raw_pattern_bytes)
    _WORKER_ASCII_PATTERN = re.compile(ascii_pattern_bytes, re.IGNORECASE)
    _WORKER_RAW_TO_GUID = raw_to_guid
    _WORKER_TARGETS_BY_GUID = targets_by_guid
    _WORKER_SEEN_BASE64_KEYS = set()

def _scan_one_chunk(job):
    start, primary_length, core_size = job
    read_start = max(0, start - CONTEXT)
    primary_start = start - read_start
    read_length = min(primary_start + primary_length + CONTEXT + 64, core_size - read_start)
    _WORKER_FILE.seek(read_start)
    data = _WORKER_FILE.read(read_length)
    primary_end = primary_start + primary_length

    candidates = {}
    raw_guid_hits = 0
    ascii_guid_hits = 0
    base64_tokens_seen = 0

    def save_candidate(guid, key, source, offset, target_path):
        key_hex = key.hex().upper()
        identity = (guid, key_hex)
        fingerprint = hashlib.sha256(key).hexdigest()[:16]
        if identity not in candidates:
            candidates[identity] = {
                "guid": guid,
                "key_hex": key_hex,
                "source": source,
                "offset": offset,
                "fingerprint": fingerprint,
                "utoc_path": target_path,
                "sources": {source},
            }
        else:
            candidates[identity]["sources"].add(source)

    def offer(guid, key, source, offset):
        if len(key) != 32:
            return
        for target in _WORKER_TARGETS_BY_GUID[guid]:
            if valid_directory_key(key, target):
                save_candidate(guid, key, source, offset, target["path"])
                return

    def offer_global_base64(key, source, offset):
        if len(key) != 32:
            return
        try:
            cipher = AES.new(key, AES.MODE_ECB)
        except Exception:
            return
        for guid in _WORKER_TARGETS_BY_GUID:
            for target in _WORKER_TARGETS_BY_GUID[guid]:
                if valid_directory_plaintext(cipher.decrypt(target["first"])):
                    save_candidate(guid, key, source, offset, target["path"])
                    break

    for match in _WORKER_RAW_PATTERN.finditer(data):
        pos = match.start()
        if pos < primary_start:
            continue
        if pos >= primary_end:
            break
        raw_guid = match.group(1)
        guid = _WORKER_RAW_TO_GUID.get(raw_guid)
        if guid is None:
            continue
        raw_guid_hits += 1
        for key_offset in RAW_KEY_OFFSETS:
            key_start = pos + key_offset
            if key_start + 32 <= len(data):
                offer(
                    guid,
                    data[key_start:key_start + 32],
                    f"aligned-memory+{key_offset}",
                    read_start + key_start,
                )

    for match in _WORKER_ASCII_PATTERN.finditer(data):
        pos = match.start()
        if pos < primary_start:
            continue
        if pos >= primary_end:
            break
        guid = match.group(1).decode("ascii").upper()
        if guid not in _WORKER_TARGETS_BY_GUID:
            continue
        ascii_guid_hits += 1
        for key_offset in ASCII_KEY_OFFSETS:
            key_start = pos + key_offset
            if key_start + 32 <= len(data):
                offer(
                    guid,
                    data[key_start:key_start + 32],
                    f"ascii-guid-memory+{key_offset}",
                    read_start + key_start,
                )

    base64_end = min(len(data), primary_end + 128)
    for token_match in BASE64_RE.finditer(data, max(0, primary_start - 1), base64_end):
        token_pos = token_match.start()
        if token_pos < primary_start:
            continue
        if token_pos >= primary_end:
            break
        base64_tokens_seen += 1
        decoded = decode_base64_token(token_match.group(0))
        if decoded is not None:
            identity = decoded.hex()
            if identity not in _WORKER_SEEN_BASE64_KEYS:
                _WORKER_SEEN_BASE64_KEYS.add(identity)
                offer_global_base64(decoded, "base64-global", read_start + token_pos)

    for token_match in BASE64_UTF16_RE.finditer(data, max(0, primary_start - 1), base64_end):
        token_pos = token_match.start()
        if token_pos < primary_start:
            continue
        if token_pos >= primary_end:
            break
        base64_tokens_seen += 1
        decoded = decode_base64_utf16_token(token_match.group(0))
        if decoded is not None:
            identity = decoded.hex()
            if identity not in _WORKER_SEEN_BASE64_KEYS:
                _WORKER_SEEN_BASE64_KEYS.add(identity)
                offer_global_base64(decoded, "base64-utf16-global", read_start + token_pos)

    return {
        "bytes_scanned": primary_length,
        "raw_guid_hits": raw_guid_hits,
        "ascii_guid_hits": ascii_guid_hits,
        "base64_tokens_seen": base64_tokens_seen,
        "candidates": list(candidates.values()),
    }

def default_worker_count():
    logical_cpus = os.cpu_count() or 2
    return min(6, max(1, logical_cpus - 2))

def main_scan(requested_workers=None):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT_DIR, 0o700)
    if not CORE.is_file():
        raise RuntimeError("Existing 1.0.0.41 core not found: " + str(CORE))
    core_stat = CORE.stat()
    if core_stat.st_size != EXPECTED_CORE_BYTES:
        raise RuntimeError(f"Core size mismatch: expected={EXPECTED_CORE_BYTES} actual={core_stat.st_size}; scan refused.")
    if core_stat.st_mtime_ns != EXPECTED_CORE_MTIME_NS:
        raise RuntimeError(f"Core mtime mismatch: expected={EXPECTED_CORE_MTIME_NS} actual={core_stat.st_mtime_ns}; scan refused.")

    known = parse_key_file(CANONICAL)
    all_utocs = []
    for root in PAK_ROOTS:
        if root.is_dir():
            all_utocs.extend(root.rglob("*.utoc"))
    all_utocs = sorted({path.resolve() for path in all_utocs if path.is_file()})
    targets_by_guid = {}
    malformed_utocs = 0
    encrypted_utocs = 0
    for path in all_utocs:
        try:
            target = parse_utoc(path)
        except Exception:
            malformed_utocs += 1
            continue
        if target is None:
            continue
        encrypted_utocs += 1
        if target["guid"] not in known:
            targets_by_guid.setdefault(target["guid"], []).append(target)

    guids = sorted(targets_by_guid)
    if not guids:
        raise RuntimeError("No encrypted non-zero UTOC GUIDs missing from AES_Key.txt were found in the searched Paks roots.")

    raw_to_guid = {}
    for guid in guids:
        raw = targets_by_guid[guid][0]["raw_guid"]
        raw_to_guid[raw] = guid
    raw_pattern_bytes = b"(?=(" + b"|".join(re.escape(raw) for raw in raw_to_guid) + b"))"
    ascii_pattern_bytes = (
        b"(?=(" + b"|".join(re.escape(guid.encode("ascii")) for guid in guids) + b"))"
    )

    jobs = [
        (start, min(CHUNK, core_stat.st_size - start), core_stat.st_size)
        for start in range(0, core_stat.st_size, CHUNK)
    ]
    workers = requested_workers if requested_workers is not None else default_worker_count()
    if workers < 1:
        raise RuntimeError("Worker count must be at least 1.")
    workers = min(workers, len(jobs))

    candidates = {}
    raw_guid_hits = 0
    ascii_guid_hits = 0
    base64_tokens_seen = 0
    scanned_bytes = 0
    started = time.time()

    print("SILVER PALACE 1.0.0.41 — PARALLEL FULL AES KEY DISCOVERY")
    print("CORE=" + str(CORE))
    print("CORE_BYTES=" + str(core_stat.st_size))
    print("CORE_MTIME_NS=" + str(core_stat.st_mtime_ns))
    print("CORE_ACCESS=READ_ONLY")
    print("NEW_CORE_CAPTURE=NO")
    print(f"UTOC_FILES_ENUMERATED={len(all_utocs)}")
    print(f"ENCRYPTED_NONZERO_UTOC_FILES={encrypted_utocs}")
    print(f"UNIQUE_MISSING_GUIDS={len(guids)}")
    print(f"CANONICAL_KEYS_ALREADY_PRESENT={len(known)}")
    print(f"CPU_LOGICAL_COUNT={os.cpu_count() or 0}")
    print(f"PARALLEL_WORKERS={workers}")
    print(f"CHUNK_SIZE_MIB={CHUNK // (1024 * 1024)}")
    print("SCAN_METHODS=all encrypted local UTOC GUIDs; raw-key windows at 8-byte offsets; ASCII GUID windows; global Base64/UTF-16LE key tokens")
    print("KEY_BYTES_ARE_NOT_PRINTED")
    print("", flush=True)

    context = multiprocessing.get_context("spawn")
    with context.Pool(
        processes=workers,
        initializer=_initialize_scan_worker,
        initargs=(
            str(CORE),
            raw_pattern_bytes,
            ascii_pattern_bytes,
            raw_to_guid,
            targets_by_guid,
        ),
    ) as pool:
        for index, result in enumerate(pool.imap_unordered(_scan_one_chunk, jobs, chunksize=1), 1):
            scanned_bytes += result["bytes_scanned"]
            raw_guid_hits += result["raw_guid_hits"]
            ascii_guid_hits += result["ascii_guid_hits"]
            base64_tokens_seen += result["base64_tokens_seen"]
            for item in result["candidates"]:
                identity = (item["guid"], item["key_hex"])
                if identity not in candidates:
                    candidates[identity] = item
                else:
                    candidates[identity]["sources"].update(item["sources"])
                    if item["offset"] < candidates[identity]["offset"]:
                        candidates[identity]["offset"] = item["offset"]
                        candidates[identity]["utoc_path"] = item["utoc_path"]
            if index % 8 == 0 or index == len(jobs):
                print(
                    f"PROGRESS={scanned_bytes}/{core_stat.st_size} "
                    f"({100.0 * scanned_bytes / core_stat.st_size:.1f}%) "
                    f"| QUICK_VALID_CANDIDATES={len(candidates)} "
                    f"| COMPLETED_CHUNKS={index}/{len(jobs)}",
                    flush=True,
                )

    rows = sorted(candidates.values(), key=lambda item: (item["guid"], item["offset"]))
    with CANDIDATES.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(["GUID", "KEY_HEX", "SOURCE", "OFFSET", "FINGERPRINT", "UTOC_PATH"])
        for item in rows:
            writer.writerow([
                item["guid"], item["key_hex"], "+".join(sorted(item["sources"])),
                item["offset"], item["fingerprint"], item["utoc_path"],
            ])
    os.chmod(CANDIDATES, 0o600)

    report = [
        "SILVER PALACE 1.0.0.41 — PARALLEL FULL AES KEY DISCOVERY",
        "=======================================================",
        "Core: ~/sp.multikey_1.0.0.41_full.core",
        f"Core bytes: {core_stat.st_size}",
        f"Core mtime ns: {core_stat.st_mtime_ns}",
        "Core access: read-only",
        "New core capture: NO",
        f"Worker processes: {workers}",
        f"Logical CPU count: {os.cpu_count() or 0}",
        f"Chunk size MiB: {CHUNK // (1024 * 1024)}",
        f"Chunks processed: {len(jobs)}",
        f"UTOC files enumerated: {len(all_utocs)}",
        f"Encrypted non-zero UTOC files: {encrypted_utocs}",
        f"Malformed/unreadable UTOCs: {malformed_utocs}",
        f"Unique encrypted GUIDs absent from canonical key file: {len(guids)}",
        f"Binary GUID occurrences: {raw_guid_hits}",
        f"ASCII GUID occurrences: {ascii_guid_hits}",
        f"Nearby base64 tokens inspected: {base64_tokens_seen}",
        f"Directory-index quick-valid candidate pairs: {len(rows)}",
        f"GUIDs with quick-valid candidates: {len({item['guid'] for item in rows})}",
        "",
        "Candidate key bytes are held only in a local mode-0600 temporary manifest for the CUE4Parse exact-UTOC validator.",
        "The scan report contains no AES key bytes.",
        "A candidate is not added to AES_Key.txt until CUE4Parse reports the exact UTOC mounted.",
        "",
        "Missing GUIDs with quick-valid candidates:",
    ]
    for guid in sorted({item["guid"] for item in rows}):
        choices = [item for item in rows if item["guid"] == guid]
        report.append(f"  {guid} | candidates={len(choices)} | " + ",".join(sorted({source for item in choices for source in item["sources"]})))
    report.extend([
        "",
        "All missing encrypted GUIDs:",
        *[f"  {guid} | UTOCs={len(targets_by_guid[guid])}" for guid in guids],
        "",
        f"Elapsed seconds: {time.time() - started:.1f}",
        f"Candidate manifest: {CANDIDATES}",
    ])
    SCAN_REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
    os.chmod(SCAN_REPORT, 0o600)
    print("\n".join(report))
    print("CANDIDATE_MANIFEST=" + str(CANDIDATES))
    print("SCAN_REPORT=" + str(SCAN_REPORT))

def display_utoc_path(value):
    full_path = Path(value).resolve()
    for root in PAK_ROOTS:
        try:
            return f"{root.name}/{full_path.relative_to(root.resolve())}"
        except ValueError:
            continue
    return full_path.name

def merge_verified():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    existing = parse_key_file(CANONICAL)
    if not VERIFIED.is_file():
        raise RuntimeError("CUE4Parse verified-key file is missing: " + str(VERIFIED))
    verified_rows = []
    with VERIFIED.open("r", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        required = {"GUID", "KEY_HEX", "SOURCE", "OFFSET", "FINGERPRINT", "UTOC_PATH"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise RuntimeError("Verified-key manifest has an unexpected header.")
        for row in reader:
            guid = row["GUID"].upper()
            key_hex = row["KEY_HEX"].upper()
            if not re.fullmatch(r"[0-9A-F]{32}", guid) or not re.fullmatch(r"[0-9A-F]{64}", key_hex):
                raise RuntimeError("Verified-key manifest contains malformed mapping data.")
            verified_rows.append(row)

    additions = []
    conflicts = []
    already_present = 0
    for row in verified_rows:
        guid = row["GUID"].upper()
        key_hex = row["KEY_HEX"].upper()
        if guid in existing:
            if existing[guid] == key_hex:
                already_present += 1
            else:
                conflicts.append(guid)
            continue
        existing[guid] = key_hex
        additions.append(row)

    if additions:
        with CANONICAL.open("a", encoding="utf-8", newline="\n") as output:
            if CANONICAL.stat().st_size and not CANONICAL.read_bytes().endswith(b"\n"):
                output.write("\n")
            output.write("\n# Silver Palace — additional keys recovered from the existing 1.0.0.41 full core\n")
            for row in additions:
                output.write(f"# Source: {row['SOURCE']}\n")
                output.write(f"# Dump offset: {row['OFFSET']}\n")
                output.write(f"# SHA-256 prefix: {row['FINGERPRINT']}\n")
                output.write("# CUE4Parse exact UTOC mount: PASS\n")
                output.write(f"# UTOC: {display_utoc_path(row['UTOC_PATH'])}\n")
                output.write(f"{row['GUID'].upper()} = {row['KEY_HEX'].lower()}\n\n")

    final_mapping = parse_key_file(CANONICAL)
    lines = [
        "SILVER PALACE 1.0.0.41 — VERIFIED AES KEY MERGE",
        "==============================================",
        f"Verified candidate rows: {len(verified_rows)}",
        f"New GUID mappings appended: {len(additions)}",
        f"Already-present identical mappings: {already_present}",
        f"Conflicting existing GUID mappings: {len(conflicts)}",
        f"Canonical AES key count after merge: {len(final_mapping)}",
        "Key bytes are not included in this report.",
        "All appended mappings passed CUE4Parse exact-UTOC mounting.",
        "",
        "New GUIDs:",
        *[f"  {row['GUID'].upper()} | {row['FINGERPRINT']} | {display_utoc_path(row['UTOC_PATH'])}" for row in additions],
        "",
        "Conflicts:",
        *[f"  {guid}" for guid in conflicts],
        "",
        "Canonical file: archive/data/AES_Key.txt",
    ]
    MERGE_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("MERGE_REPORT=" + str(MERGE_REPORT))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--merge-verified", action="store_true")
    parser.add_argument("--workers", type=int, default=None, help="Parallel worker processes (default: up to 6, leaving CPU capacity for macOS).")
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.merge_verified:
        merge_verified()
    else:
        main_scan(args.workers)
