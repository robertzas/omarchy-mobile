# SPDX-License-Identifier: MIT
"""Identity-pinned SSH operations for attended kebab NPU phases."""

from __future__ import annotations

import hashlib
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

# Keep this module independent of manifest internals. Every remote mutation is
# prefixed by IDENTITY, so a reused target or cached SSH connection cannot skip
# the compatible/model/serial checks on that connection.
IDENTITY = r'''
set -eu
[ -r /proc/device-tree/compatible ] && [ -r /proc/device-tree/model ] || exit 40
kebab_compatible=$(tr '\000' ' ' < /proc/device-tree/compatible)
case "$kebab_compatible" in
  "oneplus,kebab "*) ;;
  *) echo 'kebab-npu: compatible is not oneplus,kebab' >&2; exit 41 ;;
esac
[ "$(tr -d '\000' < /proc/device-tree/model)" = 'OnePlus 8T' ] || {
  echo 'kebab-npu: model is not OnePlus 8T' >&2; exit 42; }
[ -r /proc/device-tree/serial-number ] || {
  echo 'kebab-npu: device serial is unavailable' >&2; exit 43; }
kebab_serial_hash=$(tr -d '\000' < /proc/device-tree/serial-number | sha256sum)
kebab_serial_hash=${kebab_serial_hash%% *}
[ "$kebab_serial_hash" = "$KEBAB_SERIAL_SHA256" ] || {
  echo 'kebab-npu: pinned serial mismatch' >&2; exit 44; }
'''


class DeviceError(RuntimeError):
    """Identity, staging, execution, or validation failed on the device."""


@dataclass
class Device:
    target: str
    key: Path
    known_hosts: Path
    serial_sha256: str
    ssh_command: str = "ssh"
    command_timeout: int = 120

    def __post_init__(self):
        if not self.target.startswith("root@") or any(c.isspace() for c in self.target):
            raise DeviceError("SSH target must be an explicit root@host with no whitespace")
        if not self.key.is_file() or not self.known_hosts.is_file():
            raise DeviceError("SSH key and known-hosts files are required")
        self.serial_sha256 = self.serial_sha256.lower()
        if len(self.serial_sha256) != 64 or any(
                c not in "0123456789abcdef" for c in self.serial_sha256):
            raise DeviceError("a 64-hex-character pinned serial SHA-256 is required")

    def _arguments(self) -> list[str]:
        return [
            self.ssh_command,
            "-i", str(self.key),
            "-o", "IdentitiesOnly=yes",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=8",
            "-o", f"UserKnownHostsFile={self.known_hosts}",
            "-o", "StrictHostKeyChecking=yes",
            self.target,
        ]

    def _remote(self, body: str) -> str:
        return f"KEBAB_SERIAL_SHA256={self.serial_sha256}\n{IDENTITY}\n{body}"

    def run(self, body: str, *, data: bytes | None = None, timeout: int | None = None,
            log: Path | None = None) -> bytes:
        command = [*self._arguments(), self._remote(body)]
        result = subprocess.run(
            command, input=data, capture_output=True,
            timeout=timeout or self.command_timeout,
        )
        if log:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_bytes(result.stdout + result.stderr)
        if result.returncode:
            raise DeviceError(f"device command failed with status {result.returncode}")
        return result.stdout

    def check(self) -> bytes:
        """N5 read-only health and provenance report; no register access."""
        return self.run(r'''
printf 'KERNEL='
uname -r
printf 'ROOT='
findmnt -n -o SOURCE,TARGET,FSTYPE,OPTIONS /
printf 'UDC='
for node in /sys/class/udc/*/state; do [ ! -e "$node" ] || cat "$node"; done
printf 'WATCHDOG='
for node in /sys/class/watchdog/*/identity; do [ ! -e "$node" ] || cat "$node"; done
printf 'BLOCK_RO\n'
for node in /sys/class/block/*/ro; do printf '%s=' "$node"; cat "$node"; done
printf 'MODULE_HASHES\n'
for module in npu-power.ko npu-pas.ko msm_npu.ko; do
  path="/var/lib/omamobile/npu/modules/$module"
  [ ! -e "$path" ] || sha256sum "$path"
done
printf 'FAULT_SCAN\n'
if dmesg | grep -E 'ufshcd_err_handler|I/O error|iommu.*fault|Unhandled context fault|Kernel panic|Oops:'; then
  exit 45
fi
''')

    def stage_file(self, local: Path, remote: str, expected_sha256: str,
                   mode: int = 0o600) -> None:
        if not 0 <= mode <= 0o777:
            raise DeviceError("invalid staging mode")
        if not local.is_file() or local.is_symlink():
            raise DeviceError(f"refusing to stage non-regular file {local}")
        if not remote.startswith("/var/lib/omamobile/npu/") or ".." in Path(remote).parts:
            raise DeviceError("staging destination is outside the root-owned NPU directory")
        actual = hashlib.sha256(local.read_bytes()).hexdigest()
        if actual != expected_sha256:
            raise DeviceError(f"local hash changed before staging: {local}")
        quoted = shlex.quote(remote)
        temporary = shlex.quote(remote + ".tmp")
        body = f'''
umask 077
mkdir -p -- {shlex.quote(str(Path(remote).parent))}
cat > {temporary}
chmod {mode:03o} {temporary}
printf '%s  %s\n' {shlex.quote(expected_sha256)} {temporary} | sha256sum -c --quiet -
mv -f -- {temporary} {quoted}
'''
        self.run(body, data=local.read_bytes())

    def read_file(self, remote: str, output: Path, expected_sha256: str | None = None) -> None:
        if not remote.startswith("/run/omamobile/npu/"):
            raise DeviceError("readback is limited to NPU runtime state")
        data = self.run(f"cat -- {shlex.quote(remote)}")
        if expected_sha256 and hashlib.sha256(data).hexdigest() != expected_sha256:
            raise DeviceError("readback hash mismatch")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)

    def start_log(self, log: Path) -> subprocess.Popen:
        log.parent.mkdir(parents=True, exist_ok=True)
        stream = log.open("wb")
        process = subprocess.Popen(
            [*self._arguments(), self._remote("exec dmesg -w")],
            stdout=stream, stderr=subprocess.STDOUT,
        )
        process._kebab_log_stream = stream
        time.sleep(0.2)
        if process.poll() is not None:
            stream.close()
            raise DeviceError(
                f"kernel log stream exited with status {process.returncode} before the attended phase"
            )
        return process

    @staticmethod
    def stop_log(process: subprocess.Popen) -> None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        process._kebab_log_stream.close()

    def load(self, phase: str) -> None:
        if phase not in {"power", "pas", "attach"}:
            raise DeviceError("load phase must be power, pas, or attach")
        common = r'''
RUN=/run/omamobile/npu
BASE=/var/lib/omamobile/npu
[ -e /dev/watchdog ] || { echo 'kebab-npu: no armed kebab watchdog' >&2; exit 46; }
[ -f "$RUN/watchdog.armed" ] || {
  echo 'kebab-npu: watchdog/recovery marker is absent' >&2; exit 47; }
mkdir -p "$RUN"
'''
        if phase == "power":
            body = common + r'''
[ ! -e /sys/module/npu_power ] && [ ! -e /sys/module/npu_pas ] && [ ! -e /sys/module/msm_npu ] || {
  echo 'kebab-npu: coupled modules already loaded; use attended reboot recovery' >&2; exit 48; }
[ "$(tr -d '\000' < /proc/device-tree/soc/npu-power@9980000/status)" = okay ] || {
  echo 'kebab-npu: static attended power DT is not active' >&2; exit 59; }
insmod "$BASE/modules/npu-power.ko" power=1 q6ss_clock=1 aop=1 rcg_restore=0 hfi=0
[ "$(cat /sys/bus/platform/devices/npu-power@9980000/phase_result)" = 'READY 0' ] || {
  echo 'kebab-npu: power phase did not reach READY' >&2; exit 62; }
: > "$RUN/power.ok"
'''
        elif phase == "pas":
            body = common + r'''
[ -f "$RUN/power.ok" ] && [ -e /sys/module/npu_power ] || {
  echo 'kebab-npu: power phase is not proven in this boot' >&2; exit 49; }
[ ! -e /sys/module/npu_pas ] && [ ! -e /sys/module/msm_npu ] || {
  echo 'kebab-npu: PAS/attach already loaded; use attended reboot recovery' >&2; exit 50; }
sha256sum -c --quiet "$BASE/firmware/SHA256SUMS"
[ "$(tr -d '\000' < /proc/device-tree/soc/npu-pas@9800000/status)" = okay ] || {
  echo 'kebab-npu: static attended PAS DT is not active' >&2; exit 60; }
insmod "$BASE/modules/npu-pas.ko" load=1 no_init=0 pas_init=1 mem_setup=1 auth=1 hfi=1 gpr_wait=10000
[ "$(cat /sys/bus/platform/devices/npu-pas@9800000/phase_result)" = 'READY 0' ] || {
  echo 'kebab-npu: PAS/readiness phase did not reach READY' >&2; exit 63; }
: > "$RUN/pas.ok"
'''
        else:
            body = common + r'''
[ -f "$RUN/pas.ok" ] && [ -e /sys/module/npu_pas ] || {
  echo 'kebab-npu: PAS phase is not proven in this boot' >&2; exit 51; }
[ ! -e /sys/module/msm_npu ] || {
  echo 'kebab-npu: attach already loaded; use attended reboot recovery' >&2; exit 52; }
[ "$(tr -d '\000' < /proc/device-tree/soc/qcom,msm_npu@9900000/status)" = okay ] || {
  echo 'kebab-npu: static attended attach DT is not active' >&2; exit 61; }
insmod "$BASE/modules/msm_npu.ko" mask_err_irq=1 attach=1 attach_notify=1
[ -e /dev/msm_npu ] || { echo 'kebab-npu: /dev/msm_npu is absent' >&2; exit 53; }
[ -e /sys/kernel/debug/npu/ctrl ] || { echo 'kebab-npu: HFI control is absent' >&2; exit 54; }
echo loopback > /sys/kernel/debug/npu/ctrl
dmesg | grep -F 'attached to running fw' >/dev/null || {
  echo 'kebab-npu: firmware attach was not proven' >&2; exit 55; }
: > "$RUN/attach.ok"
'''
        self.run(body, timeout=90)

    def verify(self, *, context_hash: str, input_hash: str, backend_hash: str,
               runtime_args: list[str], device_outputs: list[str]) -> bytes:
        if not device_outputs:
            raise DeviceError("at least one native output path is required")
        for device_output in device_outputs:
            if (not device_output.startswith("output/") or ".." in Path(device_output).parts
                    or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+", device_output)):
                raise DeviceError("invalid native output path")
        output_checks = "\n".join(
            f'[ -s "$WORK/{device_output}" ] || {{ echo \'kebab-npu: native output {device_output} is absent\' >&2; exit 57; }}'
            for device_output in device_outputs
        )
        arguments = " ".join(shlex.quote(value) for value in runtime_args)
        body = f'''
RUN=/run/omamobile/npu
BASE=/var/lib/omamobile/npu
WORK="$RUN/verify"
ROOT="$BASE/rootfs"
[ -f "$RUN/attach.ok" ] && [ -e /dev/msm_npu ] || {{
  echo 'kebab-npu: attach is not proven in this boot' >&2; exit 56; }}
printf '%s  %s\n' {shlex.quote(context_hash)} "$BASE/models/context.bin" | sha256sum -c --quiet -
printf '%s  %s\n' {shlex.quote(input_hash)} "$BASE/models/input.raw" | sha256sum -c --quiet -
printf '%s  %s\n' {shlex.quote(backend_hash)} "$ROOT/vendor/lib64/qairt/libQnnHta.so" | sha256sum -c --quiet -
rm -rf "$WORK"
mkdir -p "$WORK/output" "$ROOT/run"
cp "$BASE/models/context.bin" "$WORK/context.bin"
cp "$BASE/models/input.raw" "$WORK/input.raw"
printf '%s\n' /run/input.raw > "$WORK/input_list.txt"
[ ! -e /dev/dma_heap/qcom,system ] && [ ! -L /dev/dma_heap/qcom,system ] || {{
  echo 'kebab-npu: dma-heap alias already exists; refusing to replace it' >&2; exit 58; }}
ln -s system /dev/dma_heap/qcom,system
mounted_dev=0
mounted_run=0
cleanup() {{
  rc=$?
  [ "$mounted_run" = 0 ] || umount "$ROOT/run" || true
  [ "$mounted_dev" = 0 ] || umount "$ROOT/dev" || true
  rm -f /dev/dma_heap/qcom,system
  exit "$rc"
}}
trap cleanup EXIT HUP INT TERM
mount --bind /dev "$ROOT/dev"
mounted_dev=1
mount --bind "$WORK" "$ROOT/run"
mounted_run=1
chroot "$ROOT" /system/bin/linker64 \
  --library-path /vendor/lib64/qairt:/vendor/lib64:/system/lib64 \
  /vendor/bin/qnn-net-run {arguments}
{output_checks}
'''
        return self.run(body, timeout=180)
