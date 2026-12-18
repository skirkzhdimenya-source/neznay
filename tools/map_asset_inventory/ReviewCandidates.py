#!/usr/bin/env python3
import csv
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path("/tmp/SilverPalace_MapAssetInventory")
OUT = Path(sys.argv[2]).expanduser() if len(sys.argv) > 2 else ROOT
OUT.mkdir(parents=True, exist_ok=True)

def read_rows(name):
    path = ROOT / name
    if not path.is_file():
        raise SystemExit("Required CSV not found: " + str(path))
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def merge_paths(rows):
    grouped = defaultdict(list)
    for row in rows:
        path = row.get("AssetPath", "").replace("\\", "/")
        if path:
            grouped[path].append(row)
    result = []
    for path, copies in grouped.items():
        containers = sorted({x.get("Container", "") for x in copies if x.get("Container")})
        orders = sorted({x.get("ReadOrder", "") for x in copies if x.get("ReadOrder")})
        row = dict(copies[0])
        row["AssetPath"] = path
        row["Copies"] = str(len(copies))
        row["Containers"] = "; ".join(containers)
        row["ReadOrders"] = "; ".join(orders)
        result.append(row)
    return result

def excluded(path, fragments):
    p = path.lower()
    return any(x in p for x in fragments)

def write_csv(name, rows):
    fields = ["Score", "Reason", "AssetPath", "Extension", "SizeBytes", "Copies", "Containers", "ReadOrders"]
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

def map_score(row):
    path = row["AssetPath"]
    p = path.lower()
    base = p.rsplit("/", 1)[-1]
    ext = row.get("Extension", "").lower()
    if excluded(p, ["/audio/", "wwiseaudio", "/animres/", "/seqres/", "/caseinspect/", "/plotedit/"]):
        return None
    points = 0
    reasons = []
    exact = [
        ("minimap", 150), ("mini_map", 150), ("worldmap", 150), ("world_map", 150),
        ("mapatlas", 145), ("map_atlas", 145), ("maptexture", 140), ("map_texture", 140),
        ("mapbackground", 135), ("map_background", 135), ("maptile", 130), ("map_tile", 130),
        ("mapmarker", 100), ("map_marker", 100), ("mapicon", 100), ("map_icon", 100),
        ("mapwidget", 120), ("map_widget", 120), ("mapmenu", 120), ("map_menu", 120),
        ("navigation", 50), ("radar", 40)
    ]
    for token, score in exact:
        if token in p:
            points = max(points, score)
            reasons.append(token)
    if "/ui/" in p or "/uires/" in p or "/widget/" in p:
        points += 30
        reasons.append("UI/widget path")
    if re.search(r"(^|[_./-])map($|[_./-])", base):
        points = max(points, 65)
        reasons.append("map token in filename")
    if ext in ("png", "jpg", "jpeg", "tga", "dds", "uasset"):
        points += 5
    if "atlas" in p or "texture" in p:
        points += 10
        reasons.append("atlas/texture")
    if points < 35:
        return None
    row["Score"] = str(points)
    row["Reason"] = ", ".join(dict.fromkeys(reasons)) or "map-related path"
    return row

def poi_score(row):
    path = row["AssetPath"]
    p = path.lower()
    ext = row.get("Extension", "").lower()
    if excluded(p, ["/audio/", "wwiseaudio", "/animres/", "/seqres/", "/plotedit/", "/fx/", "/effect/"]):
        return None
    points = 0
    reasons = []
    strong = [
        ("puzzleinstance", 150), ("puzzleobject", 145), ("puzzlerule", 140),
        ("taskregion", 145), ("poitask", 145), ("poiflag", 140),
        ("interactingobject", 120), ("puzzle", 110), ("poi", 95)
    ]
    for token, score in strong:
        if token in p:
            points = max(points, score)
            reasons.append(token)
    for token, score in [("treasure", 45), ("collectible", 40), ("clue", 35), ("riddle", 45), ("lockpick", 35), ("chest", 20), ("vault", 20)]:
        if token in p:
            points = max(points, score)
            reasons.append(token)
    if ext == "umap":
        points += 20
        reasons.append("level package")
    elif ext == "uasset":
        points += 12
    else:
        points -= 20
    if any(x in p for x in ["/gameplay/", "/world/", "/maps/", "/puzzle/", "/poi/", "/task/"]):
        points += 15
        reasons.append("gameplay/world path")
    if any(x in p for x in ["_c.", "bp_", "instance", "actor", "component", "datatable", "dataasset"]):
        points += 10
        reasons.append("object/data asset naming")
    if points < 35:
        return None
    row["Score"] = str(points)
    row["Reason"] = ", ".join(dict.fromkeys(reasons)) or "gameplay-related path"
    return row

def world_score(row):
    path = row["AssetPath"]
    p = path.lower()
    points = 0
    reasons = []
    tokens = [
        ("sp_ow_main", 180), ("maingrid", 150), ("sewer", 100),
        ("andlogic", 100), ("openworld", 90), ("worldpartition", 75),
        ("middle", 45), ("near", 35), ("overworld", 90)
    ]
    for token, score in tokens:
        if token in p:
            points += score
            reasons.append(token)
    if p.endswith(".umap"):
        points += 10
    row["Score"] = str(points)
    row["Reason"] = ", ".join(reasons) or "world level package"
    return row

maps = merge_paths(read_rows("MapVisualCandidates.csv"))
pois = merge_paths(read_rows("PuzzlePOICandidates.csv"))
world = merge_paths(read_rows("WorldLevelPackages.csv"))

map_ranked = sorted((x for x in (map_score(dict(r)) for r in maps) if x), key=lambda x: int(x["Score"]), reverse=True)
poi_ranked = sorted((x for x in (poi_score(dict(r)) for r in pois) if x), key=lambda x: int(x["Score"]), reverse=True)
world_ranked = sorted((world_score(dict(r)) for r in world), key=lambda x: int(x["Score"]), reverse=True)

write_csv("MapShortlist.csv", map_ranked)
write_csv("PuzzlePOIShortlist.csv", poi_ranked)
write_csv("WorldLevelShortlist.csv", world_ranked)

def lines(title, rows, limit):
    out = [title + " (" + str(len(rows)) + " unique paths; showing " + str(min(limit, len(rows))) + ")"]
    for row in rows[:limit]:
        out.append("[" + row["Score"] + "] " + row["AssetPath"] + " | " + row.get("Extension", "") + " | copies=" + row.get("Copies", "") + " | " + row["Reason"])
    return out

report = [
    "SILVER PALACE CANDIDATE REVIEW",
    "==============================",
    "Source: " + str(ROOT),
    "Unique paths after grouping duplicate container entries:",
    "  Map-name candidates: " + str(len(maps)),
    "  Puzzle/POI candidates: " + str(len(pois)),
    "  World level packages: " + str(len(world)),
    "High-signal map shortlist: " + str(len(map_ranked)),
    "High-signal puzzle/POI shortlist: " + str(len(poi_ranked)),
    "",
]
report += lines("MAP SHORTLIST", map_ranked, 50)
report += [""]
report += lines("PUZZLE / POI SHORTLIST", poi_ranked, 70)
report += [""]
report += lines("WORLD LEVEL SHORTLIST", world_ranked, 80)
report_text = "\n".join(report) + "\n"
(OUT / "Review_Summary.txt").write_text(report_text, encoding="utf-8")
try:
    subprocess.run(["pbcopy"], input=report_text, text=True, check=True)
    clip = "YES"
except Exception as exc:
    clip = "NO: " + str(exc)
print(report_text)
print("OUTPUT: " + str(OUT))
print("MAP CSV: " + str(OUT / "MapShortlist.csv"))
print("POI CSV: " + str(OUT / "PuzzlePOIShortlist.csv"))
print("WORLD CSV: " + str(OUT / "WorldLevelShortlist.csv"))
print("CLIPBOARD: " + clip)
