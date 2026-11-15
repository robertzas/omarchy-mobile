#!/bin/sh
# SPDX-License-Identifier: MIT
# tpu-fwsetup: submit a setup payload straight to the firmware through the
# driver (EDGETPU_MAP_BUFFER + one VII element), then read the firmware's own
# log from dmesg. No Tachyon core: the core sends only its own legacy setup
# once, so this is the only way to iterate the type-1 payload (TPU-PLAN U173).
#
# Usage on the phone: sh /root/tpu-fwsetup.sh PAYLOAD [CODE]
# The payload path is inside the vendor chroot (edgetpu-run runs chrooted):
# pass /vendor/etc/... and the script copies it there first.
# REPEAT=n (default 1) sends the same element n times in one process. The
# firmware's setup is a two-step handshake, and stock's SetupFirmware sends
# five syncs, so REPEAT=2 is the smallest test that can open the gate.
# TYPE12=n (default 0) writes the element's +12 word; the A17 HAL's setup
# element carries 1 there (the A14 make_elem leaves it 0). With TYPE12=1 the
# first command reaches the setup handler and returns 9/0x14140000.
set -u
# The TPU chroot is /var/lib/omamobile-tpu/chroot on the phone; the device
# package's /usr/lib/omamobile-vendor/edgetpu/root is not the CP3A pair.
# tpu-exec.py reads R from its environment, so it must be exported.
R=${TPU_ROOT:-/var/lib/omamobile-tpu/chroot}
export R
SRC=${1:-/root/setup-t1.bin}
CODE=${2:-0}
NAME=${SRC##*/}
PAYLOAD=/vendor/etc/fwsetup-$NAME

cp "$SRC" "$R$PAYLOAD"

pkill -x com.google.edge 2>/dev/null
pkill -x servicemanager 2>/dev/null
pkill -f 'vendor.google.edgetpu' 2>/dev/null
pkill -f 'edgetpu_app_service' 2>/dev/null
pkill -f 'power-service' 2>/dev/null
sleep 1

# A reboot drops the chain's bind mounts. The client needs /dev/janeiro (as
# /dev/edgetpu); the runtime needs /proc and /sys. Restore them before the
# chroot exec, or open("/dev/edgetpu") returns -1 and no TPU power-up is spent.
for d in dev proc sys; do
	if ! mountpoint -q "$R/$d"; then
		case $d in
		dev) mount --bind /dev "$R/dev" ;;
		proc) mount -t proc proc "$R/proc" ;;
		sys) mount --bind /sys "$R/sys" ;;
		esac
	fi
done
[ -e "$R/dev/edgetpu" ] || ln -sf /dev/janeiro "$R/dev/edgetpu"

echo "payload: $SRC -> $PAYLOAD ($(wc -c <"$SRC") bytes) code=$CODE"

PRELOAD="/system/lib64/libnosid.so /system/lib64/liblogstderr.so \
/system/lib64/libselinuxshim.so /system/lib64/libpropsshim.so"
if [ "${MODE:-mapped}" = "cmdsweep" ]; then
	# The 32-slot Command table: two patterns over all slots, so the firmware's
	# "command of type N" names the vtable slot it reads as the type.
	TPU_TIMEOUT="${UTIMEOUT:-40}" PRELOAD="$PRELOAD" TPU_UID=0 TPU_GID=0 \
		/root/tpu-exec.py run /vendor/bin/edgetpu-run cmdsweep
else
	TPU_TIMEOUT="${UTIMEOUT:-20}" PRELOAD="$PRELOAD" TPU_UID=0 TPU_GID=0 \
		/root/tpu-exec.py run /vendor/bin/edgetpu-run mapped "$CODE" 0 "$PAYLOAD" "${TYPE12:-0}" "${REPEAT:-1}"
fi

echo "=== firmware log"
dmesg | grep -iE 'vii|setup|scratch|command of type|payload' | tail -22
