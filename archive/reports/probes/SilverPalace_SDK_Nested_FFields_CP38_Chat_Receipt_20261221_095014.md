Last login: Mon Dec 21 09:36:39 on ttys000

denisrazuvaev\@MacBook-Pro \~ % >....                                             

rintf NOT_VERIFIED)"

printf 'J_TXT_UNCHANGED=%s\n' "$([ "$FINAL_REPO_OK" -eq 1 ] && printf YES || printf NOT_VERIFIED)"

printf 'TREE_TRUNCATED=%s\n' "$([ "$FINAL_REPO_OK" -eq 1 ] && printf false || printf NOT_VERIFIED)"

printf 'REPORT_PATH=%s\n' "$REPORT"

printf 'NESTED_EXPORT_PATH=%s\n' "$OUTPUT_GZ"

printf 'DATABASE_PATH=%s\n' "$OUTPUT_DB"

printf 'TERMINAL_PATH=%s\n' "$TERMINAL"



printf '\n===== CP38 TERMINAL LOG =====\n'

cat "$TERMINAL"



if [ "$PROBE_EXIT_STATUS" != "0" ]; then

    exit 1

fi



if [ "$GITHUB_ARCHIVE_STATUS" != "SUCCESS" ]; then

    exit 2

fi



exit 0

BASH

TERMINAL_ARCHIVE_COMMIT=3d422fd01ed6bccf73ff5b43c078c446f3cf547b

TERMINAL_ARCHIVE_PATH=archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_Terminal_20261221_095014.txt

TERMINAL_ARCHIVE_BLOB=6ebcd147ffc25f98baa71b1956c09bfaaa36bd6b

TERMINAL_READBACK=VERIFIED

MAIN_FINAL=3d422fd01ed6bccf73ff5b43c078c446f3cf547b

ROOT_ENTRIES=archive,j.txt

J_TXT_BLOB=373cef88ca2876c342b2a778cafdeff4b2d68986

TREE_ENTRIES=387

TREE_TRUNCATED=false

ROOT_LAYOUT_VALID=YES

J_TXT_UNCHANGED=YES



PROBE_EXIT_STATUS=0

GITHUB_ARCHIVE_STATUS=SUCCESS

DATA_READBACK=VERIFIED

REPORT_READBACK=VERIFIED

TERMINAL_READBACK=VERIFIED

ROOT_LAYOUT_VALID=YES

J_TXT_UNCHANGED=YES

TREE_TRUNCATED=false

REPORT_PATH=/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt

NESTED_EXPORT_PATH=/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.jsonl.gz

DATABASE_PATH=/Users/denisrazuvaev/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite

TERMINAL_PATH=/tmp/SilverPalace_SDK_Nested_FFields_CP38_Terminal_20261221_095014.txt



\===== CP38 TERMINAL LOG =====

CP38_TAG=20261221_095014

CP38_COMMIT=7a41bba75de96e44d00c761c18c1d6bcdac44f33

DEPENDENCY_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

CP32_INPUT=/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz

CP37_INPUT=/tmp/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz

REGISTRY_INPUT=/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz

CORE_INPUT=/Users/denisrazuvaev/sp.multikey.core

OUTPUT_GZIP=/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.jsonl.gz

OUTPUT_DB=/Users/denisrazuvaev/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite

REPORT=/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt

STEP_BEGIN=DOWNLOAD_VERIFY_COMPILE_SOURCES

SOURCE_FILE=core_address_space_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 26318  100 26318    0     0  81292      0 --:--:-- --:--:-- --:--:-- 81228

SOURCE_GIT_BLOB=f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147

SOURCE_COMPILE=PASS:core_address_space_probe.py

SOURCE_FILE=guobjectarray_discovery_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=4bb17b8beb7ac35745a1a78aff1e6d4628077838

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 22087  100 22087    0     0  88339      0 --:--:-- --:--:-- --:--:-- 88702

SOURCE_GIT_BLOB=4bb17b8beb7ac35745a1a78aff1e6d4628077838

SOURCE_COMPILE=PASS:guobjectarray_discovery_probe.py

SOURCE_FILE=uobject_reflection_relationship_validation_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 27755  100 27755    0     0  99802      0 --:--:-- --:--:-- --:--:-- 99838

SOURCE_GIT_BLOB=8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f

SOURCE_COMPILE=PASS:uobject_reflection_relationship_validation_probe.py

SOURCE_FILE=ustruct_childproperties_validation_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=2baaf1dc62175827f23c89dff91f288f6d42b409

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 34365  100 34365    0     0   132k      0 --:--:-- --:--:-- --:--:--  131k

SOURCE_GIT_BLOB=2baaf1dc62175827f23c89dff91f288f6d42b409

SOURCE_COMPILE=PASS:ustruct_childproperties_validation_probe.py

SOURCE_FILE=ffield_full_chain_validation_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=a7d8212da067a503290b2f38f96cb7b2656da1ae

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 25652  100 25652    0     0  84545      0 --:--:-- --:--:-- --:--:-- 84660

SOURCE_GIT_BLOB=a7d8212da067a503290b2f38f96cb7b2656da1ae

SOURCE_COMPILE=PASS:ffield_full_chain_validation_probe.py

SOURCE_FILE=ffield_property_layout_candidate_validation_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=b9a1fe2df393d12190e90522a1e9226dc0aebb86

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 23550  100 23550    0     0  79619      0 --:--:-- --:--:-- --:--:-- 79560

SOURCE_GIT_BLOB=b9a1fe2df393d12190e90522a1e9226dc0aebb86

SOURCE_COMPILE=PASS:ffield_property_layout_candidate_validation_probe.py

SOURCE_FILE=ffield_property_semantic_relation_validation_probe.py

SOURCE_COMMIT=042a1095a7868a31bf49ca9e11f3f27646203dfc

SOURCE_EXPECTED_BLOB=023c27669ffa2b44ee6883eddec4ed2cccfd5734

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 22724  100 22724    0     0  89360      0 --:--:-- --:--:-- --:--:-- 89464

SOURCE_GIT_BLOB=023c27669ffa2b44ee6883eddec4ed2cccfd5734

SOURCE_COMPILE=PASS:ffield_property_semantic_relation_validation_probe.py

SOURCE_FILE=reflection_catalog_nested_ffield_materialization_cp38.py

SOURCE_COMMIT=7a41bba75de96e44d00c761c18c1d6bcdac44f33

SOURCE_EXPECTED_BLOB=6ca5d772c1c5d83c711e05947a5b329842228098

  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current

                                 Dload  Upload   Total   Spent    Left  Speed

100 40259  100 40259    0     0  98452      0 --:--:-- --:--:-- --:--:-- 98432

SOURCE_GIT_BLOB=6ca5d772c1c5d83c711e05947a5b329842228098

SOURCE_COMPILE=PASS:reflection_catalog_nested_ffield_materialization_cp38.py

STEP_EXIT_STATUS=DOWNLOAD_VERIFY_COMPILE_SOURCES:0

STEP_BEGIN=VERIFY_CP32

CP32_BYTES=15191073

CP32_SHA256=a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478

STEP_EXIT_STATUS=VERIFY_CP32:0

STEP_BEGIN=VERIFY_CP37

CP37_BYTES=6157162

CP37_SHA256=9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673

STEP_EXIT_STATUS=VERIFY_CP37:0

STEP_BEGIN=VERIFY_REGISTRY

REGISTRY_BYTES=61276873

REGISTRY_SHA256=ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672

STEP_EXIT_STATUS=VERIFY_REGISTRY:0

STEP_BEGIN=VERIFY_EXISTING_CORE

STEP_EXIT_STATUS=VERIFY_EXISTING_CORE:0

STEP_BEGIN=CP38_SELF_TEST

CP38_SELF_TEST=PASS

CP38_SELF_TEST_CASES=14

CP38_SELF_TEST_NEGATIVE_CASES=3

STEP_EXIT_STATUS=CP38_SELF_TEST:0

STEP_BEGIN=CP38_BUILD

SILVER PALACE SDK NESTED FFIELD MATERIALIZATION — CP38

\======================================================

Reads only the CP19-validated 10,784 nested FField addresses from the existing core; no broad FField scan.

CP32_INPUT_BYTES=15191073

CP32_INPUT_SHA256=a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478

CP37_INPUT_BYTES=6157162

CP37_INPUT_SHA256=9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673

UOBJECT_REGISTRY_BYTES=61276873

UOBJECT_REGISTRY_SHA256=ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672

CP32_BASE_COUNTS={'sdk_manifest': 1, 'sdk_type': 40639, 'sdk_chain': 32726, 'sdk_alias': 53, 'sdk_field': 132274, 'total': 205693}

CP37_NESTED_REFERENCE_COUNT=10784

UNIQUE_NESTED_TARGET_ADDRESSES=10784

MATERIALIZED_NESTED_FFIELDS=10784

NESTED_RELATION_ROWS=10784

NESTED_CLASS_SLOT_POPULATION={'ArrayProperty|+0x78': 7033, 'MapProperty|+0x70': 1690, 'MapProperty|+0x78': 1690, 'OptionalProperty|+0x70': 35, 'SetProperty|+0x70': 336}

OWNER_TAG0_PARENT_MATCHES=10784/10784

NESTED_NAME_MATCH_COUNTS={'ArrayProperty|+0x78': 7033, 'MapProperty|+0x70': 1683, 'MapProperty|+0x78': 7, 'OptionalProperty|+0x70': 35, 'SetProperty|+0x70': 336}

NESTED_FFIELD_CLASS_HISTOGRAM={'BoolProperty': 96, 'ByteProperty': 139, 'ClassProperty': 89, 'DelegateProperty': 3, 'DoubleProperty': 40, 'EnumProperty': 405, 'FieldPathProperty': 1, 'FloatProperty': 407, 'Int64Property': 107, 'Int8Property': 5, 'IntProperty': 1494, 'InterfaceProperty': 6, 'NameProperty': 677, 'ObjectProperty': 1710, 'SoftClassProperty': 7, 'SoftObjectProperty': 92, 'StrProperty': 635, 'StructProperty': 4667, 'TextProperty': 9, 'UInt16Property': 4, 'UInt32Property': 91, 'UInt64Property': 15, 'WeakObjectProperty': 85}

EXTENSION_READ_FAILURES=0

EXTENSION_PAYLOAD_STATUS=COMPLETE

FUTURE_NESTED_CHILD_CANDIDATES={}

REGISTRY_SLOT_CANDIDATE_STATUSES={'ByteProperty|+0x70|FILE_BACKED': 45, 'ClassProperty|+0x70|FILE_BACKED': 89, 'ClassProperty|+0x78|FILE_BACKED': 89, 'DelegateProperty|+0x70|FILE_BACKED': 3, 'EnumProperty|+0x78|FILE_BACKED': 405, 'InterfaceProperty|+0x70|FILE_BACKED': 6, 'ObjectProperty|+0x70|FILE_BACKED': 1701, 'SoftClassProperty|+0x70|FILE_BACKED': 7, 'SoftObjectProperty|+0x70|FILE_BACKED': 92, 'StructProperty|+0x70|FILE_BACKED': 4667, 'WeakObjectProperty|+0x70|FILE_BACKED': 85}

CP19_SIGNATURE_RULE_REUSED=PASS

OWNER_TAG0_EXACT_PARENT_VALIDATION=PASS

CP19_NAME_COUNTER_RECONCILIATION=PASS



OUTPUT

NESTED_FFIELD_EXPORT_PATH=/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.jsonl.gz

NESTED_FFIELD_EXPORT_BYTES=1425534

NESTED_FFIELD_EXPORT_SHA256=2bd8829777164b272dd241bd86e82cd04ea93d91ebfde3e6729ba4a6a658625d

NESTED_FFIELD_EXPORT_GIT_BLOB=96f4a8010606e85312789dd0a99f5bdfa325042e

NESTED_FFIELD_EXPORT_RECORDS=21569

SQLITE_PATH=/Users/denisrazuvaev/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite

SQLITE_BYTES=53800960

SQLITE_SHA256=17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd

SQLITE_INTEGRITY=ok

SQLITE_COUNTS={'sdk_nested_ffield': 10784, 'sdk_nested_ffield_relation': 10784}

SQLITE_ADDRESS_LOOKUP_PLAN=[(2, 0, 39, 'SEARCH sdk_nested_ffield USING PRIMARY KEY (address=?)')]



READ COUNTERS

CORE_READ_REQUESTS=117305

CORE_READ_SUCCESSES=117305

CORE_READ_FAILURES=0

CORE_BYTES_RETURNED=5926649

FIELD_NAME_CACHE_ENTRIES=7214

FFIELDCLASS_DESCRIPTOR_CACHE_ENTRIES=23



SAFETY / LIMITS

CORE_SOURCE=existing \~/sp.multikey.core

CORE_ACCESS=read-only mmap

CORE_MODIFIED=NO

NEW_CORE_CAPTURE=NO

PROCESS_ATTACHED=NO

LIVE_MEMORY_READ=NO

GAME_MEMORY_WRITTEN=NO

IDA_READ=NO

IDA_CHANGED=NO

CP32_SOURCE_MODIFIED=NO

CP37_SOURCE_MODIFIED=NO

FPropertyLayoutValidated=NO

AUDIT_STATUS=COMPLETE

PROBE_EXIT_STATUS=0

REPORT_PATH=/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt

REPORT_BYTES=3662

REPORT_SHA256=2b5e0637689a8e37f58ae93825bb3b654fc4a85255ee150bb74d92649ba9582a

PROBE_EXIT_STATUS=0

STEP_EXIT_STATUS=CP38_BUILD:0

STEP_BEGIN=CP38_DATABASE_CHECK

SQLITE_INTEGRITY=ok

SQLITE_NESTED_FIELDS=10784

SQLITE_NESTED_RELATIONS=10784

SQLITE_MANIFEST=('silver-palace-core-sdk-nested-ffield/1', 'a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478', '9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673', 10784, 10784)

SQLITE_ADDRESS_LOOKUP_PLAN=[(2, 0, 39, 'SEARCH sdk_nested_ffield USING PRIMARY KEY (address=?)')]

DATABASE_CHECK=PASS

STEP_EXIT_STATUS=CP38_DATABASE_CHECK:0

STEP_BEGIN=CP38_REPORT_ACCEPTANCE

REPORT_ACCEPTANCE=PASS

STEP_EXIT_STATUS=CP38_REPORT_ACCEPTANCE:0

PROBE_STATUS=COMPLETE

PROBE_EXIT_STATUS=0

STEP_BEGIN=GITHUB_AUTH

github.com

  ✓ Logged in to github.com account skirkzhdimenya-source (keyring)

  - Active account: true

  - Git operations protocol: https

  - Token: gho\_\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*

  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'

STEP_EXIT_STATUS=GITHUB_AUTH:0

J_TXT_BASELINE=373cef88ca2876c342b2a778cafdeff4b2d68986

ARCHIVE_COMMIT=156170854077b4cdf0389c7a6f3629534eb2a26f

ARCHIVE_PATH=archive/data/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.jsonl.gz

ARCHIVE_BLOB=96f4a8010606e85312789dd0a99f5bdfa325042e

ARCHIVE_READBACK=VERIFIED

ARCHIVE_COMMIT=c44ea42b849511739c4e45c28fc79ef9cad65e38

ARCHIVE_PATH=archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt

ARCHIVE_BLOB=93ce261a7d40f1ad4b06ae42300c8f590a35e0b1

ARCHIVE_READBACK=VERIFIED

DATA_READBACK=VERIFIED

REPORT_READBACK=VERIFIED

MAIN_FINAL=c44ea42b849511739c4e45c28fc79ef9cad65e38

ROOT_ENTRIES=archive,j.txt

J_TXT_BLOB=373cef88ca2876c342b2a778cafdeff4b2d68986

TREE_ENTRIES=386

TREE_TRUNCATED=false

ROOT_LAYOUT_VALID=YES

J_TXT_UNCHANGED=YES

PRE_TERMINAL_REPOSITORY_CHECK=PASS

TERMINAL_SEALED=YES

denisrazuvaev\@MacBook-Pro \~ % 