import re
import struct
import traceback
import subprocess

import ida_bytes
import ida_funcs
import ida_name
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_SPMapStatus_Reflection_Dataflow_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
COMMENT_MARKER = "[SPMAP-RE-NAME]"
MAX_XREFS = 100
MAX_INSTRUCTIONS = 500
MAX_PSEUDOCODE = 18000

# Property-name data references observed in the previous consolidated trace.
# These are references to string literals, not yet assumed to be complete
# FProperty descriptors. This script decodes the surrounding metadata.
PROPERTY_STRINGS = [
    (0x10A3D4CCF, "ScaleMin"),
    (0x10A3D4CD8, "ScaleMax"),
    (0x10A3D4CE1, "MapImageOriginSize"),
    (0x10A3D4CF4, "MapCenterPosInWorld"),
    (0x10A3D4D08, "PixelSizeRate"),
    (0x10A2E23F3, "ScaleValue"),
    (0x10A3D4D16, "MaxOffset"),
    (0x10A3D4D20, "MinOffset"),
    (0x10A3D4D2A, "MapWidgetSize"),
    (0x10A3D4D38, "MapSizeInWorld"),
    (0x10A3D4C26, "SetScaleValueByAlpha"),
    (0x10A43CD1B, "SetMapImageOriginSize"),
    (0x10A43CD31, "SetMapCenterPosInWorld"),
    (0x10A43CD48, "SetPixelSizeRate"),
    (0x10A43CD92, "SetMapSizeInWorld"),
]

# All static metadata references for ScaleValue seen in the last report.
ADDITIONAL_PROPERTY_REFS = [
    (0x10C4A7A18, "ScaleMin property metadata"),
    (0x10C4A7A50, "ScaleMax property metadata"),
    (0x10C4A7B00, "MapImageOriginSize property metadata"),
    (0x10C4A7B40, "MapCenterPosInWorld property metadata"),
    (0x10C4A7B80, "PixelSizeRate property metadata"),
    (0x10BC64348, "ScaleValue additional data reference A"),
    (0x10C4A7BB8, "ScaleValue property metadata"),
    (0x10C640DF8, "ScaleValue additional data reference B"),
    (0x10C709248, "ScaleValue additional data reference C"),
    (0x10C4A7BF0, "MaxOffset property metadata"),
    (0x10C7C5A80, "MaxOffset additional data reference"),
    (0x10C4A7C30, "MinOffset property metadata"),
    (0x10C4A7C70, "MapWidgetSize property metadata"),
    (0x10C4A7CB0, "MapSizeInWorld property metadata"),
]

DATA_WINDOWS = [
    (0x10C4A7800, 0x700, "SPMapStatus reflected property metadata cluster"),
    (0x10BC64308, 0xA0, "ScaleValue external metadata reference A"),
    (0x10C640DB8, 0xA0, "ScaleValue external metadata reference B"),
    (0x10C709208, 0xA0, "ScaleValue external metadata reference C"),
    (0x10C7C5A40, 0xA0, "MaxOffset external metadata reference"),
    (0x10CB3ADB0, 0xA0, "ScaleMin and ScaleMax second metadata cluster"),
]

RENAMES = [
    # USPMapStatus native setters: exact Lua registration name/function pairs;
    # setter bodies write the corresponding reflected fields.
    (0x1073FA658, "USPMapStatus_SetMapType", "CONFIRMED", "Registered as SetMapType in USPMapStatus Lua bindings; target is the native setter."),
    (0x1073FA660, "USPMapStatus_SetScaleMin", "CONFIRMED", "Registered as SetScaleMin in USPMapStatus Lua bindings; target is the native setter."),
    (0x1073FA668, "USPMapStatus_SetScaleMax", "CONFIRMED", "Registered as SetScaleMax in USPMapStatus Lua bindings; target is the native setter."),
    (0x1073FA670, "USPMapStatus_SetAlpha", "CONFIRMED", "Registered as SetAlpha in USPMapStatus Lua bindings; target is the native setter."),
    (0x1073FA678, "USPMapStatus_SetOffset", "CONFIRMED", "Registered as SetOffset; setter writes the Offset pair at USPMapStatus +0x48."),
    (0x1073FA680, "USPMapStatus_SetMapImageOriginSize", "CONFIRMED", "Registered as SetMapImageOriginSize; setter writes MapImageOriginSize at +0x58."),
    (0x1073FA688, "USPMapStatus_SetMapCenterPosInWorld", "CONFIRMED", "Registered as SetMapCenterPosInWorld; setter writes MapCenterPosInWorld at +0x68."),
    (0x1073FA690, "USPMapStatus_SetPixelSizeRate", "CONFIRMED", "Registered as SetPixelSizeRate; setter writes PixelSizeRate at +0x78."),
    (0x1073FA698, "USPMapStatus_SetScaleValue", "CONFIRMED", "Registered as SetScaleValue; setter writes ScaleValue at +0x80."),
    (0x1073FA6A0, "USPMapStatus_SetMaxOffset", "CONFIRMED", "Registered as SetMaxOffset; setter writes MaxOffset at +0x88."),
    (0x1073FA6A8, "USPMapStatus_SetMinOffset", "CONFIRMED", "Registered as SetMinOffset; setter writes MinOffset at +0x98."),
    (0x1073FA6B0, "USPMapStatus_SetMapWidgetSize", "CONFIRMED", "Registered as SetMapWidgetSize; setter writes MapWidgetSize at +0xA8."),
    (0x1073FA6B8, "USPMapStatus_SetMapSizeInWorld", "CONFIRMED", "Registered as SetMapSizeInWorld; setter writes MapSizeInWorld at +0xB8."),

    # USPMapStatus native coordinate and geometry methods.
    (0x1073FA770, "USPMapStatus_PosWorldToMap", "CONFIRMED", "Lua method registration and native body verified; performs world-position to map-position conversion."),
    (0x1073FA7CC, "USPMapStatus_PosMapToWorld", "CONFIRMED", "Lua method registration and inverse native body verified; converts map position to world position."),
    (0x1073FA830, "USPMapStatus_SizeMapToWorld", "CONFIRMED", "Lua method registration and native body verified; converts map size to world size."),
    (0x1073FA868, "USPMapStatus_SizeWorldToMap", "CONFIRMED", "Lua method registration and native body verified; converts world size to map size."),
    (0x1073FA898, "USPMapStatus_CalcOffsetMoveToViewPos", "CONFIRMED", "Previously traced native function implements the offset/move-to-view-position calculation."),
    (0x1073FA8F8, "USPMapStatus_WorldPosToMapOffset", "CONFIRMED", "Lua method registration and native body verified; returns normalized offset from world position."),
    (0x1073FA9E0, "USPMapStatus_WorldPosToMapLocation", "CONFIRMED", "Lua method registration and native body verified; returns map location from world position."),
    (0x1073FAA5C, "USPMapStatus_WidgetPosToMapLocation", "CONFIRMED", "Lua method registration and native body verified; converts widget position to map location."),
    (0x1073FAA78, "USPMapStatus_GetCurMapFrameSize", "CONFIRMED", "Previously traced function returns current map-frame dimensions."),
    (0x1073FAB20, "USPMapStatus_WorldPosToMapOriginPos", "CONFIRMED", "Lua method registration and native body verified; derives map-origin position from world position."),
    (0x1073FAB78, "USPMapStatus_CalcDuctMapPoints", "CONFIRMED", "Previously traced native method calculates duct-map points."),

    # Lua-facing argument adapters: each adapter parses Lua arguments and calls
    # the exact native USPMapStatus/USPMapSystem method listed in its body.
    (0x106158E14, "USPMapStatus_Lua_PosMapToWorld", "CONFIRMED", "Lua argument adapter parses map coordinates and calls native PosMapToWorld at 0x1073FA7CC."),
    (0x106158FE4, "USPMapStatus_Lua_PosWorldToMap", "CONFIRMED", "Lua argument adapter parses world coordinates and calls native PosWorldToMap at 0x1073FA770."),
    (0x1061593D0, "USPMapStatus_Lua_SizeMapToWorld", "CONFIRMED", "Lua argument adapter calls native SizeMapToWorld at 0x1073FA830."),
    (0x1061595A0, "USPMapStatus_Lua_SizeWorldToMap", "CONFIRMED", "Lua argument adapter calls native SizeWorldToMap at 0x1073FA868."),
    (0x106159770, "USPMapStatus_Lua_WidgetPosToMapLocation", "CONFIRMED", "Lua argument adapter calls native WidgetPosToMapLocation at 0x1073FAA5C."),
    (0x106159940, "USPMapStatus_Lua_WorldPosToMapLocation", "CONFIRMED", "Lua argument adapter calls native WorldPosToMapLocation at 0x1073FA9E0."),
    (0x106159B10, "USPMapStatus_Lua_WorldPosToMapOffset", "CONFIRMED", "Lua argument adapter calls native WorldPosToMapOffset at 0x1073FA8F8."),
    (0x106159CE0, "USPMapStatus_Lua_WorldPosToMapOriginPos", "CONFIRMED", "Lua argument adapter calls native WorldPosToMapOriginPos at 0x1073FAB20."),
    (0x10615A86C, "USPMapSystem_Lua_CreateMapStatus", "CONFIRMED", "Lua adapter parses a uint32 key and calls USPMapSystem CreateMapStatus at 0x1073FB218."),
    (0x10615ADE4, "USPMapSystem_Lua_GetMapStatus", "CONFIRMED", "Lua adapter parses a uint32 key and calls USPMapSystem GetMapStatus at 0x1073FB3B4."),
    (0x10615AEB8, "USPMapSystem_Lua_QueryMapMiniGridTagsData", "CONFIRMED", "Argument parser calls QueryMapMiniGridTagsData at 0x1073FBFE8; identified by callee, not adjacent metadata string."),
    (0x10615B0A4, "USPMapSystem_Lua_QueryTagsData", "CONFIRMED", "Argument parser calls QueryTagsData at 0x1073FB914."),
    (0x10615B290, "USPMapSystem_Lua_RemoveTagFromMiniGrid", "CONFIRMED", "Argument parser calls RemoveTagFromMiniGrid at 0x1073FC228."),
    (0x10615B4C4, "USPMapSystem_Lua_SetTagToGrid", "CONFIRMED", "Argument parser calls SetTagToGrid at 0x1073FBAD0."),
    (0x10615B6F8, "USPMapSystem_Lua_SetTagToMapMiniGrid", "CONFIRMED", "Argument parser calls SetTagToMapMiniGrid at 0x1073FC158."),

    # USPMapSystem native methods: names are paired with function pointers in
    # the USPMapSystem Lua registration table at 0x107419D4C.
    (0x1073FB0D8, "USPMapSystem_CalcRectIndicator", "CONFIRMED", "Registered by exact name/function-pointer pair CalcRectIndicator."),
    (0x1073FB218, "USPMapSystem_CreateMapStatus", "CONFIRMED", "Registered by exact name/function-pointer pair CreateMapStatus."),
    (0x1073FB3B4, "USPMapSystem_GetMapStatus", "CONFIRMED", "Registered by exact name/function-pointer pair GetMapStatus."),
    (0x1073FB448, "USPMapSystem_DestroyMapStatus", "CONFIRMED", "Registered by exact name/function-pointer pair DestroyMapStatus."),
    (0x1073FB580, "USPMapSystem_CreateMapGrid", "CONFIRMED", "Registered by exact name/function-pointer pair CreateMapGrid."),
    (0x1073FB6EC, "USPMapSystem_GetMapGrid", "CONFIRMED", "Registered by exact name/function-pointer pair GetMapGrid."),
    (0x1073FB780, "USPMapSystem_DestroyMapGrid", "CONFIRMED", "Registered by exact name/function-pointer pair DestroyMapGrid."),
    (0x1073FB8B8, "USPMapSystem_DestroyAllMapGrid", "CONFIRMED", "Registered by exact name/function-pointer pair DestroyAllMapGrid."),
    (0x1073FB914, "USPMapSystem_QueryTagsData", "CONFIRMED", "Registered by exact name/function-pointer pair QueryTagsData."),
    (0x1073FBAD0, "USPMapSystem_SetTagToGrid", "CONFIRMED", "Registered by exact name/function-pointer pair SetTagToGrid."),
    (0x1073FBBC4, "USPMapSystem_BuildMapGrid", "CONFIRMED", "Registered by exact name/function-pointer pair BuildMapGrid."),
    (0x1073FBCA0, "USPMapSystem_CreateMapMiniGrid", "CONFIRMED", "Registered by exact name/function-pointer pair CreateMapMiniGrid."),
    (0x1073FBE0C, "USPMapSystem_GetMapMiniGrid", "CONFIRMED", "Registered by exact name/function-pointer pair GetMapMiniGrid."),
    (0x1073FBE80, "USPMapSystem_DestroyMapMiniGrid", "CONFIRMED", "Registered by exact name/function-pointer pair DestroyMapMiniGrid."),
    (0x1073FBF8C, "USPMapSystem_DestroyAllMapMiniGrid", "CONFIRMED", "Registered by exact name/function-pointer pair DestroyAllMapMiniGrid."),
    (0x1073FBFE8, "USPMapSystem_QueryMapMiniGridTagsData", "CONFIRMED", "Registered by exact name/function-pointer pair QueryMapMiniGridTagsData."),
    (0x1073FC158, "USPMapSystem_SetTagToMapMiniGrid", "CONFIRMED", "Registered by exact name/function-pointer pair SetTagToMapMiniGrid."),
    (0x1073FC228, "USPMapSystem_RemoveTagFromMiniGrid", "CONFIRMED", "Registered by exact name/function-pointer pair RemoveTagFromMiniGrid."),

    # Lua registration and bridge helpers.
    (0x1074139FC, "USPMapStatus_RegisterLuaType", "CONFIRMED", "Registers reflected fields and methods under the Lua type name USPMapStatus."),
    (0x107419D4C, "USPMapSystem_RegisterLuaType", "CONFIRMED", "Registers USPMapSystem methods using explicit Lua names and native function pointers."),
    (0x107414F1C, "HYP_USPMapStatus_RegisterScalarMethodBridge", "HYPOTHESIS", "Called for scalar methods such as SetScaleMin/SetScaleMax/SetAlpha; bridge-helper role is supported, exact generic semantics not fully proven."),
    (0x107415058, "HYP_USPMapStatus_RegisterPairMethodBridge", "HYPOTHESIS", "Called for pair setters such as SetOffset/SetMapCenterPosInWorld; exact closure/bridge details remain partially unresolved."),
    (0x107416E64, "HYP_USPMapStatus_ScalarMethodDispatchThunk", "HYPOTHESIS", "Identified as scalar-setter dispatch target in the registration path; exact ABI/dispatch semantics not fully reconstructed."),
    (0x107417294, "HYP_USPMapStatus_PairMethodDispatchThunk", "HYPOTHESIS", "Identified as pair-setter dispatch target in the registration path; exact ABI/dispatch semantics not fully reconstructed."),
    (0x107414390, "HYP_USPMapStatus_RegisterMapTypeProperty", "HYPOTHESIS", "Registration helper immediately follows reflected MapType property name; exact helper semantics need further inspection."),
    (0x107414624, "HYP_USPMapStatus_RegisterScalarProperty", "HYPOTHESIS", "Registration helper is used for ScaleMin, ScaleMax, Alpha, PixelSizeRate, and ScaleValue properties."),
    (0x1074148B8, "HYP_USPMapStatus_RegisterVectorProperty", "HYPOTHESIS", "Registration helper is used for Offset, MapImageOriginSize, MapCenterPosInWorld, MaxOffset, MinOffset, MapWidgetSize, and MapSizeInWorld."),
    (0x107414B4C, "HYP_USPMapStatus_RegisterArrayProperty", "HYPOTHESIS", "Registration helper is used for DuctMapPosList and DuctMapDirList."),

    # Reflected class setup and MapTile metadata.
    (0x106159FC8, "SPMapStatus_GetOrRegisterUClass", "CONFIRMED", "Lazily registers/returns the SPMapStatus UClass in qword_10D597848; class name and class size are explicit."),
    (0x10615A0AC, "SPMapStatus_EnsureUClass", "CONFIRMED", "Lazy SPMapStatus class-registration thunk referenced by MapStatusMap value metadata."),
    (0x106159E6C, "SPMapStatus_RegisterCalcAlphaByScaleValue", "CONFIRMED", "SPMapStatus reflected initializer registers CalcAlphaByScaleValue by name."),
    (0x10615A070, "HYP_SPMapStatus_InitializeInstanceFields", "HYPOTHESIS", "Class initializer supplies this function as an object-init callback; observed zeroing of instance fields +0xC8 and +0xD8, full initialization role not yet mapped."),
    (0x1061572C4, "SPMapGrid_GetOrRegisterUClass", "CONFIRMED", "Lazy SPMapGrid class registration helper; called from CreateMapGrid path."),
    (0x106157168, "SPMapGrid_InitializeReflectedClass", "CONFIRMED", "SPMapGrid class initializer explicitly registers BuildGrid."),
    (0x10615721C, "SPMapGrid_EnsureUClass", "CONFIRMED", "Lazy SPMapGrid class-registration thunk using reflected initializer callback."),
    (0x10615737C, "SPMapGrid_GetOrRegisterUClassFromProperty", "CONFIRMED", "MapGridMap value descriptor references this lazy UClass initializer."),
    (0x106157D48, "SPMapMiniGrid_GetOrRegisterUClass", "CONFIRMED", "Lazy SPMapMiniGrid class-registration helper; called by CreateMapMiniGrid."),
    (0x106157BEC, "SPMapMiniGrid_InitializeReflectedClass", "CONFIRMED", "SPMapMiniGrid reflected initializer registers GetOverlappedCoords."),
    (0x106157CA0, "HYP_SPMapMiniGrid_AlternateUClassInitializer", "HYPOTHESIS", "Performs the same SPMapMiniGrid UClass registration pattern as nearby helpers; reason for duplicate entry point is not resolved."),
    (0x106157E00, "HYP_SPMapMiniGrid_PropertyUClassInitializer", "HYPOTHESIS", "Referenced by MapMiniGridMap value descriptor and performs lazy UClass registration; exact descriptor callback role needs more verification."),
    (0x10615D2DC, "SPMapTile_InitializeDescriptor", "CONFIRMED", "Initializes the MapTile reflected descriptor through sub_10141DE24 and qword_10D426160."),
    (0x10615D574, "SPMapTile_RegisterDescriptor", "CONFIRMED", "Registers reflected type MapTile in /Script/SPGameFramework."),
    (0x10615D5C4, "HYP_SPMapTile_AllocateDescriptorTail", "HYPOTHESIS", "Allocates a 16-byte metadata object and writes descriptor vtable/constant; precise metadata structure not identified."),
    (0x10615D5F4, "HYP_SPMapTile_SetDescriptorFlag", "HYPOTHESIS", "Sets byte +4 to 1 in a MapTile metadata object; semantic meaning of the flag is unknown."),
    (0x10615D600, "HYP_SPMapTile_EnsureMetadataType", "HYPOTHESIS", "Lazily initializes qword_10D597898 from off_10C4ABF28; exact nested metadata type not yet decoded."),
    (0x10607FD14, "SPGameFramework_GetPackageDescriptor", "CONFIRMED", "Returns the /Script/SPGameFramework package descriptor."),

    # SPMapView and generic image tile-view integration.
    (0x106B832B8, "USPImageTileView_SetTileSize", "CONFIRMED", "Exact setter target used by SPMapView setup and USPImageTileView Lua registration."),
    (0x106B83504, "USPImageTileView_SetTotalSize", "CONFIRMED", "Exact SetTotalSize target used by SPMapView setup and USPImageTileView registration."),
    (0x106B8373C, "USPImageTileView_AddTile", "CONFIRMED", "Exact AddTile method; body places each tile at TileSize * row/column and normalizes widget geometry."),
    (0x106BA8F48, "USPImageTileView_RegisterLuaType", "CONFIRMED", "Lua registration table for USPImageTileView exposes AddTile/RemoveTile/GetTileTexture/SetTileSize/SetTotalSize."),
    (0x106BAF2CC, "USPMapView_RegisterLuaType", "CONFIRMED", "Lua registration table for USPMapView exposes map-tile material operations."),
    (0x106B82CB4, "HYP_SPMapView_ConfigureTileView", "HYPOTHESIS", "Setup path calls SetTileSize and SetTotalSize, then iterates MapTile entries and calls AddTile; full caller/UI lifecycle not proven."),
    (0x10481D208, "HYP_USPImageTileView_RegisterReflectedProperties", "HYPOTHESIS", "Builds reflected Size/TileCount/TileSize/TileBorderSize properties; exact owning class still needs confirmation."),
    (0x1047530E0, "HYP_TextureProperty_InitializeDescriptor", "HYPOTHESIS", "Referenced by MapTile Texture property metadata; exact generic property descriptor role inferred from type metadata."),
    (0x1041EDE5C, "HYP_MaterialProperty_InitializeDescriptor", "HYPOTHESIS", "Referenced by MapTile Material property metadata; exact generic property descriptor role inferred from type metadata."),

    # Generic helpers: keep HYP_ because their precise generic template/types
    # or full call contracts have not been reconstructed.
    (0x107421EE4, "HYP_GenericHashTable_InsertEntry", "HYPOTHESIS", "Observed as a generic 24-byte hash-table entry/bucket-chain insertion helper; concrete container specialization is unresolved."),
    (0x101415854, "HYP_UObject_InitializeConstructionParams", "HYPOTHESIS", "Zeroes/initializes generic UObject construction parameters; helper is not map-specific."),
    (0x10141589C, "HYP_UObject_ConstructFromInitializationParams", "HYPOTHESIS", "Generic UObject construction helper called by CreateMapStatus; exact allocator/constructor contract remains partly unresolved."),
    (0x107414DE0, "HYP_USPMapStatus_RegisterMapTypeMethodBridge", "HYPOTHESIS", "Called while registering SetMapType in the Lua binding sequence; exact generic bridge implementation remains to be reconstructed."),
]

FUNCTIONS = [
    (0x1074139FC, "USPMapStatus Lua type registration"),
    (0x107414390, "HYP property-registration helper for MapType"),
    (0x107414624, "HYP scalar reflected-property registration helper"),
    (0x1074148B8, "HYP pair/vector reflected-property registration helper"),
    (0x107414B4C, "HYP array reflected-property registration helper"),
    (0x107414DE0, "HYP SetMapType method-registration bridge"),
    (0x107414F1C, "HYP scalar method-registration bridge"),
    (0x107415058, "HYP pair method-registration bridge"),
    (0x107416E64, "HYP scalar method dispatch target"),
    (0x107417294, "HYP pair method dispatch target"),
    (0x106159E6C, "SPMapStatus reflected class initializer"),
    (0x106159FC8, "SPMapStatus lazy UClass registration"),
    (0x10615A070, "SPMapStatus object initialization callback"),
    (0x10615A0AC, "SPMapStatus class reference initializer"),
    (0x10742D264, "global initializer that registers map Lua types"),
    (0x1073FB218, "USPMapSystem CreateMapStatus"),
    (0x107419D4C, "USPMapSystem Lua type registration"),
    (0x10615A86C, "CreateMapStatus Lua argument adapter"),
    (0x10615ADE4, "GetMapStatus Lua argument adapter"),
]

# Search broad but map-specific string groups. Results are filtered by exact
# semantic terms and xrefs, avoiding generic substring matches like setOffset:.
MAP_STRING_RE = re.compile(
    r"(?:^|[^A-Za-z0-9_])(?:C_)?(?:MapTable|MapRegionInfo|MapTile|MapLandmark|"
    r"MapStatus|MapGrid|MapMiniGrid|MapCenterPosInWorld|PixelSizeRate|"
    r"MapImageOriginSize|MapWidgetSize|MapSizeInWorld|ScaleValue|"
    r"TileRowNum|TileColNum|RegionInfo|Landmark|WorldPosToMap|"
    r"PosWorldToMap|PosMapToWorld|SetMapCenterPosInWorld|"
    r"SetMapSizeInWorld|SetPixelSizeRate|SetMapImageOriginSize)(?:[^A-Za-z0-9_]|$)",
    re.IGNORECASE
)
LUA_HINT_RE = re.compile(r"(?:map|world|tile|region|landmark|scale|offset)", re.IGNORECASE)

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1200):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "...<truncated>"


def owner(ea):
    try:
        f = ida_funcs.get_func(ea)
        if f is None:
            return None
        return f
    except Exception:
        return None


def read_string(ea):
    for typ in (getattr(idc, "STRTYPE_C", 0), getattr(idc, "STRTYPE_C_16", -1)):
        try:
            raw = idc.get_strlit_contents(ea, -1, typ)
            if raw:
                if isinstance(raw, bytes):
                    if typ == getattr(idc, "STRTYPE_C_16", -999):
                        return raw.decode("utf-16le", "replace")
                    return raw.decode("utf-8", "replace")
                return str(raw)
        except Exception:
            pass
    return None


def describe_qword(value):
    if value == 0:
        return "NULL"
    parts = []
    try:
        if ida_bytes.is_loaded(value):
            name = idc.get_name(value)
            if name:
                parts.append("name=" + clean(name, 180))
            f = owner(value)
            if f:
                parts.append("function=0x%X-0x%X %s" % (
                    f.start_ea, f.end_ea, clean(idc.get_func_name(f.start_ea), 180)
                ))
            string = read_string(value)
            if string:
                parts.append("string=%r" % clean(string, 180))
    except Exception:
        pass
    return "; ".join(parts) if parts else "unresolved"


def dump_xrefs(ea, label, max_refs=MAX_XREFS):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add("XREF_ERROR 0x%X %s" % (ea, clean(exc)))
        return []
    add("XREF 0x%X | %s | COUNT=%d" % (ea, label, len(refs)))
    for ref in refs[:max_refs]:
        f = owner(ref.frm)
        dis = idc.generate_disasm_line(ref.frm, 0) or ""
        if f:
            name = idc.get_func_name(f.start_ea) or ("sub_%X" % f.start_ea)
            add("  CODE 0x%X | FUNC=0x%X %s | %s" % (
                ref.frm, f.start_ea, clean(name, 200), clean(dis, 350)
            ))
        else:
            add("  DATA 0x%X | %s" % (ref.frm, clean(dis, 350)))
    if len(refs) > max_refs:
        add("  TRUNCATED=%d" % (len(refs) - max_refs))
    return refs


def dump_window(base, size, label):
    add("")
    add("=" * 104)
    add("DATA WINDOW 0x%X SIZE=0x%X | %s" % (base, size, label))
    try:
        raw = ida_bytes.get_bytes(base, size)
    except Exception:
        raw = None
    if raw is None:
        add("UNREADABLE")
        return
    for off in range(0, len(raw), 16):
        add("  +0x%04X %s" % (off, raw[off:off + 16].hex()))
    add("QWORD VIEW")
    for off in range(0, len(raw) - 7, 8):
        ea = base + off
        value = ida_bytes.get_qword(ea)
        if value >= 0x100000000:
            desc = describe_qword(value)
        else:
            desc = "scalar"
        add("  +0x%04X [0x%X] 0x%016X | %s" % (
            off, ea, value, desc
        ))


def dump_function(ea, label):
    f = ida_funcs.get_func(ea)
    add("")
    add("=" * 104)
    if f is None:
        add("FUNCTION 0x%X NOT_DEFINED | %s" % (ea, label))
        return
    start, end = f.start_ea, f.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION 0x%X-0x%X %s | %s" % (
        start, end, clean(name, 200), label
    ))
    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            caller = owner(ref)
            if caller:
                callers.add((caller.start_ea, ref, idc.get_func_name(caller.start_ea)))
    except Exception:
        pass
    add("CALLERS=%d" % len(callers))
    for cstart, call_ea, cname in sorted(callers)[:MAX_XREFS]:
        add("  0x%X at 0x%X %s" % (cstart, call_ea, clean(cname, 180)))
    add("DISASSEMBLY")
    count = 0
    try:
        for item in idautils.FuncItems(start):
            dis = idc.generate_disasm_line(item, 0) or ""
            add("  0x%X %s" % (item, clean(dis, 400)))
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("  TRUNCATED_AFTER=%d" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())
    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudo = str(ida_hexrays.decompile(start))
            add(pseudo[:MAX_PSEUDOCODE] + (
                "\n...<truncated>" if len(pseudo) > MAX_PSEUDOCODE else ""
            ))
        except Exception as exc:
            add("DECOMPILE_ERROR=" + clean(exc))


def dump_property_refs():
    add("")
    add("A. REFLECTED PROPERTY STRING REFERENCES")
    add("---------------------------------------")
    for ea, name in PROPERTY_STRINGS:
        refs = dump_xrefs(ea, name)
        for ref in refs:
            if owner(ref.frm) is None:
                # The address is a data slot holding a string pointer.
                # Dump a bounded context to identify its owning descriptor.
                dump_xrefs(ref.frm, name + " data-slot xrefs", max_refs=30)


def discover_map_strings():
    add("")
    add("B. WIDER MAP / LUA / CONFIG STRING SEARCH")
    add("-----------------------------------------")
    try:
        all_strings = list(idautils.Strings())
    except Exception as exc:
        add("STRING_ENUMERATION_ERROR=" + clean(exc))
        return
    map_hits = []
    lua_hits = []
    for item in all_strings:
        value = clean(str(item), 260)
        ea = int(item.ea)
        if MAP_STRING_RE.search(value):
            map_hits.append((ea, value))
        elif LUA_HINT_RE.search(value) and (
            "map" in value.lower() or "tile" in value.lower()
        ):
            lua_hits.append((ea, value))
    add("MAP_SEMANTIC_STRINGS=%d" % len(map_hits))
    for ea, value in map_hits[:500]:
        add("STRING 0x%X %r" % (ea, value))
        dump_xrefs(ea, value, max_refs=20)
    add("SECONDARY_LUA_OR_RESOURCE_HINT_STRINGS=%d" % len(lua_hits))
    for ea, value in lua_hits[:100]:
        add("STRING 0x%X %r" % (ea, value))
        dump_xrefs(ea, value, max_refs=8)
    if len(map_hits) > 500:
        add("MAP_STRING_LIST_TRUNCATED=%d" % (len(map_hits) - 500))
    if len(lua_hits) > 100:
        add("SECONDARY_STRING_LIST_TRUNCATED=%d" % (len(lua_hits) - 100))


def audit_metadata_addresses():
    add("")
    add("C. REFERENCE SLOTS AND THEIR NEIGHBORHOODS")
    add("------------------------------------------")
    seen = set()
    for ea, label in ADDITIONAL_PROPERTY_REFS:
        add("")
        add("REFERENCE_SLOT 0x%X | %s | segment=%s" % (
            ea, label, idc.get_segm_name(ea) or "?"
        ))
        dump_xrefs(ea, label + " address xrefs", max_refs=40)
        base = ea - 0x40
        if base not in seen:
            seen.add(base)
            dump_window(base, 0xA0, label + " context")


def inspect_map_status_registration():
    add("")
    add("D. USPMapStatus REFLECTION REGISTRATION FUNCTIONS")
    add("-------------------------------------------------")
    for ea, label in FUNCTIONS:
        dump_function(ea, label)


def apply_project_renames():
    add("")
    add("E. COMPLETE PROJECT FUNCTION RENAME MANIFEST")
    add("---------------------------------------------")
    counts = {"RENAMED": 0, "ALREADY_CORRECT": 0,
              "SKIP_NON_GENERIC_EXISTING_NAME": 0,
              "SKIP_NOT_FUNCTION": 0, "NAME_COLLISION_OR_ERROR": 0,
              "COMMENT_ERRORS": 0}
    seen_eas = set()
    seen_names = {}
    for ea, desired, confidence, evidence in RENAMES:
        if ea in seen_eas:
            add("DUPLICATE_MANIFEST_EA 0x%X %s" % (ea, desired))
            continue
        seen_eas.add(ea)
        if confidence == "HYPOTHESIS" and not desired.startswith("HYP_"):
            add("MANIFEST_ERROR missing HYP_ prefix 0x%X %s" % (ea, desired))
            continue
        if confidence == "CONFIRMED" and desired.startswith("HYP_"):
            add("MANIFEST_ERROR confirmed name has HYP_ 0x%X %s" % (ea, desired))
            continue
        if desired in seen_names:
            add("MANIFEST_NAME_COLLISION %s at 0x%X and 0x%X" %
                (desired, seen_names[desired], ea))
            continue
        seen_names[desired] = ea

        f = ida_funcs.get_func(ea)
        if f is None or f.start_ea != ea:
            add("SKIP_NOT_FUNCTION 0x%X desired=%s" % (ea, desired))
            counts["SKIP_NOT_FUNCTION"] += 1
            continue

        current = idc.get_name(ea) or ""
        if current == desired:
            status = "ALREADY_CORRECT"
            counts[status] += 1
        else:
            old_comment = ida_funcs.get_func_cmt(f, 0) or ""
            owned_hypothesis = current.startswith("HYP_") and COMMENT_MARKER in old_comment
            if (not current) or current.startswith((
                "sub_", "nullsub_", "loc_", "unk_", "byte_", "word_",
                "dword_", "qword_", "off_", "FUN_"
            )) or owned_hypothesis:
                try:
                    ok = ida_name.set_name(ea, desired, ida_name.SN_CHECK)
                except Exception as exc:
                    ok = False
                    add("SET_NAME_EXCEPTION 0x%X %s" % (ea, clean(exc)))
                if ok:
                    status = "RENAMED"
                    counts[status] += 1
                else:
                    status = "NAME_COLLISION_OR_ERROR"
                    counts[status] += 1
            else:
                status = "SKIP_NON_GENERIC_EXISTING_NAME"
                counts[status] += 1

        old = ida_funcs.get_func_cmt(f, 0) or ""
        block = "%s %s\nEvidence: %s" % (COMMENT_MARKER, confidence, evidence)
        if COMMENT_MARKER in old:
            old = old.split(COMMENT_MARKER, 1)[0].rstrip()
        new_comment = (old + "\n\n" + block).strip() if old else block
        try:
            if not ida_funcs.set_func_cmt(f, new_comment, 0):
                counts["COMMENT_ERRORS"] += 1
                add("COMMENT_WRITE_FAILED 0x%X" % ea)
        except Exception as exc:
            counts["COMMENT_ERRORS"] += 1
            add("COMMENT_WRITE_EXCEPTION 0x%X %s" % (ea, clean(exc)))

        add("%s 0x%X | %s | confidence=%s" %
            (status, ea, idc.get_name(ea), confidence))

    add("PROJECT_RENAME_COUNTS " + repr(counts))
    add("PROJECT_RENAME_MANIFEST_ENTRIES=%d" % len(RENAMES))


def main():
    add("SILVER PALACE SPMapStatus REFLECTION DATAFLOW TRACE")
    add("==================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 300))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Static IDA database analysis. No process attachment, live memory reads, binary patches, or game writes.")
    add("This pass inspects reflected property metadata and registration helpers; it does not infer a table-to-setter path without evidence.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X; no renames performed." % EXPECTED_IMAGEBASE)
        return
    dump_property_refs()
    discover_map_strings()
    audit_metadata_addresses()
    for base, size, label in DATA_WINDOWS:
        dump_window(base, size, label)
    inspect_map_status_registration()
    apply_project_renames()
    add("")
    add("TOTAL_RENAME_MANIFEST_ENTRIES=%d" % len(RENAMES))
    add("END OF TRACE")


try:
    main()
except Exception:
    add("FATAL_ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    save_status = "OK"
except Exception as exc:
    save_status = "ERROR " + clean(exc)
try:
    cp = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True,
                        capture_output=True, check=False)
    clipboard_status = "EXIT=%s" % cp.returncode
except Exception as exc:
    clipboard_status = "ERROR " + clean(exc)
print(report)
print("REPORT_PATH=" + OUTPUT)
print("SAVE_STATUS=" + save_status)
print("CLIPBOARD_STATUS=" + clipboard_status)
