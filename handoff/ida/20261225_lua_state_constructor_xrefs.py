# IDA Pro 9.4 / IDAPython 3
# Static-only probe for references to Lua state constructors.
# Does not rename, patch, debug, or modify the IDB.

import datetime
import json
import os
import traceback

import idaapi
import ida_bytes
import ida_funcs
import ida_kernwin
import ida_lines
import ida_name
import ida_nalt
import idautils
import idc

TARGETS = (
    {
        "name": "luaL_newstate",
        "ea": 0x100D68C80,
        "purpose": "Lua auxiliary library state constructor",
    },
    {
        "name": "lua_newstate",
        "ea": 0x100D83B88,
        "purpose": "Lua core state constructor",
    },
)

REPORT_DIR = os.path.expanduser("~/neznay/archive/reports")
REPORT_PREFIX = "20261225_lua_state_constructor_xrefs"


def ea_text(ea):
    if ea is None or ea == idaapi.BADADDR:
        return None
    return "0x%X" % ea


def clean_disasm(ea):
    try:
        text = idc.generate_disasm_line(ea, 0)
        return ida_lines.tag_remove(text or "")
    except Exception:
        return ""


def get_function_info(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return {
            "start_ea": None,
            "end_ea": None,
            "name": None,
            "size": None,
        }
    return {
        "start_ea": ea_text(func.start_ea),
        "end_ea": ea_text(func.end_ea),
        "name": ida_name.get_name(func.start_ea) or idc.get_func_name(func.start_ea),
        "size": int(func.end_ea - func.start_ea),
    }


def instruction_context(site_ea, func_start, func_end, before=5, after=3):
    previous = []
    cursor = site_ea
    for _ in range(before):
        prev_ea = ida_bytes.prev_head(cursor, func_start)
        if prev_ea == idaapi.BADADDR or prev_ea >= cursor or prev_ea < func_start:
            break
        previous.append(prev_ea)
        cursor = prev_ea
    previous.reverse()

    following = []
    cursor = site_ea
    for _ in range(after):
        next_ea = ida_bytes.next_head(cursor, func_end)
        if next_ea == idaapi.BADADDR or next_ea <= cursor or next_ea >= func_end:
            break
        following.append(next_ea)
        cursor = next_ea

    return [
        {
            "ea": ea_text(ea),
            "is_site": ea == site_ea,
            "disasm": clean_disasm(ea),
        }
        for ea in previous + [site_ea] + following
    ]


def collect_target(target):
    ea = target["ea"]
    loaded = bool(ida_bytes.is_loaded(ea))
    try:
        segment_name = idc.get_segm_name(ea) or None
    except Exception:
        segment_name = None

    xrefs = []
    for xref in idautils.XrefsTo(ea, 0):
        frm = int(xref.frm)
        func = ida_funcs.get_func(frm)
        if func is None:
            caller_key = "NO_FUNCTION@%X" % frm
            caller_info = get_function_info(frm)
            context = [
                {
                    "ea": ea_text(frm),
                    "is_site": True,
                    "disasm": clean_disasm(frm),
                }
            ]
        else:
            caller_key = "%X" % func.start_ea
            caller_info = get_function_info(frm)
            context = instruction_context(frm, func.start_ea, func.end_ea)

        try:
            is_code = bool(xref.iscode)
        except Exception:
            is_code = None

        xrefs.append(
            {
                "from_ea": ea_text(frm),
                "xref_type": int(xref.type),
                "is_code": is_code,
                "caller_key": caller_key,
                "caller_function": caller_info,
                "site_disasm": clean_disasm(frm),
                "context": context,
            }
        )

    xrefs.sort(
        key=lambda item: (
            item["caller_key"],
            int(item["from_ea"], 16) if item["from_ea"] else 0,
        )
    )

    callers = {}
    for item in xrefs:
        key = item["caller_key"]
        if key not in callers:
            callers[key] = {
                "caller_function": item["caller_function"],
                "xref_count": 0,
                "sites": [],
            }
        callers[key]["xref_count"] += 1
        callers[key]["sites"].append(
            {
                "from_ea": item["from_ea"],
                "xref_type": item["xref_type"],
                "is_code": item["is_code"],
                "site_disasm": item["site_disasm"],
                "context": item["context"],
            }
        )

    return {
        "name": target["name"],
        "purpose": target["purpose"],
        "ea": ea_text(ea),
        "loaded": loaded,
        "ida_symbol_name": ida_name.get_name(ea) or None,
        "segment": segment_name,
        "target_function": get_function_info(ea),
        "xref_count": len(xrefs),
        "caller_function_count": len(callers),
        "callers": callers,
        "xrefs": xrefs,
    }


def markdown_report(report):
    lines = [
        "# Lua state constructor Xrefs",
        "",
        "- Generated: " + report["generated_local"],
        "- IDA version: " + str(report["ida_version"]),
        "- Input file: " + str(report["input_file"]),
        "- Image base: " + str(report["image_base"]),
        "- Analysis type: static IDB Xrefs only",
        "- IDB modified: NO",
        "- Runtime/debugger used: NO",
        "",
        "## Summary",
        "",
        "| Target | EA | Loaded | Xrefs | Caller functions |",
        "|---|---:|:---:|---:|---:|",
    ]

    for item in report["targets"]:
        lines.append(
            "| %s | %s | %s | %d | %d |"
            % (
                item["name"],
                item["ea"],
                "yes" if item["loaded"] else "no",
                item["xref_count"],
                item["caller_function_count"],
            )
        )

    for item in report["targets"]:
        lines.extend(
            [
                "",
                "## %s (%s)" % (item["name"], item["ea"]),
                "",
                "- Purpose: " + item["purpose"],
                "- IDA symbol: " + str(item["ida_symbol_name"]),
                "- Segment: " + str(item["segment"]),
                "- Target function: " + str(item["target_function"]),
                "- Xrefs: %d" % item["xref_count"],
                "- Caller functions: %d" % item["caller_function_count"],
            ]
        )

        if not item["callers"]:
            lines.extend(["", "No XrefsTo entries found."])
            continue

        for caller_key, caller in sorted(item["callers"].items()):
            info = caller["caller_function"]
            lines.extend(
                [
                    "",
                    "### Caller " + caller_key,
                    "",
                    "- Function: " + str(info["name"]),
                    "- Range: %s .. %s" % (
                        str(info["start_ea"]),
                        str(info["end_ea"]),
                    ),
                    "- Size: " + str(info["size"]),
                    "- Xref sites: %d" % caller["xref_count"],
                ]
            )

            for site in caller["sites"]:
                lines.extend(
                    [
                        "",
                        "- Site %s, xref_type=%s, is_code=%s: %s"
                        % (
                            site["from_ea"],
                            site["xref_type"],
                            site["is_code"],
                            site["site_disasm"],
                        ),
                        "",
                        "    EA       DISASSEMBLY",
                    ]
                )
                for instruction in site["context"]:
                    marker = " => " if instruction["is_site"] else "    "
                    lines.append(
                        marker
                        + str(instruction["ea"])
                        + "  "
                        + instruction["disasm"]
                    )

    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            "An Xref identifies a static reference site, not proof that the call executes.",
            "A caller may be a wrapper, test, or secondary VM.",
            "This report does not identify a live lua_State pointer or a safe Lua thread.",
            "",
        ]
    )
    return "\n".join(lines)


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    image_base = ida_nalt.get_imagebase()
    report = {
        "schema": 1,
        "generated_local": datetime.datetime.now().astimezone().isoformat(),
        "ida_version": idaapi.get_kernel_version(),
        "input_file": ida_nalt.get_input_file_path(),
        "image_base": ea_text(image_base),
        "targets": [],
        "safety": {
            "static_only": True,
            "idb_modified": False,
            "debugger_used": False,
            "runtime_memory_read": False,
            "lua_api_called": False,
        },
    }

    for target in TARGETS:
        report["targets"].append(collect_target(target))

    timestamp = datetime.datetime.now().strftime("%H%M%S")
    stem = "%s_%s" % (REPORT_PREFIX, timestamp)
    json_path = os.path.join(REPORT_DIR, stem + ".json")
    md_path = os.path.join(REPORT_DIR, stem + ".md")

    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(markdown_report(report))

    print("")
    print("=== LUA STATE CONSTRUCTOR XREF PROBE ===")
    print("IDA_VERSION=%s" % report["ida_version"])
    print("INPUT_FILE=%s" % report["input_file"])
    print("IMAGE_BASE=%s" % report["image_base"])
    for item in report["targets"]:
        print(
            "TARGET=%s EA=%s LOADED=%s XREFS=%d CALLER_FUNCTIONS=%d"
            % (
                item["name"],
                item["ea"],
                item["loaded"],
                item["xref_count"],
                item["caller_function_count"],
            )
        )
    print("REPORT_JSON=%s" % json_path)
    print("REPORT_MD=%s" % md_path)
    print("IDB_MODIFIED=NO")
    print("LUA_API_CALLED=NO")
    print("=== PROBE COMPLETE ===")
    ida_kernwin.msg("Lua state constructor Xrefs saved: %s\n" % md_path)


try:
    main()
except Exception:
    print("LUA_STATE_XREF_PROBE_FAILED")
    traceback.print_exc()
    raise
