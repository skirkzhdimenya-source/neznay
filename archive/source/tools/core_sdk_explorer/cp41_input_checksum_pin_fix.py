#!/usr/bin/env python3
import hashlib
import pathlib
import sys

if len(sys.argv) != 2:
    raise SystemExit("USAGE=python3 cp41_input_checksum_pin_fix.py <expanded_cp41_source.py>")

path = pathlib.Path(sys.argv[1])
source = path.read_bytes()
old = b"a2b7526b53b03c497dd253e65c09ad53362883c933219f14fdc842308e39478"
new = b"a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
if source.count(old) != 1:
    raise SystemExit(f"CP41_PIN_PATCH_REFUSED occurrences={source.count(old)}")
patched = source.replace(old, new)
compile(patched.decode("utf-8"), str(path), "exec")
digest = hashlib.sha256(patched).hexdigest()
expected = "d81d8be3757cb04ca1171d8e04e2666eca5541d52698e5489090db8bc3afb2c8"
if digest != expected:
    raise SystemExit(f"CP41_PIN_PATCH_HASH_MISMATCH sha256={digest}")
path.write_bytes(patched)
print("CP41_PIN_PATCH=PASS")
print(f"CP41_EFFECTIVE_SOURCE_SHA256={digest}")
print(f"CP41_EFFECTIVE_SOURCE_BYTES={len(patched)}")
