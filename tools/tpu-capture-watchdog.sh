#!/bin/sh
# Feed the SoC watchdog during the attended TPU capture operation.
# Start detached with setsid; stop only by the recorded PID/start identity.
set -u

pidfile=/run/tpu-capture-wd.pid
startfile=/run/tpu-capture-wd.start

[ -c /dev/watchdog0 ] || exit 1
[ ! -e "$pidfile" ] && [ ! -e "$startfile" ] || exit 1
exec 3>/dev/watchdog0 || exit 1

printf '%s\n' "$$" > "$pidfile"
awk '{print $22}' "/proc/$$/stat" > "$startfile"

stop() {
	printf 'tpu-capture-watchdog: disarmed pid=%s\n' "$$" > /dev/kmsg
	printf V >&3
	exec 3>&-
	rm -f "$pidfile" "$startfile"
	exit 0
}
trap stop TERM INT HUP

end=$(( $(date +%s) + ${1:-1800} ))
printf 'tpu-capture-watchdog: armed pid=%s\n' "$$" > /dev/kmsg
while [ "$(date +%s)" -lt "$end" ]; do
	printf k >&3
	sleep 2 & wait $!
done

# A deadline is a failed operation, not a normal disarm. Keep the identity
# files and the device open, stop feeding, and let the hardware watchdog reset
# the phone. TERM can still perform the verified magic close before that reset.
printf 'tpu-capture-watchdog: timeout pid=%s; feeding stopped\n' "$$" > /dev/kmsg
while :; do
	sleep 1000 & wait $!
done
