SILVER PALACE MAP TILE LAYOUT PROBE — USER-SUPPLIED TERMINAL RESULT
===================================================================

Probe script: archive/source/tools/map_asset_inventory/chest_probe/map_tile_png_layout_probe.swift
Git blob: 753bf77cf81a16d9c3ddbffd3d5e0d9cdf93d35e
The user verified that hash before running the probe on macOS with Swift.
Local report path: ~/SilverPalace_Map_Tile_Layout_Probe.txt
The terminal output was copied to the clipboard.
This archive record transcribes the complete source-tile hash inventory and all four grid-order results; repetitive full per-cell source paths are represented by the source inventory table.

RUN HEADER
----------
READ_ONLY=true
GAME_PROCESS_ACCESS=false
LIVE_MEMORY_ACCESS=false
RESOURCE_EXTRACTION=false
SELECTED_IMAGE=/Users/denisrazuvaev/Desktop/SP_WP_map_candidate_6x4.png
ASSET_SEARCH_ROOT=/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded
SELECTED_SHA256=e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d
EXPECTED_SELECTED_SHA256=e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d
SELECTED_DIMENSIONS=4608x3072
SOURCE_PNG_CANDIDATE_FILES=24
LOADED_SOURCE_TILES=24
MISSING_SOURCE_IDS=(empty)

SOURCE TEXTURE INVENTORY
------------------------
All are 768x768 under:
~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/SilverPalace/Content/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/

ID     SHA-256
1000  2c039d6a82d31ad780e6d1089a57a7766e61006cf48bd6f02849c9c1b65f2334
1001  ce26d06026876af477952081bbb54ed10f2874c3e68559d0ae1d168c37655ece
1002  2ee76a4e403bf8375d6b928efb4cc2fc7fb9bed38a9e0bd0a9317a75b6c62517
1003  9d4599ae545beb185b5fc9552bc7aebce67528471cab1dc5a91b8d83bbee70d9
1004  6a73c6c4c111cbd5d173332c3ce447072f388e4f87114fbe9c7b4e0590ba8c69
1005  cb6a0bee7697b539f5923a2cebd4c36eb70ea7de1bd5eac7f7b3c50d858b3a77
1020  de188f92c0030ed8b9380bca56b7831884804d7d2dfdb529d53b8e80b95a9661
1021  87d3cb3f0f6b60c641cd64cacc5b55db050ccb5d0831c1601239d6d315eaf490
1022  5c34a1b4a0d683468feb786998cbc37c9f28a2294db57940d88a0aa486ef8e66
1023  508113f8de3640ffd4648fd4076435e53c0d5259c0cd13535d17b21af1f1b98c
1024  a508e8d6d1cf21ef286f3077e03e5659b269eece8746f8d4840f6350ec46ff4e
1025  4d0cbe9cdcd6b76291c14a40ec74efe99122bfaa36f466111525353a253dfa2d
1040  aea9018224f0970ff4714cb12525818387ae175454d33bbfb93626626e314fa5
1041  cb76098da403e30827e9cac4b202f3bb4340f0a0a787034ef6284d9af77d7beb
1042  f23d458a58439cce6a172c8fc184ec377ba48b485aa94f245caa9b55295f6444
1043  0c7dc4a41a9a45690af891182a08544ec6f2a338a9071fd8edc944d6df34408a
1044  7e214842a7cc2aa0d70f502aa4c0c0d28963ebdf80df1f18fddf91e48e60a831
1045  d0f401ec2a5d3b9bed4f2d01e203ce3cc85364b9b632aedde4fb9f36270c9a67
1060  1061f02768b45a5454a37c962b6a5ed93937968f768734f4ea11982ae8d52e41
1061  6f8d72cf5d84e76d5e79bdc72b1827852b99337d44a45cf9441dc143338c0431
1062  1a89c72310aec9ae3c3ae4b9e61cb08804ca117d8fe20ea09155300324c2fb84
1063  a0b221710bb275220c9bf833f6fd30755539bfe5e6ad50b52755f4d1fc315450
1064  6c247c931dfacc7c488e98f2148f1c638b346aef4bc6aa31969c8c413b466a31
1065  f0896be66da48feca081714be1331e8609d88ad8de2c5c87d4c60c5c6b60a8c2

PIXEL MATCH METRICS
-------------------
Every cell check in all four orientations reports exactRGB=1.000000, meanRGBError=0.000000000, ambiguous=no.

GRID_A — normal top-down rows and left-right columns
----------------------------------------------------
ROW 0: 1000 | 1001 | 1002 | 1003 | 1004 | 1005
ROW 1: 1020 | 1021 | 1022 | 1023 | 1024 | 1025
ROW 2: 1040 | 1041 | 1042 | 1043 | 1044 | 1045
ROW 3: 1060 | 1061 | 1062 | 1063 | 1064 | 1065
ALL_24_EXACT_PIXEL_MATCHES=true
GRID_MATCHES_EXPECTED_ROW_MAJOR_ORDER=true
FINAL_GRID_A_NORMAL_EXACT_EXPECTED_ORDER=true

GRID_B — vertical order reversed
---------------------------------
ROW 0: 1060 | 1061 | 1062 | 1063 | 1064 | 1065
ROW 1: 1040 | 1041 | 1042 | 1043 | 1044 | 1045
ROW 2: 1020 | 1021 | 1022 | 1023 | 1024 | 1025
ROW 3: 1000 | 1001 | 1002 | 1003 | 1004 | 1005
ALL_24_EXACT_PIXEL_MATCHES=true
GRID_MATCHES_EXPECTED_ROW_MAJOR_ORDER=false
FINAL_GRID_B_REVERSE_Y_EXACT_EXPECTED_ORDER=false

GRID_C — horizontal order reversed
-----------------------------------
ROW 0: 1005 | 1004 | 1003 | 1002 | 1001 | 1000
ROW 1: 1025 | 1024 | 1023 | 1022 | 1021 | 1020
ROW 2: 1045 | 1044 | 1043 | 1042 | 1041 | 1040
ROW 3: 1065 | 1064 | 1063 | 1062 | 1061 | 1060
ALL_24_EXACT_PIXEL_MATCHES=true
GRID_MATCHES_EXPECTED_ROW_MAJOR_ORDER=false
FINAL_GRID_C_REVERSE_X_EXACT_EXPECTED_ORDER=false

GRID_D — both axes reversed
---------------------------
ROW 0: 1065 | 1064 | 1063 | 1062 | 1061 | 1060
ROW 1: 1045 | 1044 | 1043 | 1042 | 1041 | 1040
ROW 2: 1025 | 1024 | 1023 | 1022 | 1021 | 1020
ROW 3: 1005 | 1004 | 1003 | 1002 | 1001 | 1000
ALL_24_EXACT_PIXEL_MATCHES=true
GRID_MATCHES_EXPECTED_ROW_MAJOR_ORDER=false
FINAL_GRID_D_REVERSE_BOTH_EXACT_EXPECTED_ORDER=false

FINAL
-----
FINAL_GRID_A_NORMAL_EXACT_EXPECTED_ORDER=true
FINAL_GRID_B_REVERSE_Y_EXACT_EXPECTED_ORDER=false
FINAL_GRID_C_REVERSE_X_EXACT_EXPECTED_ORDER=false
FINAL_GRID_D_REVERSE_BOTH_EXACT_EXPECTED_ORDER=false

INTERPRETATION
--------------
The exact selected PNG contains the 24 source tiles in the expected row-major order only for normal left-to-right columns and top-to-bottom rows. All 24 cell identities are unique exact RGB matches; the other three orientations are rejected because their ID order differs.
The full cell-level output in the user's pasted terminal message shows the source path for each matched ID and the zero-error/100%-exact metrics. It is not replaced here with invented source data.