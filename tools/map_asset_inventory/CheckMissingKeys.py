#!/usr/bin/env python3
import hashlib
import re
import subprocess
from pathlib import Path

TARGETS = [
    ("84A55B6B46DAB9648C5683A2D599D1A1", "main-map A-M current patch"),
    ("2BFCDB0E480E819DBAB850BC5A6DCA58", "main-map N-Z current patch"),
    ("4F03C3784F88EBBFF5E3B394E0AB3036", "main-map 0-1 current patch"),
    ("39385EBC4446E9C66C70D4982C98DF00", "main-map 6-7 current patch"),
    ("40588EEA478A80BEF4C2808F145AF0D6", "main-map 8-9 current patch"),
    ("E26C9CCC46842AE7CCA6429A76D01712", "boss assets"),
    ("9F5AECBD48D9CB75366BAE8A7112627D", "effect assets"),
    ("37866CFC47150995B7423487A04AF9E9", "open-world static mesh POI I-Q older patch"),
    ("1EA6E17A4B08A5D7D221BBB1C79C19C0", "open-world static mesh POI I-Q current patch"),
    ("BF7360B0442EE6D1C8139BA6455AFB3F", "open-world static mesh POI Q-Z"),
    ("3455B7BA4BBC2BC46365C39BE37765EB", "open-world static mesh older patch"),
    ("7A5F6F8C438331A330AF86AE8F6BECB9", "animation resources"),
    ("4692F5C54D3760690E1858A901661529", "audio resources"),
    ("5BF421C841BA87C65DBED184FC4E0756", "extra resources"),
]

KEY_FILE = Path("/tmp/SilverPalace_AES_Key_All342.txt")
known = set()
if KEY_FILE.is_file():
    for line in KEY_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*([0-9A-Fa-f]{32})\s*=\s*([0-9A-Fa-f]{64})\s*$", line)
        if m:
            known.add(m.group(1).upper())

lines = [
    "SILVER PALACE MISSING-GUID KEYCHAIN CHECK",
    "========================================",
    "Existing 342-key file found: " + ("YES" if KEY_FILE.is_file() else "NO"),
    "No AES key bytes are printed or written.",
    "",
]
for guid, label in TARGETS:
    service = "SilverPalace-IoStore-" + guid
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        value = result.stdout.strip()
        if result.returncode == 0 and re.fullmatch(r"[0-9A-Fa-f]{64}", value):
            fp = hashlib.sha256(bytes.fromhex(value)).hexdigest()[:16]
            state = "FOUND_VALID"
        elif result.returncode == 0:
            fp = "-"
            state = "FOUND_BUT_FORMAT_INVALID"
        else:
            fp = "-"
            err = (result.stderr or "").lower()
            state = "NO_RECORD" if ("could not be found" in err or "not found" in err) else "SECURITY_ERROR"
    except Exception as exc:
        fp = "-"
        state = "ERROR_" + type(exc).__name__
    lines.append(
        f"{guid} | keychain={state} | fingerprint={fp} | in_342_file={'YES' if guid in known else 'NO'} | {label}"
    )

report = "\n".join(lines) + "\n"
print(report)
try:
    subprocess.run(["pbcopy"], input=report, text=True, check=True)
    print("REPORT COPIED TO CLIPBOARD")
except Exception:
    print("Clipboard copy unavailable")
