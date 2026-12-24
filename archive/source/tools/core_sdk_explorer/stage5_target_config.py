from pathlib import Path

REPO_ROOT = Path.home() / "neznay"
DATA_DIR = REPO_ROOT / "archive" / "data"
REPORT_DIR = REPO_ROOT / "archive" / "reports"

ACTIVE_PROFILE = "1.0.0.31"

BUILD_PROFILES = {
    "1.0.0.31": {
        "build_version": "1.0.0.31",
        "core_path": Path.home() / "sp.multikey.core",
        "inputs": {
            "cp37_db": Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite",
            "cp38_db": Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite",
            "cp80_db": Path.home() / "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite",
            "cp32_jsonl_gz": DATA_DIR / "SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz",
            "cp39_jsonl_gz": DATA_DIR / "SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz",
            "cp84_callable_csv": DATA_DIR / "SilverPalace_UFunction_ReturnValueOffset_Callable_CP84R2_20261223_200921.csv",
            "cp96_jsonl_gz": DATA_DIR / "SilverPalace_UEnum_Complete_Inventory_CP96_20261224_110011.jsonl.gz",
        },
        "image": {
            "preferred_base": 0x100000000,
            "runtime_slide": 0x4D0000,
        },
        "globals": {
            "uobject_array_preferred_va": 0x10D535EB8,
            "uobject_array_runtime_va": 0x10DA05EB8,
            "fname_name_registry_runtime_va": 0x10D6BDE00,
            "fname_allocator_runtime_va": 0x10D6BDEA0,
            "fname_allocator_offset_from_registry": 0xC0,
            "fname_allocator_blocks_offset": 0x10,
            "fname_block_bytes": 0x20000,
        },
        "offsets": {
            "uobject_item_stride": {"value": 0x18, "status": "CONFIRMED_IN_CAPTURED_BUILD"},
            "uobject_chunk_size": {"value": 0x10000, "status": "CONFIRMED_IN_CAPTURED_BUILD"},
            "ffield_owner": {"value": 0x10, "status": "CONFIRMED"},
            "ffield_fname": {"value": 0x20, "status": "CONFIRMED"},
            "ffield_flags": {"value": 0x28, "status": "CONFIRMED"},
            "fproperty_array_dim": {"value": 0x2C, "status": "SUPPORTED_NOT_PROMOTED"},
            "fproperty_element_size": {"value": 0x30, "status": "CONFIRMED"},
            "fproperty_offset_internal": {"value": 0x44, "status": "SUPPORTED_NOT_PROMOTED"},
            "ustruct_properties_size": {"value": 0x58, "status": "CANDIDATE_NOT_PROMOTED"},
            "uenum_cpp_type": {"value": 0x30, "status": "CAPTURED_CANDIDATE"},
            "uenum_names_array": {"value": 0x40, "status": "CONFIRMED_FOR_PRACTICAL_EXPORT"},
            "uenum_unknown_54": {"value": None, "status": "UNKNOWN"},
            "uenum_unknown_58": {"value": None, "status": "UNKNOWN"},
            "uenum_unknown_60": {"value": None, "status": "UNKNOWN"},
            "ufunction_flags": {"value": 0xB0, "status": "CAPTURED_HEADER_CANDIDATE"},
            "ufunction_native_pointer": {"value": 0xD8, "status": "VALIDATED_EXEC_POINTER_IN_CAPTURED_BUILD"},
        },
    },
    "1.0.0.41": {
        "build_version": "1.0.0.41",
        "core_path": None,
        "inputs": {
            "cp37_db": None,
            "cp38_db": None,
            "cp80_db": None,
            "cp32_jsonl_gz": None,
            "cp39_jsonl_gz": None,
            "cp84_callable_csv": None,
            "cp96_jsonl_gz": None,
        },
        "image": {"preferred_base": None, "runtime_slide": None},
        "globals": {
            "uobject_array_preferred_va": None,
            "uobject_array_runtime_va": None,
            "fname_name_registry_runtime_va": None,
            "fname_allocator_runtime_va": None,
        },
        "offsets": {},
    },
}

KNOWN_SYNTHETIC_OWNER_EXCEPTIONS = {
    "PropertyCollector": {
        "profiles": ["1.0.0.31"],
        "category": "USCRIPTSTRUCT",
        "expected_field_count": 30,
        "expected_properties_size_candidate": 1,
        "status": "CP101_KNOWN_EXCEPTION",
        "reason": "30 synthetic unnamed linked FFields; not ordinary storage members.",
    },
}

DEFAULT_LIMIT_CLASSES = 5
DEFAULT_LIMIT_STRUCTS = 5
DEFAULT_LIMIT_ENUMS = 8
MAX_PREVIEW_FIELDS_PER_TYPE = 80
