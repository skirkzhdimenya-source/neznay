# CP74 — FFieldClass parent-target and callback-pointer raw reconnaissance contract

Date: 2026-12-23  
Roadmap: item 2 — build-specific FField / FProperty model  
Status: committed input contract; consumer must not assign semantics to either observed qword field.

## 1. Exact questions and boundaries

CP73 verified the first 0x20 bytes and read the bounded tail of 31 property-oriented FFieldClass descriptors in the existing Silver Palace core. Every descriptor name matched its pinned expected name; all 31 reads completed.

CP73 exposed two distinct sets of qword values:

1. At descriptor offset +0x20, 31 rows refer to exactly six file-backed addresses. Two addresses point directly to descriptors already in the 31-row matrix:
   - ClassProperty -> the known ObjectProperty descriptor.
   - SoftClassProperty -> the known SoftObjectProperty descriptor.
   The four other target addresses have not yet been name-decoded as FFieldClass descriptors.
2. At descriptor offset +0x30, all 31 rows contain a distinct file-backed address. Their segment protection and first 16 bytes have not yet been recorded.

CP74 asks:
- What exact FName and raw 0x20-byte prefix are present at each of the six +0x20 target addresses?
- For each of the 31 +0x30 target addresses, which exact core segment covers it, what are that segment's protection/file-backed bounds, and what are the first 16 raw bytes?

This is reconnaissance only. Do **not** label +0x20 as SuperClass, or +0x30 as ConstructFn, DestructFn, serializer, allocator, or any other semantic member. Do not infer function-start status from alignment or executable-segment membership alone. Do not infer descriptor or allocation size from adjacency. No new address scan is permitted.

## 2. Exact serialized inputs and producer evidence

### Existing core
- Local path: `~/sp.multikey.core`.
- Exact expected size: 11,733,532,672 bytes.
- Access: `mmap.ACCESS_READ` / existing validated read-only CoreAddressSpace only.
- No new core capture, live process, debugger, game memory, IDA database, SQLite, or writes.

### Existing UObject registry
- Local path used by CP15: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`.
- Immutable archive commit: `92013e72c32d1b0b3019f35b95677de80eb7f8b0`.
- Archive path: `archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz`.
- Git blob: `6fb7d26285cf26c56af9b535167f11fe40437300`.
- Bytes: 61,276,873.
- SHA-256: `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- If staging is needed, use the same verified temporary-file + non-overwriting atomic hard-link policy as the corrected CP73 runner. Never replace a mismatched existing local file.

### CP73 actual report
- Path: `archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_20261223_054153_20021.txt`.
- Report commit: `dd5dc4fa361d465e91ba361c89ebf81ddea980c6`.
- Git blob: `8ea8d4d03e4c699c5585de1309adf7d4dd92e1ec`.
- Bytes: 45,067.
- SHA-256: `7b3cad15b122f4187e3e3a570f4f37bc02a86f5d140e84b9b173b71c6d303f39`.
- CP73 consumer source commit: `c810a6532ad185e184db1ca63281848aae67621e`.
- CP73 consumer Git blob: `8713220ed332255f339ece0d3f75af91e9c25668`.
- CP73 report facts: 31/31 descriptors complete; 31/31 decoded names matched; 31/31 +0x30 qwords are distinct; +0x28 and +0x38 are zero in all 31 rows; +0x20 has six distinct values with frequencies listed below.
- CP73 read the same existing core of exactly 11,733,532,672 bytes and verified the archived registry input above.

### Reused reader/FName producer contracts
- CP15 source: `archive/source/tools/core_sdk_explorer/ffield_full_chain_validation_probe.py`, immutable dependency commit `4473c89422e52eaa0e2eda2469b7a13e20c71c8c`, Git blob `a7d8212da067a503290b2f38f96cb7b2656da1ae`.
- CP14 source: `archive/source/tools/core_sdk_explorer/ustruct_childproperties_validation_probe.py`, same immutable dependency commit, Git blob `2baaf1dc62175827f23c89dff91f288f6d42b409`.
- CP15 delegates FName decoding to CP14 `decode_fname_entry`; this exact decoder validates the active FName block, header, length, payload boundary and UTF-8/UTF-16LE decode.
- CP14's `CoreAddressSpace.classify` distinguishes FILE_BACKED, NOT_FILE_BACKED, UNMAPPED and AMBIGUOUS. Segment records expose index, name, vmaddr, vmsize, fileoff, filesize, maxprot and initprot.
- Darwin `VM_PROT_EXECUTE` is bit `0x4`; CP74 may report whether `initprot & 0x4` is set, but that is only a segment-protection observation, not proof that a qword is a function pointer or function entry.

## 3. Exact +0x20 target matrix from CP73

The frequency column is the number of source descriptors that contain the exact qword value at +0x20.

| Target runtime VA | Source-row count | Expected decoded name |
|---|---:|---|
| `0x10D6EB710` | 13 | unknown; decode without assumption |
| `0x10D6EB790` | 4 | unknown; decode without assumption |
| `0x10D6EBDD0` | 10 | unknown; decode without assumption |
| `0x10D6EBCD0` | 2 | unknown; decode without assumption |
| `0x10D6EC090` | 1 | ObjectProperty |
| `0x10D6EC190` | 1 | SoftObjectProperty |

The two known names are positive controls because those exact addresses occur as the CP73 descriptors ObjectProperty and SoftObjectProperty respectively. CP74 must read their raw prefixes independently and compare both the bytes and decoded names to the CP73 source rows.

For every one of the six target addresses, CP74 must:
- require a unique FILE_BACKED mapping before reading;
- read exactly 0x20 bytes;
- decode the first little-endian uint32 FName comparison index using the existing CP14/CP15 FName decoder and the validated current FName block state;
- print raw bytes, FName ID, decode status and decoded name;
- preserve any failure as PARTIAL; do not zero-fill or infer a name from neighboring objects.

CP74 must also print the exact source-descriptor -> target-address -> decoded-target-name relationship for all 31 CP73 source rows. It may describe these only as raw +0x20 links. Do not write a semantic field label into the output.

## 4. Exact +0x30 code-target matrix from CP73

Each address below is the exact raw qword at +0x30 from the corresponding CP73 row. Do not subtract a slide, convert to an IDA EA, or assume a module mapping.

| Source descriptor | Target runtime VA |
|---|---:|
| EnumProperty | `0x1017A6654` |
| FieldPathProperty | `0x1017AB9E4` |
| ArrayProperty | `0x10184B0E8` |
| BoolProperty | `0x10186ECCC` |
| ByteProperty | `0x101870634` |
| ClassProperty | `0x101872DF0` |
| DelegateProperty | `0x101873C50` |
| InterfaceProperty | `0x101875B74` |
| LazyObjectProperty | `0x101876AF0` |
| MapProperty | `0x101878FD0` |
| MulticastInlineDelegateProperty | `0x101883A38` |
| MulticastSparseDelegateProperty | `0x101884334` |
| NameProperty | `0x1018843F0` |
| Int8Property | `0x101884CF0` |
| Int16Property | `0x101884E18` |
| IntProperty | `0x101884F40` |
| Int64Property | `0x101885068` |
| UInt16Property | `0x101885190` |
| UInt32Property | `0x1018852B8` |
| UInt64Property | `0x1018853E0` |
| FloatProperty | `0x101885508` |
| DoubleProperty | `0x101885630` |
| ObjectProperty | `0x101886914` |
| OptionalProperty | `0x10188838C` |
| SetProperty | `0x1018920A8` |
| SoftClassProperty | `0x101896630` |
| SoftObjectProperty | `0x101896FA0` |
| StructProperty | `0x101898ACC` |
| WeakObjectProperty | `0x10189C130` |
| StrProperty | `0x1018D293C` |
| TextProperty | `0x1018D45FC` |

For each address, CP74 must:
- require a unique FILE_BACKED mapping;
- report exact segment index/name/vmaddr/vmsize/fileoff/filesize/maxprot/initprot;
- report whether `initprot & 0x4` is set;
- read and print exactly the first 16 bytes only when the address is uniquely FILE_BACKED;
- preserve read/classification errors explicitly.
The output must not call these targets function starts, constructors, callbacks, or any other function category.

## 5. Global controls and completion criteria

Before substantive reads:
- verify the existing core exists with exactly 11,733,532,672 bytes;
- verify the exact registry gzip bytes/SHA-256 and use CP15's full read-only dataset validation;
- verify the archived CP73 report blob/provenance and parse exactly 31 descriptor rows;
- require exactly six distinct +0x20 values with frequencies 13, 4, 10, 2, 1, 1;
- require exactly 31 distinct +0x30 values and the exact mapping matrix above;
- verify the two known target descriptor identities against CP73's ObjectProperty and SoftObjectProperty rows;
- require the existing CP14 FName controls 2/2 and expected core/UObject-array/name-allocator controls from CP15.

Status must be COMPLETE only if all six target descriptor prefixes and all 31 code-target 16-byte windows were read and their exact segment mappings recorded. Otherwise PARTIAL with exact per-target failure reasons.

Required final controls:
- `CORE_ACCESS=READ_ONLY`
- `CORE_MODIFIED=NO`
- `NEW_CORE_CAPTURE=NO`
- `PROCESS_ATTACHED=NO`
- `LIVE_MEMORY_READ=NO`
- `DEBUGGER_USED=NO`
- `GAME_MEMORY_WRITTEN=NO`
- `IDA_ACCESSED=NO`
- `SQLITE_ACCESSED=NO`
- `FIELDCLASS_REGISTRY_IDENTIFIED=NO`
- `CONSTRUCTFN_IDENTIFIED=NO`
- `ALLOCATION_SIZE_IDENTIFIED=NO`
- `GETFIELDSIZE_IDENTIFIED=NO`
- `FPropertyLayoutValidated=NO`
- `STAGE_2=OPEN`
- `STAGE_3_UFUNCTION=BLOCKED`

No IDB mutation, no new core capture, no live process/debugger, no SQLite, no game-memory write, and no inferred struct size or member semantics.
