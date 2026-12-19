import re
import subprocess
import traceback

import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_SPMapView_Native_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_STRING_XREFS = 60
MAX_FUNCTIONS = 36
MAX_INSTRUCTIONS = 520
MAX_PSEUDOCODE_CHARS = 42000

STRING_RE = re.compile(
    r"(SPMapView|UMG_MapView|UMG_MiniMap|MiniMap_Pointer|"
    r"BigMap|MapView|MapSize|MapFrame|MapOrigin|MapExtent|MapScale|"
    r"WorldToMap|MapToWorld|WorldPosition|PlayerPosition|"
    r"MapCoordinate|CoordinateToMap|MapToCoordinate|"
    r"SetMapPosition|SetWorldPosition|SetPlayerPosition)",
    re.IGNORECASE
)

NAME_RE = re.compile(
    r"(SPMapView|MapView|MiniMap|BigMap|WorldToMap|MapToWorld|"
    r"MapSize|MapOrigin|MapExtent|MapScale|MapCoordinate|"
    r"PlayerPosition|WorldPosition)",
    re.IGNORECASE
)


def clean(value, limit=1200):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def add(value=""):
    lines.append(value)


def owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        return (
            func.start_ea,
            func.end_ea,
            idc.get_func_name(func.start_ea) or "sub_%X" % func.start_ea
        )
    except Exception:
        return None


def segment_name(ea):
    try:
        seg = ida_segment.getseg(ea)
        if seg is None:
            return "NO_SEGMENT"
        return "%s 0x%X-0x%X" % (
            idc.get_segm_name(seg.start_ea) or "?",
            seg.start_ea,
            seg.end_ea
        )
    except Exception:
        return "SEGMENT_ERROR"


def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0), 500)
    except Exception:
        return "DISASM_ERROR"


def dump_function(start, label, evidence):
    func = ida_funcs.get_func(start)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (start, label))
        return

    name = idc.get_func_name(start) or "sub_%X" % start
    add("")
    add("=" * 100)
    add("FUNCTION 0x%X-0x%X | %s" % (func.start_ea, func.end_ea, clean(name)))
    add("LABEL=" + clean(label))
    add("SEGMENT=" + segment_name(start))
    add("EVIDENCE=" + clean(evidence, 4000))

    callers = set()
    try:
        for ref in idautils.CodeRefsTo(func.start_ea, False):
            ref_owner = owner(ref)
            if ref_owner:
                callers.add((ref_owner[0], ref_owner[2], ref))
    except Exception:
        pass

    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:50]:
        add("  CALLER 0x%X | at 0x%X | %s | %s" % (
            caller_start, call_ea, clean(caller_name), disasm(call_ea)
        ))

    add("DISASSEMBLY")
    count = 0
    try:
        for ea in idautils.FuncItems(func.start_ea):
            add("  0x%X  %s" % (ea, disasm(ea)))
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(func.start_ea))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def main():
    add("SILVER PALACE SPMapView NATIVE IMPLEMENTATION TRACE")
    add("===================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only: no renames, patches, process attachment, live memory reads, or core scan.")
    add("Purpose: locate native SPMapView registration, methods, and map/world coordinate transforms.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    all_strings = []
    string_hits = []
    try:
        all_strings = list(idautils.Strings())
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())

    for item in all_strings:
        try:
            value = str(item)
            if STRING_RE.search(value):
                string_hits.append((item.ea, value))
        except Exception:
            continue

    add("STRING SEARCH")
    add("-------------")
    add("IDA strings enumerated=%d | target hits=%d" % (
        len(all_strings), len(string_hits)
    ))

    function_evidence = {}
    for ea, value in string_hits:
        try:
            xrefs = list(idautils.XrefsTo(ea))
        except Exception:
            xrefs = []
        add("")
        add("STRING 0x%X | xrefs=%d | %s" % (
            ea, len(xrefs), clean(value, 700)
        ))

        for xref in xrefs[:MAX_STRING_XREFS]:
            src = xref.frm
            ref_owner = owner(src)
            if ref_owner:
                start, end, name = ref_owner
                add("  XREF 0x%X | FUNC=0x%X-0x%X %s | %s | %s" % (
                    src, start, end, clean(name), segment_name(src), disasm(src)
                ))
                bucket = function_evidence.setdefault(start, {
                    "name": name,
                    "strings": set(),
                    "refs": set()
                })
                bucket["strings"].add(value)
                bucket["refs"].add(src)
            else:
                add("  DATA_XREF 0x%X | %s | %s" % (
                    src, segment_name(src), disasm(src)
                ))
                try:
                    backrefs = list(idautils.XrefsTo(src))
                except Exception:
                    backrefs = []
                for backref in backrefs[:20]:
                    back_owner = owner(backref.frm)
                    if back_owner:
                        add("    BACKREF 0x%X | FUNC=0x%X %s | %s" % (
                            backref.frm, back_owner[0],
                            clean(back_owner[2]), disasm(backref.frm)
                        ))
                        bucket = function_evidence.setdefault(back_owner[0], {
                            "name": back_owner[2],
                            "strings": set(),
                            "refs": set()
                        })
                        bucket["strings"].add(value)
                        bucket["refs"].add(backref.frm)

        if len(xrefs) > MAX_STRING_XREFS:
            add("  XREFS_TRUNCATED at %d" % MAX_STRING_XREFS)

    add("")
    add("MATCHING IDA NAMES")
    add("------------------")
    name_hits = []
    try:
        for ea, name in idautils.Names():
            if NAME_RE.search(name or ""):
                name_hits.append((ea, name))
    except Exception:
        add("NAME_ENUMERATION_ERROR")
        add(traceback.format_exc())

    add("Name hits=%d" % len(name_hits))
    for ea, name in sorted(name_hits)[:300]:
        refs = []
        try:
            refs = list(idautils.XrefsTo(ea))
        except Exception:
            pass
        func = owner(ea)
        add("NAME 0x%X | %s | %s | xrefs=%d" % (
            ea, clean(name), segment_name(ea), len(refs)
        ))
        if func:
            bucket = function_evidence.setdefault(func[0], {
                "name": func[2],
                "strings": set(),
                "refs": set()
            })
            bucket["strings"].add("NAME:" + name)

        for ref in refs[:20]:
            ref_owner = owner(ref.frm)
            if ref_owner:
                add("  NAME_XREF 0x%X | FUNC=0x%X %s | %s" % (
                    ref.frm, ref_owner[0], clean(ref_owner[2]), disasm(ref.frm)
                ))
                bucket = function_evidence.setdefault(ref_owner[0], {
                    "name": ref_owner[2],
                    "strings": set(),
                    "refs": set()
                })
                bucket["strings"].add("NAME_XREF:" + name)
                bucket["refs"].add(ref.frm)

    add("")
    add("FUNCTION CANDIDATES")
    add("-------------------")
    ranked = sorted(
        function_evidence.items(),
        key=lambda pair: (
            -len(pair[1]["strings"]),
            -len(pair[1]["refs"]),
            pair[0]
        )
    )
    add("Unique functions reached from target strings/names=%d" % len(ranked))

    for start, info in ranked[:MAX_FUNCTIONS]:
        evidence = (
            "strings/names=%s | ref_sites=%s"
            % (
                " || ".join(sorted(info["strings"])),
                ", ".join("0x%X" % ea for ea in sorted(info["refs"]))
            )
        )
        dump_function(start, "target string/name xref owner", evidence)

    add("")
    add("SUMMARY")
    add("-------")
    add("IDA strings enumerated: %d" % len(all_strings))
    add("Target string hits: %d" % len(string_hits))
    add("Matching IDA names: %d" % len(name_hits))
    add("Unique xref-owner functions: %d" % len(ranked))
    add("Functions dumped: %d" % min(len(ranked), MAX_FUNCTIONS))
    add("END OF TRACE")


lines = []
main()
report = "\n".join(lines) + "\n"

try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    saved = "YES"
except Exception as exc:
    saved = "NO: " + clean(exc)

try:
    subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
    clipboard = "YES"
except Exception as exc:
    clipboard = "NO: " + clean(exc)

print("Saved: " + OUTPUT + " | " + saved)
print("Clipboard: " + clipboard)
print("String hits: %d | name hits: %d | report chars: %d" % (
    len([line for line in lines if line.startswith("STRING 0x")]),
    len([line for line in lines if line.startswith("NAME 0x")]),
    len(report)
))
