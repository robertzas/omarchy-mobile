#!/bin/sh
# SPDX-License-Identifier: MIT
# One fail-closed CP3A cold-NNAPI capture. No registration or inference.
set -u

BASE=/var/lib/omamobile-tpu-cp3a-rev220
PAYLOAD=$BASE/payload
IMAGES=$BASE/images
R=$BASE/root
CAP=$BASE/capture
STATE=$CAP/run-state
RUN=$BASE/run
LOG=$BASE/log
FW=/usr/lib/firmware/updates/google/edgetpu-janeiro.fw
CP2A=$BASE/firmware/cp2a.fw
CP2A_SHA=52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3
CP3A_SHA=7ea9100fc1bd0a6c42f6dd0a5593eeb017fd7b7d629795d9e84aac6c8984ec15
SELF=$(readlink -f "$0")
MOUNTS=
firmware_armed=0
cleanup_running=0
unset LD_PRELOAD LD_LIBRARY_PATH TPU_CP3A_STOP_BEFORE_EXEC TPU_CP3A_CLIENT_EXE

identity() {
	[ "$(id -u)" = 0 ] || return 1
	[ -n "${TPU_EXPECTED_KERNEL:-}" ] && [ -n "${TPU_EXPECTED_BOOT_ID:-}" ] || return 1
	printf 'google,gs201-cheetah\0' | cmp -n 21 - /proc/device-tree/compatible >/dev/null 2>&1 || return 1
	[ "$(uname -r)" = "$TPU_EXPECTED_KERNEL" ] || return 1
	[ "$(cat /proc/sys/kernel/random/boot_id)" = "$TPU_EXPECTED_BOOT_ID" ] || return 1
	grep -Eq '^androidboot\.slot_suffix = "_b"$' /proc/bootconfig || return 1
}

fail() {
	printf 'CP3A CAPTURE FAIL: %s\n' "$1" >&2
	exit "${2:-1}"
}

must() {
	identity || fail 'intrinsic cheetah identity check failed' 81
	"$@"
	rc=$?
	[ "$rc" -eq 0 ] || fail "command failed ($rc): $*" "$rc"
}

hash_is() {
	[ -f "$1" ] && [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]
}

check_hash() {
	hash_is "$1" "$2" || fail "hash mismatch: $1" 71
}

cleanup_error() {
	cleanup_error_status=$1
	[ "${cleanup_rc:-0}" -ne 0 ] || cleanup_rc=$cleanup_error_status
	printf 'CP3A CLEANUP FAIL: %s (rc=%s)\n' "$2" "$cleanup_error_status" >&2
}

record_pid() {
	role=$1
	pid=$2
	file=$3
	mode=${4:-create}
	identity || return 81
	python3 - "$role" "$pid" "$file" "$mode" <<'PY'
import json, os, sys
from pathlib import Path
role, pid, output, mode = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
if tail[0] == b'Z':
    raise SystemExit(f'{role}: process is already a zombie')
record = {
    'role': role,
    'pid': pid,
    'start': int(tail[19]),
    'exe': os.path.realpath(f'/proc/{pid}/exe'),
    'root': os.path.realpath(f'/proc/{pid}/root'),
}
data = (json.dumps(record, sort_keys=True) + '\n').encode()
if mode == 'create':
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
elif mode == 'update':
    previous = json.loads(output.read_text())
    if previous['pid'] != pid or int(previous['start']) != record['start'] or previous['role'] != role:
        raise SystemExit(f'{role}: refusing to replace a different process record')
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
    raise SystemExit(f'invalid record mode: {mode}')
PY
}

record_or_kill() {
	role=$1
	pid=$2
	file=$3
	if ! record_pid "$role" "$pid" "$file"; then
		# pid is our unreaped direct child, so it cannot have been reused.
		kill_child "$pid"
		return 1
	fi
}

update_or_kill() {
	role=$1
	pid=$2
	file=$3
	if ! record_pid "$role" "$pid" "$file" update; then
		kill_child "$pid"
		return 1
	fi
}

kill_client_gdb() {
	pid=$1
	if [ -f "$STATE/client.json" ]; then
		stop_record "$STATE/client.json" || return $?
	else
		stop_record "$RUN/client-bootstrap.json" || return $?
	fi
	kill_child "$pid"
}

record_or_kill_client_gdb() {
	pid=$1
	file=$2
	if ! record_pid client-gdb "$pid" "$file"; then
		kill_client_gdb "$pid"
		return 1
	fi
}

update_or_kill_client_gdb() {
	pid=$1
	file=$2
	if ! record_pid client-gdb "$pid" "$file" update; then
		kill_client_gdb "$pid"
		return 1
	fi
}

kill_child() {
	# Only for an unreaped direct child spawned by this shell. Never call
	# wait from an unbounded shell trap: wait for a non-zombie state instead.
	identity || return 81
	kill -KILL "$1" 2>/dev/null || :
	python3 - "$1" <<'PY'
import sys, time
from pathlib import Path
pid = int(sys.argv[1])
for _ in range(100):
    try:
        tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
    except FileNotFoundError:
        raise SystemExit(0)
    if tail[0] == b'Z':
        raise SystemExit(0)
    time.sleep(0.05)
raise SystemExit(f'child did not die after SIGKILL: {pid}')
PY
}

signal_exit() {
	signal_status=$1
	identity || exit 81
	# Spawn deferral guarantees durable process records before this trap is
	# restored. EXIT cleanup performs PID/start/exe/root-validated termination.
	exit "$signal_status"
}

defer_signals() {
	signal_pending=0
	trap 'signal_pending=129' HUP
	trap 'signal_pending=130' INT
	trap 'signal_pending=143' TERM
}

restore_signals() {
	trap 'signal_exit 129' HUP
	trap 'signal_exit 130' INT
	trap 'signal_exit 143' TERM
	[ "${signal_pending:-0}" -eq 0 ] || signal_exit "$signal_pending"
}

stop_record() {
	file=$1
	[ -f "$file" ] || return 0
	identity || return 81
	python3 - "$file" "${TPU_EXPECTED_KERNEL}" "${TPU_EXPECTED_BOOT_ID}" <<'PY'
import json, os, signal, sys, time
from pathlib import Path
path, kernel, boot = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
record = json.loads(path.read_text())
pid = int(record['pid'])

def identity():
    compatible = Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[0]
    if compatible != b'google,gs201-cheetah' or os.uname().release != kernel:
        return False
    if Path('/proc/sys/kernel/random/boot_id').read_text().strip() != boot:
        return False
    return 'androidboot.slot_suffix = "_b"\n' in Path('/proc/bootconfig').read_text()

def state():
    try:
        tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
    except FileNotFoundError:
        return None
    return tail

tail = state()
if tail is not None and tail[0] != b'Z':
    if int(tail[19]) != int(record['start']):
        raise SystemExit(f"{record['role']}: PID was reused")
    executable = os.path.realpath(f'/proc/{pid}/exe')
    if executable != record['exe']:
        wrapper = str(Path(record['root']) / 'mnt/bin/tpu-system-exec')
        client = str(Path(record['root']) / 'mnt/bin/tpu-cp3a-nnapi')
        if not (record['role'] == 'client' and record['exe'] == wrapper and executable == client):
            raise SystemExit(f"{record['role']}: executable changed")
    if os.path.realpath(f'/proc/{pid}/root') != record['root']:
        raise SystemExit(f"{record['role']}: root changed")
    if not identity():
        raise SystemExit(f"{record['role']}: identity lost before kill")
    os.kill(pid, signal.SIGKILL)
for _ in range(100):
    tail = state()
    if tail is None or tail[0] == b'Z':
        raise SystemExit(0)
    time.sleep(0.05)
raise SystemExit(f"{record['role']}: process did not die")
PY
}

restore_firmware() {
	[ "$firmware_armed" = 1 ] || return 0
	if hash_is "$FW" "$CP2A_SHA"; then
		firmware_armed=0
		return 0
	fi
	hash_is "$FW" "$CP3A_SHA" || return 71
	hash_is "$CP2A" "$CP2A_SHA" || return 71
	tmp=${FW}.tpu-cp3a-rev220.tmp
	[ ! -e "$tmp" ] && [ ! -L "$tmp" ] || return 72
	identity || return 81
	cp "$CP2A" "$tmp" || return $?
	identity || return 81
	chmod 0644 "$tmp" || return $?
	hash_is "$tmp" "$CP2A_SHA" || return 71
	identity || return 81
	mv -T "$tmp" "$FW" || return $?
	hash_is "$FW" "$CP2A_SHA" || return 71
	firmware_armed=0
}

restore_devices() {
	file=$RUN/device-metadata.json
	[ -f "$file" ] || return 0
	identity || return 81
	python3 - "$file" "${TPU_EXPECTED_KERNEL}" "${TPU_EXPECTED_BOOT_ID}" <<'PY'
import json, os, stat, sys
from pathlib import Path
records = json.loads(Path(sys.argv[1]).read_text())
kernel, boot = sys.argv[2:]

def identity():
    if Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[0] != b'google,gs201-cheetah':
        raise SystemExit('identity lost')
    if os.uname().release != kernel or Path('/proc/sys/kernel/random/boot_id').read_text().strip() != boot:
        raise SystemExit('identity lost')
    if 'androidboot.slot_suffix = "_b"\n' not in Path('/proc/bootconfig').read_text():
        raise SystemExit('identity lost')

for record in records:
    path, current = record['path'], os.lstat(record['path'])
    if not stat.S_ISCHR(current.st_mode) or os.major(current.st_rdev) != record['major'] or os.minor(current.st_rdev) != record['minor']:
        raise SystemExit(f"device identity changed: {path}")
    identity()
    os.chown(path, record['uid'], record['gid'])
    identity()
    os.chmod(path, record['mode'])
PY
}

cleanup() {
	original_rc=$?
	[ "$cleanup_running" = 0 ] || exit "$original_rc"
	cleanup_running=1
	trap - EXIT INT TERM HUP
	cleanup_rc=0
	# A live traced client must be proven dead or killed before its tracer.
	# Otherwise destroying the tracer can detach and resume the client.
	client_dead=0
	client_record=$RUN/client-bootstrap.json
	[ ! -f "$STATE/client.json" ] || client_record=$STATE/client.json
	[ -f "$client_record" ] || client_record=
	for role in client client-gdb worker loop service gdb manager hold deadman runner; do
		case $role in
			deadman|manager|runner) file=$RUN/$role.json ;;
			*) file=$STATE/$role.json ;;
		esac
		[ "$role" = runner ] && continue
		if [ "$role" = client ]; then
			if [ -z "$client_record" ]; then
				client_dead=1
			elif stop_record "$client_record"; then
				client_dead=1
			else
				cleanup_error $? 'stop client'
			fi
			continue
		fi
		if [ "$role" = client-gdb ] && [ "$client_dead" != 1 ]; then
			cleanup_error 96 'skip client debugger: client is not proven dead'
			continue
		fi
		stop_record "$file" || cleanup_error $? "stop $role"
	done
	for target in $MOUNTS; do
		identity && umount "$target" || cleanup_error $? "unmount $target"
	done
	restore_devices || cleanup_error $? 'restore Janeiro/DMA metadata'
	restore_firmware || cleanup_error $? 'restore CP2A firmware'
	[ "$(systemctl is-active omamobile-modem 2>/dev/null)" = failed ] || cleanup_error 91 'modem state changed'
	[ "$(systemctl is-active omamobile-fp 2>/dev/null)" = inactive ] || cleanup_error 92 'fingerprint state changed'
	[ ! -e /sys/module/aoc_core ] || cleanup_error 93 'AoC state changed'
	[ "$(systemctl is-enabled omamobile-tpu 2>/dev/null)" = masked ] || cleanup_error 94 'omamobile-tpu enabled state changed'
	[ "$(systemctl is-active omamobile-tpu 2>/dev/null)" = inactive ] || cleanup_error 95 'omamobile-tpu active state changed'
	if [ "$original_rc" -ne 0 ]; then
		exit "$original_rc"
	fi
	exit "${cleanup_rc:-0}"
}

preflight() {
	identity || fail 'intrinsic cheetah identity check failed' 81
	[ "$SELF" = "$PAYLOAD/tools/tpu-cp3a-run.sh" ] || fail "unexpected runner path: $SELF" 65
	[ -d "$PAYLOAD" ] && [ ! -L "$PAYLOAD" ] || fail 'payload directory missing or linked' 65
	[ -d "$IMAGES" ] && [ -d "$R" ] && [ -d "$RUN" ] && [ -d "$LOG" ] || fail 'staging directories missing' 65
	[ -z "$(ls -A "$R")" ] || fail 'chroot mountpoint is not empty' 66
	[ ! -e "$CAP" ] || fail 'capture directory already exists; no second invocation' 67
	[ ! -e "$RUN/device-metadata.json" ] && [ ! -e "$RUN/deadman.json" ] && [ ! -e "$RUN/runner.json" ] && [ ! -e "$RUN/manager.json" ] && [ ! -e "$RUN/client-bootstrap.json" ] || fail 'stale run records' 67
	[ "${TPU_CP3A_NAMESPACE:-0}" = 1 ] || [ ! -e "$RUN/namespace.json" ] || fail 'stale namespace record' 67
	! mountpoint -q "$R" || fail 'chroot is already mounted' 68
	[ -n "${TPU_CP3A_STAGING_SHA256:-}" ] || fail 'staging manifest hash is required' 65
	printf '%s  %s\n' "$TPU_CP3A_STAGING_SHA256" "$PAYLOAD/manifest/staging.sha256" | sha256sum -c - >/dev/null || fail 'staging manifest self-hash mismatch' 71
	PYTHONDONTWRITEBYTECODE=1 python3 "$PAYLOAD/tools/tpu-cp3a-payload.py" verify-staging "$BASE" >/dev/null || fail 'staging paths, file set or hashes are invalid' 71
	check_hash "$FW" "$CP3A_SHA"
	check_hash "$CP2A" "$CP2A_SHA"
	[ "$(systemctl is-enabled omamobile-tpu 2>/dev/null)" = masked ] || fail 'omamobile-tpu is not masked' 69
	[ "$(systemctl is-active omamobile-tpu 2>/dev/null)" = inactive ] || fail 'omamobile-tpu is not inactive' 69
	[ "$(systemctl is-active omamobile-fp 2>/dev/null)" = inactive ] || fail 'fingerprint is not inactive' 69
	[ "$(systemctl is-active omamobile-modem 2>/dev/null)" = failed ] || fail 'modem is not in its preserved failed state' 69
	[ ! -e /sys/module/aoc_core ] || fail 'AoC is unexpectedly loaded' 69
	for module in trusty_core trusty_log trusty_ipc trusty_virtio gsa janeiro; do
		[ "$(cat "/sys/module/$module/initstate" 2>/dev/null)" = live ] || fail "required module is not live: $module" 69
	done
	[ -c /dev/janeiro ] && [ -c /dev/dma_heap/system ] || fail 'Janeiro/DMA device missing' 69
	fuser /dev/janeiro >/dev/null 2>&1
	[ "$?" -eq 1 ] || fail 'Janeiro already has an open holder' 70
}

require_watchdog() {
	identity || return 81
	[ -c /dev/watchdog0 ] || return 82
	python3 - "$RUN" "$PAYLOAD/tools/tpu-cp3a-watchdog.sh" <<'PY'
import hashlib, json, math, os, sys, time
from pathlib import Path
run, expected_script = Path(sys.argv[1]), Path(sys.argv[2])
pid = int((run / 'watchdog.pid').read_text().strip())
start = int((run / 'watchdog.start').read_text().strip())
heartbeat = json.loads((run / 'watchdog.heartbeat').read_text())
if heartbeat['pid'] != pid or int(heartbeat['start']) != start:
    raise SystemExit('watchdog heartbeat identity mismatch')
if heartbeat['script_sha256'] != hashlib.sha256(expected_script.read_bytes()).hexdigest():
    raise SystemExit('watchdog heartbeat script hash mismatch')
stamp = float(heartbeat['monotonic'])
age = time.monotonic() - stamp
if not math.isfinite(stamp) or age < -0.25 or age > 5.0:
    raise SystemExit(f'watchdog heartbeat is stale or invalid: age={age}')
tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
if tail[0] == b'Z' or int(tail[19]) != start:
    raise SystemExit('whole-operation watchdog is not the recorded live process')
if os.path.realpath(f'/proc/{pid}/root') != '/':
    raise SystemExit('whole-operation watchdog has an unexpected root')
command = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
if str(expected_script).encode() not in command:
    raise SystemExit('whole-operation watchdog script identity mismatch')
for fd in Path(f'/proc/{pid}/fd').iterdir():
    try:
        if os.readlink(fd) == '/dev/watchdog0':
            break
    except FileNotFoundError:
        pass
else:
    raise SystemExit('whole-operation watchdog does not hold /dev/watchdog0')
PY
}

record_device_metadata() {
	identity || return 81
	python3 - "$RUN/device-metadata.json" /dev/janeiro /dev/dma_heap/system <<'PY'
import json, os, stat, sys
from pathlib import Path
output, paths = Path(sys.argv[1]), sys.argv[2:]
records = []
for path in paths:
    value = os.lstat(path)
    if not stat.S_ISCHR(value.st_mode):
        raise SystemExit(f'not a character device: {path}')
    records.append({'path': path, 'uid': value.st_uid, 'gid': value.st_gid,
                    'mode': stat.S_IMODE(value.st_mode),
                    'major': os.major(value.st_rdev), 'minor': os.minor(value.st_rdev)})
fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w') as stream:
    json.dump(records, stream, sort_keys=True)
    stream.write('\n')
PY
}

do_mount() {
	target=$1
	shift
	! mountpoint -q "$target" || fail "already mounted: $target" 73
	must mount "$@"
	MOUNTS="$target $MOUNTS"
	findmnt -n -M "$target" >/dev/null || fail "mount did not stick: $target" 73
}

make_file() {
	path=$1
	identity || return 81
	[ ! -e "$path" ] && [ ! -L "$path" ] || return 72
	(set -C; : > "$path")
}

wait_for_file() {
	path=$1
	count=0
	while [ "$count" -lt 1200 ]; do
		[ -f "$path" ] && return 0
		[ -z "${gdb_pid:-}" ] || kill -0 "$gdb_pid" 2>/dev/null || return 1
		count=$((count + 1))
		sleep 0.1
	done
	return 1
}

wait_exe() {
	pid=$1
	expected=$2
	count=0
	while [ "$count" -lt 100 ]; do
		actual=$(readlink "/proc/$pid/exe" 2>/dev/null || true)
		[ "$actual" = "$expected" ] && return 0
		kill -0 "$pid" 2>/dev/null || return 1
		count=$((count + 1))
		sleep 0.05
	done
	return 1
}

wait_client_file() {
	path=$1
	count=0
	while [ "$count" -lt 1200 ]; do
		[ -f "$path" ] && return 0
		[ -z "${client_gdb_pid:-}" ] || kill -0 "$client_gdb_pid" 2>/dev/null || return 1
		count=$((count + 1))
		sleep 0.1
	done
	return 1
}

check_client_record() {
	file=$1
	expected_exe=$2
	states=$3
	ready=${4:-}
	identity || return 81
	python3 - "$file" "$expected_exe" "$states" "$ready" <<'PY'
import json, os, sys
from pathlib import Path
path, expected_exe, states, ready = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
record = json.loads(Path(path).read_text())
pid = int(record['pid'])
tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
if tail[0].decode() not in states:
    raise SystemExit(f'client is not in an expected stopped state: {tail[0]!r}')
current = {
    'role': 'client',
    'pid': pid,
    'start': int(tail[19]),
    'exe': os.path.realpath(f'/proc/{pid}/exe'),
    'root': os.path.realpath(f'/proc/{pid}/root'),
}
if current['exe'] != expected_exe:
    raise SystemExit(f"client executable mismatch: {current['exe']}")
for key in ('role', 'pid', 'start', 'exe', 'root'):
    if current[key] != record[key]:
        raise SystemExit(f'client {key} changed')
if ready:
    marker = json.loads(Path(ready).read_text())
    if marker.get('stopped') is not True:
        raise SystemExit('final-exec marker is not stopped')
    for key in ('pid', 'start', 'exe', 'root'):
        if marker.get(key) != current[key]:
            raise SystemExit(f'final-exec marker {key} mismatch')
PY
}

start_deadman() {
	identity || return 81
	record_pid runner $$ "$RUN/runner.json" || return $?
	defer_signals
	identity || return 81
	python3 - 120 "$STATE" "$RUN" "${TPU_EXPECTED_KERNEL}" "${TPU_EXPECTED_BOOT_ID}" <<'PY' &
import json, os, signal, sys, time
from pathlib import Path
seconds, state, run, kernel, boot = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5]
time.sleep(seconds)

def identity():
    return (Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[0] == b'google,gs201-cheetah'
            and os.uname().release == kernel
            and Path('/proc/sys/kernel/random/boot_id').read_text().strip() == boot
            and 'androidboot.slot_suffix = "_b"\n' in Path('/proc/bootconfig').read_text())

def stop(path, sig=signal.SIGKILL):
    if not path.exists():
        return True
    record = json.loads(path.read_text())
    pid = int(record['pid'])
    try:
        tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
    except FileNotFoundError:
        return True
    if tail[0] == b'Z':
        return True
    if int(tail[19]) != int(record['start']):
        return False
    executable = os.path.realpath(f'/proc/{pid}/exe')
    if os.path.realpath(f'/proc/{pid}/root') != record['root']:
        return False
    if executable != record['exe']:
        wrapper = str(Path(record['root']) / 'mnt/bin/tpu-system-exec')
        client = str(Path(record['root']) / 'mnt/bin/tpu-cp3a-nnapi')
        if not (record['role'] == 'client' and record['exe'] == wrapper and executable == client):
            return False
    if identity():
        os.kill(pid, sig)
        return True
    return False

stop(state / 'gdb.json', signal.SIGINT)
time.sleep(3)
# Never destroy the tracer unless its client is dead/absent or was killed.
client_record = state / 'client.json'
if not client_record.exists():
    client_record = run / 'client-bootstrap.json'
client_dead = stop(client_record)
if client_dead:
    stop(state / 'client-gdb.json')
for role in ('worker', 'loop', 'service'):
    stop(state / f'{role}.json')
stop(state / 'gdb.json')
stop(run / 'manager.json')
stop(state / 'hold.json')
stop(run / 'runner.json', signal.SIGTERM)
PY
	deadman_pid=$!
	record_or_kill deadman "$deadman_pid" "$RUN/deadman.json"
	deadman_record_rc=$?
	restore_signals
	return "$deadman_record_rc"
}

run_capture() {
	preflight
	[ "${TPU_CP3A_OFFLINE_TEST:-0}" != 1 ] || fail 'offline diagnostic mode is not valid on the phone' 65
	# A vendor retry loop must never produce another multi-gigabyte capture log
	# or a core dump. Capture artifacts are far below this per-process limit.
	ulimit -c 0
	ulimit -f 102400
	if [ "${TPU_CP3A_NAMESPACE:-0}" != 1 ]; then
		[ "$(readlink /proc/self/ns/mnt)" = "$(readlink /proc/1/ns/mnt)" ] || fail 'capture must start in the host mount namespace' 73
		identity || fail 'identity lost before namespace proof' 81
		exec 9</proc/self/ns/mnt
		python3 - "$RUN/namespace.json" $$ 9 <<'PY' || fail 'record original mount namespace' 73
import json, os, sys
from pathlib import Path
output, pid, fd = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
record = {'pid': pid, 'start': int(tail[19]), 'fd': fd,
          'parent_inode': os.stat(f'/proc/{pid}/fd/{fd}').st_ino}
flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
stream = os.fdopen(os.open(output, flags, 0o600), 'w')
with stream:
    json.dump(record, stream, sort_keys=True)
    stream.write('\n')
PY
		export TPU_CP3A_NAMESPACE=1 TPU_CP3A_NAMESPACE_FD=9
		identity || fail 'identity lost before namespace creation' 81
		exec unshare -m --propagation private "$SELF" run
	fi
	[ "${TPU_CP3A_NAMESPACE_FD:-}" = 9 ] || fail 'missing inherited mount-namespace FD' 73
	python3 - "$RUN/namespace.json" $$ 9 <<'PY' || fail 'fresh private mount namespace is not proven' 73
import json, os, sys
from pathlib import Path
record = json.loads(Path(sys.argv[1]).read_text())
pid, fd = int(sys.argv[2]), int(sys.argv[3])
tail = Path(f'/proc/{pid}/stat').read_bytes().rsplit(b')', 1)[1].split()
if record['pid'] != pid or int(record['start']) != int(tail[19]) or record['fd'] != fd:
    raise SystemExit('mount-namespace record does not match this process')
if os.stat(f'/proc/{pid}/fd/{fd}').st_ino != record['parent_inode']:
    raise SystemExit('inherited FD does not reference the original namespace')
if os.stat('/proc/self/ns/mnt').st_ino == record['parent_inode']:
    raise SystemExit('capture still occupies the original namespace')
if os.stat('/proc/1/ns/mnt').st_ino != record['parent_inode']:
    raise SystemExit('original namespace was not the host namespace')
PY
	require_watchdog || fail 'whole-operation watchdog is missing or invalid' 77
	must mount --make-rprivate /
	record_device_metadata || fail 'record device metadata' 74
	must chown root:1000 /dev/janeiro /dev/dma_heap/system
	must chmod 0660 /dev/janeiro /dev/dma_heap/system
	must install -d -m 0700 "$CAP" "$STATE"

	do_mount "$R" -t ext4 -o loop,ro,nosuid "$IMAGES/system.img" "$R"
	do_mount "$R/vendor" -t ext4 -o loop,ro,nosuid "$IMAGES/vendor.img" "$R/vendor"
	[ -x "$R/system/bin/env" ] || fail 'stock env is absent after system mount' 70
	do_mount "$R/apex" -t tmpfs -o mode=0755 tmpfs "$R/apex"
	must mkdir -p "$R/apex/com.android.runtime" "$R/apex/com.google.android.neuralnetworks" "$R/apex/com.android.os.statsd"
	do_mount "$R/apex/com.android.runtime" -t ext4 -o loop,ro,nosuid "$IMAGES/runtime.img" "$R/apex/com.android.runtime"
	do_mount "$R/apex/com.google.android.neuralnetworks" -t ext4 -o loop,ro,nosuid "$IMAGES/nnapi.img" "$R/apex/com.google.android.neuralnetworks"
	do_mount "$R/apex/com.android.os.statsd" -t ext4 -o loop,ro,nosuid "$IMAGES/statsd.img" "$R/apex/com.android.os.statsd"
	do_mount "$R/linkerconfig" -t tmpfs -o mode=0755 tmpfs "$R/linkerconfig"
	do_mount "$R/data" -t tmpfs -o mode=0755 tmpfs "$R/data"
	do_mount "$R/dev" -t tmpfs -o mode=0755 tmpfs "$R/dev"
	do_mount "$R/proc" -t proc proc "$R/proc"
	do_mount "$R/mnt" --bind "$PAYLOAD" "$R/mnt"
	must mount -o remount,bind,ro,nosuid,nodev "$R/mnt"
	# Bionic skips namespace path accessibility for tmpfs. Keep the reviewed
	# payload read-only and expose only the two verified preload shims through
	# this private tmpfs; no LD_LIBRARY_PATH fallback is used.
	do_mount "$R/mnt/lib" -t tmpfs -o mode=0755 tmpfs "$R/mnt/lib"
	for shim in android-selinux-allow.so tpu-cp3a-props.so; do
		expected=$(sha256sum "$PAYLOAD/lib/$shim" | cut -d' ' -f1)
		must install -m 0644 "$PAYLOAD/lib/$shim" "$R/mnt/lib/$shim"
		check_hash "$R/mnt/lib/$shim" "$expected" || fail "tmpfs shim hash mismatch: $shim" 74
	done

	must mkdir -p "$R/data/local" "$R/data/vendor" "$R/dev/binderfs" "$R/dev/dma_heap"
	must chmod 0755 "$R/data/local" "$R/data/vendor"
	must mkdir -p "$R/data/local/tmp" "$R/data/vendor/hal_neuralnetworks_darwinn/checksum_cache" "$R/data/vendor/edgetpu/cache"
	must chown root:root "$R/data/local/tmp"
	must chmod 0771 "$R/data/local/tmp"
	must chown 1000:1000 "$R/data/vendor/hal_neuralnetworks_darwinn" "$R/data/vendor/hal_neuralnetworks_darwinn/checksum_cache" "$R/data/vendor/edgetpu" "$R/data/vendor/edgetpu/cache"
	must chmod 0770 "$R/data/vendor/hal_neuralnetworks_darwinn" "$R/data/vendor/hal_neuralnetworks_darwinn/checksum_cache" "$R/data/vendor/edgetpu" "$R/data/vendor/edgetpu/cache"
	for name in null zero urandom janeiro; do
		make_file "$R/dev/$name" || fail "create device mountpoint: $name" 74
		do_mount "$R/dev/$name" --bind "/dev/$name" "$R/dev/$name"
	done
	make_file "$R/dev/dma_heap/system" || fail 'create DMA mountpoint' 74
	do_mount "$R/dev/dma_heap/system" --bind /dev/dma_heap/system "$R/dev/dma_heap/system"
	# This kernel creates binder, hwbinder and vndbinder at mount. Allow those
	# three plus one dynamically created, private NNAPI device.
	do_mount "$R/dev/binderfs" -t binder -o max=4 binder "$R/dev/binderfs"
	must python3 - "$R/dev/binderfs" <<'PY'
import fcntl, os, stat, struct, sys
from pathlib import Path
root = Path(sys.argv[1])
fd = os.open(root / 'binder-control', os.O_RDWR)
try:
    request = bytearray(struct.pack('256sII', b'nnapi', 0, 0))
    fcntl.ioctl(fd, 0xC1086201, request, True)
    major, minor = struct.unpack_from('II', request, 256)
finally:
    os.close(fd)
entries = sorted(p.name for p in root.iterdir())
if entries != ['binder', 'binder-control', 'features', 'hwbinder', 'nnapi', 'vndbinder']:
    raise SystemExit(f'unexpected private binder entries: {entries}')
value = os.stat(root / 'nnapi')
if not stat.S_ISCHR(value.st_mode) or os.major(value.st_rdev) != major or os.minor(value.st_rdev) != minor:
    raise SystemExit('private binder identity mismatch')
devices = {name: os.stat(root / name) for name in ('binder', 'hwbinder', 'vndbinder', 'nnapi')}
for name, node in devices.items():
    if not stat.S_ISCHR(node.st_mode):
        raise SystemExit(f'private binder is not a character device: {name}')
if len({node.st_rdev for node in devices.values()}) != len(devices):
    raise SystemExit('private binder device identities are not distinct')
PY
	must chown root:1000 "$R/dev/binderfs/nnapi" "$R/dev/binderfs/hwbinder"
	must chmod 0660 "$R/dev/binderfs/nnapi" "$R/dev/binderfs/hwbinder"
	must ln -s binderfs/nnapi "$R/dev/binder"
	must ln -s binderfs/hwbinder "$R/dev/hwbinder"
	must ln -s janeiro "$R/dev/edgetpu"
	must chroot "$R" /apex/com.android.runtime/bin/linkerconfig --target /linkerconfig
	must mount -o remount,ro "$R/linkerconfig"
	# linkerconfig itself needs the stock logger. After it finishes, replace the
	# stock logger with the freestanding stderr implementation so hidden
	# internal HAL/service calls cannot block on /dev/socket/logdw.
	do_mount "$R/system/lib64/liblog.so" --bind "$PAYLOAD/lib/liblog.so" "$R/system/lib64/liblog.so"
	if [ -e "$R/vendor/lib64/liblog.so" ]; then
		do_mount "$R/vendor/lib64/liblog.so" --bind "$PAYLOAD/lib/liblog.so" "$R/vendor/lib64/liblog.so"
	fi

	# NNAPI finalizes its detachable probe before the worker opens. Hold the
	# wakelock across that transition so the next open sees the same live island.
	defer_signals
	identity || fail 'identity lost before hold start' 81
	chroot "$R" /system/bin/env TPU_UID=1000 TPU_GID=1000 /mnt/bin/tpu-system-exec /mnt/bin/tpu-hold >"$CAP/hold.log" 2>&1 &
	hold_pid=$!
	record_or_kill hold "$hold_pid" "$STATE/hold.json"
	hold_record_rc=$?
	[ "$hold_record_rc" -eq 0 ] || fail 'record hold identity' 75
	wait_exe "$hold_pid" "$R/mnt/bin/tpu-hold" || { kill_child "$hold_pid"; fail 'hold did not start' 75; }
	update_or_kill hold "$hold_pid" "$STATE/hold.json" || fail 'update hold identity' 75
	restore_signals
	i=0
	while [ "$i" -lt 50 ] && ! grep -F 'tpu-hold: wakelock -> 0' "$CAP/hold.log" >/dev/null; do
		i=$((i + 1))
		sleep 0.1
	done
	grep -F 'tpu-hold: wakelock -> 0' "$CAP/hold.log" >/dev/null || fail 'hold wakelock was not acquired' 75

	defer_signals
	identity || fail 'identity lost before servicemanager start' 81
	chroot "$R" /system/bin/env LD_PRELOAD=/mnt/lib/android-selinux-allow.so TPU_UID=0 TPU_GID=0 /mnt/bin/tpu-system-exec /system/bin/servicemanager >"$CAP/manager.log" 2>&1 &
	manager_pid=$!
	record_or_kill manager "$manager_pid" "$RUN/manager.json"
	manager_record_rc=$?
	[ "$manager_record_rc" -eq 0 ] || fail 'record servicemanager identity' 75
	wait_exe "$manager_pid" "$R/system/bin/servicemanager" || { kill_child "$manager_pid"; fail 'servicemanager did not start' 75; }
	update_or_kill manager "$manager_pid" "$RUN/manager.json" || fail 'update servicemanager identity' 75
	restore_signals

	export TPU_CP3A_ROOT="$R" TPU_CP3A_PAYLOAD="$PAYLOAD" TPU_CP3A_CAPTURE="$CAP" TPU_CP3A_STATE="$STATE"
	defer_signals
	identity || fail 'identity lost before GDB start' 81
	gdb -q -nx -batch -x "$PAYLOAD/tools/tpu-cp3a-capture.gdb" >"$CAP/gdb.log" 2>&1 &
	gdb_pid=$!
	record_or_kill gdb "$gdb_pid" "$STATE/gdb.json"
	gdb_record_rc=$?
	restore_signals
	[ "$gdb_record_rc" -eq 0 ] || fail 'record GDB identity' 76
	wait_for_file "$CAP/ARM" || fail 'GDB did not reach ARM gate' 76
	start_deadman || fail 'start 120-second deadman' 77
	require_watchdog || fail 'whole-operation watchdog is not live before ARM release' 77
	identity || fail 'identity lost before releasing ARM' 81
	(set -C; printf 'armed\n' > "$CAP/ARM.go") || fail 'release ARM gate' 77
	wait_for_file "$CAP/READY" || fail 'service did not reach READY gate' 78

	require_watchdog || fail 'whole-operation watchdog is not live before client start' 77
	defer_signals
	identity || fail 'identity lost before client start' 81
	# The stock client uses mounted stock libraries and the immutable CP3A
	# property view, including stock NNAPI feature level 7. The accessible,
	# distinct private hwbinder node lets legacy enumeration return its stock
	# empty NoHwServiceManager result instead of dereferencing null.
	chroot "$R" /system/bin/env LD_PRELOAD=/mnt/lib/tpu-cp3a-props.so LD_LIBRARY_PATH=/apex/com.google.android.neuralnetworks/lib64:/apex/com.android.os.statsd/lib64:/system/lib64:/vendor/lib64 TPU_UID=1000 TPU_GID=1000 /mnt/bin/tpu-system-exec /mnt/bin/tpu-cp3a-nnapi >"$CAP/client.log" 2>&1 &
	client_pid=$!
	record_or_kill client "$client_pid" "$RUN/client-bootstrap.json"
	client_record_rc=$?
	[ "$client_record_rc" -eq 0 ] || fail 'record bootstrapping client identity' 79
	wait_exe "$client_pid" "$R/mnt/bin/tpu-cp3a-nnapi" || { kill_child "$client_pid"; fail 'client did not start' 79; }
	update_or_kill client "$client_pid" "$RUN/client-bootstrap.json" || fail 'update bootstrapping client identity' 79
	record_or_kill client "$client_pid" "$STATE/client.json" || fail 'publish final client identity' 79
	restore_signals
	wait "$gdb_pid"
	gdb_rc=$?
	[ "$gdb_rc" -eq 0 ] || fail "GDB capture failed rc=$gdb_rc" "$gdb_rc"
	[ -f "$CAP/SUCCESS" ] && [ ! -L "$CAP/SUCCESS" ] || fail 'GDB returned without SUCCESS' 80
	for artifact in dgd0-direct.bin dgc0-common.bin dgd0-embedded.bin; do
		[ -f "$CAP/$artifact" ] && [ ! -L "$CAP/$artifact" ] || fail "missing capture artifact: $artifact" 80
	done
	python3 - "$CAP" <<'PY' || fail 'invalid terminal-state or artifact binding' 80
import hashlib, json, re, sys
from pathlib import Path
cap = Path(sys.argv[1])
if (cap / 'SUCCESS').stat().st_size > 65536:
    raise SystemExit('SUCCESS record is unreasonably large')
record = json.loads((cap / 'SUCCESS').read_text())
expected_true = ('ok', 'cold_prepare', 'type5_setup_complete', 'copy_complete', 'private_data_audit',
                 'client_dead', 'worker_dead', 'loop_dead', 'service_dead')
for key in expected_true:
    if record.get(key) is not True:
        raise SystemExit(f'SUCCESS gate is not true: {key}')
for key in ('public_registration', 'cache_route'):
    if record.get(key) is not False:
        raise SystemExit(f'SUCCESS forbidden route is not false: {key}')
if record.get('terminal') != '0x1539018':
    raise SystemExit('SUCCESS terminal stop mismatch')
if type(record.get('builder_mode')) is not int or record['builder_mode'] != 0:
    raise SystemExit('SUCCESS builder mode is not zero')
artifacts = record.get('artifacts')
if not isinstance(artifacts, dict) or set(artifacts) != {'dgd0-direct.bin', 'dgc0-common.bin', 'dgd0-embedded.bin'}:
    raise SystemExit('SUCCESS artifact set mismatch')
for name, evidence in artifacts.items():
    expected = evidence.get('sha256') if isinstance(evidence, dict) else None
    if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise SystemExit(f'invalid SUCCESS artifact hash: {name}')
    actual = hashlib.sha256((cap / name).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f'SUCCESS artifact hash mismatch: {name}')
PY
	grep -E 'graph payload addr phys|register graph|holding the device open|RegisterGraphRequest completed' "$CAP/gdb.log" >/dev/null
	marker_rc=$?
	[ "$marker_rc" -ne 0 ] || fail 'prohibited registration marker in GDB log' 82
	[ "$marker_rc" -eq 1 ] || fail 'could not audit GDB registration markers' 82
	identity || fail 'identity lost before capture verification' 81
	PYTHONDONTWRITEBYTECODE=1 python3 "$PAYLOAD/tools/tpu-cp3a-payload.py" verify-capture "$CAP" >"$CAP/verify-capture.json" || fail 'capture correlation/population verification failed' 83
	identity || fail 'identity lost before direct DGD0 verification' 81
	PYTHONDONTWRITEBYTECODE=1 python3 "$PAYLOAD/tools/tpu-graph.py" dgd0 "$CAP/dgd0-direct.bin" --require-populated >"$CAP/verify-direct.json" || fail 'direct DGD0 population failed' 84
	identity || fail 'identity lost before embedded DGD0 verification' 81
	PYTHONDONTWRITEBYTECODE=1 python3 "$PAYLOAD/tools/tpu-graph.py" dgd0 "$CAP/dgd0-embedded.bin" --require-populated >"$CAP/verify-embedded.json" || fail 'embedded DGD0 population failed' 85
	printf 'CP3A CAPTURE SUCCESS: populated correlated pre-registration DGD0\n'
}

case "${1:-}" in
	preflight)
		preflight
		printf 'CP3A PREFLIGHT PASS\n'
		;;
	run)
		trap cleanup EXIT
		trap 'signal_exit 129' HUP
		trap 'signal_exit 130' INT
		trap 'signal_exit 143' TERM
		hash_is "$FW" "$CP3A_SHA" && firmware_armed=1
		run_capture
		;;
	*)
		printf 'usage: %s preflight|run\n' "$0" >&2
		exit 64
		;;
esac
