# Build Profiles

These JSON files are declarative content-build profiles consumed by
`build_detector.py`. They are data, not executable version branches.

## Two identity layers

1. **Executable identity** comes from the embedded Mach-O image in the core:
   executable basename, Mach-O UUID, CPU type, file type and preferred
   `__TEXT` base.
2. **Content-build identity** is a separate marker. It may change while the
   executable binary remains identical.

The reference cores for 1.0.0.31 and 1.0.0.41 have the same
`SilverPalaceClient` UUID (`149022eb5fdb350f8818f8ab7ae9daa0`), basename,
ARM64 CPU type and preferred text base (`0x100000000`). Their observed
runtime slides differ, but a slide is a capture-time mapping value, not a
reliable content-version identifier.

Therefore the detector must not select a content profile using the core alone
when the registered profiles share executable identity. Without an external
content-build marker it returns `CONTENT_VERSION_REQUIRED` and selects
nothing. It must not infer the version from the core filename, core size,
capture timestamp, image count or runtime slide.

## Selecting a profile

Pass a content-build version obtained from a separate, trusted source:

```bash
python3 archive/source/tools/core_sdk_explorer/build_detector.py --core ~/sp.multikey.core --build-version 1.0.0.31
```

The report labels this value `CLI_SUPPLIED_NOT_READ_FROM_CORE`. This initial
interface records an operator-supplied assertion; it does not pretend that the
version was extracted from Mach-O. A later capture workflow can supply the
same field from a capture manifest tied to the exact process/core capture.

A selected profile authorizes its values only as hints for U3. U3 must still
validate every UObject/FName candidate structurally. U2 selection does not
authorize Stage 5 export.

## U3 scanner hints

A profile may include a `scanner_hints` object with optional
`uobject_array` and `fname_pool` candidates. These values identify places
to inspect; they are never accepted as proof. U3 validates the array header,
chunk table, item stride and pointer offset through reciprocal UObject
`InternalIndex`, class/vtable and FName checks. It validates Name Pool
allocator state, every initialized block range, the active cursor boundary,
and decoded entries before returning a confirmed result.

Hints are optional. If a candidate is absent or fails, U3 performs a bounded
search in the embedded executable's file-backed data segments. Multiple
confirmed candidates are rejected as ambiguous; no candidate is promoted
without independent structural evidence.

## Adding a future content build

Add one new JSON profile following the existing schema. Do not copy or rename
the detector. If the future build changes executable identity, register its
new binary identity. If it reuses the current executable UUID, an external
content marker remains mandatory.
