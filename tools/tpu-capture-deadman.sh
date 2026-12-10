#!/bin/sh
# Fail-closed capture cleanup: stop debugger, kill its private process group.
set -u
if [ "$#" -ne 1 ]; then
    exit 64
fi
case $1 in
    ''|*[!0-9]*) exit 64 ;;
esac
gdb_pid=$1
pid_file=/tmp/tpu-capture-inferior.pid
start_file=/tmp/tpu-capture-inferior.start
pgroup_file=/tmp/tpu-capture-pgroup
gdb_start_file=/tmp/tpu-capture-gdb.start

fail() {
    printf 'CAPTURE CLEANUP FAIL: %s\n' "$1" >&2
    exit 1
}

# Job control makes the capture GDB a process-group leader. Recorded PGID
# survives GDB exit and covers an unrecorded/detached inferior.
if [ -r "$pgroup_file" ]; then
    read -r pgid < "$pgroup_file" || fail "unreadable process group"
elif [ -r "/proc/$gdb_pid/stat" ]; then
    pgid=$(cut -d' ' -f5 "/proc/$gdb_pid/stat") || fail "cannot read process group"
else
    fail "missing process group identity"
fi
case $pgid in
    ''|*[!0-9]*) fail "invalid process group" ;;
esac

# Stop GDB first: it cannot issue continue while children are enumerated.
if [ -r "/proc/$gdb_pid/cmdline" ]; then
    if ! tr '\0' ' ' < "/proc/$gdb_pid/cmdline" | grep -c 'tpu-capture-postmap.gdb' >/dev/null; then
        fail "debugger command identity mismatch"
    fi
    if [ -r "$gdb_start_file" ]; then
        read -r expected_start < "$gdb_start_file" || fail "unreadable debugger start time"
        actual_start=$(cut -d' ' -f22 "/proc/$gdb_pid/stat") || fail "cannot read debugger start time"
        [ "$actual_start" = "$expected_start" ] || fail "debugger PID was reused"
    fi
    kill -STOP "$gdb_pid" || fail "cannot stop debugger"
fi

# Validate and kill a recorded inferior first, when present.
inferior=
if [ -r "$pid_file" ]; then
    read -r inferior < "$pid_file" || inferior=
fi
if [ -n "$inferior" ]; then
    case $inferior in
        ''|*[!0-9]*) fail "invalid inferior PID" ;;
    esac
    if [ -r "/proc/$inferior/cmdline" ]; then
        [ -r "$start_file" ] || fail "missing inferior start time"
        read -r expected_start < "$start_file" || fail "unreadable inferior start time"
        actual_start=$(cut -d' ' -f22 "/proc/$inferior/stat") || fail "cannot read inferior start time"
        if [ "$actual_start" != "$expected_start" ]; then
            printf 'inferior PID %s was reused; original process is already gone\n' "$inferior"
        else
            if ! tr '\0' ' ' < "/proc/$inferior/cmdline" | grep -E -c 'chroot|edgetpu-run-capture' >/dev/null; then
                printf 'unexpected inferior command; killing by verified PID/start time\n'
            fi
            if ! kill -KILL "$inferior" && [ -e "/proc/$inferior" ]; then
                fail "cannot kill inferior $inferior"
            fi
        fi
    fi
fi

# Kill every remaining inferior in the capture-private group. This covers a
# delayed, missed or detached child even when no individual PID file exists.
members=$(ps -eo pid=,pgid=,args= | awk -v pgid="$pgid" '$2 == pgid')
printf '%s\n' "$members" | while read -r member rest; do
    [ -n "$member" ] || continue
    [ "$member" = "$gdb_pid" ] && continue
    case $member in
        *[!0-9]*) continue ;;
    esac
    if ! kill -KILL "$member" && [ -e "/proc/$member" ]; then
        printf 'CAPTURE CLEANUP FAIL: cannot kill group member %s\n' "$member" >&2
        exit 1
    fi
done || fail "capture process-group cleanup failed"

# Wait until no live member remains in the capture group (zombies are dead).
i=0
while [ "$i" -lt 100 ]; do
    live=$(ps -eo pid=,pgid=,stat= | awk -v pgid="$pgid" -v gdb="$gdb_pid" '$2 == pgid && $1 != gdb && $3 !~ /^Z/ {print $1}')
    [ -z "$live" ] && break
    i=$((i + 1))
    sleep 0.05
done
live=$(ps -eo pid=,pgid=,stat= | awk -v pgid="$pgid" -v gdb="$gdb_pid" '$2 == pgid && $1 != gdb && $3 !~ /^Z/ {print $1}')
[ -z "$live" ] || fail "capture process group still has live members: $live"

# Only after all inferiors are dead may GDB itself be killed.
if [ -r "/proc/$gdb_pid/cmdline" ]; then
    if ! kill -KILL "$gdb_pid" && [ -e "/proc/$gdb_pid" ]; then
        fail "cannot kill debugger $gdb_pid"
    fi
fi
rm -f "$pid_file" "$start_file" "$pgroup_file" "$gdb_start_file" /tmp/tpu-capture-gdb.pid
exit 0
