#!/bin/sh
set -eu
LC_ALL=C
export LC_ALL

if [ "$(/usr/bin/id -u)" -ne 0 ]; then
    echo "ERROR: start_reader_root must run as root."
    exit 77
fi
if [ "$#" -ne 0 ]; then
    echo "ERROR: this fixed-purpose helper accepts no arguments."
    exit 2
fi

PRIV_DIR="/Library/PrivilegedHelperTools/SilverPalaceHUD"
READER="$PRIV_DIR/sp_live_position_reader"
STOP_HELPER="$PRIV_DIR/stop_reader"
SESSION="$PRIV_DIR/reader.session"
JSON="/tmp/sp_live_position.json"
LOG="/var/log/com.silverpalace.hud-reader.log"

valid_number() {
    case "$1" in ''|*[!0-9]*) return 1 ;; *) return 0 ;; esac
}
process_start_identity() {
    /bin/ps -p "$1" -o lstart= 2>/dev/null | /usr/bin/sed 's/^[[:space:]]*//; s/[[:space:]]*$//'
}
process_command() {
    /bin/ps -ww -p "$1" -o command= 2>/dev/null | /usr/bin/sed 's/^[[:space:]]*//; s/[[:space:]]*$//'
}
write_session() {
    temp_session="$SESSION.tmp.$$"
    umask 077
    printf '%s|%s|%s\n' "$1" "$2" "$3" > "$temp_session"
    /usr/sbin/chown root:wheel "$temp_session"
    /bin/chmod 600 "$temp_session"
    /bin/mv -f "$temp_session" "$SESSION"
}

if [ ! -x "$READER" ]; then
    echo "ERROR: installed read-only reader is missing."
    exit 1
fi

if [ -f "$SESSION" ]; then
    saved_pid=""
    saved_game_pid=""
    saved_start=""
    extra=""
    IFS='|' read -r saved_pid saved_game_pid saved_start extra < "$SESSION" || true
    if ! valid_number "$saved_pid" || ! valid_number "$saved_game_pid" ||
       [ -z "$saved_start" ] || [ -n "$extra" ]; then
        echo "ERROR: reader session record is malformed; refusing to signal or start."
        exit 1
    fi
    if /bin/kill -0 "$saved_pid" 2>/dev/null; then
        current_start="$(process_start_identity "$saved_pid")"
        current_command="$(process_command "$saved_pid")"
        expected_command="$READER $saved_game_pid $JSON"
        if [ "$current_start" != "$saved_start" ] || [ "$current_command" != "$expected_command" ]; then
            echo "ERROR: recorded PID exists but its identity does not match; refusing to touch it."
            exit 1
        fi
        if [ -s "$JSON" ] && /usr/bin/grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"' "$JSON"; then
            echo "Reader already active and safely tracked (PID $saved_pid)."
            exit 0
        fi
        i=0
        while [ "$i" -lt 30 ]; do
            if [ -s "$JSON" ] && /usr/bin/grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"' "$JSON"; then
                echo "Reader is active (PID $saved_pid)."
                exit 0
            fi
            /bin/sleep 0.2
            i=$((i + 1))
        done
        echo "ERROR: tracked reader did not produce a valid sample."
        exit 1
    fi
    /bin/rm -f "$SESSION" "$JSON"
fi

existing_pid=""
existing_game_pid=""
existing_start=""
for candidate in $(/usr/bin/pgrep -f "$READER" 2>/dev/null || true); do
    [ "$candidate" = "$$" ] && continue
    candidate_command="$(process_command "$candidate")"
    case "$candidate_command" in
        "$READER "*"$JSON")
            set -- $candidate_command
            if [ "$#" -ne 3 ] || [ "$1" != "$READER" ] || ! valid_number "$2" || [ "$3" != "$JSON" ]; then
                echo "ERROR: found a reader using the HUD JSON path with unexpected arguments; refusing a second writer."
                exit 1
            fi
            if [ -n "$existing_pid" ]; then
                echo "ERROR: multiple untracked readers target the HUD JSON; refusing to choose one."
                exit 1
            fi
            existing_pid="$candidate"
            existing_game_pid="$2"
            existing_start="$(process_start_identity "$candidate")"
            ;;
    esac
done

if [ -n "$existing_pid" ]; then
    if [ -z "$existing_start" ] || ! /bin/kill -0 "$existing_game_pid" 2>/dev/null; then
        echo "ERROR: possible untracked reader found but its process identity cannot be verified."
        exit 1
    fi
    write_session "$existing_pid" "$existing_game_pid" "$existing_start"
    echo "Adopted existing verified HUD reader (PID $existing_pid)."
    i=0
    while [ "$i" -lt 30 ]; do
        if [ -s "$JSON" ] && /usr/bin/grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"' "$JSON"; then
            echo "Reader is active. JSON: $JSON"
            exit 0
        fi
        /bin/sleep 0.2
        i=$((i + 1))
    done
    echo "ERROR: adopted reader did not produce a valid sample."
    "$STOP_HELPER" || true
    /bin/cat "$LOG" 2>/dev/null || true
    exit 1
fi

GAME_PID="$(/usr/bin/pgrep -f '[S]ilverPalaceClient' | /usr/bin/head -n 1 || true)"
if [ -z "$GAME_PID" ] || ! valid_number "$GAME_PID"; then
    echo "ERROR: SilverPalaceClient is not running. Open Silver Palace in PlayCover first."
    exit 1
fi

echo "SilverPalaceClient PID: $GAME_PID"
/usr/bin/nohup "$READER" "$GAME_PID" "$JSON" >> "$LOG" 2>&1 < /dev/null &
READER_PID=$!

i=0
while [ "$i" -lt 30 ]; do
    reader_start="$(process_start_identity "$READER_PID")"
    reader_command="$(process_command "$READER_PID")"
    if [ -n "$reader_start" ] && [ "$reader_command" = "$READER $GAME_PID $JSON" ]; then
        write_session "$READER_PID" "$GAME_PID" "$reader_start"
        break
    fi
    if ! /bin/kill -0 "$READER_PID" 2>/dev/null; then
        echo "ERROR: reader process exited during startup."
        /bin/cat "$LOG" 2>/dev/null || true
        exit 1
    fi
    /bin/sleep 0.1
    i=$((i + 1))
done

if [ ! -f "$SESSION" ]; then
    echo "ERROR: could not safely capture the new reader's process identity; no signal will be sent to an unverified PID."
    exit 1
fi

i=0
while [ "$i" -lt 30 ]; do
    if [ -s "$JSON" ] && /usr/bin/grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"' "$JSON"; then
        echo "Reader is active. JSON: $JSON"
        exit 0
    fi
    if ! /bin/kill -0 "$READER_PID" 2>/dev/null; then
        break
    fi
    /bin/sleep 0.2
    i=$((i + 1))
done

echo "ERROR: reader did not produce a valid coordinate sample."
"$STOP_HELPER" || true
/bin/cat "$LOG" 2>/dev/null || true
exit 1
