#!/bin/sh
# SPDX-License-Identifier: MIT
# Whole-operation watchdog for the reviewed CP3A capture runbook.
# A deadline is a failure: feeding stops without a magic close.
set -u

BASE=/var/lib/omamobile-tpu-cp3a-rev220
RUN=$BASE/run
PIDFILE=$RUN/watchdog.pid
STARTFILE=$RUN/watchdog.start
HEARTBEAT=$RUN/watchdog.heartbeat
DEVICE=/dev/watchdog0
SELF=$(readlink -f "$0")

identity() {
	[ "$(id -u)" = 0 ] || return 1
	[ -n "${TPU_EXPECTED_KERNEL:-}" ] && [ -n "${TPU_EXPECTED_BOOT_ID:-}" ] || return 1
	printf 'google,gs201-cheetah\0' | cmp -n 21 - /proc/device-tree/compatible >/dev/null 2>&1 || return 1
	[ "$(uname -r)" = "$TPU_EXPECTED_KERNEL" ] || return 1
	expected_boot=$TPU_EXPECTED_BOOT_ID
	actual_boot=$(cat /proc/sys/kernel/random/boot_id) || return 1
	[ "$actual_boot" = "$expected_boot" ] || return 1
	grep -Eq '^androidboot\.slot_suffix = "_b"$' /proc/bootconfig || return 1
}

kmsg() {
	identity || return 1
	printf 'tpu-cp3a-watchdog: %s\n' "$*" > /dev/kmsg
}

process_start() {
	python3 - "$1" <<'PY'
import sys
from pathlib import Path
pid = int(sys.argv[1])
tail = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
print(int(tail[19]))
PY
}

write_new() {
	path=$1
	value=$2
	identity || return 1
	(set -C; printf '%s\n' "$value" > "$path")
}

holders_clear() {
	command -v fuser >/dev/null 2>&1 || return 1
	fuser "$DEVICE" >/dev/null 2>&1
	rc=$?
	# fuser returns 1 for no holders and 0 for holders. Every other
	# result is an error, never proof that the device is free.
	[ "$rc" -eq 1 ]
}

remove_state() {
	identity || return 1
	rm -f "$PIDFILE" "$STARTFILE" "$HEARTBEAT"
}

publish_heartbeat() {
	identity || return 1
	python3 - "$HEARTBEAT" "$SELF" $$ "$start" <<'PY'
import hashlib, json, os, sys, time
from pathlib import Path
output, script, pid, start = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
if output.is_symlink():
    raise SystemExit('heartbeat must not be a symlink')
digest = hashlib.sha256(script.read_bytes()).hexdigest()
record = {'pid': pid, 'start': start, 'script_sha256': digest,
          'monotonic': time.monotonic()}
data = (json.dumps(record, sort_keys=True) + '\n').encode()
if output.exists():
    temporary = output.with_name(output.name + '.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()
else:
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(data)
PY
}

if [ "${1:-}" = "--verify-disarmed" ]; then
	[ "$#" = 3 ] || exit 64
	oldpid=$2
	oldstart=$3
	case $oldpid in ''|*[!0-9]*) exit 64 ;; esac
	case $oldstart in ''|*[!0-9]*) exit 64 ;; esac
	identity || exit 81
	[ ! -e "$PIDFILE" ] && [ ! -e "$STARTFILE" ] && [ ! -e "$HEARTBEAT" ] || exit 82
	if [ -r "/proc/$oldpid/stat" ]; then
		actual=$(process_start "$oldpid") || exit 83
		state=$(python3 - "$oldpid" <<'PY'
import sys
from pathlib import Path
tail = Path(f"/proc/{int(sys.argv[1])}/stat").read_bytes().rsplit(b")", 1)[1].split()
print(tail[0].decode())
PY
) || exit 83
		if [ "$actual" = "$oldstart" ] && [ "$state" != Z ]; then
			exit 84
		fi
	fi
	[ -c "$DEVICE" ] || exit 85
	# A close from the feeder can race its final process exit. Retry both
	# holder checks and the fresh magic close, then require a stable clear state.
	i=0
	verified=0
	while [ "$i" -lt 10 ]; do
		identity || exit 86
		[ -c "$DEVICE" ] || exit 85
		if holders_clear && printf V > "$DEVICE" 2>/dev/null; then
			verified=1
			break
		fi
		i=$((i + 1))
		sleep 0.2
	done
	[ "$verified" -eq 1 ] || exit 87
	i=0
	while ! holders_clear; do
		i=$((i + 1))
		[ "$i" -lt 10 ] || exit 88
		sleep 0.2
	done
	holders_clear || exit 88
	kernel_log=$(dmesg) || exit 89
	if printf '%s\n' "$kernel_log" | grep -F 'watchdog did not stop' >/dev/null 2>&1; then
		exit 89
	fi
	printf 'WATCHDOG DISARM VERIFIED\n'
	exit 0
fi

[ "$#" -le 1 ] || exit 64
seconds=${1:-1800}
case $seconds in ''|*[!0-9]*) exit 64 ;; esac
[ "$seconds" -ge 30 ] && [ "$seconds" -le 86400 ] || exit 64
identity || exit 81
[ -c "$DEVICE" ] || exit 82
[ -d "$RUN" ] && [ ! -L "$RUN" ] || exit 83
[ "$(stat -c %u:%g:%a "$RUN")" = 0:0:700 ] || exit 84
[ ! -e "$PIDFILE" ] && [ ! -e "$STARTFILE" ] && [ ! -e "$HEARTBEAT" ] || exit 85
holders_clear || exit 86
start=$(process_start "$$") || exit 87
write_new "$PIDFILE" "$$" || exit 88
write_new "$STARTFILE" "$start" || {
	remove_state
	exit 89
}
identity || {
	remove_state
	exit 90
}
exec 3> "$DEVICE" || {
	remove_state
	exit 91
}

armed=1
stop() {
	trap - EXIT
	trap '' TERM INT HUP
	identity || failed "identity-lost-during-disarm"
	[ "$(cat "$PIDFILE")" = "$$" ] || failed "identity-file-mismatch"
	[ "$(cat "$STARTFILE")" = "$start" ] || failed "start-file-mismatch"
	identity || failed "identity-lost-before-magic-close"
	printf V >&3 || failed "magic-write-failed"
	exec 3>&-
	armed=0
	remove_state || exit 92
	kmsg "disarmed pid=$$" || exit 93
	exit 0
}

failed() {
	trap - EXIT
	# A failure or deadline is never an owner-approved disarm. Ignore the
	# normal disarm signals and keep the device open without feeding it.
	trap '' TERM INT HUP
	kmsg "$1 pid=$$; feeding stopped" || :
	while :; do
		sleep 1000 3>&- & wait $!
	done
}

unexpected_exit() {
	rc=$?
	trap - EXIT
	[ "${armed:-0}" = 1 ] || exit "$rc"
	failed "unexpected-exit-$rc"
}

trap stop TERM INT HUP
trap unexpected_exit EXIT
printf k >&3 || failed "initial-feed-failed"
publish_heartbeat || failed "initial-heartbeat-failed"
kmsg "armed pid=$$" || failed "arm-log-failed"
end=$(python3 - "$seconds" <<'PY'
import sys, time
print(time.monotonic() + int(sys.argv[1]))
PY
) || failed "monotonic-clock-failed"
while python3 - "$end" <<'PY'
import sys, time
raise SystemExit(0 if time.monotonic() < float(sys.argv[1]) else 1)
PY
do
	identity || failed "identity-lost"
	printf k >&3 || failed "feed-failed"
	publish_heartbeat || failed "heartbeat-failed"
	sleep 2 3>&- & wait $!
done
failed "timeout"
