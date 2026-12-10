#!/bin/sh
# SPDX-License-Identifier: MIT
# tpu-chain-exec.sh: start the one Android service the Edge TPU's clients need,
# the vendor service manager (/dev/vndbinder), in the vendor chroot, as stock's
# init starts vndservicemanager at boot. libedgetpu_util looks up its stats
# service there at every client start (and skips metrics when it is absent);
# without a context manager on /dev/vndbinder it waits for one for ever. The
# Edge TPU vendor and Tachyon services are lazy on stock (started only when a
# client asks) and no client here asks, so they are not started.
#
# omamobile-tpu-stack runs it:
#   R=CHROOT TPU_EXEC=/usr/lib/omamobile-tpu/tpu-exec.py sh tpu-chain-exec.sh [stop]
# A service manager this script started before is stopped first (its pidfile),
# so it can run again in the same boot.
#
# servicemanager is Google's binary, unmodified, with two preloaded shims that
# tools/tpu-provision builds from tools/android-*.c: libselinuxshim answers its
# SELinux calls (this kernel has no SELinux and the chroot no selinuxfs; it
# aborts without), liblogstderr sends its log to /tmp/sm.log instead of logd.
set -u
R=${R:?R must name the chroot}
TPU_EXEC=${TPU_EXEC:-/usr/lib/omamobile-tpu/tpu-exec.py}
RUN=${TPU_RUN:-/run/omamobile-tpu}
WAIT_MS=${TPU_WAIT_MS:-20000}
L=/system/lib64
SM="$L/liblogstderr.so $L/libselinuxshim.so"

die() { echo "tpu-chain: $*" >&2; exit 1; }

# ours NAME: the pid in NAME's pidfile, if that process still runs in this chroot.
ours() {
	p=$(cat "$RUN/$1.pid" 2>/dev/null) || return 1
	[ -n "$p" ] && [ "$(readlink "/proc/$p/root" 2>/dev/null)" = "$R" ] && echo "$p"
}

stop() {
	if p=$(ours sm); then
		kill "$p" 2>/dev/null
		i=0
		while [ -d "/proc/$p" ] && [ $i -lt 50 ]; do sleep 0.1; i=$((i + 1)); done
		[ -d "/proc/$p" ] && kill -9 "$p" 2>/dev/null
	fi
	rm -f "$RUN/sm.pid"
}

if [ "${1:-}" = stop ]; then
	stop
	exit 0
fi

# Nodes the TPU's clients open: binderfs, the system dma-buf heap, the TPU.
# /dev is bound whole (urandom, the linker's and libbinder's nodes).
mkdir -p "$RUN" /dev/binderfs "$R/dev" "$R/proc" "$R/sys"
mountpoint -q "$R/dev" || mount --rbind /dev "$R/dev"
mountpoint -q /dev/binderfs || mount -t binder binder /dev/binderfs
mountpoint -q "$R/dev/binderfs" || mount --bind /dev/binderfs "$R/dev/binderfs"
ln -sfn binderfs/vndbinder /dev/vndbinder
chmod 666 /dev/binderfs/vndbinder
ln -sfn janeiro /dev/edgetpu
ln -sfn janeiro /dev/edgetpu-soc
chown root:1000 /dev/janeiro 2>/dev/null
chmod 660 /dev/janeiro
[ -e /dev/dma_heap/system ] || die "no /dev/dma_heap/system"
chmod 666 /dev/dma_heap/system
mkdir -p "$R/data/vendor/edgetpu/cache" "$R/data/local/tmp"
chmod 777 "$R/data/vendor/edgetpu" "$R/data/vendor/edgetpu/cache" "$R/data/local/tmp"
mountpoint -q "$R/proc" || mount -t proc proc "$R/proc"
mountpoint -q "$R/sys" || mount --rbind /sys "$R/sys"

stop
PIDDIR="$RUN" R="$R" TPU_UID=0 TPU_GID=0 LOG=/tmp/sm.log PRELOAD="$SM" \
	python3 "$TPU_EXEC" daemon sm /system/bin/servicemanager /dev/vndbinder >/dev/null \
	|| die "servicemanager did not start"
# Ready once it answers for itself ("manager").
R="$R" TPU_UID=0 TPU_GID=0 TPU_TIMEOUT=$((WAIT_MS / 1000 + 5)) \
	python3 "$TPU_EXEC" run /vendor/bin/tpu-svcwait "$WAIT_MS" manager >/dev/null \
	|| die "servicemanager does not answer on /dev/vndbinder"
echo "servicemanager $(ours sm) on /dev/vndbinder"
