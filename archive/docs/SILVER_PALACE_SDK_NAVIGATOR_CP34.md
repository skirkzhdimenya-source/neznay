# Silver Palace SDK Navigator — CP34

## Purpose

CP34 is a local, offline, read-only navigation layer over the semantically validated CP32 canonical SDK dataset. It creates a derived SQLite index for fast lookup and opens an interactive terminal shell. The CP32 gzip remains the source of truth and is never modified.

CP34 does not read the original core dump, attach to the game, inspect live memory, write game memory, or mutate the IDA database. It does not infer native FProperty payload offsets or change `FPropertyLayoutValidated=NO`.

## Source

- Script: `archive/source/tools/core_sdk_explorer/reflection_sdk_navigator_cp34.py`
- Current implementation commit: `644ef9b0998fc5caeff0fe1ce37f225922a60e4b`
- Git blob: `c5a12da11f95aff2e25107c5fd99141355a71a69`
- Runtime: macOS Terminal, Python 3, standard library only (`sqlite3`, `gzip`, `hashlib`, etc.); no third-party packages.

The script pins the exact CP32 gzip by byte size and SHA-256, verifies the manifest and snapshot row counts, then creates a local SQLite database. It refuses to overwrite an existing database or partial build. SQLite is checked with `PRAGMA integrity_check`. The shell opens the database with `mode=ro` and `PRAGMA query_only=ON`.

## Input

Default CP32 gzip:

```text
/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz
```

Expected size: 15,191,073 bytes.

Expected SHA-256:

```text
a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478
```

## Build

Download the immutable script from its commit-pinned raw GitHub URL, run `python3 -m py_compile`, then `python3 SCRIPT --self-test`. The current release self-test target is 10 checks. The synthetic manifest check verifies its own declared counts without applying the full production snapshot count gate; the real CP32 build still enforces the exact 205,693-row snapshot.

Build a local database at a new path:

```bash
python3 SCRIPT build --input /tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz --output "$HOME/SilverPalace_SDK_Navigator_CP34.sqlite"
```

The output path must not already exist. The build prints the database path, byte size, SHA-256, record totals, SQLite integrity result, and a report path. The default CP32 input can be omitted from `--input` when it is at the pinned path.

The first user run passed source identity and `py_compile` but exposed a synthetic-test manifest gate that incorrectly enforced production totals on a four-type fixture. This is corrected in the current source by making production snapshot enforcement explicit: enabled by default for the real build and disabled only for the synthetic self-test. The failed run report/log and normalized Chat Receipt are archived.

## Open interactive Navigator

```bash
python3 SCRIPT check "$HOME/SilverPalace_SDK_Navigator_CP34.sqlite"
python3 SCRIPT shell "$HOME/SilverPalace_SDK_Navigator_CP34.sqlite"
```

The `check` command opens SQLite read-only and verifies the indexed record totals, category distribution, chain/field counts, key reference targets, and SQLite integrity. Type `help` in the `sdk>` prompt.

## Commands

| Command | Purpose |
|---|---|
| `find <text> [limit]` | Search extracted type and FField names |
| `type <address-or-name>` | Show type identity, canonical/alias refs, SuperStruct, ChildProperties, Outer, and source metadata |
| `list <category-or-class> [limit]` | Filter types by UCLASS/USCRIPTSTRUCT/UFUNCTION or reflected object class |
| `super <address-or-name>` | Walk the SuperStruct chain from the selected type upward |
| `subclasses <address-or-name> [limit]` | List direct SuperStruct children |
| `fields <address-or-name> [limit]` | Show its ChildProperties field chain |
| `chain <head> [limit]` | Show all source types and the ordered FField chain |
| `field <address>` | Show one FField, canonical Owner, predecessor, Next, and raw source metadata |
| `aliases <address-or-name>` | Show Function/LuaFunction canonical alias relations |
| `outer <address-or-name>` | Show the preserved Outer stub and whether the target is present among exported types |
| `stats` | Show schema and record counts |
| `check <database>` | Validate the built SQLite index (run outside the shell) |
| `help` / `quit` | Help / exit |

Use hexadecimal addresses such as `0x10A2...`. Quote names containing spaces. If an exact name is ambiguous, use the address shown in the result list.

## Navigation semantics and limits

- Every sdk_type and sdk_field row remains represented in the SQLite index.
- Each canonical ChildProperties chain is stored once; LuaFunction alias objects remain separate types and resolve through sdk_alias to their canonical Function.
- FField rows expose canonical Owner and Next references, and chain output follows the stored ordered field_refs list.
- SuperStruct navigation uses only the validated exported type references.
- Outer stubs remain source metadata. A target not found as an exported sdk_type is labelled `EXTERNAL_OR_NOT_EXPORTED`; it is not treated as a broken CP33 reference.
- Field names/classes are extracted from known metadata keys where present; the complete source_metadata JSON is retained for inspection through `field`.
- CP34 is an index/navigation aid. It is not a native Unreal SDK header generator and does not validate FProperty payload memory layout.

## Acceptance

CP34 must pass source compilation and its 10 self-tests, build from the exact pinned CP32 gzip, verify all expected row counts and a clean SQLite integrity check, and pass `check` before being considered complete. Reports and sealed terminal output must be archived with Git blob equality and byte-for-byte readback. The derived SQLite file is local to the user's Mac and is reproducible from the archived CP32 gzip; it is not itself the canonical source dataset.
