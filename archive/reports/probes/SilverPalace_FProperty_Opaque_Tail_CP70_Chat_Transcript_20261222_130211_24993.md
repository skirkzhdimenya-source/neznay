Last login: Tue Dec 22 14:02:07 on ttys000

denisrazuvaev\@MacBook-Pro \~ % curl -fsSL https\://raw\.githubusercontent.com/skirkzhdimenya-source/neznay/ccc2d7b1aaf4aaa7699d8b0bbd08e42d5f353828/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&

test "$(git hash-object /tmp/sp_cp70_runner.py)" = "4bb0cb66a5057f5b4f25d20cae2f2554eecb901b" &&

python3 /tmp/sp_cp70_runner.py

CP70_TAG=20261222_130211_24993

ROADMAP_ITEM=2_FField_FProperty

MODE=OFFLINE_CP37_CP38_SQLITE_ONLY

CORE_READS=0

IDA_ACCESS=NO

LIVE_PROCESS_ACCESS=NO

GAME_MEMORY_WRITES=NO

DATABASE_WRITES=NO

GITHUB_AUTH_COMMAND=gh auth status

GITHUB_AUTH_EXIT=0

github.com

  ✓ Logged in to github.com account skirkzhdimenya-source (keyring)

  - Active account: true

  - Git operations protocol: https

  - Token: gho\_\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*\*

  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'

PREFLIGHT_ROOT_ENTRIES=['archive', 'j.txt']

PREFLIGHT_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

PREFLIGHT_TREE_ENTRIES=621

PREFLIGHT_TREE_TRUNCATED=false

PREFLIGHT_INVARIANTS=PASS

FAKE_AUTH_COMMAND=gh auth status

FAKE_AUTH_EXIT=0

logged in

FAKE_REPO_STATE_ROOT_ENTRIES=['archive', 'j.txt']

FAKE_REPO_STATE_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

FAKE_REPO_STATE_TREE_ENTRIES=1

FAKE_REPO_STATE_TREE_TRUNCATED=false

FAKE_REPO_STATE_INVARIANTS=PASS

FAKE_NEW_EXISTENCE_EXIT=1

FAKE_NEW_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_NEW_NOT_FOUND=EXPECTED

FAKE_NEW_ARCHIVE_PATH=archive/reports/probes/sample.txt

FAKE_NEW_ARCHIVE_BLOB=7d6d6deacd010d8541db8c2039d381d9e82a8783

FAKE_NEW_ARCHIVE_BYTES=23

FAKE_NEW_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

FAKE_NEW_READBACK=VERIFIED

FAKE_AFTER_UPLOAD_ROOT_ENTRIES=['archive', 'j.txt']

FAKE_AFTER_UPLOAD_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

FAKE_AFTER_UPLOAD_TREE_ENTRIES=1

FAKE_AFTER_UPLOAD_TREE_TRUNCATED=false

FAKE_AFTER_UPLOAD_INVARIANTS=PASS

FAKE_IDENTICAL_ARCHIVE_PATH=archive/reports/probes/sample.txt

FAKE_IDENTICAL_ARCHIVE_BLOB=7d6d6deacd010d8541db8c2039d381d9e82a8783

FAKE_IDENTICAL_ARCHIVE_BYTES=23

FAKE_IDENTICAL_ARCHIVE_STATUS=ALREADY_PRESENT_IDENTICAL

FAKE_IDENTICAL_READBACK=VERIFIED

FAKE_TRANSIENT_404_EXISTENCE_EXIT=1

FAKE_TRANSIENT_404_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_TRANSIENT_404_NOT_FOUND=EXPECTED

FAKE_TRANSIENT_404_READBACK_1_EXIT=1

FAKE_TRANSIENT_404_READBACK_1_ERROR=HTTP 404: injected readback delay

FAKE_TRANSIENT_404_ARCHIVE_PATH=archive/reports/probes/sample.txt

FAKE_TRANSIENT_404_ARCHIVE_BLOB=7d6d6deacd010d8541db8c2039d381d9e82a8783

FAKE_TRANSIENT_404_ARCHIVE_BYTES=23

FAKE_TRANSIENT_404_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

FAKE_TRANSIENT_404_READBACK=VERIFIED

FAKE_PERMANENT_404_EXISTENCE_EXIT=1

FAKE_PERMANENT_404_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_PERMANENT_404_NOT_FOUND=EXPECTED

FAKE_PERMANENT_404_READBACK_1_EXIT=1

FAKE_PERMANENT_404_READBACK_1_ERROR=HTTP 404: injected readback delay

FAKE_PERMANENT_404_READBACK_2_EXIT=1

FAKE_PERMANENT_404_READBACK_2_ERROR=HTTP 404: injected readback delay

FAKE_PERMANENT_404_READBACK_3_EXIT=1

FAKE_PERMANENT_404_READBACK_3_ERROR=HTTP 404: injected readback delay

FAKE_NON_404_EXISTENCE_EXIT=1

FAKE_NON_404_EXISTENCE_ERROR=HTTP 500: injected API failure

FAKE_UPLOAD_FAILURE_EXISTENCE_EXIT=1

FAKE_UPLOAD_FAILURE_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_UPLOAD_FAILURE_NOT_FOUND=EXPECTED

FAKE_UPLOAD_FAILURE_UPLOAD_EXIT=1

FAKE_UPLOAD_FAILURE_UPLOAD_ERROR=HTTP 500: injected upload failure

FAKE_MISMATCH_EXISTENCE_EXIT=1

FAKE_MISMATCH_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_MISMATCH_NOT_FOUND=EXPECTED

FAKE_TRUNCATED_TREE_ROOT_ENTRIES=['archive', 'j.txt']

FAKE_TRUNCATED_TREE_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

FAKE_TRUNCATED_TREE_TREE_ENTRIES=1

FAKE_TRUNCATED_TREE_TREE_TRUNCATED=true

FAKE_TRUNCATED_TREE_INVARIANTS=FAIL

FAKE_BAD_ROOT_ROOT_ENTRIES=['archive', 'j.txt', 'oops']

FAKE_BAD_ROOT_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

FAKE_BAD_ROOT_TREE_ENTRIES=1

FAKE_BAD_ROOT_TREE_TRUNCATED=false

FAKE_BAD_ROOT_INVARIANTS=FAIL

FAKE_AUTH_FAILURE_COMMAND=gh auth status

FAKE_AUTH_FAILURE_EXIT=1

not logged in

FAKE_PROBE_FAILURE_REPORT_EXISTENCE_EXIT=1

FAKE_PROBE_FAILURE_REPORT_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_PROBE_FAILURE_REPORT_NOT_FOUND=EXPECTED

FAKE_PROBE_FAILURE_REPORT_ARCHIVE_PATH=archive/reports/probes/probe_failed.txt

FAKE_PROBE_FAILURE_REPORT_ARCHIVE_BLOB=da9347329cb5dc8bed54f9adf077f3a9e85727a0

FAKE_PROBE_FAILURE_REPORT_ARCHIVE_BYTES=27

FAKE_PROBE_FAILURE_REPORT_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

FAKE_PROBE_FAILURE_REPORT_READBACK=VERIFIED

FAKE_PROBE_FAILURE_TERMINAL_EXISTENCE_EXIT=1

FAKE_PROBE_FAILURE_TERMINAL_EXISTENCE_ERROR=HTTP 404: Not Found

FAKE_PROBE_FAILURE_TERMINAL_NOT_FOUND=EXPECTED

FAKE_PROBE_FAILURE_TERMINAL_ARCHIVE_PATH=archive/reports/probes/probe_failed_terminal.txt

FAKE_PROBE_FAILURE_TERMINAL_ARCHIVE_BLOB=0ce8b087e9641076974e8f897207a9805865f8f5

FAKE_PROBE_FAILURE_TERMINAL_ARCHIVE_BYTES=21

FAKE_PROBE_FAILURE_TERMINAL_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

FAKE_PROBE_FAILURE_TERMINAL_READBACK=VERIFIED

CP70_FAKE_GH_TESTS=PASS

CP70_FAKE_GH_CASES=13

DOWNLOAD_CP70_SOURCE_COMMAND=curl --fail --location --silent --show-error --retry 2 --connect-timeout 20 https\://raw\.githubusercontent.com/skirkzhdimenya-source/neznay/a185b0ee91c3f165006cfd4a1f6a81e16f1348f1/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70.py --output /var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py

DOWNLOAD_CP70_SOURCE_EXIT=0

CP70_SOURCE_GIT_BLOB=0882ec1c1d7219b97dce588313f11aafda0941c1

CP70_SOURCE_PIN=VERIFIED

PY_COMPILE_COMMAND=/opt/homebrew/opt/python\@3.15/bin/python3.15 -m py_compile /private/tmp/sp_cp70_runner.py /var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py

PY_COMPILE_EXIT=0

PY_COMPILE=PASS

CP70_SELF_TEST_COMMAND=/opt/homebrew/opt/python\@3.15/bin/python3.15 -S /var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py self-test

CP70_SELF_TEST_EXIT=0

CP70_SELF_TEST=PASS

CP70_SELF_TEST_CASES=26

CP70_SELF_TEST_NEGATIVE_CASES=8

CP70_SELF_TEST_AMBIGUITY_CASES=4

CP70_CLI_INTEGRATION=PASS

CP70_AUDIT_TIMEOUT_LIMIT_SECONDS=900

CP70_AUDIT_PROGRESS=STARTED; hashing and read-only validation of CP37/CP38 may take several minutes

CP70_AUDIT_COMMAND=/opt/homebrew/opt/python\@3.15/bin/python3.15 -S /var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py audit --cp37 /Users/denisrazuvaev/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite --cp38 /Users/denisrazuvaev/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite --report /var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_130211_24993.txt --tag 20261222_130211_24993

CP70_AUDIT_EXIT=1

CP70_ERROR=RuntimeError: 0x75A1463B0 +0x70 UObject address is NULL

Traceback (most recent call last):

  File ("/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py", line 773, in <module>

    main()

    \~\~\~\~^^

  File ("/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py", line 768, in main

    run_audit(args.cp37,args.cp38,args.report,args.tag,fixture=args.test_fixture)

    \~\~\~\~\~\~\~\~\~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

  File ("/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py", line 401, in run_audit

    identity_index, canonical, nested, descriptor_conflicts = build_identity_index(db37, db38)

                                                             \~\~\~\~\~\~\~\~\~\~\~\~\~\~\~\~\~\~\~\~^^^^^^^^^^^^

  File ("/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py", line 301, in build_identity_index

    uobject_address = parse_address(uobject.get("address"), f"{row['address']} {pointer_item.get('offset')} UObject address")

  File ("/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/sp_cp70_20261222_130211_24993_hk0ptfwt/ffield_opaque_tail_identity_reconciliation_cp70.py", line 104, in parse_address

    raise RuntimeError(f"{label} is NULL")

RuntimeError: 0x75A1463B0 +0x70 UObject address is NULL

PRE_ARCHIVE_ROOT_ENTRIES=['archive', 'j.txt']

PRE_ARCHIVE_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

PRE_ARCHIVE_TREE_ENTRIES=621

PRE_ARCHIVE_TREE_TRUNCATED=false

PRE_ARCHIVE_INVARIANTS=PASS

CP70_REPORT_EXISTENCE_EXIT=1

CP70_REPORT_EXISTENCE_ERROR=gh: Not Found (HTTP 404)

CP70_REPORT_NOT_FOUND=EXPECTED

CP70_REPORT_ARCHIVE_PATH=archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_130211_24993.txt

CP70_REPORT_ARCHIVE_BLOB=f30ca7250bd083c3d8795e734574a1b001d6a7b1

CP70_REPORT_BYTES=299

CP70_REPORT_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

CP70_REPORT_READBACK=VERIFIED

CP70_TERMINAL_EXISTENCE_EXIT=1

CP70_TERMINAL_EXISTENCE_ERROR=gh: Not Found (HTTP 404)

CP70_TERMINAL_NOT_FOUND=EXPECTED

CP70_TERMINAL_ARCHIVE_PATH=archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Terminal_20261222_130211_24993.txt

CP70_TERMINAL_ARCHIVE_BLOB=f542b51f8c493428c736e24e9ffc910114815306

CP70_TERMINAL_BYTES=8763

CP70_TERMINAL_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

CP70_TERMINAL_READBACK=VERIFIED

CP70_RECEIPT_EXISTENCE_EXIT=1

CP70_RECEIPT_EXISTENCE_ERROR=gh: Not Found (HTTP 404)

CP70_RECEIPT_NOT_FOUND=EXPECTED

CP70_RECEIPT_ARCHIVE_PATH=archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Finalization_20261222_130211_24993.txt

CP70_RECEIPT_ARCHIVE_BLOB=08d6d2351328b7f0f6b4496c7a591a446f0f1fe8

CP70_RECEIPT_BYTES=1103

CP70_RECEIPT_ARCHIVE_STATUS=UPLOADED_AND_VERIFIED

CP70_RECEIPT_READBACK=VERIFIED

FINAL_ROOT_ENTRIES=['archive', 'j.txt']

FINAL_J_TXT_BLOB=14e89f27bdb478bc3e0357b42366823d5b2cc785

FINAL_TREE_ENTRIES=624

FINAL_TREE_TRUNCATED=false

FINAL_INVARIANTS=PASS

PROBE_EXIT_STATUS=1

GITHUB_ARCHIVE_STATUS=SUCCESS

REPORT_PATH=/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_130211_24993.txt

TERMINAL_PATH=/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/SilverPalace_FProperty_Opaque_Tail_CP70_Terminal_20261222_130211_24993.txt

RECEIPT_PATH=/var/folders/zy/gv5fmjrs1816k0l0bsyd0yjw0000gn/T/SilverPalace_FProperty_Opaque_Tail_CP70_Finalization_20261222_130211_24993.txt

ARCHIVED_FILE_COUNT=3

denisrazuvaev\@MacBook-Pro \~ % 