import re
import subprocess
import traceback

import ida_funcs
import ida_name
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_SPMapView_Layout_Record_Dispatch_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
COMMENT_MARKER = "[SPMAP-RE-NAME]"
MAX_CALLERS = 180
MAX_CALLEES = 100
MAX_SELECTED_INSTRUCTIONS = 900
MAX_PSEUDOCODE_CHARS = 26000
MAX_STRING_HITS = 100
MAX_STRING_XREFS = 40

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
    # New evidence-supported hypotheses from the completed AddTile trace.
    (0x10615BE24, "HYP_SPMapView_AddTileFromGridIterator", "HYPOTHESIS", "The function advances a map-view iterator, obtains two integer grid coordinates, and passes them to USPImageTileView_AddTile at 0x106B8373C; the exact owning UI component role remains to be confirmed."),
    (0x104618848, "HYP_SPMapTile_CreateImageWidget", "HYPOTHESIS", "Called by USPImageTileView_AddTile and allocates/initializes a vtable-backed image/widget object plus wrapper; exact reflected widget class identity is not yet proven."),
    (0x106BB96BC, "HYP_GenericHashTable_FindOrInsertEntry", "HYPOTHESIS", "The body hashes a 64-bit key and performs bucket lookup/insertion; the exact container specialization and its role in the tile path remain unresolved."),
    (0x1041E5EB8, "HYP_LayoutUpdate_UpsertFloatRecord", "HYPOTHESIS", "Maintains a variable-length array of 48-byte records keyed by a pointer plus byte/dword discriminators; updates four float fields and invokes 0x1041E5AA0 when the tuple changes. Concrete widget property semantics and dispatch behavior remain unresolved.")
]

TARGETS = [
    (0x1041E5EB8, "underlying layout / widget operation called by the SPMapView placement wrapper"),
    (0x1041EDA14, "thin wrapper used by AddTile to invoke the underlying layout operation"),
    (0x104618848, "tile image/widget construction helper called by AddTile"),
    (0x10615BE24, "map-view grid iterator caller of AddTile"),
    (0x106B8373C, "USPImageTileView AddTile native handler"),
    (0x106B82CB4, "SPMapView initial tile setup and refresh path"),
    (0x106B832B8, "USPImageTileView SetTileSize implementation"),
    (0x106B83504, "USPImageTileView SetTotalSize implementation"),
    (0x106BB96BC, "hash-based lookup/insert helper used by tile paths"),
    (0x10615D2DC, "MapTile reflected descriptor initialization"),
    (0x10615D574, "MapTile reflected type registration"),
    (0x1041E5AA0, "operation dispatcher called when an existing/new layout record changes"),
    (0x1041F69E8, "dynamic record-array growth helper called by the layout record updater"),
    (0x1041EAE2C, "first alternate caller of the four-float record updater"),
    (0x1041EC188, "second alternate caller of the four-float record updater"),
    (0x1041ED934, "third alternate caller of the four-float record updater"),
    (0x1041EDA8C, "fourth alternate caller of the four-float record updater"),
    (0x1041EDB7C, "tail-call wrapper into the four-float record updater"),
]

GLOBAL_REFERENCES = [
    (0x10BCB7660, "vtable/interface constant observed in tile widget construction"),
    (0x10B89EED0, "secondary vtable/interface constant observed in tile widget construction"),
    (0x10BB5C660, "tertiary vtable/interface constant observed in tile widget construction"),
    (0x10B651338, "base/interface constant observed in tile widget construction"),
    (0x10BCB9748, "wrapper vtable observed in tile widget construction"),
]

STRING_RE = re.compile(
    r"(CanvasPanelSlot|OverlaySlot|HorizontalBoxSlot|VerticalBoxSlot|"
    r"SetPosition|SetSize|SetDesiredSize|SetOffsets|SetAnchors|SetAlignment|"
    r"SetAutoSize|SetPadding|SetRenderTranslation|SetRenderScale|"
    r"SetBrush|SetResourceObject|MapTile|TileSizeX|TileSizeY|"
    r"AddTile|RemoveTile|SetTileSize|SetMapSize|SPMapView|USPMapView|"
    r"WidgetLayout|WidgetGeometry|ImageWidget|UImage)",
    re.IGNORECASE
)


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1800):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def generic_name(name):
    if not name:
        return True
    prefixes = (
        "sub_", "nullsub_", "loc_", "unk_", "byte_", "word_",
        "dword_", "qword_", "off_", "unk", "FUN_"
    )
    return name.startswith(prefixes)


def write_function_comment(func, confidence, evidence):
    old = ida_funcs.get_func_cmt(func, 0) or ""
    block = "%s %s\nEvidence: %s" % (
        COMMENT_MARKER, confidence, evidence
    )
    if COMMENT_MARKER in old:
        old = old.split(COMMENT_MARKER, 1)[0].rstrip()
    new_comment = (old + "\n\n" + block).strip() if old else block
    return ida_funcs.set_func_cmt(func, new_comment, 0)


def apply_renames():
    add("A. APPLY COMPLETE ACCUMULATED FUNCTION RENAME MANIFEST")
    add("------------------------------------------------------")
    counts = {
        "RENAMED": 0,
        "ALREADY_CORRECT": 0,
        "SKIP_NON_GENERIC_EXISTING_NAME": 0,
        "SKIP_NOT_FUNCTION": 0,
        "NAME_COLLISION_OR_ERROR": 0,
        "COMMENT_ERRORS": 0,
        "MANIFEST_ERRORS": 0,
    }
    seen_eas = set()
    seen_names = {}

    for ea, desired, confidence, evidence in RENAMES:
        if ea in seen_eas:
            add("MANIFEST_DUPLICATE_EA 0x%X %s" % (ea, desired))
            counts["MANIFEST_ERRORS"] += 1
            continue
        seen_eas.add(ea)

        if confidence == "HYPOTHESIS" and not desired.startswith("HYP_"):
            add("MANIFEST_ERROR missing HYP_ prefix 0x%X %s" % (ea, desired))
            counts["MANIFEST_ERRORS"] += 1
            continue
        if confidence == "CONFIRMED" and desired.startswith("HYP_"):
            add("MANIFEST_ERROR confirmed name has HYP_ 0x%X %s" % (ea, desired))
            counts["MANIFEST_ERRORS"] += 1
            continue
        if desired in seen_names:
            add("MANIFEST_NAME_COLLISION %s at 0x%X and 0x%X" %
                (desired, seen_names[desired], ea))
            counts["MANIFEST_ERRORS"] += 1
            continue
        seen_names[desired] = ea

        func = ida_funcs.get_func(ea)
        if func is None or func.start_ea != ea:
            add("SKIP_NOT_FUNCTION 0x%X desired=%s" % (ea, desired))
            counts["SKIP_NOT_FUNCTION"] += 1
            continue

        current = idc.get_name(ea) or ""
        if current == desired:
            status = "ALREADY_CORRECT"
            counts[status] += 1
        else:
            old_comment = ida_funcs.get_func_cmt(func, 0) or ""
            owned_hypothesis = current.startswith("HYP_") and COMMENT_MARKER in old_comment
            if generic_name(current) or owned_hypothesis:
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

        try:
            if not write_function_comment(func, confidence, evidence):
                counts["COMMENT_ERRORS"] += 1
                add("COMMENT_WRITE_FAILED 0x%X" % ea)
        except Exception as exc:
            counts["COMMENT_ERRORS"] += 1
            add("COMMENT_EXCEPTION 0x%X %s" % (ea, clean(exc)))

        add("%s 0x%X | requested=%s | confidence=%s | current=%s" %
            (status, ea, desired, confidence, idc.get_name(ea) or "<unnamed>"))

    add("RENAME_APPLY_COUNTS " + repr(counts))
    add("RENAME_MANIFEST_ENTRIES=%d" % len(RENAMES))
    return counts


def verify_renames():
    add("")
    add("B. VERIFY ACTUAL IDA NAMES AND FUNCTION COMMENTS")
    add("------------------------------------------------")
    counts = {
        "NAME_MATCH": 0,
        "NAME_MISMATCH": 0,
        "COMMENT_MATCH": 0,
        "COMMENT_MISMATCH": 0,
        "FUNCTION_MISSING": 0,
    }

    for ea, desired, confidence, evidence in RENAMES:
        func = ida_funcs.get_func(ea)
        if func is None or func.start_ea != ea:
            add("VERIFY_FUNCTION_MISSING 0x%X desired=%s" % (ea, desired))
            counts["FUNCTION_MISSING"] += 1
            continue

        actual_name = idc.get_name(ea) or ""
        comment = ida_funcs.get_func_cmt(func, 0) or ""
        name_ok = actual_name == desired
        comment_ok = (
            COMMENT_MARKER in comment and
            (COMMENT_MARKER + " " + confidence) in comment and
            ("Evidence: " + evidence) in comment
        )

        if name_ok:
            counts["NAME_MATCH"] += 1
        else:
            counts["NAME_MISMATCH"] += 1

        if comment_ok:
            counts["COMMENT_MATCH"] += 1
        else:
            counts["COMMENT_MISMATCH"] += 1

        add("VERIFY 0x%X | name=%s | comment=%s | actual=%s" %
            (ea, "OK" if name_ok else "MISMATCH",
             "OK" if comment_ok else "MISMATCH", actual_name or "<unnamed>"))

    add("RENAME_VERIFY_COUNTS " + repr(counts))
    return counts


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
        return clean(idc.generate_disasm_line(ea, 0), 700)
    except Exception:
        return "DISASM_ERROR"


def dump_function(requested_ea, label, caller_limit=MAX_CALLERS):
    func = ida_funcs.get_func(requested_ea)
    add("")
    add("=" * 120)

    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (requested_ea, label))
        add("CURRENT_NAME=" + clean(idc.get_name(requested_ea) or "<none>"))
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or "sub_%X" % start
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("REQUESTED_EA=0x%X" % requested_ea)
    add("LABEL=" + clean(label, 1000))
    add("SEGMENT=" + segment_name(start))
    try:
        add("TYPE=" + clean(idc.get_type(start) or "<no type info>", 3000))
    except Exception:
        add("TYPE=<type query unavailable>")

    try:
        comment = ida_funcs.get_func_cmt(func, 0) or ""
        if comment:
            add("FUNCTION_COMMENT=" + clean(comment, 2200))
    except Exception:
        pass

    callers = set()
    try:
        for call_ea in idautils.CodeRefsTo(start, False):
            call_owner = owner(call_ea)
            if call_owner:
                callers.add((call_owner[0], call_owner[2], call_ea))
    except Exception as exc:
        add("CALLER_ENUMERATION_ERROR=" + clean(exc))

    add("DIRECT_CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:caller_limit]:
        add("  CALLER 0x%X | at 0x%X | %s | %s" %
            (caller_start, call_ea, clean(caller_name), disasm(call_ea)))
    if len(callers) > caller_limit:
        add("CALLERS_TRUNCATED=%d" % (len(callers) - caller_limit))

    callees = {}
    selected = 0
    add("SELECTED_DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            line = idc.generate_disasm_line(ea, 0) or ""
            mnemonic = idc.print_insn_mnem(ea).upper()
            is_call = mnemonic in ("BL", "BLR", "B") or mnemonic.startswith("BL")
            is_memory = bool(re.search(
                r"\[(?:X|W)\d+,\s*#(?:0x[0-9A-Fa-f]+|\d+)\]", line
            ))
            if is_call or is_memory:
                selected += 1
                add("  0x%X  %s" % (ea, clean(line, 700)))

            if is_call:
                try:
                    for target in idautils.CodeRefsFrom(ea, False):
                        target_owner = owner(target)
                        if target_owner:
                            callees[(target_owner[0], target_owner[2])] = ea
                except Exception:
                    pass

            if selected >= MAX_SELECTED_INSTRUCTIONS:
                add("SELECTED_INSTRUCTIONS_TRUNCATED=%d" %
                    MAX_SELECTED_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(callees))
    for (target_start, target_name), call_ea in sorted(callees.items())[:MAX_CALLEES]:
        add("  TARGET 0x%X | callsite=0x%X | %s" %
            (target_start, call_ea, clean(target_name)))

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(start))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def dump_global_xrefs():
    add("")
    add("=" * 120)
    add("C. TILE-CONSTRUCTION GLOBAL / VTABLE XREFS")
    add("-------------------------------------------")
    for ea, label in GLOBAL_REFERENCES:
        add("")
        add("GLOBAL 0x%X | %s | name=%s | segment=%s" %
            (ea, label, idc.get_name(ea) or "<unnamed>", segment_name(ea)))
        try:
            refs = list(idautils.XrefsTo(ea, 0))
        except Exception as exc:
            add("XREF_ERROR=" + clean(exc))
            continue
        add("XREF_COUNT=%d" % len(refs))
        for ref in refs[:MAX_STRING_XREFS]:
            ref_owner = owner(ref.frm)
            if ref_owner:
                add("  XREF 0x%X | owner=0x%X %s | %s" %
                    (ref.frm, ref_owner[0], clean(ref_owner[2]), disasm(ref.frm)))
            else:
                add("  DATA_XREF 0x%X | %s" % (ref.frm, disasm(ref.frm)))


def dump_related_strings():
    add("")
    add("=" * 120)
    add("D. WIDGET-LAYOUT / TILE / IMAGE RELATED STRINGS")
    add("-----------------------------------------------")
    try:
        strings = list(idautils.Strings())
    except Exception as exc:
        add("STRING_ENUMERATION_ERROR=" + clean(exc))
        return

    hits = 0
    xref_sites = 0
    for item in strings:
        try:
            value = str(item)
        except Exception:
            continue
        if not STRING_RE.search(value):
            continue

        hits += 1
        try:
            refs = list(idautils.XrefsTo(item.ea, 0))
        except Exception:
            refs = []

        add("")
        add("STRING 0x%X | xrefs=%d | %s" %
            (item.ea, len(refs), clean(value, 700)))

        for ref in refs[:MAX_STRING_XREFS]:
            xref_sites += 1
            ref_owner = owner(ref.frm)
            if ref_owner:
                add("  XREF 0x%X | owner=0x%X %s | %s" %
                    (ref.frm, ref_owner[0], clean(ref_owner[2]), disasm(ref.frm)))
            else:
                add("  DATA_XREF 0x%X | %s" % (ref.frm, disasm(ref.frm)))

        if hits >= MAX_STRING_HITS:
            add("STRING_HITS_TRUNCATED_AT=%d" % MAX_STRING_HITS)
            break

    add("STRING_SUMMARY hits=%d xref_sites=%d" % (hits, xref_sites))


def main():
    add("SILVER PALACE SPMapView LAYOUT RECORD / DISPATCH TRACE")
    add("=======================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("The script applies function names/comments to the IDA database, then performs static inspection.")
    add("It does not patch instructions, modify the app binary, attach to the game, read live memory, or write game memory.")
    add("Existing analyst-owned non-generic names are preserved.")
    add("Rename manifest entries=%d" % len(RENAMES))
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X; no renames or analysis performed." %
            (EXPECTED_IMAGEBASE, imagebase))
        return

    apply_counts = apply_renames()
    verify_counts = verify_renames()

    add("")
    add("E. LAYOUT RECORD / DISPATCH — NEW TARGETED INSPECTION")
    add("-----------------------------------------------------")
    for ea, label in TARGETS:
        dump_function(ea, label)

    dump_global_xrefs()
    dump_related_strings()

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Rename manifest entries=%d" % len(RENAMES))
    add("Rename application counts=" + repr(apply_counts))
    add("Rename verification counts=" + repr(verify_counts))
    add("Primary new target=0x1041E5AA0")
    add("No semantic role is asserted for 0x1041E5AA0 until its body/callers/type evidence are inspected.")
    add("Output path=" + OUTPUT)
    add("END OF TRACE")


lines = []
try:
    main()
except Exception:
    add("FATAL SCRIPT ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    saved = "YES"
except Exception as exc:
    saved = "NO: " + clean(exc)

try:
    subprocess.run(
        ["/usr/bin/pbcopy"],
        input=report,
        text=True,
        check=True,
        capture_output=True
    )
    clipboard = "YES"
except Exception as exc:
    clipboard = "NO: " + clean(exc)

print("REPORT_SAVE=" + saved + " | " + OUTPUT)
print("CLIPBOARD_COPY=" + clipboard)
print("REPORT_CHARS=%d" % len(report))
print(report)
