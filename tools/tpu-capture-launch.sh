#!/bin/sh
# Fail-closed capture launcher. It self-enters a private mount namespace.
set -u
if [ "${TPU_CAPTURE_NAMESPACE:-}" != 1 ]; then
    export TPU_CAPTURE_NAMESPACE=1
    exec unshare -m /root/tpu-capture-launch.sh
fi

R=/var/lib/omamobile-tpu/chroot
CAPDIR=/var/lib/omamobile-tpu/capture
EXPECTED_HAL=edf6abfbd146d4002d4a0ffa8fb2eca6368be120176547406665d383dc630405
EXPECTED_CLIENT=2e4acb60769cf15508b294a5187b6f58203a9ccc518d691179a78864ccc18bb6
EXPECTED_GRAPH=4e4ec8fcdffecf157d3462324518a43b3e085e83cf16ae47f32017d70fc82546
EXPECTED_GDB=77fd4bb811d0620605b7bddc3f983552a8220902e9ff0d9eb8eecaf4280f896e
EXPECTED_DEADMAN=6df58fbc5f2d6d095d7e7e96b183b01d9d696fff4b975c75a729636d91a5275c
pid=

cleanup() {
    rc=$?
    cleanup_rc=0
    if [ -n "$pid" ]; then
        /root/tpu-capture-deadman "$pid" || cleanup_rc=$?
    fi
    if [ "$cleanup_rc" -eq 0 ]; then
        systemctl stop tpu-capture-deadman.timer tpu-capture-deadman.service 2>/dev/null || cleanup_rc=$?
    fi
    if [ "$cleanup_rc" -eq 0 ]; then
        rm -f /tmp/tpu-capture-gdb.pid /tmp/tpu-capture-gdb.start /tmp/tpu-capture-pgroup /tmp/tpu-capture-inferior.pid /tmp/tpu-capture-inferior.start
    else
        printf 'CAPTURE CLEANUP FAIL: timer left armed; manual process inspection required\n' >&2
        exit "$cleanup_rc"
    fi
    exit "$rc"
}
trap cleanup EXIT

check_hash() {
    path=$1
    expected=$2
    label=$3
    [ -f "$path" ] || {
        printf 'CAPTURE FAIL: missing %s\n' "$label"
        exit 70
    }
    actual=$(sha256sum "$path" | cut -d' ' -f1)
    [ "$actual" = "$expected" ] || {
        printf 'CAPTURE FAIL: %s hash mismatch\n' "$label"
        exit 71
    }
}

check_hash /root/tpu-capture-postmap.gdb "$EXPECTED_GDB" "GDB script"
check_hash /root/tpu-capture-deadman "$EXPECTED_DEADMAN" "dead-man"
[ -e "$CAPDIR" ] && {
    printf 'CAPTURE FAIL: %s already exists; preserve it and use a new run\n' "$CAPDIR"
    exit 72
}
mount --make-rprivate / || exit 73
mount --bind "$R/vendor/lib64/libdarwinn_hal.so.orig" "$R/vendor/lib64/libdarwinn_hal.so" || exit 74
mount -o remount,bind,ro "$R/vendor/lib64/libdarwinn_hal.so" || exit 75
findmnt -n -o OPTIONS -T "$R/vendor/lib64/libdarwinn_hal.so" | grep -E -c '(^|,)ro(,|$)' >/dev/null || {
    printf 'CAPTURE FAIL: pristine HAL bind is not read-only\n'
    exit 76
}
check_hash "$R/vendor/lib64/libdarwinn_hal.so" "$EXPECTED_HAL" "pristine HAL"
check_hash "$R/vendor/bin/edgetpu-run-capture" "$EXPECTED_CLIENT" "capture client"
check_hash "$R/tmp/mini-compiled.dgc0" "$EXPECTED_GRAPH" "mini graph"
mkdir "$CAPDIR" || exit 77
printf 'capture mount namespace %s\n' "$(readlink /proc/self/ns/mnt)"

# Job control gives GDB and its inferior a capture-private process group.
set -m
gdb -q -batch -x /root/tpu-capture-postmap.gdb >"$CAPDIR/gdb.log" 2>&1 &
pid=$!
set +m
printf '%s\n' "$pid" > /tmp/tpu-capture-gdb.pid
printf '%s\n' "$pid" > /tmp/tpu-capture-pgroup
if [ -r "/proc/$pid/stat" ]; then
    cut -d' ' -f22 "/proc/$pid/stat" > /tmp/tpu-capture-gdb.start || exit 78
    actual_pgid=$(cut -d' ' -f5 "/proc/$pid/stat")
    [ -n "$actual_pgid" ] && printf '%s\n' "$actual_pgid" > /tmp/tpu-capture-pgroup
    [ "$actual_pgid" = "$pid" ] || {
        printf 'CAPTURE FAIL: GDB is not a capture-private group leader\n'
        exit 78
    }
fi
inferior=
i=0
while [ "$i" -lt 100 ] && [ -z "$inferior" ]; do
    for child in $(pgrep -P "$pid" 2>/dev/null || true); do
        inferior=$child
        break
    done
    [ -n "$inferior" ] && break
    kill -0 "$pid" 2>/dev/null || break
    i=$((i + 1))
    sleep 0.05
done
if [ -z "$inferior" ]; then
    printf 'CAPTURE FAIL: could not acquire inferior identity; killing capture process group\n'
    exit 78
fi
printf '%s\n' "$inferior" > /tmp/tpu-capture-inferior.pid
cut -d' ' -f22 "/proc/$inferior/stat" > /tmp/tpu-capture-inferior.start || exit 78
systemd-run --unit=tpu-capture-deadman --on-active=120 \
    /root/tpu-capture-deadman "$pid" || exit 79
wait "$pid"
gdb_rc=$?
cat "$CAPDIR/gdb.log"
if grep -c 'graph payload addr phys' "$CAPDIR/gdb.log" >/dev/null; then
    printf 'CAPTURE FAIL: graph address substitution was not disabled\n'
    exit 80
fi
if ! grep -c 'CAPTURE SUCCESS' "$CAPDIR/gdb.log" >/dev/null; then
    printf 'CAPTURE FAIL: no successful pre-submit DGD0 result (gdb rc=%s)\n' "$gdb_rc"
    exit 81
fi

[ "$(stat -c %s "$CAPDIR/postmap-options.bin")" -eq 56 ] || exit 82
[ "$(stat -c %s "$CAPDIR/entry-builder-pointer.bin")" -eq 32 ] || exit 83
[ -s "$CAPDIR/captured.dgd0" ] || exit 84
if { [ -f "$CAPDIR/entry-parameters.bin" ] && [ ! -f "$CAPDIR/postmap-parameters.bin" ]; } ||
   { [ ! -f "$CAPDIR/entry-parameters.bin" ] && [ -f "$CAPDIR/postmap-parameters.bin" ]; }; then
    printf 'CAPTURE FAIL: entry/final parameter file mismatch\n'
    exit 85
fi
if [ -f "$CAPDIR/entry-parameters.bin" ]; then
    cmp "$CAPDIR/entry-parameters.bin" "$CAPDIR/postmap-parameters.bin" || exit 86
    size=$(stat -c %s "$CAPDIR/entry-parameters.bin")
    [ "$size" -gt 0 ] && [ $((size % 16)) -eq 0 ] || exit 87
    count=$((size / 16))
else
    count=0
fi
printf 'parameter-count=%s\n' "$count" > "$CAPDIR/parameter-count.txt"
sha256sum "$CAPDIR/postmap-options.bin" "$CAPDIR/entry-builder-pointer.bin" \
    "$CAPDIR/captured.dgd0" > "$CAPDIR/manifest.txt" || exit 88
if [ "$count" -gt 0 ]; then
    sha256sum "$CAPDIR/entry-parameters.bin" "$CAPDIR/postmap-parameters.bin" \
        >> "$CAPDIR/manifest.txt" || exit 89
fi
cat "$CAPDIR/parameter-count.txt" "$CAPDIR/manifest.txt"
exit 0
