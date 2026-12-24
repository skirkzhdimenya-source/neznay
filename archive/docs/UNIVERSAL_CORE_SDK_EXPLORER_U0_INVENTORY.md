# Universal Core SDK Explorer — U0 inventory and architecture contract

- **Plan:** [UNIVERSAL_CORE_SDK_EXPLORER_PLAN.md](UNIVERSAL_CORE_SDK_EXPLORER_PLAN.md)
- **Snapshot audited:** main at commit 6150d9306ef7046499d81b40c9b6c40e40d0580c
- **Date:** 2026-12-24
- **Stage:** U0 — inventory and architecture contract
- **Purpose:** consolidate existing work; this is not a new game-version research task.

## 1. Executive conclusion

The repository already contains most of the domain knowledge and many working algorithms needed for the Universal Core SDK Explorer. The missing part is a clean, reusable runtime architecture.

The main recurring problem is **mixing reusable algorithms with capture-specific configuration**:

- core paths and expected file sizes are module-level constants;
- preferred/runtime addresses, counts, hashes and control objects are embedded in probes/exporters;
- reflection modules import one another as a long chain and inherit mutable global settings;
- the 1.0.0.41 wrapper changes imported modules at runtime instead of passing an explicit context;
- Stage 5 already has a profile mechanism, but its 1.0.0.41 profile is still a placeholder and some build-specific population expectations remain inside exporter code.

Therefore, the existing work is useful and should be reused. We should **extract and parameterize it**, not restart the analysis and not copy it for each new build.

## 2. Repository inventory

At the audited commit, archive/source/tools/core_sdk_explorer/ contains **170 files**, including **166 Python sources** (including compressed .py.gz sources) and four shell scripts.

The complete tree was not truncated. The files fall into these functional families:

| Family | Files | Classification |
|---|---:|---|
| Core/image identity/discovery | 7 | Candidate shared foundation plus build-specific probes |
| UObject/FName/registry | 16 | Reusable discovery and parsing algorithms mixed with capture-specific checks |
| Reflection/FField | 49 | Valuable semantic research and chain algorithms; mostly CP/audit tools, not a clean runtime library |
| SDK sidecars and function/enum research | 32 | Historical data processors, audits and evidence builders; input contracts are often snapshot-pinned |
| Stage 4/5 exporters and configuration | 5 | Stage 4 closed; Stage 5 is the existing profile-driven practical exporter |
| CP runners/tests/archive utilities | 55 | Historical research execution, tests, archive runners and task-specific tooling |
| Build/IDA tooling | 2 | Auxiliary build-marker and IDA work, not the core end-to-end exporter |
| Other/maintenance | 4 | Local-only SQLite preservation and artifact/archive maintenance |

The CP/IDA/audit files are not disposable. They are the evidence base for confirmed semantics and regression fixtures. They should remain available as historical research artifacts. They should not all be imported into the production runtime.

## 3. Source-level classification of the active pipeline

The following high-impact modules were inspected at source level, including their imports, module-level configuration, function boundaries and relevant execution paths.

### 3.1. Core Reader and image identity

| Existing module | What is reusable | What prevents it from being universal | U0 disposition |
|---|---|---|---|
| **core_address_space_probe.py** | Segment, ReadResult, CoreAddressSpace; interval indexing; read() and classify(); overlap and file-backed checks | CLI probe embeds ~/sp.multikey.core, old expected size, /tmp output and old control-object addresses | Extract parser/address-space implementation into a library; move path, expected identity and controls to caller/profile |
| **core_all_image_infos_probe.py** | Parsing of LC_NOTE/all_image_infos structures; image entries and segment descriptions | Default core, expected UUID, executable name, size, runtime header and slide are pinned to 1.0.0.41 | Retain parser; move expected identity assertions into profile/validator |
| **core_build_identity_probe.py** | Mach-O command parsing, segment range checks, UUID extraction and core structural reporting | Default core path and expected size are 1.0.0.41-specific; it is an all-in-one probe | Reuse parsing/validation helpers; keep the CLI as a diagnostic front end or replace with shared Core Reader |
| **core_global_address_candidates_1_0_0_41.py** | Candidate inspection and mapping diagnostics | Explicit 1.0.0.41 identity and candidate addresses; includes comparisons with old-build addresses | Historical discovery evidence; extract only generic candidate scoring/inspection if needed |
| **core_registry_candidate_validation_1_0_0_41.py** | Strong candidate-validation logic: image identity, UObject/FName consistency, vtable and sample-index checks | Candidate globals, expected headers and counts are fixed to the 1.0.0.41 capture | Use as validation reference and test oracle; refactor checks into Scanner, not as the production engine |

**Important existing API:** CoreAddressSpace(data, segments, file_size) already provides a useful foundation and reports explicit outcomes such as OK, AMBIGUOUS, UNMAPPED, NOT_FILE_BACKED and FILE_RANGE_INVALID. It must be preserved conceptually. The new design should not replace this with unchecked pointer arithmetic.

### 3.2. UObject Array and FName

| Existing module | Reusable part | Capture-specific part | U0 disposition |
|---|---|---|---|
| **guobjectarray_discovery_probe.py** | Candidate table/root inspection, bounded candidate search and testing against UObject anchors | Historical preferred/runtime candidates, object count and known control-object addresses are globals | Extract a parameterized discovery engine; anchors become optional profile/test inputs |
| **guobjectarray_item_and_count_validation_probe.py** | Sample-index generation, pointer checks, InternalIndex reciprocity and boundary checks | Selected chunk size, stride, pointer offset and candidate addresses are hard-coded | Convert into reusable validation rules with candidate inputs |
| **fname_pool_candidate_layout_probe.py** | Candidate range inspection and pointer-target diagnostics | Fixed old NameRegistry candidate and old-slide fallback | Keep as historical discovery evidence; generalize only the scanner primitives |
| **fname_pool_allocator_layout_probe.py** | Allocator-state and entry decoding logic | Fixed old core, NameRegistry and allocator offsets | Extract allocator reader/decoder; inject layout candidates |
| **fname_pool_active_block_validation_probe.py** | Active-block walk, narrow/wide decoding and bounds checks | Fixed old core and registry/allocator addresses | Reuse decoder and boundary checks via a supplied FName layout |
| **core_registry_candidate_validation_1_0_0_41.py** | A more recent cross-validation of array and name-pool candidates | Explicit 1.0.0.41 expected values | Use as 1.0.0.41 regression oracle |

This establishes that UObject and FName work is not missing. The missing piece is a single Scanner API that accepts a Core Context, profile hints and optional anchors, then returns a validated result plus evidence.

### 3.3. UObject Registry

Two parallel exporters exist:

- **uobject_registry_full_export.py** — original 1.0.0.31 implementation.
- **uobject_registry_full_export_1_0_0_41.py** — 1.0.0.41-specific implementation.

They share the same central algorithm and function structure: name resolution, UObject header decoding, registry item addressing, class resolution, per-index row construction, JSONL gzip readback and report generation.

Differences include the following:

- each pins a different core file, byte size, runtime slide/global addresses, registry header and FName state;
- each carries build-specific control objects and expected values;
- the 1.0.0.41 exporter adds stronger image identity and file-opening checks, including O_NOFOLLOW;
- output paths and report labels differ.

**U0 decision:** do not maintain these as two production exporters. Consolidate their common algorithm into one Registry Exporter. Preserve the stronger safety checks from 1.0.0.41. Put both builds' expected identities, hints and test anchors in data profiles/fixtures.

The registry row model already has a useful shape: record_type=uobject_registry_entry, registry_index, object/class details, outer link, row_status and errors. It can be retained as the initial Registry schema, with a manifest that records source-core identity, profile ID, schema version, row totals and checksums.

### 3.4. Reflection and FField

The present practical chain is not a single independent exporter. It is a dependency chain:

    core_address_space_probe
        |
    guobjectarray_discovery_probe
        |
    uobject_reflection_relationship_validation_probe
        |
    ustruct_childproperties_validation_probe (CP14)
        |
    ffield_full_chain_validation_probe (CP15)
        |
    ffield_property_layout_candidate_validation_probe (CP18)
        |
    ffield_property_semantic_relation_validation_probe (CP19)
        |
    reflection_catalog_export_probe (CP27)

Not every arrow means a clean one-way library dependency: CP14 also imports the reflection relationship validator, and CP18/CP19 import earlier CP modules. These are historical script modules serving simultaneously as libraries and executable probes.

Findings from the inspected source:

- The relationship validator pins the old core, registry path, registry byte size/SHA, array globals and counts.
- CP14 repeats those pins and validates registry, FName and reflection anchors against the old capture.
- CP15 inherits its input constants from CP14.
- CP18 imports CP15 and uses its CP14 dependency; it defines FField pointer-slot maps.
- CP19 imports CP15 and CP18 and owns the semantic field-collection/relationship logic.
- CP27 imports CP19, writes preliminary reflected_type and reflected_field JSONL records, and has fixed expected population counts for the historical dataset.
- The 1.0.0.41 wrapper imports CP27, the old relationship validator and the 1.0.0.41 Registry exporter. Its configure_profile() mutates globals across CP14/CP15/CP18/CP19/CP27 and replaces loader/collector functions at runtime.

**U0 decision:** preserve the proven reflection algorithms, but stop treating CP14/CP15/CP18/CP19/CP27 as a production module chain. In U5, extract focused, context-driven services (reflection population/classification, FField chain reader, layout/reference interpretation, catalog serializer). CP scripts remain reproducible historical probes and test oracles. The 1.0.0.41 monkey-patching wrapper is transitional and must not become the common architecture.

### 3.5. Reflection sidecars and semantic research

The CP32/CP37/CP38/CP39/CP84/CP96 family and subsequent CP audits provide material for the final SDK:

- CP32 creates the canonical type/field inventory and tracks alias/shared-chain facts.
- CP37 enriches property references.
- CP38 materializes nested FFields.
- CP39 surveys UFunction header/parameter candidates.
- CP84/CP84R2 work on function return and callable population.
- CP96 creates the complete enum inventory.
- CP45–CP99 and FField/enum audit tasks preserve semantic validations and exception evidence.

A number of these scripts pin exact old inputs by path, byte size, SHA and expected row counts. That is acceptable for immutable historical CP artifacts. It is not acceptable as the runtime interface for a new build.

**U0 decision:** CP outputs are versioned evidence/sidecars. Each artifact must carry a manifest with source build identity, input hashes, schema version and generation tool version. U6 must reject cross-build sidecars unless compatibility is independently demonstrated.

### 3.6. Stage 5 SDK Exporter

| Module | Current state | U0 disposition |
|---|---|---|
| **stage5_target_config.py** | ACTIVE_PROFILE = 1.0.0.31; .31 has populated core/CP paths, image/global data and offsets; .41 is a placeholder with null core/inputs/image/globals and empty offsets | Retain as the first profile source; formalize schema and evidence metadata |
| **stage5_sdk_export.py** | Large practical exporter; uses --profile, reads profile-specific inputs and supports preview/full export; includes self-tests and C++/JSON rendering | Preserve business logic where valid; move remaining build-specific expected callable population/class counts out of module constants; make inputs/outputs explicit |

The Stage 5 exporter has real profile-driven architecture already. It should be improved incrementally rather than rewritten from scratch. However, the current .41 placeholder is not export-ready, and the .31 profile must remain active until the new profile's CP inputs pass validation.

The existing .31 full SDK is a regression golden, not a reason to redo Stage 4. Known limitations (for example candidate property offsets, enum underlying types and unresolved function parameter roles) must remain visible after refactoring.

### 3.7. Combined runner and auxiliary tools

- **unreal_build_reflection_validation_runner.py** is an earlier combined build-marker/reflection runner, still pinned to the old core and registry. It is useful as a workflow predecessor, not as the new orchestrator.
- IDA probes and rename helpers are auxiliary reverse-engineering tools. They are not dependencies of the offline core-to-SDK runtime pipeline unless a later, explicit feature requires them.
- Archive/mirror/local-SQLite preservation scripts are repository operations, not SDK runtime modules.

## 4. Target architecture and explicit contracts

The following contracts are the U0 design baseline. Their concrete implementation belongs to later stages.

### 4.1. Core Context

One opened core and its parsed address space are represented by a context object, passed explicitly to consumers.

Required fields:

- core path and immutable file identity (size, modification metadata and SHA-256 where required);
- parsed Mach-O header and segment table;
- main-image identity and image list;
- preferred image base, runtime load address and computed slide;
- address-space reader with read(address, size) and classify(address);
- read-only mode and diagnostic counters.

Consumers must not reopen an implicit home-directory path or read a module-level CORE global.

### 4.2. Build Identity

Identity should distinguish:

- executable basename/path;
- Mach-O UUID;
- CPU architecture and file type;
- preferred image base and observed load address/slide;
- app/build version as optional supporting metadata, not sole identity proof.

A runtime slide is measured from the capture. A historical slide may be recorded as evidence, but must not be used as a substitute for reading the current core.

### 4.3. Build Profile

Profile schema should be versioned and declarative. Proposed top-level structure:

- schema_version;
- profile_id and application_version;
- image_identity matcher (UUID, executable name, architecture);
- global_hints (preferred VAs or relative locations, clearly marked as hints);
- layout_variants (candidate/confirmed array, item, FName and reflection layouts);
- control_anchors (names/class paths and optional capture-specific anchors);
- evidence (source capture, probe/report reference, tested samples and assertions);
- limitations and known exceptions.

Every material value carries an evidence status: CONFIRMED, CANDIDATE, UNKNOWN, UNSUPPORTED or REJECTED. A profile hint does not become confirmed merely by being loaded. Discovery/validation results must say why the value was accepted.

**Important distinction:** capture-specific virtual addresses, cursors, counts and object addresses are not portable layout facts. Store them as capture-specific validation evidence, not as global truths for the whole application version.

### 4.4. Scanner Result

The Scanner returns a structured result rather than mutating an imported module:

- selected UObject Array candidate and parsed header;
- chunk table and validated item layout;
- FName registry/allocator and validated block layout;
- decoded anchors and sample statistics;
- validation assertions and evidence references;
- per-field confidence/status and any rejection reasons.

No exporter may proceed on an ambiguous or insufficiently validated Scanner result.

### 4.5. Registry Manifest and schema

Registry export should have:

1. A manifest: schema version, build/profile identity, core identity, export timestamp, source hashes and totals.
2. JSONL records: one row per UObject registry index, including NULL/error rows.
3. A report: validation counters, exceptions, output SHA-256 and full readback result.

The existing uobject_registry_entry row schema is the compatibility starting point. Schema changes must be explicitly versioned.

### 4.6. Reflection Catalog Manifest and schema

Reflection output should contain:

- source Registry manifest/hash and build identity;
- schema version;
- reflected type records and FField records;
- references/relationships and their evidence status;
- cycle, incomplete-chain and unresolved-target details;
- counts derived from observed data, not hardcoded expected counts in the runtime path.

The existing reflected_type and reflected_field JSONL record types are the starting point. Expected population counts belong in regression fixtures, not production logic.

### 4.7. SDK Export Inputs and outputs

Every CP/sidecar input must declare:

- source build/profile identity;
- schema version;
- exact source artifact identity/hash;
- generator/tool version;
- compatibility declaration.

SDK export must reject mismatches by default. Outputs include C++ header, structured JSON and a report that preserves confidence/status and all known limitations.

## 5. Target dependency direction

The production pipeline must have one-way dependencies:

    Core Reader
        |
    Image Identity
        |
    Build Detector + Profile Manager
        |
    UObject/FName Scanner
        |
    UObject Registry Exporter
        |
    Reflection Engine
        |
    Reflection Catalog Exporter
        |
    SDK Exporter
        |
    Validation + Reporting

Rules:

- lower layers never import higher layers;
- no runtime monkey-patching;
- no mutable cross-module configuration globals;
- dependencies are passed as typed/structured context or explicit arguments;
- CP scripts may call production libraries, but production libraries must not import CP runners;
- profiles and manifests are data, not executable version branches.

## 6. Regression and acceptance plan

The known .31 and .41 captures/exports are regression references. No new exploratory analysis is needed just to recreate their known facts.

| Test surface | 1.0.0.31 reference | 1.0.0.41 reference | Acceptance |
|---|---|---|---|
| Mach-O/Core Reader | Existing captured core | Full core, UUID 149022eb5fdb350f8818f8ab7ae9daa0, observed slide 0x75C000 | Same reader code parses both; no hardcoded core path/size |
| UObject Array | Historical validated array/header | Runtime candidate 0x10DC91EB8, 385,051 elements, 6 active chunks | Scanner independently validates each capture |
| FName | Existing registry/allocator evidence | Registry runtime candidate 0x10D949E00, allocator at registry + 0xC0, 164 initialized blocks | Same decoder API; profile/capture data supplied separately |
| UObject Registry | Historical full registry evidence | 385,051 rows; 372,254 OK rows; 12,797 NULL; 0 error/partial rows | One exporter implementation; complete readback |
| Reflection | Existing CP27/CP32 baseline | 1.0.0.41 Registry ready; preliminary catalog wrapper exists but successful run not yet evidenced | One exporter; compare semantics and validate completeness |
| SDK | Full 1.0.0.31 Stage 5 SDK | .41 CP inputs still need to be newly generated/revalidated | One Stage 5 exporter; reject mismatched sidecars |

Tests must distinguish:
- parser self-tests;
- profile matching/rejection tests;
- real-capture regression tests;
- schema and readback tests;
- semantic consistency checks.

Exit code 0 alone is never sufficient for acceptance.

## 7. Backlog boundaries

The following are explicitly **not** U0 work and must not derail the architecture stage:

- investigating new map/gameplay behavior or unrelated game systems;
- reopening Stage 3 or Stage 4 investigations without a concrete regression;
- resolving every remaining FProperty semantic candidate;
- reverse-engineering unrelated IDA targets;
- producing a separate exporter for .41 or a future patch;
- doing a full Stage 5 .41 export before its fresh inputs are prepared under U6.

Those topics remain backlog items unless they block the current universalization step.

## 8. U0 result and next step

### U0 findings

1. Existing work is substantially reusable: address-space reading, image identity parsing, object-array candidate validation, FName entry decoding, registry row construction, reflection traversal, field semantics and Stage 5 rendering all have concrete implementations.
2. Existing pipeline is not yet universal: capture constants and path/hash checks are embedded in several probes/exporters.
3. The most valuable first refactor target is the shared **Core Reader API**, because Registry and Reflection already depend on it.
4. UObject/FName discovery should then consume that same context and return a structured validation result.
5. Registry .31 and .41 implementations should be consolidated only after the common context/profile contract is in place.
6. Reflection should be extracted from the CP import chain while keeping CP outputs as immutable historical evidence.
7. Stage 5 should be extended, not rewritten; its .31 regression path and current active profile remain untouched.

### U0 acceptance

The repository inventory, active dependency chain, reusable/legacy classification, proposed module contracts and regression plan are now documented here. This satisfies the U0 architecture/inventory deliverable. The implementation and real-capture compatibility checks belong to U1–U7.

### Next authorized stage

**U1 — Universal Core Reader.**

Scope for U1 is limited to extracting the existing Mach-O/address-space implementation into a reusable, explicit API and proving it on the already captured .31 and .41 cores. Do not start another version-specific research task.
