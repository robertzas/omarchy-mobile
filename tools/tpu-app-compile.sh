#!/bin/bash
# SPDX-License-Identifier: MIT
# Compile-only CP2A App/compiler experiment on Omarchy. No TPU driver is loaded.

set -euo pipefail

BASE=/var/lib/omamobile-tpu/app-compile
IMAGES=$BASE/images
ROOT=$BASE/root
LOGS=$BASE/logs
PIDS=$BASE/pids
EXEC=${TPU_EXEC:-/root/tpu-exec.py}
LP=/apex/com.android.runtime/lib64/bionic:/system/lib64:/system_ext/lib64:/vendor/lib64
STATSLP=/apex/com.android.os.statsd/lib64:/apex/com.android.runtime/lib64/bionic:/system/lib64
unset PRELOAD LD_PRELOAD LD_LIBRARY_PATH

fail() {
    printf 'tpu-app-compile: %s\n' "$*" >&2
    exit 1
}

mounted() {
    grep -c " $1 " /proc/mounts >/dev/null
}

loop_ro() {
    local image=$1 target=$2
    if ! mounted "$target"; then
        mount -t ext4 -o loop,ro,nosuid,nodev "$image" "$target" || fail "mount $image"
    fi
    grep " $target " /proc/mounts | grep -c ' ro,' >/dev/null || fail "$target is not read-only"
}

run() {
    local binder=$1 uid=$2 gid=$3 groups=$4
    shift 4
    TPU_UID=$uid TPU_GID=$gid LD_LIBRARY_PATH=$LP \
        chroot "$ROOT" /tmp/tpu-system-exec "$@"
}

run_bg() {
    local name=$1 binder=$2 uid=$3 gid=$4 groups=$5 lp=$6
    shift 6
    TPU_UID=$uid TPU_GID=$gid LD_LIBRARY_PATH=$lp \
        chroot "$ROOT" /tmp/tpu-system-exec "$@" >"$LOGS/$name.log" 2>&1 &
    local pid=$!
    sleep 0.3
    if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid" || true
        fail "start $name exited; see $LOGS/$name.log"
    fi
    printf '%s\n' "$pid" >"$PIDS/$name"
}

wait_service() {
    local binder=$1 name=$2 count=0
    while [ "$count" -lt 100 ]; do
        if [ "$binder" = /dev/vndbinder ]; then
            if run "$binder" 1000 1000 '' /vendor/bin/dumpsys -l 2>/dev/null | grep -c "$name" >/dev/null; then
                printf '%s\n' "$name"
                return 0
            fi
        elif run "$binder" 1000 1000 '' /system/bin/service check "$name" >/dev/null 2>&1; then
            run "$binder" 1000 1000 '' /system/bin/service check "$name"
            return 0
        fi
        count=$((count + 1))
        sleep 0.2
    done
    fail "service did not register: $name"
}

setup() {
    [ "$(id -u)" = 0 ] || fail "root is required"
    [ -f "$EXEC" ] || fail "missing $EXEC"
    for image in system.img vendor.img system_ext.img vendor_dlkm.img runtime.img nnapi.img statsd.img; do
        [ -f "$IMAGES/$image" ] || fail "missing $IMAGES/$image"
    done
    mkdir -p "$ROOT" "$LOGS" "$PIDS" "$ROOT/vendor" "$ROOT/system_ext" "$ROOT/vendor_dlkm" "$ROOT/apex"
    loop_ro "$IMAGES/system.img" "$ROOT"
    loop_ro "$IMAGES/vendor.img" "$ROOT/vendor"
    loop_ro "$IMAGES/system_ext.img" "$ROOT/system_ext"
    loop_ro "$IMAGES/vendor_dlkm.img" "$ROOT/vendor_dlkm"

    if ! mounted "$ROOT/data"; then
        mount -t tmpfs tmpfs "$ROOT/data" || fail "mount data tmpfs"
    fi
    if ! mounted "$ROOT/tmp"; then
        mount -t tmpfs tmpfs "$ROOT/tmp" || fail "mount tmp tmpfs"
    fi
    if ! mounted "$ROOT/apex"; then
        mount -t tmpfs tmpfs "$ROOT/apex" || fail "mount APEX tmpfs"
    fi
    mkdir -p "$ROOT/apex/com.android.runtime" "$ROOT/apex/com.google.android.neuralnetworks" "$ROOT/apex/com.android.os.statsd"
    loop_ro "$IMAGES/runtime.img" "$ROOT/apex/com.android.runtime"
    loop_ro "$IMAGES/nnapi.img" "$ROOT/apex/com.google.android.neuralnetworks"
    loop_ro "$IMAGES/statsd.img" "$ROOT/apex/com.android.os.statsd"

    if ! grep -c ' /dev/binderfs ' /proc/mounts >/dev/null; then
        mkdir -p /dev/binderfs
        mount -t binder binder /dev/binderfs || fail "mount binderfs"
    fi
    if [ ! -e /dev/binder ] && [ ! -L /dev/binder ]; then
        ln -s /dev/binderfs/binder /dev/binder
    fi
    if [ ! -e /dev/vndbinder ] && [ ! -L /dev/vndbinder ]; then
        ln -s /dev/binderfs/vndbinder /dev/vndbinder
    fi
    chmod 0666 /dev/binderfs/binder /dev/binderfs/hwbinder /dev/binderfs/vndbinder
    if [ "${DIRECT_COMPILE:-0}" != 1 ]; then
        [ -f "$ROOT/sepolicy" ] || fail "missing stock SELinux policy"
        if ! grep -c ' /sys/fs/selinux ' /proc/mounts >/dev/null; then
            mkdir -p /sys/fs/selinux
            mount -t selinuxfs selinuxfs /sys/fs/selinux || fail "mount selinuxfs"
        fi
    fi

    if ! mounted "$ROOT/dev"; then
        mount --rbind /dev "$ROOT/dev" || fail "bind dev"
    fi
    if ! mounted "$ROOT/dev/pts"; then
        [ -d /dev/pts ] || mkdir -p /dev/pts
        mount --rbind /dev/pts "$ROOT/dev/pts" || fail "bind devpts"
    fi
    if ! mounted "$ROOT/sys"; then
        mount --rbind /sys "$ROOT/sys" || fail "bind sys"
    fi
    if ! mounted "$ROOT/proc"; then
        mount -t proc proc "$ROOT/proc" || fail "mount proc"
    fi
    if [ "${DIRECT_COMPILE:-0}" != 1 ]; then
        [ -f "$ROOT/sepolicy" ] || fail "missing stock SELinux policy"
        if ! grep -c ' /sys/fs/selinux ' /proc/mounts >/dev/null; then
            mkdir -p /sys/fs/selinux
            mount -t selinuxfs selinuxfs /sys/fs/selinux || fail "mount selinuxfs"
        fi
    fi
    mkdir -p /dev/__properties__ /dev/socket "$ROOT/data/vendor/hal_neuralnetworks_darwinn" "$ROOT/data/vendor/edgetpu/cache" "$ROOT/data/misc/statsd" "$ROOT/data/local/tmp"
    chown 1000:1000 "$ROOT/data/vendor/hal_neuralnetworks_darwinn" "$ROOT/data/vendor/edgetpu" "$ROOT/data/vendor/edgetpu/cache"
    chown 1066:1066 "$ROOT/data/misc/statsd"
    chmod 0770 "$ROOT/data/vendor/hal_neuralnetworks_darwinn" "$ROOT/data/vendor/edgetpu/cache" "$ROOT/data/misc/statsd"
    install -m 0755 "$BASE/bin/tpu-app-compile" "$ROOT/tmp/tpu-app-compile"
    install -m 0755 "$BASE/bin/tpu-system-exec" "$ROOT/tmp/tpu-system-exec"
    install -m 0755 "$BASE/bin/tpu-load-selinux" "$ROOT/tmp/tpu-load-selinux"
    if [ -f "$BASE/bin/tpu-compile" ]; then
        install -m 0755 "$BASE/bin/tpu-compile" "$ROOT/tmp/tpu-compile"
    fi
    for model in "$BASE/bin"/*.tflite; do
        [ -f "$model" ] || continue
        install -m 0644 "$model" "$ROOT/tmp/$(basename "$model")"
    done
    printf 'App/compiler chroot ready; no TPU driver loaded\n'
}

start_stack() {
    setup
    if [ ! -f "$PIDS/dmesg" ]; then
        dmesg -w >"$LOGS/dmesg.log" 2>&1 &
        printf '%s\n' "$!" >"$PIDS/dmesg"
    fi
    chroot "$ROOT" /tmp/tpu-load-selinux || fail "load stock SELinux policy"
    run_bg servicemanager /dev/binder 0 0 '' "$LP" /system/bin/servicemanager
    run_bg vndservicemanager /dev/vndbinder 0 0 '' "$LP" /vendor/bin/vndservicemanager /dev/vndbinder
    run_bg logd /dev/binder 0 0 '' "$LP" /system/bin/logd
    run_bg logcat /dev/binder 1000 1000 '' "$LP" /system/bin/logcat -b all -v threadtime
    run_bg statsd /dev/binder 1066 1066 1007 "$STATSLP" /apex/com.android.os.statsd/bin/statsd
    wait_service /dev/binder android.frameworks.stats.IStats/default

    run_bg vendor-compiler /dev/vndbinder 1000 1000 '' "$LP" /vendor/bin/hw/vendor.google.edgetpu_vendor_service@1.0-service
    wait_service /dev/vndbinder com.google.edgetpu.IEdgeTpuVendorService/default

    run_bg app-service /dev/binder 1000 1000 '' "$LP" /system_ext/bin/hw/vendor.google.edgetpu_app_service@1.0-service
    wait_service /dev/binder com.google.edgetpu.IEdgeTpuAppService/default
}

client() {
    TPU_APP_TIMEOUT=120 run /dev/binder 1000 1000 '' /tmp/tpu-app-compile /tmp/mini-fc-u8.tflite /tmp/app-compile-output.bin
    cp "$ROOT/tmp/app-compile-output.bin" "$BASE/app-compile-output.bin"
    printf 'saved %s/app-compile-output.bin\n' "$BASE"
}

init_stack() {
    setup
    chroot "$ROOT" /tmp/tpu-load-selinux || fail "load stock SELinux policy"
    unshare --pid --fork --mount-proc bash -c '
        export LD_LIBRARY_PATH=/apex/com.android.runtime/lib64/bionic:/system/lib64:/system_ext/lib64:/vendor/lib64
        exec chroot "$1" /system/bin/init --first-stage
    ' _ "$ROOT" &
    local init_pid=$!
    sleep 15
    TPU_UID=1000 TPU_GID=1000 LD_LIBRARY_PATH=$LP \
        nsenter -t "$init_pid" -a chroot "$ROOT" /tmp/tpu-system-exec /tmp/tpu-app-compile /tmp/mini-fc-u8.tflite /tmp/app-compile-output.bin
    local rc=$?
    kill "$init_pid" 2>/dev/null || true
    return "$rc"
    cp "$ROOT/tmp/app-compile-output.bin" "$BASE/app-compile-output.bin"
    printf 'saved %s/app-compile-output.bin\n' "$BASE"
}

direct() {
    local input_model=${1:-mini-fc-u8.tflite}
    local output_name=${2:-direct-compile-output.bin}
    DIRECT_COMPILE=1 setup
    env -u COMPILER R=$ROOT TPU_UID=1000 TPU_GID=1000 TPU_TIMEOUT=120 TPU_LP=$LP \
        python3 "$EXEC" run /tmp/tpu-compile "/tmp/$input_model" "/tmp/$output_name"
    cp "$ROOT/tmp/$output_name" "$BASE/$output_name"
    printf 'saved %s/%s\n' "$BASE" "$output_name"
}

status() {
    run /dev/binder 1000 1000 '' /system/bin/service check android.frameworks.stats.IStats/default
    run /dev/vndbinder 1000 1000 '' /vendor/bin/dumpsys -l | grep -c com.google.edgetpu.IEdgeTpuVendorService/default
    run /dev/binder 1000 1000 '' /system/bin/service check com.google.edgetpu.IEdgeTpuAppService/default
}

stop() {
    for pidfile in "$PIDS"/*; do
        [ -f "$pidfile" ] || continue
        kill "$(cat "$pidfile")" 2>/dev/null || true
    done
    sleep 1
    for target in "$ROOT/tmp" "$ROOT/data" "$ROOT/apex/com.android.runtime" "$ROOT/apex/com.google.android.neuralnetworks" "$ROOT/apex/com.android.os.statsd" "$ROOT/apex" "$ROOT/dev/pts" "$ROOT/proc" "$ROOT/vendor_dlkm" "$ROOT/system_ext" "$ROOT/vendor"; do
        umount "$target" 2>/dev/null || true
    done
    umount -l "$ROOT/dev" "$ROOT/sys" "$ROOT" 2>/dev/null || true
    rm -f "$PIDS"/*
}

case "${1:-}" in
    setup) setup ;;
    start) start_stack ;;
    init) printf 'tpu-app-compile: no genuine first-stage boot is implemented; --first-stage is invalid\n' >&2; exit 64 ;;
    client) client ;;
    direct) direct "${2:-}" "${3:-}" ;;
    status) status ;;
    stop) stop ;;
    *) printf 'usage: %s setup|start|client|direct|status|stop (init is disabled: invalid stage selector)\n' "$0" >&2; exit 64 ;;
esac
