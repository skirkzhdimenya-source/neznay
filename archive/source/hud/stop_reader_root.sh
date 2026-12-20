#!/bin/sh
set -eu
LC_ALL=C
export LC_ALL

if [ "$(/usr/bin/id -u)" -ne 0 ]; then
    echo "ERROR: stop_reader_root must run as root."
    exit 77
fi
if [ "$#" -ne 0 ]; then
    echo "ERROR: this fixed-purpose helper accepts no arguments."
    exit 2
fi

PRIV_DIR="/Library/PrivilegedHelperTools/SilverPalaceHUD"
READER="$PRIV_DIR/sp_live_position_reader"
SESSION="$PRIV_DIR/reader.session"
JSON="/tmp/sp_live_position.json"

valid_number() {
    case "$1" in ''|*[!0-9]*) return 1 ;; *) return 0 ;; esac
}
process_start_identity() {
    /bin/ps -p "$1" -o lstart= 2>/dev/null | /usr/bin/sed 's/^[[:space:]]*//; s/[[:space:]]*$//'
}
process_command() {
    /bin/ps -ww -p "$1" -o command= 2>/dev/null | /usr/bin/sed 's/^[[:space:]]*//; s/[[:space:]]*$//'
}
remove_stopped_session() {
    /bin/rm -f "$SESSION" "$JSON"
    echo "Verified HUD reader stopped; session record and JSON removed."
}

if [ ! -f "$SESSION" ]; then
    echo "No tracked HUD reader session; nothing to stop."
    exit 0
fi

reader_pid=""
game_pid=""
expected_start=""
extra=""
IFS='|' read -r reader_pid game_pid expected_start extra < "$SESSION" || true
if ! valid_number "$reader_pid" || ! valid_number "$game_pid" ||
   [ -z "$expected_start" ] || [ -n "$extra" ]; then
    echo "ERROR: session record is malformed; refusing to signal any process."
    exit 1
fi

if ! /bin/kill -0 "$reader_pid" 2>/dev/null; then
    remove_stopped_session
    exit 0
fi

current_start="$(process_start_identity "$reader_pid")"
current_command="$(process_command "$reader_pid")"
expected_command="$READER $game_pid $JSON"
if [ "$current_start" != "$expected_start" ] || [ "$current_command" != "$expected_command" ]; then
    echo "ERROR: PID $reader_pid no longer matches the recorded reader identity."
    echo "No signal was sent; the session record was retained."
    exit 1
fi

echo "Stopping verified HUD reader PID $reader_pid..."
/bin/kill -TERM "$reader_pid"

i=0
while [ "$i" -lt 30 ]; do
    if ! /bin/kill -0 "$reader_pid" 2>/dev/null; then
        remove_stopped_session
        exit 0
    fi
    current_start="$(process_start_identity "$reader_pid")"
    current_command="$(process_command "$reader_pid")"
    if [ "$current_start" != "$expected_start" ] || [ "$current_command" != "$expected_command" ]; then
        echo "ERROR: identity changed while waiting; refusing escalation and retaining the record."
        exit 1
    fi
    /bin/sleep 0.1
    i=$((i + 1))
done

if /bin/kill -0 "$reader_pid" 2>/dev/null; then
    current_start="$(process_start_identity "$reader_pid")"
    current_command="$(process_command "$reader_pid")"
    if [ "$current_start" != "$expected_start" ] || [ "$current_command" != "$expected_command" ]; then
        echo "ERROR: identity changed before escalation; refusing SIGKILL."
        exit 1
    fi
    echo "Reader ignored SIGTERM; sending SIGKILL to the same verified process."
    /bin/kill -KILL "$reader_pid"
fi

i=0
while [ "$i" -lt 20 ]; do
    if ! /bin/kill -0 "$reader_pid" 2>/dev/null; then
        remove_stopped_session
        exit 0
    fi
    current_start="$(process_start_identity "$reader_pid")"
    current_command="$(process_command "$reader_pid")"
    if [ "$current_start" != "$expected_start" ] || [ "$current_command" != "$expected_command" ]; then
        echo "ERROR: PID identity changed after SIGKILL; retaining session record."
        exit 1
    fi
    /bin/sleep 0.1
    i=$((i + 1))
done

echo "ERROR: reader remains present after SIGKILL; session record retained."
exit 1
