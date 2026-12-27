#!/bin/bash
set -e

ARCHIVE="$HOME/SilverPalaceMapInventory"
DEFAULT_DIR="$ARCHIVE/ida_map_recon"
STATE="$HOME/SilverPalaceMapInventory/ida_scripts/.sent_reports.tsv"
REPO="$HOME/neznay"

if [ "$#" -gt 1 ]; then
    echo "Usage: send_ida_report.sh [report_path]"
    exit 2
fi

if [ "$#" -eq 1 ]; then
    REPORT_INPUT="$1"
    case "$REPORT_INPUT" in
        /*) ;;
        *) REPORT_INPUT="$PWD/$REPORT_INPUT" ;;
    esac
else
    REPORT_INPUT="$(/bin/ls -t "$DEFAULT_DIR"/IDA_*.txt 2>/dev/null | /usr/bin/head -n 1 || true)"
fi

test -n "$REPORT_INPUT" && test -f "$REPORT_INPUT" || {
    echo "ERROR: IDA report not found"
    exit 2
}

REPORT_PARENT="$(cd "$(dirname "$REPORT_INPUT")" && pwd)"
REPORT="$REPORT_PARENT/$(basename "$REPORT_INPUT")"

case "$REPORT" in
    "$ARCHIVE"/*) ;;
    *)
        echo "ERROR: report must be inside $ARCHIVE"
        exit 2
        ;;
esac

test -s "$REPORT" || {
    echo "ERROR: report is empty"
    exit 2
}

SHA="$(/usr/bin/shasum -a 256 "$REPORT" | /usr/bin/awk '{print $1}')"

cd "$REPO"
git pull --ff-only

SENT_TRANSFER=""
if [ -f "$STATE" ]; then
    SENT_TRANSFER="$(/usr/bin/awk -F '\t' -v hash="$SHA" '$1 == hash { value=$2 } END { print value }' "$STATE")"
fi

if [ -n "$SENT_TRANSFER" ]; then
    URL="https://github.com/skirkzhdimenya-source/neznay/blob/main/$SENT_TRANSFER"
    printf '%s' "$URL" | pbcopy 2>/dev/null || true
    echo "REPORT_ALREADY_TRANSFERRED=True"
    echo "GITHUB_REPORT=$URL"
    echo "URL_COPIED_TO_CLIPBOARD=True"
    exit 0
fi

test -d archive/reports/ida || {
    echo "ERROR: transport directory not found"
    exit 2
}

RUN_ID="$(/bin/date '+%Y%m%d_%H%M%S')_$$"
BASE="$(basename "$REPORT" .txt)"
TRANSFER="archive/reports/ida/${BASE}_upload_${RUN_ID}.txt"

test ! -e "$TRANSFER" || {
    echo "ERROR: transfer file already exists"
    exit 2
}

cp "$REPORT" "$TRANSFER"

git diff --cached --quiet || {
    echo "ERROR: staged changes already exist; refusing to stage anything"
    exit 2
}

git add -- "$TRANSFER"
git commit -m "Transfer IDA report $BASE $RUN_ID"
git push origin main

printf '%s\t%s\t%s\n' "$SHA" "$TRANSFER" "$REPORT" >> "$STATE"

URL="https://github.com/skirkzhdimenya-source/neznay/blob/main/$TRANSFER"
printf '%s' "$URL" | pbcopy 2>/dev/null || true

echo
echo "RUN_STATUS=PASS"
echo "REPORT_SHA256=$SHA"
echo "LOCAL_REPORT=$REPORT"
echo "GITHUB_REPORT=$URL"
echo "URL_COPIED_TO_CLIPBOARD=True"
