#!/system/bin/sh
# SPDX-License-Identifier: MIT
# Run pristine CP2A userspace under a rooted CP41 stock recovery boot.
# This script never writes a partition. Payload mounts are read-only.

set -eu

BASE=/data/local/tmp/tpu-stock
IMAGES=$BASE/images
STOCK=/stock
USERDATA=/dev/block/platform/14700000.ufs/by-name/userdata

fail() {
    printf 'tpu-stock-recovery: %s\n' "$*" >&2
    exit 1
}

is_mounted() {
    grep -c " $1 " /proc/mounts >/dev/null
}

require_ro() {
    grep " $1 " /proc/mounts | grep -c ' ro,' >/dev/null || fail "$1 is not mounted read-only"
}

loop_mount() {
    image=$1
    target=$2
    if ! is_mounted "$target"; then
        mkdir -p "$target"
        mount -t ext4 -o loop,ro,nosuid,nodev "$image" "$target" || fail "mount $image at $target"
    fi
    require_ro "$target"
}

bind_ro() {
    source=$1
    target=$2
    if ! is_mounted "$target"; then
        mount --bind "$source" "$target" || fail "bind $source to $target"
        mount -o remount,bind,ro "$target" || fail "make $target read-only"
    fi
    require_ro "$target"
}

setup() {
    [ "$(id -u)" = 0 ] || fail "root is required"
    restorecon --recursive "$BASE" || fail "label payload staging"
    for image in system.img vendor.img system_ext.img vendor_dlkm.img runtime.img nnapi.img statsd.img; do
        [ -f "$IMAGES/$image" ] || fail "missing $IMAGES/$image"
    done
    [ -f "$BASE/system-exec" ] || fail "missing system-UID launcher"
    [ -f "$BASE/client" ] || fail "missing matched CP2A FC client"
    chmod 0755 "$BASE/system-exec" "$BASE/client"

    mkdir -p /mnt/omamobile "$STOCK" /vendor /system_ext /vendor_dlkm /apex /data/local/tmp
    if ! is_mounted /mnt/omamobile; then
        mount -t f2fs -o ro,nosuid,nodev "$USERDATA" /mnt/omamobile || fail "mount userdata read-only"
    fi
    require_ro /mnt/omamobile

    loop_mount "$IMAGES/system.img" "$STOCK"
    loop_mount "$IMAGES/vendor.img" /vendor
    loop_mount "$IMAGES/system_ext.img" /system_ext
    loop_mount "$IMAGES/vendor_dlkm.img" /vendor_dlkm
    bind_ro "$STOCK/system/lib64" /system/lib64
    bind_ro "$STOCK/system/etc/vintf" /system/etc/vintf
    [ -x "$STOCK/system/bin/service" ] || fail "missing stock service client"
    [ -x "$STOCK/system/bin/logcat" ] || fail "missing stock logcat"

    if ! is_mounted /apex; then
        mount -t tmpfs tmpfs /apex || fail "mount APEX tmpfs"
    fi
    loop_mount "$IMAGES/runtime.img" /apex/com.android.runtime
    loop_mount "$IMAGES/nnapi.img" /apex/com.google.android.neuralnetworks
    loop_mount "$IMAGES/statsd.img" /apex/com.android.os.statsd

    mkdir -p /data/vendor/hal_neuralnetworks_darwinn /data/vendor/edgetpu/cache /data/vendor/powerhal /data/misc/statsd /data/local/tmp
    chown system:system /data/vendor/hal_neuralnetworks_darwinn /data/vendor/edgetpu /data/vendor/edgetpu/cache /data/vendor/powerhal
    chown statsd:statsd /data/misc/statsd
    chown shell:shell /data/local/tmp
    chmod 0770 /data/vendor/hal_neuralnetworks_darwinn /data/vendor/edgetpu/cache /data/vendor/powerhal /data/misc/statsd
    chmod 0771 /data/local/tmp
    restorecon -R /data/vendor/hal_neuralnetworks_darwinn /data/vendor/edgetpu /data/vendor/powerhal /data/misc/statsd /data/local/tmp

    if [ ! -e /dev/vndbinder ] && [ ! -L /dev/vndbinder ]; then
        ln -s /dev/binderfs/vndbinder /dev/vndbinder
    fi
    unset LD_PRELOAD LD_LIBRARY_PATH
    /apex/com.android.runtime/bin/linkerconfig --target /linkerconfig || fail "generate stock linker configuration"
    modprobe -D -d /vendor janeiro > "$BASE/modprobe-dry-run.txt" || fail "resolve stock janeiro dependencies"
    start tpu_stock_dmesg
    start tpu_stock_logcat
    wait_init_running tpu_stock_dmesg
    wait_init_running tpu_stock_logcat
    restorecon --recursive "$BASE" || fail "label payload logs"
    printf 'stock payload ready; userdata and all payload mounts are read-only; logs active\n'
}

wait_init_running() {
    name=$1
    count=0
    while [ "$count" -lt 100 ]; do
        [ "$(getprop "init.svc.$name")" = running ] && return 0
        count=$((count + 1))
        sleep 0.2
    done
    fail "init service did not reach running: $name"
}

wait_service() {
    name=$1
    count=0
    while [ "$count" -lt 100 ]; do
        if "$STOCK/system/bin/service" check "$name" >/dev/null 2>&1; then
            "$STOCK/system/bin/service" check "$name"
            return 0
        fi
        count=$((count + 1))
        sleep 0.2
    done
    fail "service did not register: $name"
}

start_stack() {
    setup
    unset LD_PRELOAD LD_LIBRARY_PATH
    modprobe -d /vendor janeiro || fail "load stock janeiro"

    start vndservicemanager
    start statsd
    wait_service android.frameworks.stats.IStats/default

    start vendor.power-hal-aidl
    wait_service android.hardware.power.IPower/default

    start edgetpu_vendor_service
    wait_service com.google.edgetpu.IEdgeTpuVendorService/default

    start edgetpu_tachyon_service
    wait_service com.google.edgetpu.tachyon.IComputeService/default

    start edgetpu_app_service
    wait_service com.google.edgetpu.IEdgeTpuAppService/default

    start hal_neuralnetworks_darwinn
    wait_service android.hardware.neuralnetworks.IDevice/google-edgetpu
}

status() {
    for name in \
        android.frameworks.stats.IStats/default \
        android.hardware.power.IPower/default \
        com.google.edgetpu.IEdgeTpuVendorService/default \
        com.google.edgetpu.tachyon.IComputeService/default \
        com.google.edgetpu.IEdgeTpuAppService/default \
        android.hardware.neuralnetworks.IDevice/google-edgetpu; do
        "$STOCK/system/bin/service" check "$name" || true
    done
}

case "${1:-}" in
    setup)
        setup
        ;;
    start)
        start_stack
        ;;
    status)
        status
        ;;
    client)
        [ -x "$BASE/system-exec" ] || fail "missing system-UID launcher"
        [ -f "$BASE/client" ] || fail "missing matched CP2A FC client"
        unset LD_PRELOAD LD_LIBRARY_PATH
        restorecon --recursive "$BASE" || fail "label client log"
        exec "$BASE/system-exec" "$BASE/client"
        ;;
    *)
        printf 'usage: %s setup|start|status|client\n' "$0" >&2
        exit 64
        ;;
esac
