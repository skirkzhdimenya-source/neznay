# Silver Palace FField EnumProperty / ByteProperty Payload Audit — CP50

## Position in the SDK roadmap

CP50 is a bounded offline audit inside roadmap item 2 — FField/FProperty. It follows CP49 and is not an attempt to begin UFunction work. \`FPropertyLayoutValidated=NO\` remains in force.

## Immutable source and runner

- Audit source: \`archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50.py\`
- Source commit: \`d2c17cb8c04d684aebdd25d15b03e3d9e8d7137e\`
- Source blob: \`fb5a6b7e5bf207947cb9b913dc3dd966a18a5e92\`
- One-command runner: \`archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py\`
- Runner commit: \`981595c14e2df7f8547514f13b4a03231fe39be4\`
- Runner blob: \`6fd030a41c776dc7fe2cc406911c3afc0fd4e618\`

## Scope

The audit uses only the existing CP37 and CP38 local SQLite indexes, both opened with SQLite \`mode=ro\` and \`PRAGMA query_only=ON\`.

1. Reconcile all canonical EnumProperty +0x78 targets against CP37's typed UEnum reference rows and raw candidate pointers.
2. Reconcile canonical ByteProperty +0x70 optional enum pointers, preserving all 454 expected NULL cases and validating the 1,614 non-NULL registry references.
3. Inspect canonical EnumProperty +0x70 underlying-property candidates and the corresponding +0x70/+0x78 slots for all materialized nested EnumProperty and ByteProperty records.
4. Classify pointers only when the exact address is present in the canonical FField index, materialized nested FField index, or exported Reflection type index. Keep other non-NULL addresses explicitly unresolved; file-backed status is not promoted to FField identity.
5. Tabulate EnumProperty ElementSize candidate distributions by resolved target class where identity is available.

The pinned input identities are:
- CP37 SQLite: 998,715,392 bytes; SHA-256 \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\`.
- CP38 SQLite: 53,800,960 bytes; SHA-256 \`17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd\`.
- CP32 provenance: 15,191,073 bytes; SHA-256 \`a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478\`.

The source verifies schema manifests, record counts, and SQLite integrity before running. It performs no core reads, no live-process access, no IDA access, and no game-memory writes. It promotes no semantic member names or flags.

## Run

Paste this one line into macOS Terminal:

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/981595c14e2df7f8547514f13b4a03231fe39be4/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
\`\`\`

The runner pins the immutable source commit/blob, runs \`py_compile\`, eight self-tests, and the audit. It then archives the full report and terminal log to \`archive/reports/probes/\`, checks Git blob identities and byte readbacks, and verifies that the repository root remains exactly \`archive/\` and \`j.txt\`, the current \`j.txt\` blob remains unchanged, and the recursive tree is not truncated.

## Expected interpretation

A target is classified as a canonical or nested FField only if its exact address is in the corresponding validated dataset. A target present in the exported Reflection type catalog is classified as a Reflection type. All other non-null pointers remain unresolved. CP50 is an offline reconciliation step; any candidate that remains unresolved may justify a later narrowly targeted, read-only materialization using the already existing core, but does not authorize a broad rescan.

**Current status: CP50 PREPARED_NOT_RUN. Roadmap item 2 remains OPEN; \`FPropertyLayoutValidated=NO\`.**
