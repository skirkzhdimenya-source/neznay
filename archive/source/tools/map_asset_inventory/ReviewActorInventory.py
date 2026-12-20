import csv
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path("/tmp/SilverPalace_MainMiddleNear")
ACTORS = ROOT if ROOT.is_file() else ROOT / "Actors.csv"
OUT = (ACTORS.parent if ACTORS.is_file() else ROOT) / "ReviewActors"
OUT.mkdir(parents=True, exist_ok=True)

def norm(value):
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())

def choose(headers, aliases):
    lookup = {norm(h): h for h in headers}
    for alias in aliases:
        if norm(alias) in lookup:
            return lookup[norm(alias)]
    for alias in aliases:
        key = norm(alias)
        for h in headers:
            if norm(h).startswith(key):
                return h
    return None

def value(row, column):
    return str(row.get(column, "") or "").strip() if column else ""

def number(text):
    match = re.search(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", str(text or ""))
    return match.group(0) if match else ""

if not ACTORS.is_file():
    raise SystemExit("ERROR: Actors.csv not found: " + str(ACTORS))

with ACTORS.open("r", encoding="utf-8-sig", newline="") as handle:
    reader = csv.DictReader(handle)
    headers = reader.fieldnames or []
    rows = list(reader)

if not headers:
    raise SystemExit("ERROR: CSV has no header row: " + str(ACTORS))

columns = {
    "class": choose(headers, ["ActorClass", "ClassName", "ResolvedClass", "BlueprintClass", "Class", "ExportType", "Type"]),
    "name": choose(headers, ["ActorName", "ObjectName", "ExportName", "Name"]),
    "label": choose(headers, ["ActorLabel", "Label", "DisplayName"]),
    "package": choose(headers, ["PackagePath", "Package", "WorldAsset", "AssetPath", "LevelPackage"]),
    "grid": choose(headers, ["Grid", "GridName", "RuntimeGrid"]),
    "cell": choose(headers, ["CellId", "Cell", "CellName", "WorldPartitionCell"]),
    "x": choose(headers, ["RootComponentX", "RootX", "WorldX", "LocationX", "TranslationX", "X"]),
    "y": choose(headers, ["RootComponentY", "RootY", "WorldY", "LocationY", "TranslationY", "Y"]),
    "z": choose(headers, ["RootComponentZ", "RootZ", "WorldZ", "LocationZ", "TranslationZ", "Z"]),
    "properties": choose(headers, ["PropertyNames", "Properties", "PropertyList", "PropertyKeys", "ComponentNames"])
}

property_columns = [h for h in headers if "propert" in norm(h) or "component" in norm(h)]
technical_classes = {
    "worldsettings", "staticmeshactor", "pointlight", "spotlight", "niagaraactor",
    "pvsgridactor", "boxreflectioncapture", "postprocessvolume", "pcgriver", "pclake",
    "chaosdebugdrawactor", "worldpartitionruntimelevelstreamingcell"
}
terms = [
    ("puzzleinstance", 165), ("puzzleobject", 160), ("puzzlerule", 155), ("sppuzzlesystem", 150),
    ("taskregion", 125), ("poitask", 120), ("poiflag", 115), ("lockpick", 125),
    ("keypad", 115), ("password", 110), ("combination", 95), ("treasure", 100),
    ("collectible", 90), ("questitem", 95), ("riddle", 110), ("clue", 90),
    ("mechanism", 85), ("interactingobject", 95), ("interactive", 75), ("interaction", 75),
    ("vault", 95), ("chest", 80), ("safe", 75), ("secret", 55), ("hidden", 50),
    ("lever", 70), ("switch", 55), ("pressureplate", 80), ("button", 45),
    ("lock", 45), ("trigger", 35), ("door", 25), ("cheque", 65), ("letter", 35),
    ("diary", 45), ("memo", 35), ("note", 30), ("inspect", 35), ("painting", 30),
    ("clock", 30), ("moonphase", 25), ("mirror", 35), ("symbol", 40), ("rune", 45),
    ("altar", 40), ("shrine", 40), ("resetbox", 75), ("resetpoint", 65)
]
gameplay_paths = ("gameplay", "puzzle", "quest", "task", "interact", "poi", "treasure", "collectible")
records = []
class_counts = Counter()
for index, row in enumerate(rows, 1):
    cls = value(row, columns["class"])
    name = value(row, columns["name"])
    label = value(row, columns["label"])
    package = value(row, columns["package"])
    grid = value(row, columns["grid"])
    cell = value(row, columns["cell"])
    props = value(row, columns["properties"])
    if not props and property_columns:
        props = " | ".join(value(row, h) for h in property_columns if value(row, h))
    class_key = norm(cls)
    class_counts[cls or "(class unavailable)"] += 1

    fields = {
        "class": norm(cls),
        "name": norm(name),
        "label": norm(label),
        "package": norm(package),
        "properties": norm(props)
    }
    score = 0
    reasons = []
    strong_specific = False
    for token, weight in terms:
        weights = []
        if token in fields["class"]:
            weights.append(weight)
            strong_specific = strong_specific or weight >= 75
        if token in fields["name"]:
            weights.append(int(weight * 0.85))
            strong_specific = strong_specific or weight >= 95
        if token in fields["label"]:
            weights.append(int(weight * 0.75))
            strong_specific = strong_specific or weight >= 100
        if token in fields["package"]:
            weights.append(int(weight * 0.42))
        if token in fields["properties"]:
            weights.append(int(weight * 0.30))
        if weights:
            score += max(weights)
            reasons.append(token)

    full_text = " ".join(fields.values())
    if "bp" in class_key or class_key.endswith("c"):
        score += 12
    if any(token in fields["package"] for token in gameplay_paths):
        score += 22
    if class_key in technical_classes and not strong_specific:
        continue
    if any(token in full_text for token in ("nightbuildinglight", "postprocess", "reflectioncapture", "foliage", "pcgplacementpresets")):
        score -= 20
    if score < 38:
        continue

    confidence = "HIGH" if score >= 120 else "MEDIUM" if score >= 70 else "LOW"
    records.append({
        "Score": score,
        "Confidence": confidence,
        "Grid": grid,
        "Cell": cell,
        "Package": package,
        "Class": cls,
        "Name": name,
        "Label": label,
        "X": number(value(row, columns["x"])),
        "Y": number(value(row, columns["y"])),
        "Z": number(value(row, columns["z"])),
        "Properties": props,
        "Reasons": ",".join(dict.fromkeys(reasons)),
        "SourceRow": index
    })

records.sort(key=lambda item: (-item["Score"], item["Grid"], item["Cell"], item["Package"], item["Name"]))
csv_path = OUT / "GameplayActorShortlist.csv"
fieldnames = ["Score", "Confidence", "Grid", "Cell", "Package", "Class", "Name", "Label", "X", "Y", "Z", "Properties", "Reasons", "SourceRow"]
with csv_path.open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(records)

candidate_classes = Counter(item["Class"] or "(class unavailable)" for item in records)
confidence_counts = Counter(item["Confidence"] for item in records)
report = []
report.append("SILVER PALACE ACTOR INVENTORY REVIEW")
report.append("===================================")
report.append("Input: " + str(ACTORS))
report.append("Rows: " + str(len(rows)))
report.append("Columns: " + ", ".join(headers))
report.append("Detected columns: " + "; ".join(k + "=" + (v or "(not found)") for k, v in columns.items()))
report.append("Candidates: " + str(len(records)))
report.append("Confidence counts: " + ", ".join(k + "=" + str(confidence_counts.get(k, 0)) for k in ("HIGH", "MEDIUM", "LOW")))
report.append("Shortlist CSV: " + str(csv_path))
report.append("")
report.append("TOP ACTOR CLASSES IN SOURCE")
for cls, count in class_counts.most_common(45):
    report.append(str(count).rjust(6) + "  " + cls)
report.append("")
report.append("TOP CANDIDATE CLASSES")
for cls, count in candidate_classes.most_common(50):
    report.append(str(count).rjust(6) + "  " + cls)
report.append("")
report.append("TOP 100 CANDIDATE INSTANCES")
for item in records[:100]:
    coords = ",".join(item[k] or "?" for k in ("X", "Y", "Z"))
    report.append(
        "[" + item["Confidence"] + " " + str(item["Score"]) + "] "
        + (item["Class"] or "(class unavailable)") + " | "
        + (item["Label"] or item["Name"] or "(unnamed)")
    )
    report.append("  Grid=" + (item["Grid"] or "?") + " Cell=" + (item["Cell"] or "?") + " XYZ=" + coords)
    report.append("  Package=" + (item["Package"] or "?"))
    report.append("  Name=" + (item["Name"] or "?"))
    report.append("  Props=" + (item["Properties"] or "?"))
    report.append("  Signals=" + (item["Reasons"] or "?"))

report_text = "\n".join(report) + "\n"
report_path = OUT / "ReviewActors_Report.txt"
report_path.write_text(report_text, encoding="utf-8")
clip = "NO"
try:
    subprocess.run(["pbcopy"], input=report_text[:24000], text=True, check=True)
    clip = "YES"
except Exception:
    pass

print("Input rows:", len(rows))
print("Candidate rows:", len(records))
print("High / medium / low:", confidence_counts.get("HIGH", 0), "/", confidence_counts.get("MEDIUM", 0), "/", confidence_counts.get("LOW", 0))
print("Report:", report_path)
print("CSV:", csv_path)
print("Clipboard:", clip)
