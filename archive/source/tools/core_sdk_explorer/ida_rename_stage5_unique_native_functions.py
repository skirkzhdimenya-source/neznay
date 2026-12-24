import collections
import gzip
import json
from pathlib import Path

import ida_funcs
import ida_idaapi
import ida_name
import ida_nalt
import ida_segment
import idc

REPORT_DIR = Path.home() / "neznay" / "archive" / "reports"
REPORT_PATTERN = "SilverPalace_SDK_Full_1.0.0.31_*.json.gz"
EXPECTED_IMAGEBASE = 0x100000000
EXPECTED_CANONICAL_FUNCTIONS = 23083
EXPECTED_UNIQUE_NATIVE_TARGETS = 19249
UNIQUE_NATIVE_ROLE = "UNIQUE_NATIVE_EXEC_TARGET_CANDIDATE"
SHARED_ROLES = {
    "SHARED_NATIVE_EXEC_TARGET_CANDIDATE",
    "SHARED_NON_NATIVE_EXEC_TARGET_CANDIDATE",
}
APPLY_RENAMES = False
EXAMPLE_LIMIT = 20


def parse_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            return None
    return None


def load_latest_export():
    files = sorted(REPORT_DIR.glob(REPORT_PATTERN), key=lambda item: item.name)
    if not files:
        raise RuntimeError("FULL_SDK_JSON_NOT_FOUND")
    path = files[-1]
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        data = json.load(stream)
    return path, data


def collect_functions(data):
    functions = []
    for type_row in data.get("types", []):
        functions.extend(type_row.get("functions", []))
    functions.extend(data.get("detached_functions", []))
    return functions


def validate_export(data, functions):
    if data.get("target_build") != "1.0.0.31":
        raise RuntimeError("TARGET_BUILD_MISMATCH")
    if data.get("export_mode") != "FULL_SDK" or data.get("preview") is not False:
        raise RuntimeError("INPUT_IS_NOT_FULL_SDK_EXPORT")

    export_summary = data.get("function_export_summary", {})
    exec_summary = data.get("function_exec_target_summary", {})
    if export_summary.get("canonical_callable_count") != EXPECTED_CANONICAL_FUNCTIONS:
        raise RuntimeError("CANONICAL_CALLABLE_SUMMARY_MISMATCH")
    if len(functions) != EXPECTED_CANONICAL_FUNCTIONS:
        raise RuntimeError("CANONICAL_CALLABLE_RECORD_COUNT_MISMATCH")

    addresses = [parse_int(item.get("address")) for item in functions]
    if any(value is None for value in addresses) or len(set(addresses)) != len(addresses):
        raise RuntimeError("CANONICAL_CALLABLE_ADDRESS_SET_INVALID")

    computed_roles = collections.Counter(
        str(item.get("func_exec_target_role_candidate") or "UNKNOWN")
        for item in functions
    )
    summary_roles = exec_summary.get("exec_target_role_counts", {})
    if dict(computed_roles) != summary_roles:
        raise RuntimeError("EXEC_TARGET_ROLE_SUMMARY_MISMATCH")

    if computed_roles.get(UNIQUE_NATIVE_ROLE, 0) != EXPECTED_UNIQUE_NATIVE_TARGETS:
        raise RuntimeError("UNIQUE_NATIVE_ROLE_COUNT_MISMATCH")

    image = data.get("config", {}).get("image", {})
    runtime_slide = parse_int(image.get("runtime_slide"))
    if parse_int(image.get("preferred_base")) != EXPECTED_IMAGEBASE:
        raise RuntimeError("EXPORT_IMAGEBASE_MISMATCH")
    if runtime_slide is None or runtime_slide < 0:
        raise RuntimeError("RUNTIME_SLIDE_MISSING")

    pointer_counts = collections.Counter()
    for item in functions:
        pointer = parse_int(item.get("implementation_runtime_va_candidate"))
        if pointer is not None and pointer > 0:
            pointer_counts[pointer] += 1

    candidates = [
        item for item in functions
        if item.get("func_native_candidate") is True
        and item.get("func_exec_target_role_candidate") == UNIQUE_NATIVE_ROLE
        and parse_int(item.get("func_exec_target_pointer_group_count")) == 1
    ]
    if len(candidates) != EXPECTED_UNIQUE_NATIVE_TARGETS:
        raise RuntimeError("UNIQUE_NATIVE_CANDIDATE_COUNT_MISMATCH")

    for item in candidates:
        pointer = parse_int(item.get("implementation_runtime_va_candidate"))
        ida_ea = parse_int(item.get("implementation_ida_ea_candidate"))
        if (
            pointer is None
            or pointer <= 0
            or pointer_counts.get(pointer) != 1
            or ida_ea is None
            or ida_ea != pointer - runtime_slide
            or item.get("implementation_address_status") != "SUPPORTED_BY_CP39_SIDECAR_AND_EXEC_SEGMENT"
            or item.get("d8_sidecar_consistency") != "MATCH"
            or item.get("native_target_classification") != "MAIN_IMAGE_EXEC:__TEXT"
        ):
            raise RuntimeError("UNIQUE_NATIVE_ADDRESS_EVIDENCE_MISMATCH")

    return candidates, computed_roles, runtime_slide


def build_rename_plan(candidates):
    skips = collections.Counter()
    planned = []
    target_eas = set()

    for item in candidates:
        ea = parse_int(item.get("implementation_ida_ea_candidate"))
        if ea in target_eas:
            skips["duplicate_ida_ea"] += 1
            continue
        target_eas.add(ea)

        if ida_segment.getseg(ea) is None:
            skips["no_segment"] += 1
            continue

        function = ida_funcs.get_func(ea)
        if function is None or int(function.start_ea) != ea:
            skips["no_exact_function"] += 1
            continue

        old_name = ida_name.get_name(ea) or ""
        if not old_name.startswith("sub_"):
            skips["already_meaningful_name"] += 1
            continue

        owner_name = item.get("owner_name")
        function_name = item.get("name")
        if not isinstance(owner_name, str) or not owner_name:
            skips["missing_owner_name"] += 1
            continue
        if not isinstance(function_name, str) or not function_name:
            skips["missing_function_name"] += 1
            continue

        new_name = owner_name + "::exec" + function_name
        if len(new_name) >= ida_name.MAXNAMELEN or not ida_name.is_ident(new_name):
            skips["invalid_ida_name"] += 1
            continue

        planned.append({
            "ea": ea,
            "old_name": old_name,
            "new_name": new_name,
            "owner_name": owner_name,
            "function_name": function_name,
        })

    name_groups = collections.defaultdict(list)
    for item in planned:
        name_groups[item["new_name"]].append(item)

    unique_plan = []
    for new_name, group in name_groups.items():
        if len(group) != 1:
            skips["duplicate_proposed_name"] += len(group)
            continue
        item = group[0]
        existing_ea = int(idc.get_name_ea_simple(new_name))
        if existing_ea != int(ida_idaapi.BADADDR) and existing_ea != item["ea"]:
            skips["name_already_used"] += 1
            continue
        unique_plan.append(item)

    unique_plan.sort(key=lambda item: item["ea"])
    return unique_plan, skips


def print_summary(path, functions, roles, candidates, plan, skips, runtime_slide):
    print("SILVER PALACE STAGE 5 IDA FUNCTION RENAME")
    print("MODE=" + ("APPLY" if APPLY_RENAMES else "DRY_RUN"))
    print("JSON=" + path.name)
    print("IMAGEBASE=0x%X RUNTIME_SLIDE=0x%X" % (int(ida_nalt.get_imagebase()), runtime_slide))
    print("CANONICAL_FUNCTIONS=%d UNIQUE_NATIVE_TARGETS=%d SHARED_TARGET_FUNCTIONS=%d" % (
        len(functions),
        len(candidates),
        sum(roles.get(role, 0) for role in SHARED_ROLES),
    ))
    print("WOULD_RENAME=%d ALREADY_NAMED=%d NO_EXACT_FUNCTION=%d" % (
        len(plan),
        skips.get("already_meaningful_name", 0),
        skips.get("no_exact_function", 0),
    ))
    print("OTHER_SKIPS=%d" % (
        sum(skips.values())
        - skips.get("already_meaningful_name", 0)
        - skips.get("no_exact_function", 0)
    ))
    for index, item in enumerate(plan[:EXAMPLE_LIMIT], 1):
        print("EXAMPLE_%02d=0x%X %s -> %s" % (
            index, item["ea"], item["old_name"], item["new_name"]
        ))


def main():
    if int(ida_nalt.get_imagebase()) != EXPECTED_IMAGEBASE:
        raise RuntimeError("IDA_IMAGEBASE_MISMATCH")

    path, data = load_latest_export()
    functions = collect_functions(data)
    candidates, roles, runtime_slide = validate_export(data, functions)
    plan, skips = build_rename_plan(candidates)

    print_summary(path, functions, roles, candidates, plan, skips, runtime_slide)

    if not APPLY_RENAMES:
        print("IDB_CHANGED=NO")
        return

    renamed = 0
    failed = 0
    for item in plan:
        if ida_name.set_name(
            item["ea"],
            item["new_name"],
            ida_name.SN_NOWARN | ida_name.SN_NON_AUTO,
        ):
            renamed += 1
        else:
            failed += 1

    print("RENAMED=%d RENAME_FAILED=%d" % (renamed, failed))
    print("IDB_CHANGED=" + ("YES" if renamed else "NO"))


try:
    main()
except Exception as error:
    print("STAGE5_IDA_RENAME_ABORTED=" + str(error))
    print("IDB_CHANGED=NO")
