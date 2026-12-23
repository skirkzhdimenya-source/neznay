# CP75 correction — IDAPython segment lookup compatibility

Date: 2026-12-23  
Scope: compatibility correction to the read-only CP75 IDA association probe. This note supplements, and does not replace or rewrite, the frozen CP75 input contract.

## Observed production failure

The real IDA Pro 9.4 run archived the following failure:

- CP75 tag: `20261223_075145_63079`.
- Failure report: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_20261223_075145_63079.txt`.
- Failure report blob: `7b600e681adcc12705ddff7ee1ceb49e91c0584e`.
- Terminal log blob: `04b0370fff8c45a00e6f6dd9ce9833b765a706b8`.
- Error: `AttributeError: module 'ida_segment' has no attribute 'get_segm_by_ea'`.
- The failure occurred in `segment_info()` before any target segment/byte/function observations could be made.
- The report confirms `IDB_MODIFIED=NO`, zero renames/comments/patches/types/structures/segment/flag changes, and zero functions created.

## Confirmed API contract

The current official Hex-Rays IDAPython reference documents:

- `ida_segment.getseg(ea) -> segment_t *`
- The argument is a linear address belonging to the segment.
- The return is a segment pointer or null when no segment contains the address.

The attempted symbol `ida_segment.get_segm_by_ea` is not present in the real IDA 9.4 module, as confirmed by the production traceback.

## Minimal correction

- In `segment_info(ea, size)`, replace only the segment lookup call with `ida_segment.getseg(ea)`.
- Update the unit-test fake IDA segment API to expose `getseg(ea)` rather than the nonexistent `get_segm_by_ea(ea)`.
- Keep the same null handling, segment-boundary check, execute-permission check, byte comparison, function-boundary inspection and no-write behavior.
- Do not modify the CP74 input report, the frozen CP75 input contract, address translation, target bytes, executable fingerprint, or semantic gates.

## Status

This is an API-name compatibility fix only. It does not validate any of the 31 target addresses, does not identify `ConstructFn`, does not validate FProperty layout or GetFieldSize, and does not close Stage 2. A new read-only IDA run is required after syntax and unit-test preflight.

Required status until that run is reviewed:

- `CONSTRUCTFN_IDENTIFIED=NO`
- `FPropertyLayoutValidated=NO`
- `GETFIELDSIZE_IDENTIFIED=NO`
- `STAGE_2=OPEN`
- `STAGE_3_UFUNCTION=BLOCKED`
